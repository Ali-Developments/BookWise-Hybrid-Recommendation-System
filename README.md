# Hybrid Book Recommendation System

This academic project uses Book-Crossing to compare demographic, knowledge-based, content-based, collaborative filtering, matrix factorization, and hybrid recommendation. The [progress tracker](PROJECT_PROGRESS.md) records technical and learning status separately.

## Run the Phase 10 API

From the repository root with the processed exports present:

```powershell
.venv/Scripts/python.exe -m pip install -r requirements.txt
$env:OPENBLAS_NUM_THREADS = '1'
.venv/Scripts/python.exe -B -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Startup fits a serving snapshot once per worker. Check `http://127.0.0.1:8000/health/ready` and open `/docs` for request examples. The API is intended for a local demonstration. [Backend contract and tests](reports/10_backend_development.md)

## Run the Phase 11 frontend

The React, TypeScript and Tailwind interface in `frontend/` talks to the Phase 10 API. Start the backend first, then in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. The dev server proxies `/api/v1` and `/health` to `http://127.0.0.1:8000`; set `BOOK_API_PROXY_TARGET` to point elsewhere, or set `VITE_API_BASE_URL` to call the API directly (the server allows the documented Vite origins through `BOOK_CORS_ORIGINS`). Use `npm run typecheck` for TypeScript checks and `npm run build` for a production bundle in `frontend/dist/`.

## Accounts and cold start

Phase 11-B adds accounts to the same API. Create one from **Create Account** on the landing page, or with the endpoints below:

| Endpoint | Purpose |
| --- | --- |
| `POST /api/v1/auth/register` | Create an account and start a session (201). |
| `POST /api/v1/auth/login` | Start a session for an existing account. |
| `POST /api/v1/auth/logout` | End the current session. |
| `GET /api/v1/auth/me` | The signed-in account, its user state, preferences, history and ratings. |
| `PUT /api/v1/users/me/preferences` | Save the cold-start author or title preference. |
| `POST /api/v1/users/me/reader-link` | Attach a verified Book-Crossing reading history (optional). |
| `POST /api/v1/users/me/history` | Mark a catalog book as read. |
| `POST /api/v1/users/me/ratings` | Save a 1–10 rating; the book also enters reading history. |
| `POST /api/v1/users/me/recommendations` | Recommendations routed from the stored user state. |

Signed-in calls send `Authorization: Bearer <token>`. Passwords are stored only as salted PBKDF2-SHA256 derivations and session tokens only as SHA-256 digests in `data/bookwise.db` (override with `BOOK_CROSSING_ACCOUNT_DB`); the file is excluded from Git. Account ids are application ids and are never taken from the dataset. A reading history can be linked only after the server confirms the reader exists, has served-catalog interactions, and is not already linked to another account.

The server decides what to recommend from persisted state alone: an account with a verified, usable reading history receives hybrid recommendations, an account with saved preferences or activity receives knowledge-based recommendations, and a brand-new account receives the popularity cold-start fallback until it saves a preference. Application ratings and history are stored for the account and used to exclude books already read; they are not inputs to the fitted models.

The direct recommendation endpoints additionally accept request-level information without storing it: `POST /api/v1/recommendations/hybrid` uses optional `age`/`location` demographics for the S2 scenario only when they are actually supplied (accounts never carry demographics, and none are ever invented), a `query_isbn` book seed for the content-based path used by new or low-interaction books (S7), and returns the popularity cold pool with a clear explanation when nothing is supplied (S3). Hybrid candidates are fused with Reciprocal Rank Fusion over per-source ranks — the serving default (`hybrid_strategy: rrf`), not numerical weighted-score fusion.

Frontend routes: `/` landing, `/signup`, `/login`, then `/dashboard`, `/onboarding`, `/recommend`, `/history` and `/profile`. The last five require a session and redirect to `/login` otherwise; `/signup` and `/login` redirect to `/dashboard` once signed in.

```powershell
.venv/Scripts/python.exe -B -m unittest discover -s tests -v   # 161 tests
.venv/Scripts/python.exe -B tests/run_auth_smoke.py            # live account flow
```

## Run the whole stack with Docker (Phase 12)

The production-oriented stack runs the same API and a compiled frontend behind Nginx. Prerequisites: Docker Desktop (or Docker Engine) with the Compose plugin, and the processed exports present in `data/processed/`.

