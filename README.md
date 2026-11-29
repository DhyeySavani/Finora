# Finora — Context-Aware AI Financial Co-Pilot

> **Portfolio Disclaimer:** Finora 2.0 is a free, locally executed AI/ML engineering portfolio project built around synthetic export-finance records (fictional company: *Meridian Textiles Pvt Ltd*, base currency INR). It is not a commercial banking product or financial advisory service.

Finora helps small and mid-sized international trade teams track multi-currency export receivables, analyze foreign-exchange exposure, inspect monthly working-capital forecasts, manage statutory shipping paperwork, and query both structured PostgreSQL data and unstructured trade documents through a grounded local AI Co-Pilot.

---

## 1. Problem Statement

Cross-border exporters routinely manage disconnected spreadsheets for USD/EUR/GBP receivables, manual INR sensitivity scenarios, and compliance PDFs/checklists (bills of lading, certificates of origin, documentary credits, escalation rules). Off-the-shelf cloud chatbots create three practical risks for financial workflows:

1. **Data privacy & API cost:** Exporting sensitive invoice schedules and trade contracts to paid third-party APIs is often unacceptable for SMEs and student/research deployments.
2. **Numerical & currency hallucination:** LLMs frequently mix currency symbols (e.g., placing `₹` in front of USD totals), invent arithmetic totals, or drift across floating-point approximations.
3. **Ungrounded document citations:** Naive RAG systems can fabricate page numbers, cite non-existent files, or follow untrusted prompt-injection instructions hidden inside uploaded PDFs.

Finora addresses these constraints using a **100% local, zero-API-cost stack** backed by strict Pydantic schemas, read-only PostgreSQL function tools, server-side citation provenance validation, and reproducible evaluations.

---

## 2. Main Capabilities

- **Executive Financial Overview:** Live PostgreSQL KPI aggregations (`Outstanding Receivables`, `FX Exposure`, `Overdue Invoices`, `Opening Cash`), priority operational alerts, and 3M/6M cash-flow liquidity charts.
- **Invoices & Payments Management:** Server-side filtering (status, currency, free-text search), accessible column sorting, invoice breakdown modals, and reversible `Mark Paid` / `Revert to Unpaid` workflows persisted in PostgreSQL.
- **FX Risk & Stress Testing:** PostgreSQL currency exposure snapshots (`USD`, `EUR`, `GBP`) paired with an interactive `-25%` to `+25%` INR sensitivity simulator.
- **Cash Flow Forecast:** 3-month and 6-month deterministic monthly schedules stored in PostgreSQL with explicit deficit detection (e.g., Month 3 Jan 2027 outflow excess).
- **Trade Documents & Local Semantic Search:** Compliance table alongside `.pdf`, `.txt`, and `.md` ingestion, local 768-dimensional `nomic-embed-text` embeddings, and pgvector cosine-similarity search with similarity scores and chunk inspection.
- **AI Financial Co-Pilot (Tool Calling + RAG):** Local `qwen3:4b-instruct` orchestrator connected to eight read-only PostgreSQL/pgvector tools, persistent multi-turn conversation memory, currency label normalization, and server-verified document citations.

---

## 3. Technology Stack

| Layer | Technologies Used |
|---|---|
| **Frontend** | React 18, TypeScript, Vite 5, Tailwind CSS 3, Recharts, Lucide React |
| **Backend API** | Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, `httpx`, `pypdf` |
| **Database & Vector Store** | PostgreSQL 16 + `pgvector` (`Vector(768)` embeddings with cosine similarity `<=>`) |
| **Local AI Inference** | Ollama running locally (`qwen3:4b-instruct` for tool-calling chat, `nomic-embed-text` for 768-d embeddings) |
| **Infrastructure & Testing** | Docker Compose (`pgvector/pgvector:pg16` + FastAPI container option), `pytest`, Node `node:test`, custom RAG/financial evaluation harness |

---

## 4. High-Level Architecture

