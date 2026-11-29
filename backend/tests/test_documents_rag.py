import hashlib
import io
import math
import os
from pathlib import Path
import re
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
from pypdf import PdfWriter
import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.v1.documents import get_embedding_provider
from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app
from app.models import Customer, DocumentChunk, TradeDocument
from app.services.embeddings import (
    EmbeddingProviderError,
    EmbeddingUnavailableError,
    OllamaEmbeddingProvider,
)

DEMO_DOCS_DIR = Path(__file__).resolve().parents[1] / "demo_documents"


class DeterministicTestEmbedder:
    """Offline 768-d hash-projection embedder implementing cosine relevance without network/LLM calls."""

    def __init__(self, model: str = "mock-nomic-embed-text", dimensions: int = 768) -> None:
        self.model = model
        self.dimensions = dimensions
        self.calls: list[list[str]] = []

    def _project(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        if not tokens:
            vec[0] = 1.0
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [self._project(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        self.calls.append([text])
        return self._project(text)


def _make_doc_client(db_session: Session, embedder=None) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    if embedder is not None:
        app.dependency_overrides[get_embedding_provider] = lambda: embedder
    return TestClient(app)


def _build_blank_scanned_pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=400)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_ollama_embedding_provider_validation_and_error_handling() -> None:
    """Verify /api/embed request format, vector dimension checks, finite validation, and errors."""
    valid_vec = [0.01 * ((i % 7) + 1) for i in range(768)]

    def ok_transport(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embed"
        return httpx.Response(200, json={"model": "nomic-embed-text", "embeddings": [valid_vec]})

    provider = OllamaEmbeddingProvider(
        Settings(_env_file=None, ollama_embed_model="nomic-embed-text", ollama_embed_dimensions=768),
        transport=httpx.MockTransport(ok_transport),
    )
    vec = provider.embed_query("overdue payment terms")
    assert len(vec) == 768
    assert all(math.isfinite(x) for x in vec)

    # Wrong vector dimensions rejected cleanly
    bad_dim_provider = OllamaEmbeddingProvider(
        Settings(_env_file=None, ollama_embed_dimensions=768),
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3]]})
        ),
    )
    with pytest.raises(EmbeddingProviderError, match="dimension mismatch"):
        bad_dim_provider.embed_query("test")

    # Non-finite vector values rejected
    nan_vec = list(valid_vec)
    nan_vec[5] = float("nan")
    non_finite_provider = OllamaEmbeddingProvider(
        Settings(_env_file=None, ollama_embed_dimensions=768),
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                content=b'{"embeddings": [[' + b",".join([b"0.1"] * 767 + [b"NaN"]) + b"]]}",
                headers={"Content-Type": "application/json"},
            )
        ),
    )
    with pytest.raises(EmbeddingProviderError):
        non_finite_provider.embed_query("test")

    # Offline / model-not-found / timeout error mapping
    offline_provider = OllamaEmbeddingProvider(
        Settings(_env_file=None),
        transport=httpx.MockTransport(
            lambda req: (_ for _ in ()).throw(httpx.ConnectError("refused", request=req))
        ),
    )
    with pytest.raises(EmbeddingUnavailableError):
        offline_provider.embed_query("test")


