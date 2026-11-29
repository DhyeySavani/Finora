from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import io
import os
from pathlib import Path, PureWindowsPath
import re
from typing import Any
from uuid import UUID, uuid4

from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.models import Customer, DocumentChunk, TradeDocument
from app.services.embeddings import EmbeddingProvider

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".markdown"}
EXTENSION_TO_MIME = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
}
ALLOWED_MIMES = {
    "",
    "application/pdf",
    "text/plain",
    "text/markdown",
    "text/x-markdown",
    "application/octet-stream",
}
SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ \-]{0,250}$")
CURRENT_RAG_INDEXING_VERSION = "4"
PDF_NUMBERED_HEADING_RE = re.compile(r"^\d{1,2}\.\s+[A-Z].{3,}$")
PDF_LIST_OR_LABEL_RE = re.compile(
    r"^(?:[-*•]\s+|\d+\s+to\s+\d+\s+[A-Za-z ]+:|Over\s+\d+\s+[A-Za-z ]+:|Under\s+\d+\s+[A-Za-z ]+:|"
    r"\[[A-Z0-9 _—-]+\])"
)


class DocumentValidationError(ValueError):
    """Raised when an uploaded filename, file type, or size fails validation."""


class DocumentTooLargeError(DocumentValidationError):
    """Raised when uploaded file exceeds configured maximum byte limit."""


class EmptyDocumentError(DocumentValidationError):
    """Raised when uploaded file has zero bytes or no extractable text."""


class DocumentNotFoundError(LookupError):
    """Raised when a target document or linked customer cannot be found."""


@dataclass(frozen=True)
class ExtractedSegment:
    """Extracted text segment preserving optional PDF page number or Markdown section."""

    text: str
    page_number: int | None
    section_title: str | None


@dataclass(frozen=True)
class ChunkCandidate:
    """Deterministic text chunk queued for embedding and PostgreSQL persistence."""

    chunk_index: int
    chunk_text: str
    page_number: int | None
    section_title: str | None
    char_count: int
    content_hash: str


@dataclass(frozen=True)
class UploadIngestionOutcome:
    """Result returned by `ingest_document_upload`."""

    document: TradeDocument
    chunks_created: int
    duplicate_skipped: bool
    embedding_model: str | None
    embedding_dimensions: int | None
    message: str


@dataclass(frozen=True)
class SemanticSearchHit:
    """Single ranked vector-similarity result paired with parent metadata."""

    chunk: DocumentChunk
    document: TradeDocument
    customer_name: str | None
    similarity_score: float


