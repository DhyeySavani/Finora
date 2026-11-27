# Finora 2.0 — Evaluation Methodology & Results

All metrics below are reproduced directly from `Finora/backend/evals/run_evals.py` against local PostgreSQL 16 + `pgvector` and local Ollama `nomic-embed-text` (`768` dimensions), combined with prior verified CPU runs for `qwen3:4b-instruct`.

---

## 1. Benchmark Summary

| Category | Measured Result | Methodology / Tool |
|---|---|---|
| **RAG Corpus Size** | `4` synthetic demo docs, `16` indexed chunks | `backend/demo_documents/` (`indexing_version="4"`) |
| **RAG Evaluation Dataset** | `16` queries (`14` positive evidence, `2` negative/isolation) | `backend/evals/datasets/rag_eval_dataset.json` |
| **Recall@1** | **13 / 14 (92.86%)** | Real pgvector cosine search (`nomic-embed-text`) |
| **Recall@3** | **14 / 14 (100.00%)** | Expected source doc ranked in Top 3 hits |
| **MRR@3** | **13.5 / 14 (0.9643)** | Mean Reciprocal Rank at cutoff 3 |
| **Supporting Fact Coverage (Top 3)** | **14 / 14 (100.00%)** | Expected domain facts present in Top 3 chunks |
| **Metadata Filter Accuracy** | **3 / 3 (100.00%)** | `doc_type` & scope isolation checks (`rag-13`, `rag-14`, `rag-16`) |
| **Retrieval Latency** | **308.45 ms mean** (min `285.55`, median `309.54`, p95 `323.91`, max `333.08`; cold-start ~`687.44 ms`) | End-to-end query embedding + pgvector cosine ranking |
| **Negative / No-Evidence Isolation** | `rag-16`: **PASS** (`0` hits via filter); `rag-15`: **PARTIAL** (`3` raw candidate hits, `top_sim = 0.667284`) | `rag-15` abstained cleanly at Qwen3 generation stage in Step 12 |
| **Financial Tool Checks** | **13 / 13 PASSED** | `backend/evals/datasets/financial_eval_dataset.json` (deterministic & multi-turn tool assertions) |
| **Citation Provenance & Security Checks** | **6 / 6 PASSED** | Real embeddings; rejects invented IDs, wrong page numbers, prompt-injection payloads, and no-evidence citations |
| **Live Local Qwen3 CPU Inference** | Positive RAG turn: **68.7 s** (Step 10); Negative no-evidence turn: **38.57 s** (Step 12); Multi-turn range: **31–39 s** (Step 7.2) | Real Ollama `qwen3:4b-instruct` CPU inference |

---

## 2. Per-Case RAG Retrieval Breakdown (Verified Step 14 Run)

- **`rag-01` through `rag-06`, `rag-08` through `rag-14`:** Rank `1`, Recall@1 = `YES`, Recall@3 = `YES`, Supporting Facts = `100%` (including `doc_type` filtered `rag-13` Payment Policy and `rag-14` Logistics Guide).
- **`rag-07` (`export_compliance_coo`):** Ranked `2` (Recall@1 = `NO`, Recall@3 = `YES`, Supporting Facts = `2/2`).
- **`rag-16` (`no_evidence_metadata_isolation`):** `PASS` (`0` hits returned under isolated metadata filter).
- **`rag-15` (`no_evidence_out_of_domain`):** Reported `PARTIAL` at raw vector-retrieval level (`3` nearest-neighbor hits returned, max similarity `0.667284`) because pgvector returns uncalibrated nearest neighbors unless filtered by calibrated threshold; downstream Qwen3 evidence rules (`SYSTEM_INSTRUCTIONS` Rule 3 + `_NO_EVIDENCE_RE` citation clearing) verify and reject unsupported citations at response validation time.

---

## 3. Important Engineering & Evaluation Caveats

1. **Small Synthetic Corpus:** Evaluation scores measure retrieval over **4 synthetic trade documents (`16` chunks)** authored for Finora; they do not extrapolate to noisy, heterogeneous 10,000+ document enterprise repositories.
2. **Deterministic Tool Checks vs. Full Live-LLM Benchmarking:** The `13/13` financial checks assert deterministic SQL/Decimal tool execution and schema contracts via controlled test providers rather than running expensive repeated end-to-end live-LLM stochastic sampling.
3. **Citation Provenance vs. Factual Prose Accuracy:** Server-side verification guarantees that attached citation cards come genuinely from retrieved PostgreSQL chunks with matching `document_id`, `chunk_id`, `source_filename`, and `page_number`. It **does not guarantee** that every sentence in the LLM's natural-language prose is 100% error-free.
4. **Out-of-Domain Abstention Boundary:** Because semantic embeddings return nearest neighbors even for unrelated concepts (`rag-15` top similarity `0.667`), out-of-domain abstention cannot be mathematically guaranteed for every unseen user query without calibrated similarity thresholds + cross-encoder reranking.
5. **Hardware Latency:** Local `qwen3:4b-instruct` runs on CPU in `30–70 seconds` per conversational turn depending on prompt/tool-result context length.