def test_upload_pdf_txt_markdown_idempotent_and_search(db_session: Session) -> None:
    """Ingest real PDF, TXT, MD; verify chunks, duplicates, filters, ranking, and provenance."""
    embedder = DeterministicTestEmbedder()
    pdf_path = DEMO_DOCS_DIR / "01_meridian_export_payment_terms_guide.pdf"
    md_path = DEMO_DOCS_DIR / "02_export_shipping_and_port_instructions.md"
    txt_path = DEMO_DOCS_DIR / "03_trade_compliance_export_checklist.txt"
    assert pdf_path.exists() and md_path.exists() and txt_path.exists()

    # Isolate inside rolled-back SAVEPOINT so persisted demo corpus does not short-circuit upload assertions
    db_session.execute(
        delete(TradeDocument).where(
            TradeDocument.source_filename.in_([pdf_path.name, md_path.name, txt_path.name])
        )
    )
    db_session.flush()

    alpine = db_session.scalar(select(Customer).where(Customer.name == "Alpine Imports"))
    assert alpine is not None

    with _make_doc_client(db_session, embedder) as client:
        # 1. Multi-page PDF ingestion
        r_pdf = client.post(
            "/api/v1/documents/upload",
            files={"file": (pdf_path.name, pdf_path.read_bytes(), "application/pdf")},
            data={"name": "Export Payment Terms Guide", "doc_type": "Payment Policy"},
        )
        assert r_pdf.status_code == 201
        d_pdf = r_pdf.json()
        assert d_pdf["duplicate_skipped"] is False
        assert d_pdf["chunks_created"] >= 2
        assert d_pdf["document"]["indexing_status"] == "indexed"
        assert d_pdf["document"]["page_count"] == 2
        assert d_pdf["embedding_dimensions"] == 768
        pdf_doc_id = d_pdf["document"]["id"]

        # Verify page numbers stored in document detail endpoint
        detail_pdf = client.get(f"/api/v1/documents/{pdf_doc_id}")
        assert detail_pdf.status_code == 200
        pages_seen = {c["page_number"] for c in detail_pdf.json()["chunks"]}
        assert pages_seen == {1, 2}

        # 2. Duplicate upload -> idempotent skip without inserting extra chunks
        before_chunks = db_session.scalar(
            select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == pdf_doc_id)
        )
        r_dup = client.post(
            "/api/v1/documents/upload",
            files={"file": (pdf_path.name, pdf_path.read_bytes(), "application/pdf")},
        )
        assert r_dup.status_code == 201
        assert r_dup.json()["duplicate_skipped"] is True
        assert r_dup.json()["chunks_created"] == 0
        after_chunks = db_session.scalar(
            select(func.count()).select_from(DocumentChunk).where(DocumentChunk.document_id == pdf_doc_id)
        )
        assert after_chunks == before_chunks

        # 3. Markdown & TXT uploads linked to customer / doc_type
        r_md = client.post(
            "/api/v1/documents/upload",
            files={"file": (md_path.name, md_path.read_bytes(), "text/markdown")},
            data={
                "name": "Shipping & Port Instructions",
                "doc_type": "Logistics Guide",
                "shipment_ref": "EXP-2026-441",
                "customer_id": str(alpine.id),
            },
        )
        assert r_md.status_code == 201
        md_doc_id = r_md.json()["document"]["id"]
        md_detail = client.get(f"/api/v1/documents/{md_doc_id}").json()
        assert any(c["section_title"] for c in md_detail["chunks"])

        r_txt = client.post(
            "/api/v1/documents/upload",
            files={"file": (txt_path.name, txt_path.read_bytes(), "text/plain")},
            data={
                "name": "Trade Compliance Checklist",
                "doc_type": "Compliance Checklist",
                "shipment_ref": "EXP-2026-460",
            },
        )
        assert r_txt.status_code == 201

        # 4. List endpoint preserves seeded metadata docs + newly indexed docs
        listed = client.get("/api/v1/documents")
        assert listed.status_code == 200
        assert listed.json()["total"] >= 10

        # 5. Semantic search with ranking & metadata filters
        search_resp = client.post(
            "/api/v1/documents/search",
            json={
                "query": "Alpine Imports Hamburg Certificate of Origin customs clearance",
                "top_k": 3,
                "customer_id": str(alpine.id),
            },
        )
        assert search_resp.status_code == 200
        s_data = search_resp.json()
        assert s_data["total_hits"] >= 1
        assert all(hit["customer_id"] == str(alpine.id) for hit in s_data["results"])
        assert s_data["results"][0]["source_filename"] == md_path.name
        assert s_data["results"][0]["section_title"] is not None

        # Payment terms PDF search finds page references cleanly
        pdf_search = client.post(
            "/api/v1/documents/search",
            json={
                "query": "Net 30 Net 35 overdue receivables escalation protocol",
                "top_k": 3,
                "doc_type": "Payment Policy",
            },
        )
        assert pdf_search.status_code == 200
        pdf_hits = pdf_search.json()["results"]
        assert pdf_hits
        assert all(h["document_id"] == pdf_doc_id for h in pdf_hits)
        assert all(h["page_number"] in (1, 2) for h in pdf_hits)