def sanitize_source_filename(raw_filename: str | None) -> tuple[str, str]:
    """Validate uploaded filename strictly and return `(safe_basename, lowercase_ext)`."""
    if not raw_filename or not raw_filename.strip():
        raise DocumentValidationError("Uploaded filename is required.")

    raw_stripped = raw_filename.strip()
    # Reject explicit path traversal or path separators rather than silently stripping directories
    if (
        ".." in raw_stripped
        or "/" in raw_stripped
        or "\\" in raw_stripped
        or ":" in raw_stripped
        or "\x00" in raw_stripped
    ):
        raise DocumentValidationError(
            "Uploaded filename must not contain path separators or directory traversal sequences."
        )

    win_name = PureWindowsPath(raw_stripped).name
    posix_name = Path(win_name).name
    if not SAFE_FILENAME_RE.fullmatch(posix_name):
        raise DocumentValidationError(
            "Uploaded filename contains unsupported characters or invalid length."
        )

    ext = Path(posix_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentValidationError(
            f"Unsupported file extension '{ext or '(none)'}'. Supported types: .pdf, .txt, .md."
        )
    return posix_name, ext


def validate_upload_bytes(
    *,
    filename: str | None,
    content_type: str | None,
    data: bytes,
    max_bytes: int,
) -> tuple[str, str, str]:
    """Validate filename, MIME type, non-emptiness, and size limit."""
    safe_name, ext = sanitize_source_filename(filename)

    normalized_mime = (content_type or "").split(";")[0].strip().lower()
    if normalized_mime and normalized_mime not in ALLOWED_MIMES:
        raise DocumentValidationError(
            f"Unsupported content type '{normalized_mime}'. Only PDF, plain text, and Markdown are accepted."
        )

    if len(data) == 0:
        raise EmptyDocumentError("Uploaded file is empty (0 bytes).")
    if len(data) > max_bytes:
        raise DocumentTooLargeError(
            f"Uploaded file ({len(data)} bytes) exceeds maximum allowed limit ({max_bytes} bytes)."
        )

    resolved_mime = EXTENSION_TO_MIME[ext]
    return safe_name, ext, resolved_mime


def _unwrap_pdf_paragraph_lines(lines: list[str]) -> str:
    """Normalize hard PDF layout line wraps while gluing numbered headings to their first paragraph."""
    paragraphs: list[str] = []
    current_parts: list[str] = []
    pending_heading: str | None = None

    def _flush_current() -> None:
        nonlocal pending_heading
        if current_parts:
            text = " ".join(current_parts)
            text = re.sub(r"\s{2,}", " ", text).strip()
            if text:
                if pending_heading:
                    paragraphs.append(f"{pending_heading}\n{text}")
                    pending_heading = None
                else:
                    paragraphs.append(text)
            current_parts.clear()

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            _flush_current()
            continue

        if PDF_NUMBERED_HEADING_RE.match(stripped):
            _flush_current()
            if pending_heading:
                paragraphs.append(pending_heading)
            pending_heading = stripped
            continue

        if PDF_LIST_OR_LABEL_RE.match(stripped) and current_parts:
            _flush_current()

        if current_parts and current_parts[-1].endswith("-") and len(current_parts[-1]) > 3 and stripped[:1].islower():
            current_parts[-1] = current_parts[-1][:-1] + stripped
        else:
            current_parts.append(stripped)

        if stripped.endswith("]") and stripped.startswith("["):
            _flush_current()

    _flush_current()
    if pending_heading:
        paragraphs.append(pending_heading)
    return "\n\n".join(paragraphs)


def _extract_pdf_segments(data: bytes) -> tuple[list[ExtractedSegment], int, bool]:
    """Extract normalized per-page text preserving headings, lists, and accurate page numbers."""
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if getattr(reader, "is_encrypted", False):
            raise DocumentValidationError(
                "Encrypted or password-protected PDF files are not supported."
            )
        num_pages = len(reader.pages)
        if num_pages == 0:
            raise EmptyDocumentError("PDF contains zero pages.")

        segments: list[ExtractedSegment] = []
        total_chars = 0
        for idx, page in enumerate(reader.pages, start=1):
            raw_text = (page.extract_text() or "").strip()
            if raw_text:
                total_chars += len(raw_text)
                normalized = _unwrap_pdf_paragraph_lines(raw_text.splitlines())
                if normalized:
                    first_line = normalized.splitlines()[0].strip()[:120]
                    segments.append(
                        ExtractedSegment(
                            text=normalized,
                            page_number=idx,
                            section_title=first_line or f"Page {idx}",
                        )
                    )
    except (DocumentValidationError, EmptyDocumentError):
        raise
    except (PdfReadError, Exception) as exc:
        raise DocumentValidationError(f"Failed to parse PDF document: {exc.__class__.__name__}") from exc

    if total_chars < 10:
        return [], num_pages, True
    return segments, num_pages, False


def _extract_text_segments(data: bytes, *, is_markdown: bool) -> list[ExtractedSegment]:
    """Extract UTF-8 sections from `.txt` or `.md` bytes."""
    if b"\x00" in data:
        raise DocumentValidationError("Binary content detected inside text/Markdown upload.")
    try:
        decoded = data.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        raise DocumentValidationError(
            "Text or Markdown file must be valid UTF-8 encoded text."
        ) from exc

    cleaned = decoded.replace("\r\n", "\n").strip()
    if len(cleaned) < 5:
        raise EmptyDocumentError("Uploaded document contains insufficient readable text.")

    if not is_markdown:
        return [ExtractedSegment(text=cleaned, page_number=None, section_title="Full Text")]

    segments: list[ExtractedSegment] = []
    current_heading = "Overview"
    current_lines: list[str] = []

    for line in cleaned.split("\n"):
        heading_match = re.match(r"^\s{0,3}(#{1,4})\s+(.+?)\s*$", line)
        if heading_match:
            body = "\n".join(current_lines).strip()
            if body:
                segments.append(
                    ExtractedSegment(
                        text=body,
                        page_number=None,
                        section_title=current_heading[:200],
                    )
                )
            current_heading = heading_match.group(2).strip()[:200]
            current_lines = [line]
        else:
            current_lines.append(line)

    tail = "\n".join(current_lines).strip()
    if tail:
        segments.append(
            ExtractedSegment(
                text=tail,
                page_number=None,
                section_title=current_heading[:200],
            )
        )
    return segments


def _split_long_block(block: str, max_chars: int, overlap: int) -> list[str]:
    """Split an oversized block along whitespace boundaries with clean overlap."""
    if len(block) <= max_chars:
        return [block]

    parts: list[str] = []
    start = 0
    length = len(block)
    step_floor = max(50, max_chars - overlap)

    while start < length:
        end = min(length, start + max_chars)
        if end < length:
            split_at = block.rfind(" ", start + step_floor // 2, end)
            if split_at > start:
                end = split_at
        piece = block[start:end].strip()
        if piece:
            parts.append(piece)
        if end >= length:
            break
        start = max(start + 1, end - overlap)
    return parts


def _trim_overlap_to_word_boundary(text: str, overlap_chars: int) -> str:
    """Slice trailing context overlap forward to a clean word boundary without cutting words."""
    if overlap_chars <= 0 or not text:
        return ""
    if len(text) <= overlap_chars:
        return text.strip()
    start = len(text) - overlap_chars
    while start < len(text) and not text[start - 1].isspace():
        start += 1
    tail = text[start:].strip()
    return tail or text[-overlap_chars:].strip()


def chunk_segments(
    segments: list[ExtractedSegment],
    *,
    chunk_size_chars: int,
    chunk_overlap_chars: int,
) -> list[ChunkCandidate]:
    """Split extracted segments into overlapping passages preserving page/section references."""
    if chunk_size_chars < 100:
        raise ValueError("chunk_size_chars must be at least 100.")
    if chunk_overlap_chars < 0 or chunk_overlap_chars >= chunk_size_chars:
        raise ValueError("chunk_overlap_chars must be in [0, chunk_size_chars).")

    chunks: list[ChunkCandidate] = []
    next_index = 0

    for seg in segments:
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", seg.text) if p.strip()]
        if not paragraphs:
            continue

        expanded_units: list[str] = []
        for para in paragraphs:
            expanded_units.extend(_split_long_block(para, chunk_size_chars, chunk_overlap_chars))

        buffer = ""
        current_title = seg.section_title
        idx = 0
        while idx < len(expanded_units):
            unit = expanded_units[idx]
            idx += 1
            unit_first_line = unit.splitlines()[0].strip() if unit else ""
            unit_is_heading = bool(PDF_NUMBERED_HEADING_RE.match(unit_first_line))
            candidate = unit if not buffer else f"{buffer}\n\n{unit}"
            if len(candidate) <= chunk_size_chars:
                buffer = candidate
                continue

            # Avoid flushing an undersized header/banner stub before long prose: split at sentence boundaries
            if buffer and len(buffer) < chunk_size_chars // 2 and len(unit) > chunk_size_chars // 2:
                sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", unit) if s.strip()]
                if len(sentences) >= 2:
                    taken = 0
                    while taken < len(sentences):
                        nxt = sentences[taken]
                        prop = f"{buffer}\n\n{nxt}" if taken == 0 else f"{buffer} {nxt}"
                        if len(prop) <= chunk_size_chars:
                            buffer = prop
                            taken += 1
                        else:
                            break
                    if taken > 0 and taken < len(sentences):
                        remainder = " ".join(sentences[taken:])
                        expanded_units.insert(idx, remainder)
                        unit = ""

            if buffer:
                chunks.append(
                    ChunkCandidate(
                        chunk_index=next_index,
                        chunk_text=buffer,
                        page_number=seg.page_number,
                        section_title=current_title,
                        char_count=len(buffer),
                        content_hash=hashlib.sha256(buffer.encode("utf-8")).hexdigest(),
                    )
                )
                next_index += 1
                if not unit:
                    # Continuation after sentence-packed split always carries context overlap
                    overlap_tail = _trim_overlap_to_word_boundary(buffer, chunk_overlap_chars)
                    next_u = expanded_units[idx]
                    idx += 1
                    next_first = next_u.splitlines()[0].strip() if next_u else ""
                    if PDF_NUMBERED_HEADING_RE.match(next_first):
                        current_title = next_first[:180]
                    buffer = f"{overlap_tail} {next_u}".strip() if overlap_tail and len(overlap_tail) + 1 + len(next_u) <= chunk_size_chars else next_u[:chunk_size_chars]
                elif unit_is_heading:
                    # Do not bleed prior unrelated section body across a distinct numbered heading
                    buffer = unit[:chunk_size_chars]
                    current_title = unit_first_line[:180]
                else:
                    overlap_tail = _trim_overlap_to_word_boundary(buffer, chunk_overlap_chars)
                    if overlap_tail and len(overlap_tail) + 2 + len(unit) <= chunk_size_chars:
                        buffer = f"{overlap_tail}\n\n{unit}"
                    elif overlap_tail and len(unit) < chunk_size_chars:
                        budget = max(0, chunk_size_chars - len(unit) - 2)
                        trimmed = _trim_overlap_to_word_boundary(overlap_tail, budget)
                        buffer = f"{trimmed}\n\n{unit}" if trimmed else unit
                    else:
                        buffer = unit[:chunk_size_chars]
            else:
                buffer = unit
                if unit_is_heading:
                    current_title = unit_first_line[:180]

        if buffer:
            chunks.append(
                ChunkCandidate(
                    chunk_index=next_index,
                    chunk_text=buffer,
                    page_number=seg.page_number,
                    section_title=current_title,
                    char_count=len(buffer),
                    content_hash=hashlib.sha256(buffer.encode("utf-8")).hexdigest(),
                )
            )
            next_index += 1

    return chunks


def get_document_chunk_counts(db: Session, doc_ids: list[UUID]) -> dict[UUID, int]:
    """Return stored chunk counts keyed by `document_id`."""
    if not doc_ids:
        return {}
    rows = db.execute(
        select(DocumentChunk.document_id, func.count(DocumentChunk.id))
        .where(DocumentChunk.document_id.in_(doc_ids))
        .group_by(DocumentChunk.document_id)
    ).all()
    return {doc_id: int(cnt) for doc_id, cnt in rows}


def ingest_document_upload(
    db: Session,
    *,
    embedder: EmbeddingProvider,
    filename: str | None,
    content_type: str | None,
    file_bytes: bytes,
    document_id: UUID | None = None,
    name: str | None = None,
    doc_type: str | None = None,
    customer_id: UUID | None = None,
    shipment_ref: str | None = None,
    is_demo_document: bool = True,
    force_reindex: bool = False,
    settings: Settings | None = None,
) -> UploadIngestionOutcome:
    """Validate, extract text, chunk, embed locally via Ollama, and persist idempotently."""
    cfg = settings or get_settings()
    safe_name, ext, resolved_mime = validate_upload_bytes(
        filename=filename,
        content_type=content_type,
        data=file_bytes,
        max_bytes=cfg.rag_max_upload_bytes,
    )

    content_hash = hashlib.sha256(file_bytes).hexdigest()

    # Check duplicate upload by SHA-256 content hash first (idempotency across uploads)
    existing_by_hash = db.scalar(
        select(TradeDocument)
        .options(joinedload(TradeDocument.customer))
        .where(TradeDocument.content_hash == content_hash)
    )
    if (
        not force_reindex
        and existing_by_hash is not None
        and existing_by_hash.indexing_status == "indexed"
    ):
        existing_count = get_document_chunk_counts(db, [existing_by_hash.id]).get(
            existing_by_hash.id, 0
        )
        if existing_count > 0:
            return UploadIngestionOutcome(
                document=existing_by_hash,
                chunks_created=0,
                duplicate_skipped=True,
                embedding_model=embedder.model,
                embedding_dimensions=embedder.dimensions,
                message=(
                    f"Duplicate content detected (SHA-256 match); reused existing indexed "
                    f"document '{existing_by_hash.name}' with {existing_count} stored chunks."
                ),
            )

    # Resolve target TradeDocument if attaching to existing record or verifying customer_id
    target_doc: TradeDocument | None = None
    if document_id is not None:
        target_doc = db.get(TradeDocument, document_id)
        if target_doc is None:
            raise DocumentNotFoundError(f"Target trade document {document_id} was not found.")
        if (
            existing_by_hash is not None
            and existing_by_hash.id != target_doc.id
            and existing_by_hash.indexing_status == "indexed"
        ):
            raise DocumentValidationError(
                "Identical file content is already indexed under a different document record."
            )
    elif existing_by_hash is not None:
        target_doc = existing_by_hash

    resolved_customer: Customer | None = None
    if customer_id is not None:
        resolved_customer = db.get(Customer, customer_id)
        if resolved_customer is None:
            raise DocumentNotFoundError(f"Customer {customer_id} was not found.")

    # Extract text / detect scanned PDFs
    if ext == ".pdf":
        segments, page_count, needs_ocr = _extract_pdf_segments(file_bytes)
    else:
        segments = _extract_text_segments(file_bytes, is_markdown=ext in (".md", ".markdown"))
        page_count = None
        needs_ocr = False

    today = date.today()
    now_utc = datetime.now(timezone.utc)

    if target_doc is None:
        doc_title = (name or "").strip() or Path(safe_name).stem.replace("_", " ").replace("-", " ").title()
        target_doc = TradeDocument(
            external_id=f"upl-{uuid4().hex[:12]}",
            customer_id=customer_id,
            invoice_id=None,
            name=doc_title[:200],
            doc_type=(doc_type or "Trade Reference").strip()[:100],
            shipment_ref=(shipment_ref or "GENERAL-EXPORT").strip()[:100],
            origin_port="Ahmedabad / Indian Export Hub",
            destination_port="Global Trade Lanes",
            status="Complete",
            last_updated=today,
            deadline_date=today,
            issuing_authority="Meridian Textiles Demo Repository",
            notes="Local uploaded synthetic document for semantic RAG retrieval.",
            source_filename=safe_name,
            mime_type=resolved_mime,
            file_size_bytes=len(file_bytes),
            content_hash=content_hash,
            indexing_status="pending",
            indexing_error=None,
            page_count=page_count,
            is_demo_document=is_demo_document,
            indexed_at=None,
        )
        db.add(target_doc)
    else:
        target_doc.source_filename = safe_name
        target_doc.mime_type = resolved_mime
        target_doc.file_size_bytes = len(file_bytes)
        target_doc.content_hash = content_hash
        target_doc.page_count = page_count
        target_doc.is_demo_document = is_demo_document
        target_doc.indexing_error = None
        if customer_id is not None:
            target_doc.customer_id = customer_id
        if doc_type:
            target_doc.doc_type = doc_type.strip()[:100]
        if shipment_ref:
            target_doc.shipment_ref = shipment_ref.strip()[:100]

    if needs_ocr:
        target_doc.indexing_status = "needs_ocr"
        target_doc.indexing_error = (
            "PDF contains no extractable text layer and appears scanned; OCR is unsupported in Step 9."
        )
        db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == target_doc.id))
        db.commit()
        db.refresh(target_doc)
        return UploadIngestionOutcome(
            document=target_doc,
            chunks_created=0,
            duplicate_skipped=False,
            embedding_model=None,
            embedding_dimensions=None,
            message="Uploaded PDF metadata, but document requires OCR (no extractable text).",
        )

    chunk_candidates = chunk_segments(
        segments,
        chunk_size_chars=cfg.rag_chunk_size_chars,
        chunk_overlap_chars=cfg.rag_chunk_overlap_chars,
    )
    if not chunk_candidates:
        raise EmptyDocumentError("No non-empty text chunks could be extracted from document.")

    # Generate embeddings before mutating chunk rows so upstream failure rolls back cleanly
    vectors = embedder.embed_documents([c.chunk_text for c in chunk_candidates])

    db.flush()
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == target_doc.id))

    customer_name = resolved_customer.name if resolved_customer else (
        target_doc.customer.name if target_doc.customer else None
    )

    for candidate, vector in zip(chunk_candidates, vectors, strict=True):
        db.add(
            DocumentChunk(
                document_id=target_doc.id,
                chunk_index=candidate.chunk_index,
                chunk_text=candidate.chunk_text,
                page_number=candidate.page_number,
                section_title=candidate.section_title,
                char_count=candidate.char_count,
                content_hash=candidate.content_hash,
                embedding=vector,
                embedding_model=embedder.model,
                chunk_metadata={
                    "source_filename": safe_name,
                    "doc_type": target_doc.doc_type,
                    "customer_name": customer_name,
                    "shipment_ref": target_doc.shipment_ref,
                    "is_demo_document": target_doc.is_demo_document,
                    "indexing_version": CURRENT_RAG_INDEXING_VERSION,
                },
            )
        )

    target_doc.indexing_status = "indexed"
    target_doc.indexing_error = None
    target_doc.indexed_at = now_utc
    db.commit()
    db.refresh(target_doc)

    return UploadIngestionOutcome(
        document=target_doc,
        chunks_created=len(chunk_candidates),
        duplicate_skipped=False,
        embedding_model=embedder.model,
        embedding_dimensions=embedder.dimensions,
        message=(
            f"Successfully extracted and indexed {len(chunk_candidates)} chunk(s) "
            f"using {embedder.model} ({embedder.dimensions}d)."
        ),
    )