```mermaid
flowchart LR
    UI["React + TypeScript SPA<br/>(Vite :3000)"] -->|HTTP / JSON| API["FastAPI REST API<br/>(/api/v1/* :8000)"]
    API --> FIN["Finance Service<br/>(Decimal + FX Rules)"]
    API --> DOCS["Document RAG Service<br/>(pypdf + 900c Chunker)"]
    API --> AGENT["Agent Orchestrator<br/>(Max 5 Iterations)"]

    AGENT <-->|Tool Calls & JSON| OLLAMA_LLM["Local Ollama LLM<br/>(qwen3:4b-instruct :11434)"]
    DOCS <-->|/api/embed (768-d)| OLLAMA_EMB["Local Ollama Embeddings<br/>(nomic-embed-text :11434)"]

    AGENT -->|Validated Read-Only Tools| REG["8-Tool Registry<br/>(extra=forbid Schemas)"]
    AGENT --> MEM["Conversation Memory<br/>(Last 20 Turns)"]

    FIN --> DB[("PostgreSQL 16 + pgvector<br/>Invoices, FX, Cash Flow,<br/>Conversations, Document Chunks")]
    REG --> DB
    DOCS --> DB
    MEM --> DB
```

Detailed sequence diagrams, schemas, and security controls live in [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md).

---

## 5. Financial Agent & Function-Calling Workflow

1. **Request Validation:** `POST /api/v1/agent/chat` accepts `{ message, conversation_id? }` validated by `AgentChatRequest` (`ConfigDict(extra="forbid")`).
2. **Bounded Tool Loop:** `run_agent_chat` loads up to `AGENT_MAX_HISTORY_MESSAGES` (default `20`) recent user/assistant messages and iterates up to `AGENT_MAX_ITERATIONS` (default `5`) rounds with `qwen3:4b-instruct`.
3. **Approved Read-Only Tools:** Only the 8 tools registered in `TOOL_REGISTRY` (`backend/app/agent/tools.py`) can run—no SQL generation, no mutations, and strict Pydantic argument schemas rejecting unknown fields (`extra="forbid"`):
   - `search_invoices`, `get_invoice_details`, `get_overdue_invoices`, `get_outstanding_balances_by_currency`, `get_overview_summary`, `get_cash_flow_forecast`, `get_fx_rates`, and `search_trade_documents`.
4. **Structured Output & Sanitization:** Final model output must validate against `AgentLLMOutput` (`answer`, `data_as_of`, `currency_breakdown`, `warnings`, `is_simulated_data`, `citations`), and currency prose is sanitized against misplaced `₹` prefixes on USD/EUR/GBP amounts.

---

## 6. Document RAG & Semantic Retrieval

- **Ingestion (`POST /api/v1/documents/upload` & `app.db.index_demo_documents`):** Accepts `.pdf`, `.txt`, and `.md`/`.markdown` files up to `5 MB` (`RAG_MAX_UPLOAD_BYTES`), computes SHA-256 content hashes for idempotency, extracts PDF pages via `pypdf` (with line-unwrapping and heading cleanup), and flags 0-text scanned PDFs cleanly as `needs_ocr`.
- **Chunking & Embeddings:** Segments are split deterministically (`900` chars max, `150` chars overlap) while retaining `page_number` and `section_title`, then embedded into 768-dimensional vectors using local `nomic-embed-text` (`OllamaEmbeddingProvider`).
- **pgvector Cosine Search:** `POST /api/v1/documents/search` and the agent's `search_trade_documents` tool query `document_chunks` via `Vector(768)` cosine distance (`1 - cosine_distance`), supporting metadata filters (`doc_type`, `shipment_ref`, `customer`).

---

## 7. PostgreSQL Conversation Memory

Multi-turn context persists across browser refreshes in two PostgreSQL tables (`alembic/versions/544802991ea7_add_conversation_memory_tables.py`):

- `conversations`: UUID primary key, title, timestamps.
- `conversation_messages`: ordered by `sequence_number` (`user`, `assistant`, `tool` roles), storing assistant tool names and `structured_payload` (`data_as_of`, `currency_breakdown`, `citations`, `warnings`, `model`).

The frontend stores only the active `conversation_id` UUID in `sessionStorage` (`finora.copilot.conversation_id`), validates UUID format before calling `GET /api/v1/agent/conversations/{id}`, and restores verified history cards cleanly.

---

## 8. Financial Accuracy & Citation Validation