def test_document_upload_rejections_needs_ocr_and_rollback(db_session: Session) -> None:
    """Validate unsafe paths, unsupported/oversized/empty files, needs_ocr PDFs, and rollback."""
    embedder = DeterministicTestEmbedder()

    with _make_doc_client(db_session, embedder) as client:
        # Unsupported extension
        assert client.post(
            "/api/v1/documents/upload",
            files={"file": ("malware.exe", b"MZbinary", "application/octet-stream")},
        ).status_code == 400

        # Path traversal attempt rejected
        assert client.post(
            "/api/v1/documents/upload",
            files={"file": ("../../etc/passwd.txt", b"hello world text", "text/plain")},
        ).status_code == 400

        # Empty file rejected cleanly (422)
        assert client.post(
            "/api/v1/documents/upload",
            files={"file": ("empty.txt", b"", "text/plain")},
        ).status_code == 422

        # Binary garbage disguised as .txt rejected cleanly
        assert client.post(
            "/api/v1/documents/upload",
            files={"file": ("fake.txt", b"\x00\xff\xfe\x00binary", "text/plain")},
        ).status_code == 400

        # Oversized file (> 5 MB default) rejected cleanly (413)
        big_bytes = b"A" * (5 * 1024 * 1024 + 128)
        assert client.post(
            "/api/v1/documents/upload",
            files={"file": ("huge.txt", big_bytes, "text/plain")},
        ).status_code == 413

        # Scanned PDF without text layer receives explicit needs_ocr status & zero chunks
        scanned_pdf = _build_blank_scanned_pdf_bytes()
        r_scan = client.post(
            "/api/v1/documents/upload",
            files={"file": ("scanned_bill.pdf", scanned_pdf, "application/pdf")},
        )
        assert r_scan.status_code == 201
        d_scan = r_scan.json()
        assert d_scan["document"]["indexing_status"] == "needs_ocr"
        assert d_scan["document"]["page_count"] == 1
        assert d_scan["chunks_created"] == 0
        assert "ocr" in d_scan["document"]["indexing_error"].lower()

        # Unknown document / customer lookups return 404
        assert client.get(f"/api/v1/documents/{uuid4()}").status_code == 404
        assert client.post(
            "/api/v1/documents/upload",
            files={"file": ("doc.txt", b"Valid sample trade note.", "text/plain")},
            data={"customer_id": str(uuid4())},
        ).status_code == 404

    # Embedding provider failure rolls back cleanly without orphan chunks or doc rows
    class FailingEmbedder:
        model = "nomic-embed-text"
        dimensions = 768

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            raise EmbeddingUnavailableError("Ollama offline during rollback test")

        def embed_query(self, text: str) -> list[float]:
            raise EmbeddingUnavailableError("Ollama offline during rollback test")

    initial_docs = db_session.scalar(select(func.count()).select_from(TradeDocument))
    initial_chunks = db_session.scalar(select(func.count()).select_from(DocumentChunk))

    with _make_doc_client(db_session, FailingEmbedder()) as client:
        r_fail = client.post(
            "/api/v1/documents/upload",
            files={"file": ("rollback_test.txt", b"Meridian synthetic payment note text.", "text/plain")},
        )
        assert r_fail.status_code == 503

    assert db_session.scalar(select(func.count()).select_from(TradeDocument)) == initial_docs
    assert db_session.scalar(select(func.count()).select_from(DocumentChunk)) == initial_chunks


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_OLLAMA_EMBED_TESTS", "").strip() != "1",
    reason="Live Ollama embedding test requires RUN_LIVE_OLLAMA_EMBED_TESTS=1 with nomic-embed-text running.",
)
def test_live_ollama_nomic_embed_and_semantic_search(db_session: Session) -> None:
    """Real end-to-end ingestion & pgvector cosine retrieval using Ollama nomic-embed-text."""
    demo_files = [
        ("01_meridian_export_payment_terms_guide.pdf", "application/pdf", "Payment Policy"),
        ("02_export_shipping_and_port_instructions.md", "text/markdown", "Logistics Guide"),
        ("03_trade_compliance_export_checklist.txt", "text/plain", "Compliance Checklist"),
        ("04_documentary_credit_presentation_notes.md", "text/markdown", "Documentary Credit"),
    ]
    db_session.execute(
        delete(TradeDocument).where(
            TradeDocument.source_filename.in_([fname for fname, _, _ in demo_files])
        )
    )
    db_session.flush()

    with _make_doc_client(db_session) as client:
        total_chunks = 0
        for fname, mime, dtype in demo_files:
            fpath = DEMO_DOCS_DIR / fname
            resp = client.post(
                "/api/v1/documents/upload",
                files={"file": (fname, fpath.read_bytes(), mime)},
                data={"doc_type": dtype, "is_demo_document": "true"},
            )
            assert resp.status_code == 201
            body = resp.json()
            assert body["document"]["indexing_status"] == "indexed"
            assert body["embedding_model"] == "nomic-embed-text"
            assert body["embedding_dimensions"] == 768
            total_chunks += body["chunks_created"]

        assert total_chunks >= 4

        # Query 1: Payment terms & overdue escalation (PDF multi-page match)
        q1 = client.post(
            "/api/v1/documents/search",
            json={"query": "What are Meridian standard Net 30 and overdue escalation tiers?", "top_k": 3},
        )
        assert q1.status_code == 200
        q1_data = q1.json()
        assert q1_data["embedding_model"] == "nomic-embed-text"
        assert q1_data["embedding_dimensions"] == 768
        assert q1_data["total_hits"] >= 1
        assert q1_data["results"][0]["source_filename"] == "01_meridian_export_payment_terms_guide.pdf"
        assert q1_data["results"][0]["similarity_score"] > 0.3

        # Query 2: Marine Cargo Insurance / Certificate of Origin compliance
        q2 = client.post(
            "/api/v1/documents/search",
            json={"query": "What cargo insurance clause and HS code checks are required for export customs?", "top_k": 3},
        )
        assert q2.status_code == 200
        q2_data = q2.json()
        assert q2_data["total_hits"] >= 1
        top_sources = {h["source_filename"] for h in q2_data["results"]}
        assert (
            "03_trade_compliance_export_checklist.txt" in top_sources
            or "04_documentary_credit_presentation_notes.md" in top_sources
        )


def test_step12_pdf_line_unwrap_section_headings_and_clean_overlap() -> None:
    """Step 12: PDF hard line wraps and numbered section headers produce coherent unbroken passages."""
    from app.services.documents import _extract_pdf_segments, chunk_segments

    pdf_bytes = (DEMO_DOCS_DIR / "01_meridian_export_payment_terms_guide.pdf").read_bytes()
    segments, page_count, needs_ocr = _extract_pdf_segments(pdf_bytes)
    assert page_count == 2
    assert needs_ocr is False
    assert [s.page_number for s in segments] == [1, 2]
    assert "Kyoto Home Goods" in segments[0].text
    assert "January 2027 reflects" in segments[1].text

    chunks = chunk_segments(segments, chunk_size_chars=900, chunk_overlap_chars=150)
    assert any("Kyoto Home Goods" in c.chunk_text for c in chunks)
    assert any(
        "January 2027" in c.chunk_text and "raw cotton procurement" in c.chunk_text
        for c in chunks
    )
    assert any("4. Cash Flow Procurement" in (c.section_title or "") for c in chunks)