def search_document_chunks(
    db: Session,
    *,
    embedder: EmbeddingProvider,
    query: str,
    top_k: int = 5,
    document_id: UUID | None = None,
    customer_id: UUID | None = None,
    doc_type: str | None = None,
    shipment_ref: str | None = None,
    min_similarity: float = -1.0,
) -> list[SemanticSearchHit]:
    """Perform exact pgvector cosine similarity search over indexed trade document chunks."""
    cleaned_query = (query or "").strip()
    if len(cleaned_query) < 2:
        raise DocumentValidationError("Search query must contain at least 2 non-whitespace characters.")

    query_vector = embedder.embed_query(cleaned_query)
    distance_expr = DocumentChunk.embedding.cosine_distance(query_vector).label("cosine_distance")

    stmt: Select[Any] = (
        select(DocumentChunk, TradeDocument, Customer.name, distance_expr)
        .join(TradeDocument, DocumentChunk.document_id == TradeDocument.id)
        .outerjoin(Customer, TradeDocument.customer_id == Customer.id)
        .where(TradeDocument.indexing_status == "indexed")
    )

    if document_id is not None:
        stmt = stmt.where(DocumentChunk.document_id == document_id)
    if customer_id is not None:
        stmt = stmt.where(TradeDocument.customer_id == customer_id)
    if doc_type and doc_type.strip():
        stmt = stmt.where(TradeDocument.doc_type.ilike(f"%{doc_type.strip()}%"))
    if shipment_ref and shipment_ref.strip():
        stmt = stmt.where(TradeDocument.shipment_ref == shipment_ref.strip())

    stmt = stmt.order_by(distance_expr.asc()).limit(top_k)
    rows = db.execute(stmt).all()

    hits: list[SemanticSearchHit] = []
    for chunk, doc, customer_name, raw_dist in rows:
        similarity = max(-1.0, min(1.0, 1.0 - float(raw_dist)))
        if similarity < min_similarity:
            continue
        hits.append(
            SemanticSearchHit(
                chunk=chunk,
                document=doc,
                customer_name=customer_name,
                similarity_score=round(similarity, 6),
            )
        )
    return hits