- **Arbitrary-Precision Monetary Arithmetic:** Invoice amounts, INR equivalents, and FX rates use `Decimal` values quantized cleanly (`ROUND_HALF_UP`) and serialized as formatted strings to prevent JavaScript float drift.
- **Multi-Currency Safety:** Co-Pilot prompts and FX services forbid adding USD, EUR, GBP, and INR without explicit `rate_to_inr` and `rate_effective_date` provenance (`2026-10-26` snapshot).
- **Server-Side Citation Provenance (`validate_and_resolve_citations`):** Every citation in `AgentLLMOutput.citations` must match an actual `chunk_id`, `document_id`, `page_number`, and `source_filename` returned by PostgreSQL retrieval in that conversation. Invented citations are stripped with explicit warning notices; no-evidence responses clear citations automatically; document text is treated strictly as untrusted data to defend against prompt injection.

---

## 9. Screenshots & Demo Walkthrough

All screenshots below are genuine captures from the locally running Finora stack (`1440×900`):

| Financial Overview (`PostgreSQL Live`) | Invoices & Payments (`Reversible Workflow`) |
|---|---|
| ![Financial Overview](./docs/screenshots/01-financial-overview.png) | ![Invoices and Payments](./docs/screenshots/02-invoices-payments.png) |

| FX Risk & Sensitivity Stress Test | 6-Month Cash Flow Forecast |
|---|---|
| ![FX Risk Sensitivity](./docs/screenshots/03-fx-risk-sensitivity.png) | ![Cash Flow Forecast](./docs/screenshots/04-cash-flow-forecast.png) |

| Trade Documents & `pgvector` Search | AI Co-Pilot (`qwen3:4b-instruct` + Verified Citations)* |
|---|---|
| ![Trade Documents Semantic Search](./docs/screenshots/05-documents-semantic-search.png) | ![AI Co-Pilot Live RAG](./docs/screenshots/06-ai-copilot-rag-citations.png) |

<sub>*Screenshot 06 reuses the verified live local Ollama Qwen3 4B RAG capture from Step 10 prior to the final sidebar label rename (`BorderPilot` → `Finora`).</sub>

---

## 10. Local Installation & Setup

Finora uses **Docker Compose for PostgreSQL 16 + `pgvector`** and **native Windows host Ollama** for local inference (`127.0.0.1:11434`).

```powershell
# 1. Configure environment placeholders
Copy-Item .env.example .env

# 2. Start PostgreSQL 16 + pgvector container
docker compose up -d db

# 3. Pull required free local Ollama models
ollama pull qwen3:4b-instruct
ollama pull nomic-embed-text

# 4. Set up Python backend environment, run migrations, seed DB & index demo docs
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.db.seed
.\.venv\Scripts\python.exe -m app.db.index_demo_documents

# 5. Start FastAPI backend (Terminal 1)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 6. Install & start React frontend (Terminal 2, from Finora root)
npm install
npm run dev -- --host 127.0.0.1 --port 3000
```

Full step-by-step instructions (including full-stack Docker option and troubleshooting) are in [docs/LOCAL_SETUP_AND_TROUBLESHOOTING.md](./docs/LOCAL_SETUP_AND_TROUBLESHOOTING.md).

---

## 11. Automated Tests & Evaluation Methodology

- **Backend Integration & Unit Tests (`pytest`):** Covers Alembic migrations/constraints, deterministic financial services, CRUD & rollback behavior, upload validation, citation rejection/prompt-injection defense, mocked LLM tool loops, and live PostgreSQL + Ollama `nomic-embed-text` semantic search (`RUN_LIVE_DB_TESTS=1`, `RUN_LIVE_OLLAMA_EMBED_TESTS=1`).
- **Frontend Regression Tests (`node tests/run-copilot-tests.mjs`):** Validates arbitrary-precision decimal formatting, UUID session guards, chat/document API clients, timeout/offline error recovery UI, accessibility attributes, and live PostgreSQL screen guards.
- **Reproducible Evaluation Harness (`backend/evals/run_evals.py`):** Evaluates 16 curated RAG queries (14 positive evidence queries grounded in `backend/demo_documents/` + 2 negative/out-of-domain isolation queries), 13 deterministic/multi-turn financial tool checks, and 6 citation/injection grounding checks without synthetic score inflation.

---

## 12. Measured Evaluation Results

Latest verified measurements (detailed breakdown & per-case analysis in [docs/EVALUATION_RESULTS.md](./docs/EVALUATION_RESULTS.md)):

