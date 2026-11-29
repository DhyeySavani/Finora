# Finora 2.0 — GitHub Portfolio Hygiene & Security

---

## 1. Repository Inventory (Published vs. Local Only)

### Included on Public `main` Branch
- **Frontend Source & Tests:** `index.html`, `package.json`, `package-lock.json`, `tsconfig.json`, `tailwind.config.js`, `postcss.config.js`, `vite.config.ts`, `src/**`, `tests/**`
- **Backend Source, Migrations & Evals:** `backend/pyproject.toml`, `backend/requirements.txt`, `backend/Dockerfile`, `backend/alembic.ini`, `backend/alembic/**`, `backend/app/**`, `backend/evals/**` (code, datasets, `README.md`), `backend/tests/**`
- **Demo Corpus & Docker Config:** `backend/demo_documents/*` (4 synthetic trade files), `docker-compose.yml`, `docker/postgres/init.sql`, `.env.example`, `.gitignore`
- **Documentation & Visuals:** Root `README.md`, `docs/*.md`, `docs/screenshots/*.png`

### Excluded / Kept Local Only
- **Secrets & Environment Files:** `.env`, `backend/.env` (verified ignored via `.gitignore:16`)
- **Dependencies & Virtual Environments:** `node_modules/`, `backend/.venv/` (verified ignored via `.gitignore`)
- **Build & Runtime Caches:** `dist/`, `backend/.pytest_cache/`, `__pycache__/`, `*.pyc`, local PostgreSQL Docker volumes (`finora_postgres_data`)
- **Development Reports & Ad-hoc Eval Outputs:** Generated PDF step reports under `reports/` and generated run snapshots under `backend/evals/results/` remain local only and were omitted from GitHub tracking.

---

## 2. Security, Privacy & Third-Party License Review

- **Secrets Audit:** Scanned tracked and untracked project files; `.env` and `backend/.env` are excluded cleanly via `.gitignore`, `.env.example` contains safe placeholders only (`change_me_local_password`, blank `OPENAI_API_KEY=`), and **0 exposed API keys, tokens, or private keys** exist in the repository.
- **Data Privacy:** All seeded customer records (*Meridian Textiles Pvt Ltd*, *Northstar Retail*, etc.) and indexed documents are 100% synthetic demonstration fixtures. Screenshots under `docs/screenshots/` contain zero host file paths, credentials, or dev-console warnings.
- **Third-Party Dependencies & Attribution:**
  - Frontend: React (`MIT`), React DOM (`MIT`), Vite (`MIT`), Tailwind CSS (`MIT`), Recharts (`MIT`), Lucide React (`ISC`), TypeScript (`Apache-2.0`).
  - Backend: FastAPI (`MIT`), Pydantic / Pydantic Settings (`MIT`), SQLAlchemy (`MIT`), Alembic (`MIT`), psycopg (`LGPL-3.0-or-later`), pgvector (`PostgreSQL License`), httpx (`BSD-3-Clause`), pypdf (`BSD-3-Clause`), openai (`Apache-2.0`), uvicorn (`BSD-3-Clause`), pytest (`MIT`).
  - Local Models (downloaded dynamically by user via Ollama, not redistributed in repo): `qwen3:4b-instruct` (`Apache-2.0`) and `nomic-embed-text` (`Apache-2.0`).
- **Repository License Decision:** No `LICENSE` file is included; the repository owner intentionally chose to keep the repository without an explicit license for now while keeping source publicly viewable for portfolio review.

---

## 3. GitHub Publication & Branch Status

- **Public Repository:** [`https://github.com/DhyeySavani/Finora`](https://github.com/DhyeySavani/Finora) (`visibility: public`, default branch: `main`).
- **Pull Request #1 Merged:** [`https://github.com/DhyeySavani/Finora/pull/1`](https://github.com/DhyeySavani/Finora/pull/1) (`feat/finora-ai` → `main`) merged cleanly via normal merge commit (`fd78ac9`), preserving the logical commit history:
  1. `a9a23f6` — `feat(backend): implement financial APIs, PostgreSQL schema and migrations`
  2. `38f9b18` — `feat(ai): implement local LLM agent, RAG and evaluation suite`
  3. `e3c2bb8` — `feat(frontend): integrate dashboard, Co-Pilot and document search`
  4. `9332240` — `docs: add README, architecture guides and application screenshots`
- **Feature Branch Preserved:** `feat/finora-ai` remains intact on `origin` alongside the updated `main` branch.

### Safe Local Hygiene Check Commands

```powershell
# Confirm ignored local files remain untracked
git status
git check-ignore -v .env backend/.env backend/.venv node_modules dist
```