def list_trade_documents(
    db: Session,
    *,
    indexing_status: str | None = None,
    doc_type: str | None = None,
    customer_id: UUID | None = None,
    status_filter: str | None = None,
) -> tuple[list[TradeDocument], dict[UUID, int]]:
    """Return trade documents ordered cleanly along with per-document chunk counts."""
    stmt = (
        select(TradeDocument)
        .options(joinedload(TradeDocument.customer))
        .order_by(TradeDocument.created_at.desc(), TradeDocument.external_id.asc())
    )
    if indexing_status:
        stmt = stmt.where(TradeDocument.indexing_status == indexing_status)
    if doc_type:
        stmt = stmt.where(TradeDocument.doc_type.ilike(f"%{doc_type.strip()}%"))
    if customer_id is not None:
        stmt = stmt.where(TradeDocument.customer_id == customer_id)
    if status_filter:
        stmt = stmt.where(TradeDocument.status == status_filter)

    docs = list(db.scalars(stmt).all())
    counts = get_document_chunk_counts(db, [d.id for d in docs])
    return docs, counts


def get_trade_document_detail(
    db: Session,
    *,
    document_id: UUID,
) -> tuple[TradeDocument, list[DocumentChunk]]:
    """Return one TradeDocument and its ordered chunks, or raise DocumentNotFoundError."""
    doc = db.scalar(
        select(TradeDocument)
        .options(joinedload(TradeDocument.customer), joinedload(TradeDocument.chunks))
        .where(TradeDocument.id == document_id)
    )
    if doc is None:
        raise DocumentNotFoundError(f"Trade document {document_id} was not found.")
    return doc, list(doc.chunks)