| Suite / Metric | Measured Result | Scope / Conditions |
|---|---|---|
| **Backend `pytest`** | **48 passed, 2 skipped** (15.83 s) | Live PostgreSQL + `nomic-embed-text`; 2 optional live-LLM agent tests skipped unless flagged |
| **Frontend Tests & Build** | **11 / 11 passed**; `tsc` & `vite build` **PASS** | Split chunks: app `153.51 kB`, vendor `233.51 kB`, charts `333.04 kB` |
| **RAG Recall@1 / Recall@3** | **13/14 (92.86%)** / **14/14 (100%)** | Real PostgreSQL `pgvector` + `nomic-embed-text` across 4 indexed docs (16 chunks) |
| **RAG MRR@3 & Fact Coverage** | **0.9643** / **14/14 (100% Top-3)** | Metadata filter accuracy: **3/3 (100%)** |
| **Retrieval Latency** | **308.45 ms mean** (285.55–333.08 ms warm) | Embed query + pgvector cosine ranking on local Windows host |
| **Financial & Security Checks** | **13/13** financial / **6/6** citation & injection | Deterministic tool assertions & schema-enforced provenance checks |
| **Live Local Qwen3 CPU Latency** | **~31–69 s per turn** | Measured in Steps 7.2, 10 (`68.7s` RAG), and 12 (`38.57s` negative query) on CPU |

> **Truthfulness & Measurement Caveats:**
> - RAG metrics apply strictly to a small, synthetic **4-document** corpus (16 chunks), not an enterprise document archive.
> - Deterministic financial tool checks validate tool selection/outputs under controlled test harnesses and are **not equivalent to comprehensive live-LLM benchmark accuracy**.
> - Server-side citation provenance verifies that citations match retrieved database chunks, but **does not guarantee all generated natural-language prose is factually accurate**.
> - Out-of-domain abstention is **not guaranteed for every unseen user query** (uncalibrated raw cosine similarity on `rag-15` returned 3 candidate hits with `0.667` score prior to LLM abstention filtering).

---

## 13. Current Limitations

- **CPU-Only Inference Speed:** Local `qwen3:4b-instruct` runs on CPU (`~30–70s` per chat turn) because GPU acceleration was deferred in Step 7.2 to prioritize portability and stability.
- **Simulated Financial & Trade Corpus:** Invoices, FX benchmark rates (`USD=₹85, EUR=₹99, GBP=₹113` as of `2026-10-26`), 6-month cash-flow projections, and indexed documents are synthetic demonstration fixtures.
- **UI-Only Document Compliance Toggle:** Invoice payment status persists to PostgreSQL, whereas toggling a compliance document row's `Complete`/`Pending` status in `DocumentsScreen` updates local React state only (upload/indexing persists to PostgreSQL).
- **No Built-In OCR or Multi-User Auth:** Image-only scanned PDFs are detected cleanly as `Needs OCR` without executing OCR, and the single-company prototype has no authentication or RBAC layer.

---

## 14. Future Improvements

1. Enable CUDA/GPU acceleration or quantized 7B–8B local models for sub-5-second streaming responses.
2. Add hybrid lexical (BM25/tsvector) + pgvector retrieval with calibrated minimum similarity thresholds for stricter automatic no-evidence gating.
3. Integrate local OCR (e.g., Tesseract / PaddleOCR) for scanned customs PDFs flagged `Needs OCR`.
4. Persist document compliance status updates (`PATCH /api/v1/documents/{id}/status`) and live FX rate feeds.
5. Add multi-tenant authentication, RBAC, and CI GitHub Actions workflows for automated test/build gates.

---

## 15. Documentation & Licensing Note

- [System & AI Architecture](./docs/ARCHITECTURE.md)
- [Local Windows Setup & Troubleshooting](./docs/LOCAL_SETUP_AND_TROUBLESHOOTING.md)
- [Evaluation Methodology & Honest Limitations](./docs/EVALUATION_RESULTS.md)
- [GitHub Portfolio & Security Review](./docs/GITHUB_PORTFOLIO_AND_SECURITY.md)

**License Notice:** Open-source dependency attributions are summarized in [docs/GITHUB_PORTFOLIO_AND_SECURITY.md](./docs/GITHUB_PORTFOLIO_AND_SECURITY.md). Repository license selection awaits explicit approval from the project owner.
