# Finora 2.0 — System & AI Architecture

This document describes the **actual implemented architecture** in the Finora codebase (`Finora/src/`, `Finora/backend/app/`). Every component, schema, tool name, and constraint listed here maps directly to existing source files.

---

## 1. End-to-End Request & Data Flow

```mermaid
sequenceDiagram
    actor User
    participant UI as React Co-Pilot (useCopilotChat.ts)
    participant API as FastAPI (/api/v1/agent/chat)
    participant Orch as Agent Orchestrator (orchestrator.py)
    participant LLM as Ollama qwen3:4b-instruct
    participant Tools as Tool Registry (8 Read-Only Tools)
    participant Embed as Ollama nomic-embed-text
    participant DB as PostgreSQL 16 + pgvector

    User->>UI: Ask financial or trade-doc question
    UI->>API: POST { message, conversation_id? }
    API->>Orch: run_agent_chat(db, provider, user_message)
    Orch->>DB: Load/create conversation + last 20 turns
    loop Up to AGENT_MAX_ITERATIONS (default 5)
        Orch->>LLM: System prompt + history + 8 compact tool schemas
        LLM-->>Orch: Tool call(s) OR final JSON answer
        alt Tool Call Requested
            Orch->>Tools: Validate Pydantic schema (extra=forbid)
            opt search_trade_documents
                Tools->>Embed: Embed query (768-d vector)
                Embed-->>Tools: Query vector
                Tools->>DB: pgvector <=> cosine similarity query + filters
            end
            opt Financial Tool (invoices/FX/cash-flow)
                Tools->>DB: Read-only SQLAlchemy Decimal queries
            end
            DB-->>Tools: Verified DB rows / ranked chunks
            Tools-->>Orch: Structured JSON tool result
        end
    end
    Orch->>Orch: Validate AgentLLMOutput + strip invalid citations + sanitize currency labels
    Orch->>DB: Persist user, tool, and assistant messages (transaction commit)
    Orch-->>API: AgentChatResponse
    API-->>UI: Verified answer, currency_breakdown, citations, warnings
```

---

## 2. Frontend Architecture (`src/`)

- **Routing & State Coordination (`src/App.tsx`):** Tab-based workspace switching across 6 screens (`overview`, `invoices`, `fx-risk`, `cash-flow`, `documents`, `copilot`) with centralized modal focus management (`src/hooks/useModalFocus.ts`) and undoable toast notifications (`src/components/common/Toast.tsx`).
- **Typed API Client (`src/api/client.ts`):** Uses `VITE_API_BASE_URL` (default `http://127.0.0.1:8000`) and wraps network/HTTP errors into `ApiError` so components render explicit PostgreSQL/Ollama retry banners without silently substituting static mock data.
- **Co-Pilot State Hook (`src/hooks/useCopilotChat.ts`):** Persists only the current `conversation_id` UUID in `sessionStorage` (`finora.copilot.conversation_id`), verifies UUID structure client-side before restoring history via `GET /api/v1/agent/conversations/{id}`, and formats monetary amounts from decimal strings (`formatDecimalCurrencyDisplay`) without floating-point rounding drift.

---

## 3. FastAPI Endpoint Surface (`backend/app/api/`)

| Method & Path | Module | Purpose |
|---|---|---|
| `GET /health` | `api/routes/health.py` | Database connectivity & health probe |
| `GET /api/v1/overview` | `api/v1/overview.py` | KPI summary, currency buckets, FX exposures, top overdue invoice |
| `GET /api/v1/invoices`, `GET /api/v1/invoices/{id}` | `api/v1/invoices.py` | Paginated search/filter/sort invoice list & detail |
| `PATCH /api/v1/invoices/{id}/status` | `api/v1/invoices.py` | Update invoice status (`Paid` / `Overdue` / `Due soon` / `Upcoming`) with rollback |
| `GET /api/v1/cash-flow` | `api/v1/cash_flow.py` | Monthly forecast rows & totals (`3` or `6` months) |
| `GET /api/v1/documents`, `GET /api/v1/documents/{id}` | `api/v1/documents.py` | Trade document list & stored semantic chunk details |
| `POST /api/v1/documents/upload` | `api/v1/documents.py` | Multipart `.pdf`/`.txt`/`.md` ingestion, hash deduplication, local chunk embedding |
| `POST /api/v1/documents/search` | `api/v1/documents.py` | Direct semantic cosine-similarity search with metadata filters |
| `POST /api/v1/agent/chat` | `api/v1/agent.py` | Read-only tool-calling AI Co-Pilot turn with PostgreSQL persistence |
| `GET /api/v1/agent/conversations/{conversation_id}` | `api/v1/agent.py` | Chronological persisted conversation history retrieval |

---

## 4. Eight Read-Only Agent Tools (`backend/app/agent/tools.py`)

All tool parameter schemas inherit from `pydantic.BaseModel` with `ConfigDict(extra="forbid")`. Schema decoration metadata (`title`, nullable `anyOf` branches) is stripped via `_compact_tool_parameters` to reduce prompt token usage while keeping all regex patterns, bounds, and types intact.