```powershell
Copy-Item .env.example .env      # optional; every value has a safe default
docker compose up -d --build     # build both images and start the stack
docker compose ps                # both services must report "healthy"
```

| What | Where |
| --- | --- |
| Frontend (React app) | `http://localhost:8080` |
| API through the Nginx proxy | `http://localhost:8080/api/v1/...`, `/health`, `/health/ready` |
| API docs (Swagger UI) | `http://localhost:8010/docs` |
| OpenAPI schema | `http://localhost:8010/openapi.json` |

The backend takes about 90 seconds to become ready because it refits the recommendation models from `data/processed/` on every start; the frontend container waits for the backend health check before it starts, and `/health/ready` only answers 200 once the models are available. Ports are configurable in `.env` (`BOOKWISE_WEB_PORT`, `BOOKWISE_API_PORT`).

```powershell
docker compose logs -f backend   # watch startup and model fitting
docker compose restart backend   # restart only the API (data is kept)
docker compose down              # stop and remove containers (data is kept)
docker compose down -v           # DANGER: also deletes the account database
```

Registered accounts, sessions, preferences, reading history and ratings live in the named volume `bookwise-data` at `/var/lib/bookwise/bookwise.db` inside the backend container — never in the image and never next to the datasets. They survive `restart` and `down`/`up`. To back up or restore:

```powershell
docker run --rm -v bookwise-data:/data -v ${PWD}:/backup alpine `
  tar czf /backup/bookwise-backup.tar.gz -C /data .
docker run --rm -v bookwise-data:/data -v ${PWD}:/backup alpine `
  tar xzf /backup/bookwise-backup.tar.gz -C /data
```

Troubleshooting: if the backend stays `starting`, check `docker compose logs backend` — a missing `data/processed/` export fails startup loudly rather than serving empty models. If the frontend shows the app but every request fails, the backend is not healthy yet; wait for `docker compose ps` to show `healthy`. Only one process may own a host port: stop the local dev servers (`uvicorn` on 8000, Vite on 5173) if you use the same ports for something else — the Compose defaults (8080/8010) were verified free. Local development is unchanged: the sections above still run the API and Vite dev server directly.

## Run notebooks in VS Code

Use Python 3.11.9 and the VS Code Python and Jupyter extensions. From the project root, install the pinned packages into the project environment if needed.

```powershell
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

1. Open the Phase 01 notebook. Choose **Select Kernel → Python Environments** and select the interpreter ending in `.venv/Scripts/python.exe`.
2. Restart the kernel and select **Run All**. The first code cell prints the kernel executable and Python version.
3. Repeat with Phase 02. The default run tests a temporary CSV export and validates existing permanent outputs. The explicit `--export` audit option publishes a new export and refuses to overwrite existing CSVs or the manifest.
4. Open Phase 03 with the same kernel to run actual-data recommendations and the user-disjoint ranking evaluation.
5. Open Phase 04 to exercise metadata requirements, preferences, and no-interaction catalog items.

The automated audit starts independent Jupyter kernels using the same project executable. Phase 01 starts from the project root and Phase 02 starts from `notebooks/`, so both supported working directories are exercised.

```powershell
.venv/Scripts/python.exe -B tests/run_data_audit.py
.venv/Scripts/python.exe -B -m unittest discover -s tests -v
.venv/Scripts/python.exe -B tests/run_popularity_benchmark.py
```

Run the later notebook audits individually or by passing multiple phase options. The comparison notebook uses single-threaded OpenBLAS for its recorded timings.

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$env:OPENBLAS_NUM_THREADS = '1'
.venv/Scripts/python.exe -B tests/run_data_audit.py --phase 5 --phase 6 --phase 7 --phase 8 --phase 9
```

## Project files

