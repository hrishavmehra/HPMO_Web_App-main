# HPMO — HPC Memory Optimization Platform

An enterprise-grade, full-stack **HPC Memory Optimization (HPMO)** platform built on top of the existing HPMO RAG research foundation. HPMO helps cluster operators and Slurm users determine right-sized memory allocations for incoming High-Performance Computing (HPC) jobs—balancing **memory wastage reduction** against **Out-Of-Memory (OOM) failure prevention**.

---

## Architecture Overview

HPMO implements a 5-stage Retrieval-Augmented Generation (RAG) pipeline:

1. **Stage 1 — Historical Knowledge Base (Read-Only Reuse)**
   - Connects through `langchain-chroma` (`Chroma`) to the existing persisted ChromaDB collection `hpmo_jobs_pilot_1000` (1,000 indexed jobs) and processed workload CSV datasets (`hpmo_processed_knowledge_base.csv`).
   - Preserves existing research files, datasets, and vector collections without overwriting or re-indexing.
2. **Stage 2 — Leakage-Free Job Representation**
   - Uses strictly the 6 submission-time features (`alloccpus`, `allocgpus`, `allocmem`, `timelimit`, `partition`, `nsteps`) for similarity search.
   - Separates historical outcomes (`maxrss`, `state`) into metadata so target leakage never occurs.
3. **Stage 3 — Local Structured Feature Similarity & Diversity-Aware Retrieval**
   - Extracts job features with pure Python string processing (no regular expressions) and ranks historical jobs locally using configurable feature weights (`0.35` memory, `0.30` CPUs, `0.15` time limit, `0.10` partition, `0.05` GPUs, `0.05` steps) without invoking quota-exhausted Gemini embedding endpoints.
   - Groups identical job configurations and caps per-configuration representation (`MAX_RECORDS_PER_CONFIG=3`) so repeated configurations do not crowd out neighboring historical workloads in Top-K (`TOP_K=20`).
4. **Stage 4 — Evidence Context Construction**
   - Builds a structured prompt context strictly from Top-K retrieved jobs, including completed peak memory percentiles (`P50`, `P75`, `P90`, `Max`), OOM risk signals, and cluster occurrence statistics.
5. **Stage 5 — LLM Reasoning & Guardrailed Validation**
   - Invokes a configurable LangChain LLM (`google_genai`, `openai`, or `openai_compatible`) with a structured system prompt and validates the returned JSON via Pydantic, enforcing memory bounds, supporting-record verification, and insufficient-evidence safeguards.

---

## Project Structure

```text
Minor Project/
├── backend/
│   ├── app/
│   │   ├── api/routes.py               # FastAPI endpoints (/api/*)
│   │   ├── core/config.py              # Pydantic Settings & env compatibility
│   │   ├── core/logging.py             # Structured JSON logging
│   │   ├── schemas/                    # Request/Response Pydantic contracts
│   │   ├── services/
│   │   │   ├── vector_store_service.py # Single LangChain Chroma connection
│   │   │   ├── retriever_service.py    # Similarity + diversity-aware Top-K
│   │   │   ├── context_builder.py      # Stage 4 LLM evidence builder
│   │   │   ├── llm_service.py          # Configurable LLM & JSON parser
│   │   │   ├── recommendation_service.py # Guardrails & orchestration
│   │   │   ├── history_store.py        # SQLite recommendation persistence
│   │   │   └── analytics_service.py    # Real KPIs & held-out metrics
│   │   └── main.py
│   ├── tests/                          # Pytest unit & integration suite
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/client.js
│   │   ├── components/
│   │   └── pages/                      # Dashboard, Recommend, Results, Jobs, Analytics, About
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Configuration

Copy `.env.example` to `.env` and fill in your LLM API key:

```bash
cp .env.example .env
```

Key environment variables:
- `LLM_PROVIDER`: `google_genai` (default), `openai`, or `openai_compatible`
- `LLM_MODEL`: e.g., `gemini-3.8-flash` or `gpt-4o-mini`
- `GOOGLE_API_KEY` (or `GOOGLE_API_KEY_1` for compatibility with the existing research project)
- `OPENAI_API_KEY`: required when `LLM_PROVIDER=openai`
- `CHROMA_COLLECTION_NAME`: `hpmo_jobs_pilot_1000`
- `CHROMA_PERSIST_DIRECTORY`: path to existing ChromaDB persistence directory
- `TOP_K`: default `20`
- `WEIGHT_ALLOCMEM`, `WEIGHT_ALLOCCPUS`, `WEIGHT_TIMELIMIT`, `WEIGHT_PARTITION`, `WEIGHT_ALLOCGPUS`, `WEIGHT_NSTEPS`

Never commit `.env` or real API credentials.

---

## Running Locally (Development)

### 1. Backend (FastAPI)

```powershell
# From project root
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt

# Start FastAPI server (Swagger UI at http://127.0.0.1:8000/docs)
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload
```

### 2. Frontend (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite automatically proxies `/api/*` requests to `http://127.0.0.1:8000`.

### 3. Running Tests

All unit and API integration tests mock external LLM APIs and do not require an active paid subscription:

```powershell
.\.venv\Scripts\pytest.exe backend\tests -v
```

---

## Running with Docker Compose (Production)

`docker-compose.yml` mounts the existing ChromaDB persistence directory and processed datasets as volumes so the historical knowledge base is preserved across container restarts:

```bash
docker compose up --build -d
```

- Frontend Dashboard: `http://localhost:3000`
- Backend API & Swagger Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/health`

To stop containers without losing data:

```bash
docker compose down
```

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | ChromaDB, dataset, and LLM configuration status |
| `GET` | `/api/dashboard` | Real KPI metrics, distributions, partition trends, and recent recommendations |
| `GET` | `/api/partitions` | Available Slurm partitions from dataset & ChromaDB |
| `GET` | `/api/jobs` | Search, filter, and paginate historical KB jobs |
| `GET` | `/api/jobs/{record_id}` | Detailed features and outcomes for a historical record |
| `POST` | `/api/recommend` | Execute 5-stage RAG + LLM memory recommendation |
| `GET` | `/api/recommendations` | List persisted recommendation runs |
| `GET` | `/api/recommendations/{id}` | Fetch full details of a saved recommendation |
| `GET` | `/api/analytics` | Workload utilization, wastage, OOM frequency, and held-out validation results |