| Tool Name | Validation Schema | Backend Service / Data Scope |
|---|---|---|
| `search_invoices` | `SearchInvoicesArgs` (`status`, `customer`, `currency`, `search`, `sort_by`, `sort_order`, `limit <= 50`) | `query_invoices_paginated` |
| `get_invoice_details` | `GetInvoiceDetailsArgs` (`invoice_id` UUID or `invoice_number`, `reference_date`) | `get_invoice_by_id` / lookup |
| `get_overdue_invoices` | `GetOverdueInvoicesArgs` (`reference_date`, `target_currency`, `fx_as_of_date`) | `get_overdue_invoices`, `get_overdue_totals_by_currency` |
| `get_outstanding_balances_by_currency` | `GetOutstandingBalancesArgs` (`target_currency`, `fx_as_of_date`) | `get_currency_wise_outstanding`, `convert_currency_totals` |
| `get_overview_summary` | `GetOverviewSummaryArgs` (`target_currency`, `fx_as_of_date`, `reference_date`) | `get_overview_metrics` |
| `get_cash_flow_forecast` | `GetCashFlowForecastArgs` (`months 1..24`, `start_date`, `end_date`) | `get_cash_flow_summary` |
| `get_fx_rates` | `GetFXRatesArgs` (`base_currency`, `quote_currency`, `as_of_date`) | PostgreSQL `fx_rates` table |
| `search_trade_documents` | `SearchTradeDocumentsArgs` (`query`, `top_k 1..8`, `doc_type`, `shipment_ref`, `customer`) | `search_document_chunks` (`nomic-embed-text` + pgvector) |

---

## 5. Structured Schemas & Multi-Turn Memory (`backend/app/schemas/agent.py`)

- **`AgentLLMOutput` (`extra="forbid"`):** Enforces `answer` (`min_length=1`), `data_as_of` (`"2026-10-26"`), `currency_breakdown` (`list[AgentCurrencyAmount]`), `warnings`, `is_simulated_data`, and `citations` (`list[AgentDocumentCitation]`).
- **`AgentCurrencyAmount`:** Restricts `currency` to `Literal["USD", "EUR", "GBP", "INR"]`, validates `rate_to_inr` via regex `^\d+(?:\.\d{1,6})?$` and `Decimal > 0`, and validates ISO calendar dates on `rate_effective_date`.
- **Persistence (`conversations` & `conversation_messages`):** Each `run_agent_chat` transaction stores the user turn, tool execution trace, and assistant turn with sequential numbering (`sequence_number`). Follow-up prompts load up to `AGENT_MAX_HISTORY_MESSAGES` (`20`) prior turns.

---

## 6. Document Ingestion, Chunking & pgvector Retrieval (`backend/app/services/documents.py`)

```mermaid
flowchart TD
    Upload["Uploaded File (.pdf / .txt / .md <= 5 MB)"] --> Val["Validate Filename Regex, Extension, MIME, Non-Empty"]
    Val --> Hash["Compute SHA-256 Content Hash<br/>(Skip Duplicate if Already Indexed v4)"]
    Hash --> Extract{"File Type"}
    Extract -->|.pdf| PDF["pypdf PdfReader per page<br/>+ PDF Line Unwrapping & Heading Cleanup"]
    Extract -->|.txt / .md| TXT["UTF-8 / Latin-1 Text Extraction<br/>+ Markdown Heading Detection"]
    PDF -->|0 extractable chars| OCR["Mark indexing_status = needs_ocr<br/>Return explicit warning"]
    PDF -->|Text present| Chunk["Deterministic Chunker<br/>900 chars max, 150 chars overlap"]
    TXT --> Chunk
    Chunk --> Emb["Ollama /api/embed<br/>(nomic-embed-text, 768 dims)"]
    Emb --> Store["Atomic PostgreSQL Insert<br/>trade_documents + document_chunks (Vector 768)"]
```

- **Retrieval Scoring:** Query strings are embedded locally via `OllamaEmbeddingProvider.embed_query` (`768` dimensions). SQLAlchemy executes `1 - DocumentChunk.embedding.cosine_distance(query_vec)` against PostgreSQL `pgvector`, optionally filtered by `doc_type`, `shipment_ref`, or `customer`.

---

## 7. Grounding, Financial Precision & Security Controls

1. **Verified Citation Provenance (`orchestrator.py` `validate_and_resolve_citations`):**
   - Citations emitted by `qwen3:4b-instruct` are accepted **only** if `(chunk_id, document_id, source_filename, page_number)` exactly match chunks returned by `search_trade_documents` in the current turn or persisted turn history.
   - Any mismatched/invented citation is stripped and appended to `warnings`.
   - When the model reports no evidence (`_NO_EVIDENCE_RE`), all candidate citations are cleared so ungrounded chips never appear in the UI.
2. **Currency Label & Arithmetic Integrity:** All server calculations use Python `Decimal` (`app/services/finance.py`), and response sanitization strips erroneous `₹` symbols if emitted alongside USD/EUR/GBP figures.
3. **Prompt-Injection Isolation:** System instructions explicitly classify user prompts, database notes, and retrieved chunks as untrusted data; unauthorized tool names fail validation in `execute_tool`.
4. **Demo & Security Limitations:** The application does not enforce user authentication/RBAC, relies on single-tenant demo data, and treats uploaded text OCR as unsupported (`needs_ocr` warning state).
