# Finora 2.0 Evaluation Suite (Step 11)

Reproducible local AI/ML evaluation harness for **Finora 2.0**:
- **100% Free & Local:** Uses PostgreSQL 16 + `pgvector`, local Ollama `nomic-embed-text` (768-d embeddings), and deterministic/mocked agent synthesis separated strictly from expensive local CPU `qwen3:4b-instruct` runs.
- **Zero Synthetic Score Inflation:** All RAG queries are grounded directly in `backend/demo_documents/`, all financial expectations are derived directly from `backend/app/db/seed.py`, and numerators/denominators + per-case failures are reported verbatim.

## Quick Reproduction (Windows PowerShell)

1. Prepare the persistent demo corpus (safe & idempotent; skips existing docs without duplicating chunks or resetting financial data):
   ```powershell
   cd c:\Users\admin\Downloads\Finora_AI_ML\Finora\backend
   .\.venv\Scripts\python.exe -m app.db.index_demo_documents
   ```

2. Run the full PostgreSQL + `nomic-embed-text` evaluation suite (writes JSON + Markdown outputs under `evals/results/`):
   ```powershell
   cd c:\Users\admin\Downloads\Finora_AI_ML\Finora\backend
   .\.venv\Scripts\python.exe -m evals.run_evals
   ```

3. *(Optional, single-query live CPU Qwen3 sanity check ~45–75s)*:
   ```powershell
   .\.venv\Scripts\python.exe -m evals.run_evals --include-live-llm
   ```
