# HPMO Cloud Deployment Guide (Render + Vercel + GitHub)

This document explains how to deploy **HPMO (HPC Memory Optimization)** publicly using 100% free hosting tiers:
- **Backend (FastAPI + LangChain ChromaDB):** Render Free Web Service
- **Frontend (React + Vite):** Vercel Free Hobby Plan
- **Source Control:** GitHub

---

## 1. Architecture & ChromaDB Persistence Strategy

Render's **Free Web Service** tier provides **512 MB RAM**, **shared CPU**, and an **ephemeral filesystem** (persistent disks are not included on the free tier).

To preserve the existing pre-indexed ChromaDB collection (`hpmo_jobs_pilot_1000`, 1,000 records) without re-indexing or calling Gemini embedding APIs:
1. The existing read-only ChromaDB directory is packaged into `backend/data/knowledge_base/chroma_db_bundle.tar.gz` (~2.7 MB).
2. Processed reference datasets (`hpmo_processed_knowledge_base.csv`, `hpmo_processed_validation_data.csv`, and `heldout_validation_results.txt`) are also packaged in `backend/data/knowledge_base/`.
3. During Render's `buildCommand`, `backend/scripts/restore_kb.py` extracts `chroma_db_bundle.tar.gz` into `./backend/data/chroma_db` and verifies via `langchain-chroma` that `hpmo_jobs_pilot_1000` contains 1,000 records.
4. At runtime, `CHROMA_AUTO_RESTORE=true` guarantees automatic restoration if the directory is missing, and a read-only SQLite pre-check (`verify_collection_exists_readonly`) ensures an empty collection is never silently created if misconfigured.

---

## 2. Backend Deployment on Render (Free Web Service)

### Option A: Deploy via `render.yaml` Blueprint (Recommended)
1. Push your repository to GitHub.
2. In the [Render Dashboard](https://dashboard.render.com/), click **New +** -> **Blueprint**.
3. Connect your GitHub repository (`HPMO_Web_App`) and select the `main` branch.
4. Render reads `render.yaml` automatically and prompts for the two secret/deployment-specific variables (`sync: false`):
   - `LLM_API_KEY`: Your external LLM provider API key (e.g., Gemini API key).
   - `FRONTEND_URL`: Your deployed Vercel URL (initially you can set `http://localhost:5173`, then update it once Vercel finishes deploying).
5. Click **Apply**.

### Option B: Manual Web Service Configuration
If creating a Web Service manually in Render:
- **Language / Runtime:** Python 3
- **Root Directory:** `.` (repository root) *(or `backend` if adjusting commands below)*
- **Build Command (root `.`):**
  ```bash
  pip install --upgrade pip && pip install -r backend/requirements.txt && python backend/scripts/restore_kb.py
  ```
- **Start Command (root `.`):**
  ```bash
  uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT --workers 1
  ```
- **Health Check Path:** `/health`
- **Instance Type:** Free

### Required Backend Environment Variables (Render)
| Variable | Value | Notes |
| :--- | :--- | :--- |
| `PYTHON_VERSION` | `3.12.8` | Required for `numpy>=2.5` / `pandas>=3.1` wheels |
| `LLM_PROVIDER` | `google_genai` | Or `openai` / `openai_compatible` |
| `LLM_MODEL` | `gemini-3.5-flash-lite` | Configurable model name |
| `LLM_API_KEY` | `<your-api-key>` | Secret — never commit to Git |
| `FRONTEND_URL` | `https://<your-app>.vercel.app` | Enables CORS for Vercel frontend |
| `COLLECTION_NAME` | `hpmo_jobs_pilot_1000` | Existing ChromaDB collection name |
| `CHROMA_PERSIST_DIRECTORY` | `./backend/data/chroma_db` | Restored read-only directory |
| `CHROMA_AUTO_RESTORE` | `true` | Restores from packaged `.tar.gz` if missing |
| `CHROMA_EXPECTED_MIN_RECORDS` | `1000` | Startup record count validation |
| `KNOWLEDGE_BASE_CSV_PATH` | `./backend/data/knowledge_base/hpmo_processed_knowledge_base.csv` | Used for analytics & partitions |
| `VALIDATION_CSV_PATH` | `./backend/data/knowledge_base/hpmo_processed_validation_data.csv` | Validation dataset |
| `HELDOUT_RESULTS_PATH` | `./backend/data/knowledge_base/heldout_validation_results.txt` | Held-out evaluation metrics |

Verify the backend after deployment by visiting:
- `https://<your-render-service>.onrender.com/health`
- `https://<your-render-service>.onrender.com/docs`

---

## 3. Frontend Deployment on Vercel (Free Hobby Plan)

1. In the [Vercel Dashboard](https://vercel.com/new), click **Add New...** -> **Project** and import the same GitHub repository.
2. Configure Project Settings:
   - **Framework Preset:** `Vite`
   - **Root Directory:** `frontend`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
3. Add **Environment Variable** (NO API keys or secrets here):
   - `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com` *(no trailing slash)*
4. Click **Deploy**.
5. Once Vercel gives you the production URL (e.g., `https://hpmo-web-app.vercel.app`), go back to Render -> **Environment** -> update `FRONTEND_URL` to that exact Vercel URL and trigger a quick redeploy/restart so CORS permits the Vercel origin.

---

## 4. Known Free-Tier Limitations

1. **Render Cold Starts:** Free Web Services spin down after 15 minutes of inactivity. The first request after sleep takes ~30–60 seconds. The HPMO frontend automatically detects slow responses, shows a non-blocking wakeup banner, retries transient GET requests once, and allows 75–95 second timeouts.
2. **Ephemeral Recommendation History:** Render's free tier does not include persistent disks. New recommendations written to `recommendations_history.sqlite3` persist while the instance stays warm, but reset to the repository baseline whenever the container restarts or redeploys.
3. **Memory Budget:** Render Free provides 512 MB RAM. Keep `--workers 1` in Uvicorn so memory stays comfortably around ~180–220 MB.
4. **External LLM Quotas:** Final recommendation generation depends on your configured external LLM API provider's quota and rate limits.
