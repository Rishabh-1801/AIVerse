# AIVerse – AI Model Research & Evaluation Lab

An enterprise-grade AI Research & Evaluation Platform built to evaluate, compare, benchmark, detect hallucinations, audit RAG pipelines, and monitor multiple Large Language Models (LLMs).

---

## Key Modules

1. **AI Research Dashboard (`/`)** — Database-driven KPIs (experiments, models evaluated, avg accuracy, hallucination rate, latency, tokens, estimated expenditure), **Recent Change** regression alert banner, filterable/sortable matrix with expandable historical bar-trend charts (mean, range, spread, std. dev., runs), and live audit activity feed.
2. **Model Comparison Lab (`/compare`)** — Side-by-side prompt execution across **Google Gemini**, **OpenAI**, and **Hugging Face** adapters (plus clearly labeled Local Demo Mode fallback), configurable temperature/max tokens, latency & token pricing ledger, ground-truth vs heuristic scoring badges, and **CSV/JSON export**.
3. **AI Evaluation Engine (`/evaluate`)** — Answer correctness, token Precision/Recall/F1, ROUGE-L, TF-IDF cosine semantic similarity, context relevance, faithfulness, completeness, safety pattern checks, evaluation history, and human-in-the-loop review/approval.
4. **Research Experiment Manager (`/experiments`)** — Create experiments attached to immutable hashed dataset & prompt versions, run multi-model evaluations, automated regression gates, run item inspector, and **deterministic reproduction** (`repro_hash` verification).
5. **Hallucination Detection Lab (`/hallucination`)** — Claim decomposition against trusted reference documents, numeric contradiction detection, closest supporting evidence passages, status badges (`SUPPORTED`, `PARTIAL`, `SUSPICIOUS`, `UNSUPPORTED`), and explicit limitations disclosure.
6. **RAG Evaluation Lab (`/rag`)** — Upload PDF/TXT/MD/JSON/CSV documents, configurable chunk size & overlap, vector search (local TF-IDF or optional `sentence-transformers`), Precision@K / Recall@K / MRR retrieval evaluation, **chunk-size × top-K configuration sweep**, and inline citation verification.
7. **Benchmarks, Drift & Model Recommender (`/benchmarks`)** — Horizontal metric bar comparison, interactive Recharts drift monitoring & reliability charts, and weighted recommendation sliders (Accuracy, Hallucination Safety, Latency, Cost Efficiency).
8. **Research Report Generator (`/reports`)** — Compile and download real **ReportLab PDF reports** containing objectives, dataset config, methodology, results tables, embedded vector bar charts, limitations, and conclusions.
9. **Datasets & Prompt Versioning (`/library`)** — Upload JSON/JSONL/CSV datasets, track SHA-256 content hashes, and manage versioned prompt templates.
10. **Providers, Pricing & Admin (`/settings`)** — Fernet-encrypted API key storage, connectivity probe, configurable per-1M token pricing, API expenditure summary, runtime ML framework detection (`torch`, `transformers`, `sentence_transformers`, `langchain`, `ragas`, `deepeval`, `mlflow`), and RBAC-protected audit logs.

---

## Data Integrity Guarantees

- **Zero fabricated live metrics:** Demo records are explicitly tagged `is_demo=true` with visible `DEMO` badges and warning banners.
- **Ground-truth vs heuristic separation:** Without a reference answer, `correctness` is returned as `null` and labeled `automated_heuristic`.
- **Honest hallucination detection:** Every audit includes a limitations notice clarifying that automated checks are not 100% accurate.
- **Missing API key transparency:** Strict live mode returns structured errors (`missing_api_key`) when credentials are unset.

---

## Tech Stack

- **Frontend:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Recharts, Framer Motion, Lucide Icons
- **Backend:** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, ReportLab, pypdf, scikit-learn
- **Databases & Infra:** PostgreSQL 16 (with zero-config SQLite fallback for local dev), Redis 7 (with in-memory TTL fallback), Docker Compose, optional MLflow
- **Optional ML Integrations (`backend/requirements-ml.txt`):** PyTorch, Hugging Face Transformers, Sentence Transformers, LangChain, RAGAS, DeepEval, MLflow

---

## Quick Start (Local Development)

### 1. Environment Variables
```bash
cp .env.example .env
```
Add `GEMINI_API_KEY`, `OPENAI_API_KEY`, or `HUGGINGFACE_API_TOKEN` for live provider calls. Leave them blank to run in clearly labeled **Local Demo Mode**.

### 2. Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# Optional heavy ML frameworks:
# .\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt

# Run tests
.\.venv\Scripts\python.exe -m pytest tests -v

# Start API server (auto-creates schema & seeds clearly labeled demo data)
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
API docs: `http://localhost:8000/docs`

### 3. Frontend (Next.js)
```powershell
cd frontend
npm install
npm run dev
```
Open: `http://localhost:3000`

### 4. Seeded Demo Accounts (RBAC)
| Role | Email | Password |
| :--- | :--- | :--- |
| Admin | `admin@aiverse.lab` | `AIVerse!2026` |
| Researcher | `researcher@aiverse.lab` | `Research!2026` |
| Viewer | `viewer@aiverse.lab` | `Viewer!2026` |

---

## Docker Compose Deployment (Production Stack)

```bash
cp .env.example .env
docker compose up --build -d
```
To also launch the optional MLflow tracking server:
```bash
docker compose --profile ml up -d
```

Database migrations (PostgreSQL):
```bash
docker compose exec backend alembic upgrade head
```

---

## Testing

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```
Covers unit tests (metrics, ground-truth vs heuristic separation, safety checks, hallucination numeric flagging, RAG chunking/MRR/citations, token cost) and full FastAPI integration tests (auth, RBAC, comparison, strict missing-key errors, experiments, reproducibility hash matching, feedback, RAG upload/sweep, benchmarks, recommender, PDF report download).

---

## Project Structure

```
AIVerse/
├── backend/
│   ├── alembic/                  # Database migrations
│   ├── app/
│   │   ├── api/                  # 12 FastAPI routers
│   │   ├── core/                 # Config, DB, JWT/Fernet security, logging, Redis
│   │   ├── evaluation/           # Metrics, hallucination detector, RAG, engine
│   │   ├── models/               # 17 relational SQLAlchemy tables
│   │   ├── providers/            # Gemini, OpenAI, HuggingFace, Demo adapters
│   │   ├── schemas/              # Pydantic v2 contracts
│   │   └── services/             # Audit, PDF generator, demo seed
│   ├── tests/                    # Unit & API integration tests
│   ├── Dockerfile
│   ├── requirements.txt
│   └── requirements-ml.txt
├── frontend/
│   ├── src/app/(app)/            # 10 full interactive research modules
│   ├── src/app/login/            # Auth & RBAC sign-in/register
│   ├── src/components/           # Sidebar, TopBar, RunTrendChart, UI primitives
│   ├── src/lib/                  # Typed API client, auth, theme, types
│   └── Dockerfile
├── docker-compose.yml
├── .env.example
└── README.md
```