| File or directory | Purpose |
| --- | --- |
| `README.md` | Entry point and execution instructions. |
| `requirements.txt` | Direct data-analysis and kernel dependencies. |
| `Dockerfile` | Backend image: Python 3.11, pinned requirements, source and processed exports. |
| `docker-compose.yml` | Two-service stack with health-gated startup, network and persistent volume. |
| `.dockerignore` | Keeps environments, caches, logs, reports and local databases out of the build context. |
| `.env.example` | Documented port and database settings for Compose (copy to `.env`). |
| `frontend/Dockerfile` | Multi-stage frontend image: type-check and Vite build, then Nginx. |
| `frontend/nginx.conf` | SPA fallback plus same-origin `/api` and `/health` reverse proxy. |
| `.gitignore` | Excludes local environments, inputs and generated exports from Git. |
| `data/raw/` | The three original Book-Crossing CSV files. |
| `data/processed/` | Approved, validated CSVs and the export manifest. |
| [Data dictionary](data/DATA_DICTIONARY.md) | Raw and preview field definitions and types. |
| [Phase 01 notebook](notebooks/01_data_understanding.ipynb) | Source schema, quality, and reference inspection. |
| [Phase 02 notebook](notebooks/02_data_preprocessing_eda.ipynb) | Cleaned analytical fields, sparsity audit, EDA, and permanent export validation. |
| [Phase 03 notebook](notebooks/03_demographic_recommendation.ipynb) | Actual-data recommendations, cohort support, fallbacks, and holdout evaluation. |
| [Phase 04 notebook](notebooks/04_knowledge_based_recommendation.ipynb) | Catalog queries, preference examples, and verification for a book with zero interactions. |
| [Phase 05 notebook](notebooks/05_content_based_recommendation.ipynb) | Metadata similarity, history profiles, and cold-catalog examples. |
| [Phase 06 notebook](notebooks/06_collaborative_filtering.ipynb) | Separate explicit and implicit item CF evaluation. |
| [Phase 07 notebook](notebooks/07_matrix_factorization.ipynb) | Explicit SGD, implicit ALS, repeatability, and clip diagnostics. |
| [Phase 08 notebook](notebooks/08_hybrid_recommendation.ipynb) | Routing, constraint checks, and real-catalog fallback demonstrations. |
| [Phase 09 notebook](notebooks/09_evaluation_comparison.ipynb) | Paired warm and cold comparison and shared-pair rating errors. |
| [Phase 01 report](reports/01_data_understanding.md) | Verified raw counts and source fingerprints. |
| [Phase 02 report](reports/02_preprocessing_preview.md) | Rule-by-rule evidence, limitations, and readiness assessment. |
| [Phase 03 report](reports/03_demographic_recommendation.md) | Scoring method, actual recommendations, evaluation metrics, and performance. |
| [Phase 04 report](reports/04_knowledge_based_recommendation.md) | Constraint semantics, examples, and validation. |
| [Phase 07 report](reports/07_matrix_factorization.md) | Factorization results and handover findings. |
| [Phase 08 report](reports/08_hybrid_recommendation.md) | Hybrid architecture and scenario validation. |
| [Phase 09 report](reports/09_evaluation_comparison.md) | Holdout comparison, latency, and coverage. |
| [Technical audit](reports/phase_01_02_audit.md) | Execution evidence, findings, and approval checklist. |
| [Progress tracker](PROJECT_PROGRESS.md) | Phase status and review gates. |
| `tests/run_data_audit.py` | Strict CSV checks and fresh-kernel validation of Phases 01–09. |
| `tests/run_popularity_benchmark.py` | Training-only popularity comparison on the frozen Phase 03 holdout. |
| `tests/run_auth_smoke.py` | Live account, state-detection, routing, and persistence smoke on the real dataset. |
| `tests/run_docker_verification.py` | End-to-end checks against the running Docker stack: infrastructure, auth, recommendation states, prediction value and persistence. |
| `tests/test_demographic.py` | Unit tests for grouping, scoring, fallback, and leakage controls. |
| `tests/test_knowledge_based.py` | Unit tests for constraints, preferences, missing metadata, and result order. |
| `tests/test_accounts.py` | Registration, sessions, user-state detection, cold-start routing, and activity persistence tests. |
| `src/recommenders/demographic.py` | Demographic model and user-disjoint evaluation. |
| `src/recommenders/knowledge_based.py` | Standalone metadata requirement and preference matching. |
| `src/api/store.py` | SQLite account, session, preference, history, and rating storage with password hashing. |
| `src/api/accounts.py` | Account use cases, server-side user-state detection, and recommendation routing. |
| `frontend/src/auth.tsx` | Session context, profile bootstrap, and route guards. |
