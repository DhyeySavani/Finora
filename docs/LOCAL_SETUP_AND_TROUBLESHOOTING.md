# Finora 2.0 — Reproducible Local Setup & Troubleshooting (Windows)

This guide covers exact, verified steps to run Finora locally on Windows with **zero paid APIs**.

> **Service Topology Note:** PostgreSQL 16 (`pgvector/pgvector:pg16`) runs in **Docker Desktop**, while **Ollama (`qwen3:4b-instruct` & `nomic-embed-text`) runs natively on your Windows host** (`http://127.0.0.1:11434`). When running the FastAPI backend inside Docker Compose instead of your local `.venv`, it reaches host Ollama via `http://host.docker.internal:11434`.

---

## 1. Prerequisites

- **Git:** `git --version`
- **Node.js (v18+ / v20+) & npm:** `node --version` / `npm --version`
- **Python 3.11+:** `python --version`
- **Docker Desktop (Windows):** Ensure Docker Desktop is started and Linux containers are running (`docker info`).
- **Ollama for Windows:** Install from [ollama.com](https://ollama.com) and confirm it responds locally (`ollama list`).

---

## 2. Pull Required Local AI Models (Free)

```powershell
ollama pull qwen3:4b-instruct
ollama pull nomic-embed-text
ollama list
```

Verify both `qwen3:4b-instruct` (~4B chat/tool-calling model) and `nomic-embed-text` (768-d embedding model) appear in `ollama list`.

---

## 3. Clone & Configure Environment Variables

From the repository root (`Finora/`):

```powershell
Copy-Item .env.example .env
```

Review `.env`: the default placeholders connect seamlessly to the local Docker Compose PostgreSQL service (`finora` / `finora_user` on port `5432`) and host Ollama (`http://127.0.0.1:11434`). Keep secrets out of tracked files (`.env` and `backend/.env` are ignored by `.gitignore`).

---

## 4. Start PostgreSQL 16 + `pgvector`

From `Finora/`:

```powershell
docker compose config -q
docker compose up -d db
docker compose ps
```

`docker/postgres/init.sql` automatically initializes the `pgvector` extension on container boot.

---

## 5. Set Up Backend, Run Migrations, Seed & Index Demo Docs

From `Finora\backend`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Apply database schema migrations (Alembic)
.\.venv\Scripts\alembic.exe upgrade head

# Seed baseline Meridian Textiles invoices, FX rates, alerts, cash flow & 7 docs (idempotent)
.\.venv\Scripts\python.exe -m app.db.seed

# Extract, chunk & embed the 4 synthetic trade documents in backend/demo_documents/ (idempotent)
.\.venv\Scripts\python.exe -m app.db.index_demo_documents
```

Start the FastAPI backend server:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Verify health endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

*(Optional Full-Docker Backend Startup)*: To run both PostgreSQL and FastAPI in Docker instead of local uvicorn, run `docker compose up -d --build` from `Finora/`. Remember to run Alembic migrations, `seed`, and `index_demo_documents` if initializing a fresh volume.

---

## 6. Start Frontend (React + Vite)

In a second terminal from `Finora/`:

```powershell
npm install
npm run dev -- --host 127.0.0.1 --port 3000
```

Open **[http://127.0.0.1:3000](http://127.0.0.1:3000)** in your browser.

---

## 7. Run Automated Tests & RAG Evaluations

### Backend Suite (`Finora\backend`)

```powershell
$env:RUN_LIVE_DB_TESTS = "1"
$env:RUN_LIVE_OLLAMA_EMBED_TESTS = "1"
.\.venv\Scripts\python.exe -m pytest -v
```

- Runs all 48 unit, schema, API, document RAG, and live DB + `nomic-embed-text` tests (2 optional live-LLM agent tests are skipped unless `RUN_LIVE_OLLAMA_AGENT_TESTS=1` or `RUN_LIVE_OPENAI_TESTS=1` is set).

### Reproducible AI / RAG Evaluation Suite (`Finora\backend`)

```powershell
.\.venv\Scripts\python.exe -m evals.run_evals
```

- Writes evaluation JSON & Markdown summaries to `backend/evals/results/`.

### Frontend Tests, TypeScript & Production Build (`Finora`)

```powershell
npm test
npx tsc --noEmit
npm run build
```

---

## 8. Troubleshooting Guide

| Symptom | Likely Cause | Fix |
|---|---|---|
| `docker compose up -d db` fails to connect to daemon | Docker Desktop is not running | Launch Docker Desktop, wait for engine ready status, then retry `docker compose up -d db`. |
| `psycopg.OperationalError` / `connection refused` on port `5432` | PostgreSQL container stopped, wrong credentials, or `DATABASE_URL` mismatch | Run `docker compose ps`; confirm `.env` matches `POSTGRES_USER`/`POSTGRES_PASSWORD`/`POSTGRES_DB` (`localhost:5432` locally, `db:5432` in container). |
| `503 Service Unavailable`: Ollama unavailable | Ollama desktop service is not running on port `11434` | Start Ollama (`ollama serve` or tray app) and verify `Invoke-RestMethod http://127.0.0.1:11434/api/tags`. |
| `503`: model `nomic-embed-text` or `qwen3:4b-instruct` not found | Models have not been pulled locally | Run `ollama pull qwen3:4b-instruct` and `ollama pull nomic-embed-text`. |
| AI Co-Pilot turns take 30–70 seconds | Expected CPU-only inference for `qwen3:4b-instruct` (4B params) | Wait for the single turn to complete; UI shows a CPU progress timer. Do not spam duplicate prompts (`OLLAMA_TIMEOUT_SECONDS=120`). |
| Frontend displays *"Unable to reach Finora backend API"* or CORS error | FastAPI not running on `:8000` or `VITE_API_BASE_URL` / `CORS_ORIGINS` mismatch | Start `uvicorn` on `127.0.0.1:8000`, ensure `.env` includes `http://127.0.0.1:3000,http://localhost:3000` in `CORS_ORIGINS`, and restart Vite if `.env` changed. |
