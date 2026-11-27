import json
import os

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.index_demo_documents import DEMO_CORPUS_SPECS, ensure_demo_corpus_indexed
from app.models import Customer, Invoice, TradeDocument
from app.services.documents import ingest_document_upload
from app.services.embeddings import build_embedding_provider
from evals.run_evals import (
    DATASETS_DIR,
    evaluate_citation_grounding,
    evaluate_financial_tools,
    evaluate_rag_retrieval,
    render_markdown_summary,
)
from tests.test_documents_rag import DeterministicTestEmbedder


def test_demo_corpus_indexer_is_idempotent_and_preserves_user_and_financial_data(
    db_session: Session,
) -> None:
    """Demo indexing CLI must ingest 4 docs once, skip repeats cleanly, and preserve user/financial rows."""
    embedder = DeterministicTestEmbedder()
    demo_names = [spec.filename for spec in DEMO_CORPUS_SPECS]
    db_session.execute(delete(TradeDocument).where(TradeDocument.source_filename.in_(demo_names)))
    db_session.flush()

    initial_invoices = db_session.scalar(select(func.count()).select_from(Invoice))
    initial_customers = db_session.scalar(select(func.count()).select_from(Customer))

    # Add a simulated user-uploaded document before running demo indexer
    user_doc = ingest_document_upload(
        db_session,
        embedder=embedder,
        filename="user_custom_contract.txt",
        content_type="text/plain",
        file_bytes=b"Custom buyer agreement terms preserved during demo corpus sync.",
        doc_type="Buyer Contract",
        is_demo_document=False,
    )

    first = ensure_demo_corpus_indexed(db_session, embedder=embedder)
    assert first["demo_documents_expected"] == 4
    assert first["indexed_now"] == 4
    assert first["skipped_existing"] == 0
    assert first["demo_chunks_stored"] >= 4

    # Re-run: skips all 4 without creating duplicate embeddings
    second = ensure_demo_corpus_indexed(db_session, embedder=embedder)
    assert second["indexed_now"] == 0
    assert second["skipped_existing"] == 4
    assert second["chunks_created_now"] == 0
    assert second["demo_chunks_stored"] == first["demo_chunks_stored"]

    # Preserves user-uploaded document and existing seeded financial records
    assert db_session.get(TradeDocument, user_doc.document.id) is not None
    assert db_session.scalar(select(func.count()).select_from(Invoice)) == initial_invoices
    assert db_session.scalar(select(func.count()).select_from(Customer)) == initial_customers

    # Step 12: Stale indexing_version on one demo doc triggers clean in-place re-index preserving ID & user docs
    from app.models import DocumentChunk

    first_pdf_id = first["documents"][0]["document_id"]
    stale_chunks = list(
        db_session.scalars(
            select(DocumentChunk).where(DocumentChunk.document_id == first_pdf_id)
        ).all()
    )
    assert stale_chunks
    for c in stale_chunks:
        c.chunk_metadata = {**(c.chunk_metadata or {}), "indexing_version": "1"}
    db_session.flush()

    third = ensure_demo_corpus_indexed(db_session, embedder=embedder)
    assert third["indexed_now"] == 1
    assert third["skipped_existing"] == 3
    assert third["documents"][0]["action"] == "reindexed"
    assert third["documents"][0]["document_id"] == first_pdf_id
    assert db_session.get(TradeDocument, user_doc.document.id) is not None
    assert db_session.scalar(select(func.count()).select_from(Invoice)) == initial_invoices


def test_eval_datasets_metrics_financial_tools_and_citation_grounding(
    db_session: Session,
) -> None:
    """Validate evaluation datasets, RAG retrieval metrics, financial accuracy, and citation safety checks."""
    rag_ds = json.loads((DATASETS_DIR / "rag_eval_dataset.json").read_text(encoding="utf-8"))
    fin_ds = json.loads((DATASETS_DIR / "financial_eval_dataset.json").read_text(encoding="utf-8"))
    assert len(rag_ds["cases"]) >= 12
    assert len(fin_ds["cases"]) >= 10
    assert any(not c["should_find_evidence"] for c in rag_ds["cases"])
    assert any(c.get("metadata_filters") for c in rag_ds["cases"])

    embedder = DeterministicTestEmbedder()
    demo_names = [spec.filename for spec in DEMO_CORPUS_SPECS]
    db_session.execute(delete(TradeDocument).where(TradeDocument.source_filename.in_(demo_names)))
    db_session.flush()
    demo_summary = ensure_demo_corpus_indexed(db_session, embedder=embedder)

    rag_results = evaluate_rag_retrieval(db_session, embedder=embedder)
    assert rag_results["evidence_cases_count"] >= 12
    assert 0.0 <= rag_results["metrics"]["recall_at_1"]["value"] <= 1.0
    assert 0.0 <= rag_results["metrics"]["recall_at_3"]["value"] <= 1.0
    assert 0.0 <= rag_results["metrics"]["mrr_at_3"]["value"] <= 1.0
    assert rag_results["metrics"]["metadata_filter_accuracy"]["numerator"] >= 1

    fin_results = evaluate_financial_tools(db_session)
    assert fin_results["passed"] == fin_results["total_cases"]
    assert fin_results["pass_rate"]["value"] == 1.0

    cit_results = evaluate_citation_grounding(embedder=embedder, db=db_session)
    by_id = {c["id"]: c["status"] for c in cit_results["checks"]}
    for required_id in ("ground-01", "ground-02", "ground-03", "ground-05", "ground-06"):
        assert by_id[required_id] == "PASS"

    md = render_markdown_summary(
        {
            "generated_at": "2026-11-27T00:00:00Z",
            "demo_corpus": demo_summary,
            "rag_retrieval": rag_results,
            "financial_tools": fin_results,
            "citation_grounding": cit_results,
        }
    )
    assert "Recall@1:" in md
    assert "Citation Grounding & Prompt-Injection Defense" in md


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_OLLAMA_EMBED_TESTS", "").strip() != "1",
    reason="Requires RUN_LIVE_OLLAMA_EMBED_TESTS=1 with local Ollama nomic-embed-text.",
)
def test_live_ollama_citation_grounding_full_pass() -> None:
    """Verify all 6/6 citation provenance, fact support, abstention, and injection checks with nomic-embed-text."""
    cit_results = evaluate_citation_grounding(embedder=build_embedding_provider())
    assert cit_results["passed"] == 6
    assert cit_results["total_checks"] == 6
    assert cit_results["pass_rate"]["value"] == 1.0
