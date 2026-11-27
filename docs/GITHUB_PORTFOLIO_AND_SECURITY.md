# Finora 2.0 — GitHub Portfolio Hygiene, Security & Commit Plan

---

## 1. Repository Inventory (What Belongs in GitHub vs. Local Only)

### Include in GitHub
- **Frontend Source & Tests:** `index.html`, `package.json`, `package-lock.json`, `tsconfig.json`, `tailwind.config.js`, `postcss.config.js`, `vite.config.ts`, `src/**`, `tests/**`
- **Backend Source, Migrations & Evals:** `backend/pyproject.toml`, `backend/requirements.txt`, `backend/Dockerfile`, `backend/alembic.ini`, `backend/alembic/**`, `backend/app/**`, `backend/evals/**` (code, datasets, `README.md`), `backend/tests/**`
- **Demo Corpus & Docker Config:** `backend/demo_documents/*` (4 synthetic trade files), `docker-compose.yml`, `docker/postgres/init.sql`, `.env.example`, `.gitignore`
- **Documentation & Visuals:** Root `README.md`, `docs/*.md`, `docs/screenshots/*.png`

### Keep Local / Excluded from GitHub
- **Secrets & Environment Files:** `.env`, `backend/.env` (verified ignored via `.gitignore:16`)
- **Dependencies & Virtual Environments:** `node_modules/`, `backend/.venv/` (verified ignored via `.gitignore`)
- **Build & Runtime Caches:** `dist/`, `backend/.pytest_cache/`, `__pycache__/`, `*.pyc`, local PostgreSQL Docker volumes (`finora_postgres_data`)
- **Intermediate Development Reports & Ad-hoc Eval Outputs:**
  - `reports/` currently holds `17` PDF reports generated incrementally across Steps 3–14 (~5.2 MB total).
  - **Recommended Curation:** Instead of committing all intermediate step reports, either keep `reports/` local (add `reports/*.pdf` to `.gitignore` or commit only curated final summaries such as `reports/FINORA_STEP_13_FINAL_UI_E2E_REPORT.pdf` and `reports/FINORA_STEP_14_GITHUB_PORTFOLIO_REPORT.pdf`).
  - `backend/evals/results/` stores timestamped local evaluation snapshots; keep datasets and `evals/run_evals.py` in Git, and omit redundant ad-hoc runs if desired.

---

## 2. Security, Privacy & Third-Party License Review

- **Secrets Audit:** Scanned tracked and untracked project files; `.env` and `backend/.env` are excluded cleanly via `.gitignore`, `.env.example` contains safe placeholders only (`change_me_local_password`, blank `OPENAI_API_KEY=`), and **0 exposed API keys, tokens, or private keys** exist in source files.
- **Data Privacy:** All seeded customer records (*Meridian Textiles Pvt Ltd*, *Northstar Retail*, etc.) and indexed documents are 100% synthetic demonstration fixtures. Screenshots under `docs/screenshots/` contain zero host file paths, credentials, or dev-console warnings.
- **Third-Party Dependencies & Attribution:**
  - Frontend: React (`MIT`), React DOM (`MIT`), Vite (`MIT`), Tailwind CSS (`MIT`), Recharts (`MIT`), Lucide React (`ISC`), TypeScript (`Apache-2.0`).
  - Backend: FastAPI (`MIT`), Pydantic / Pydantic Settings (`MIT`), SQLAlchemy (`MIT`), Alembic (`MIT`), psycopg (`LGPL-3.0-or-later`), pgvector (`PostgreSQL License`), httpx (`BSD-3-Clause`), pypdf (`BSD-3-Clause`), openai (`Apache-2.0`), uvicorn (`BSD-3-Clause`), pytest (`MIT`).
  - Local Models (downloaded dynamically by user via Ollama, not redistributed in repo): `qwen3:4b-instruct` (`Apache-2.0`) and `nomic-embed-text` (`Apache-2.0`).
- **Repository License Status:** No `LICENSE` file currently exists in the repository; the owner should explicitly select and add a license (e.g., `MIT` or `Apache-2.0`, checking compatibility with dependencies) before publishing publicly.

---

## 3. Proposed GitHub Commit Plan (Review-Ready — Not Executed)

- **Active Local Branch:** `feat/finora-ai` (`527f6cb`, currently aligned with `main` and `origin/main`).
- **Remote:** `origin -> https://github.com/DhyeySavani/Finora.git`.
- **Policy:** No `git add`, `git commit`, `git push`, `git merge`, or `git reset` commands have been executed.

### Suggested Logical Commit Groups

1. **`feat(backend): add FastAPI financial API, PostgreSQL schema, Alembic migrations, and seed data`**
   - Scope: `backend/pyproject.toml`, `backend/requirements.txt`, `backend/Dockerfile`, `backend/alembic.ini`, `backend/alembic/`, `backend/app/core/`, `backend/app/db/base.py`, `backend/app/db/session.py`, `backend/app/db/seed.py`, `backend/app/models/`, `backend/app/schemas/`, `backend/app/services/finance.py`, `backend/app/api/routes/`, `backend/app/api/v1/{invoices,overview,cash_flow,serializers}.py`, `backend/app/main.py`, `docker-compose.yml`, `docker/`, `.env.example`, `.gitignore`.
2. **`feat(ai): implement local Ollama tool-calling financial agent, pgvector RAG, and evaluation suite`**
   - Scope: `backend/app/agent/`, `backend/app/api/v1/{agent,documents}.py`, `backend/app/services/{documents,embeddings}.py`, `backend/app/db/index_demo_documents.py`, `backend/demo_documents/`, `backend/evals/datasets/`, `backend/evals/README.md`, `backend/evals/run_evals.py`, `backend/evals/__init__.py`, `backend/tests/`.
3. **`feat(frontend): connect Finora React workspace to PostgreSQL APIs, local AI Co-Pilot, and semantic search`**
   - Scope: `index.html`, `package.json`, `package-lock.json`, `vite.config.ts`, `src/`, `tests/`.
4. **`docs: add comprehensive README, AI architecture, setup guide, evaluation summary, and UI screenshots`**
   - Scope: `README.md`, `docs/` (plus curated final PDF reports under `reports/` if owner chooses to retain them).

### Safe PowerShell Commands for Owner Manual Review & Staging

```powershell
# 1. Inspect working tree & confirm ignored secrets remain untracked
git status
git check-ignore -v .env backend/.env backend/.venv node_modules dist

# 2. Fetch remote state without modifying branches
git fetch origin
git log --oneline -n 5 main origin/main

# 3. Stage logical commits cleanly (after owner decision on reports/PDF retention)
# git add .gitignore .env.example docker-compose.yml docker/ backend/...
# git commit -m "feat(backend): ..."
# ...

# 4. Safe integration to main after review (no force-push)
# git switch main
# git pull --ff-only origin main
# git merge --no-ff feat/finora-ai
# git push origin main
```
