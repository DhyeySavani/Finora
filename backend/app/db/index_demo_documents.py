"""Idempotent CLI and service helper to index Finora's 4 synthetic demo trade documents."""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import DocumentChunk, TradeDocument
from app.services.documents import (
    CURRENT_RAG_INDEXING_VERSION,
    get_document_chunk_counts,
    ingest_document_upload,
)
from app.services.embeddings import EmbeddingProvider, build_embedding_provider

DEMO_DOCS_DIR = Path(__file__).resolve().parents[2] / "demo_documents"


@dataclass(frozen=True)
class DemoDocumentSpec:
    """Metadata specification for one canonical synthetic Finora demo document."""

    filename: str
    content_type: str
    name: str
    doc_type: str
    shipment_ref: str = "ALL-EXPORT"


DEMO_CORPUS_SPECS: tuple[DemoDocumentSpec, ...] = (
    DemoDocumentSpec(
        filename="01_meridian_export_payment_terms_guide.pdf",
        content_type="application/pdf",
        name="Meridian Export Payment Terms & Receivables Guide",
        doc_type="Payment Policy",
        shipment_ref="ALL-EXPORT",
    ),
    DemoDocumentSpec(
        filename="02_export_shipping_and_port_instructions.md",
        content_type="text/markdown",
        name="Export Shipping & Port Instructions",
        doc_type="Logistics Guide",
        shipment_ref="ALL-EXPORT",
    ),
    DemoDocumentSpec(
        filename="03_trade_compliance_export_checklist.txt",
        content_type="text/plain",
        name="Finora Trade Compliance Preparation Checklist",
        doc_type="Compliance Checklist",
        shipment_ref="ALL-EXPORT",
    ),
    DemoDocumentSpec(
        filename="04_documentary_credit_presentation_notes.md",
        content_type="text/markdown",
        name="Documentary Credit & Presentation Notes",
        doc_type="Documentary Credit",
        shipment_ref="ALL-EXPORT",
    ),
)


def ensure_demo_corpus_indexed(
    db: Session,
    *,
    embedder: EmbeddingProvider | None = None,
    docs_dir: Path | None = None,
) -> dict[str, Any]:
    """Idempotently ingest the 4 synthetic demo trade documents into PostgreSQL + pgvector.

    - Skips any document whose SHA-256 content hash is already indexed with >= 1 chunk.
    - Never duplicates chunk embeddings.
    - Never deletes or modifies user-uploaded documents or seeded financial records.
    """
    corpus_dir = docs_dir or DEMO_DOCS_DIR
    active_embedder: EmbeddingProvider | None = embedder

    per_document: list[dict[str, Any]] = []
    indexed_now = 0
    skipped_existing = 0
    total_chunks_created = 0

    for spec in DEMO_CORPUS_SPECS:
        file_path = corpus_dir / spec.filename
        if not file_path.exists():
            raise FileNotFoundError(f"Missing required synthetic demo document: {file_path}")

        raw_bytes = file_path.read_bytes()
        content_hash = hashlib.sha256(raw_bytes).hexdigest()

        existing = db.scalar(
            select(TradeDocument).where(TradeDocument.content_hash == content_hash)
        )
        is_stale_version = False
        if existing is not None and existing.indexing_status == "indexed":
            chunk_metas = list(
                db.scalars(
                    select(DocumentChunk.chunk_metadata).where(
                        DocumentChunk.document_id == existing.id
                    )
                ).all()
            )
            existing_chunks = len(chunk_metas)
            if existing_chunks > 0 and all(
                isinstance(meta, dict)
                and meta.get("indexing_version") == CURRENT_RAG_INDEXING_VERSION
                for meta in chunk_metas
            ):
                skipped_existing += 1
                per_document.append(
                    {
                        "source_filename": spec.filename,
                        "document_id": str(existing.id),
                        "external_id": existing.external_id,
                        "doc_type": existing.doc_type,
                        "action": "skipped_existing",
                        "chunks_created": 0,
                        "stored_chunks": existing_chunks,
                        "page_count": existing.page_count,
                        "indexing_version": CURRENT_RAG_INDEXING_VERSION,
                        "content_hash": content_hash,
                    }
                )
                continue
            is_stale_version = True

        if active_embedder is None:
            active_embedder = build_embedding_provider()

        outcome = ingest_document_upload(
            db,
            embedder=active_embedder,
            filename=spec.filename,
            content_type=spec.content_type,
            file_bytes=raw_bytes,
            document_id=existing.id if (existing is not None and is_stale_version) else None,
            name=spec.name,
            doc_type=spec.doc_type,
            shipment_ref=spec.shipment_ref,
            is_demo_document=True,
            force_reindex=is_stale_version,
        )
        stored_chunks = get_document_chunk_counts(db, [outcome.document.id]).get(
            outcome.document.id, 0
        )
        if outcome.duplicate_skipped:
            skipped_existing += 1
            action = "skipped_existing"
        else:
            indexed_now += 1
            total_chunks_created += outcome.chunks_created
            action = "reindexed" if is_stale_version else "indexed"

        per_document.append(
            {
                "source_filename": spec.filename,
                "document_id": str(outcome.document.id),
                "external_id": outcome.document.external_id,
                "doc_type": outcome.document.doc_type,
                "action": action,
                "chunks_created": outcome.chunks_created,
                "stored_chunks": stored_chunks,
                "page_count": outcome.document.page_count,
                "indexing_version": CURRENT_RAG_INDEXING_VERSION,
                "content_hash": content_hash,
            }
        )

    demo_hashes = [row["content_hash"] for row in per_document]
    demo_doc_ids = list(
        db.scalars(select(TradeDocument.id).where(TradeDocument.content_hash.in_(demo_hashes))).all()
    )
    demo_chunks_total = (
        int(
            db.scalar(
                select(func.count())
                .select_from(DocumentChunk)
                .where(DocumentChunk.document_id.in_(demo_doc_ids))
            )
            or 0
        )
        if demo_doc_ids
        else 0
    )
    total_docs_in_db = int(db.scalar(select(func.count()).select_from(TradeDocument)) or 0)
    total_indexed_in_db = int(
        db.scalar(
            select(func.count())
            .select_from(TradeDocument)
            .where(TradeDocument.indexing_status == "indexed")
        )
        or 0
    )
    total_chunks_in_db = int(db.scalar(select(func.count()).select_from(DocumentChunk)) or 0)

    return {
        "demo_documents_expected": len(DEMO_CORPUS_SPECS),
        "indexed_now": indexed_now,
        "skipped_existing": skipped_existing,
        "chunks_created_now": total_chunks_created,
        "demo_chunks_stored": demo_chunks_total,
        "total_documents_in_db": total_docs_in_db,
        "total_indexed_documents_in_db": total_indexed_in_db,
        "total_chunks_in_db": total_chunks_in_db,
        "documents": per_document,
    }


def main() -> None:
    """CLI entrypoint to prepare Finora's local demo RAG corpus."""
    with SessionLocal() as db:
        summary = ensure_demo_corpus_indexed(db)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
