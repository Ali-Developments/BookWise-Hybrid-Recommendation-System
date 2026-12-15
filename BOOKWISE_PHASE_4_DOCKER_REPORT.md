# BookWise — Phase 4 Docker Build & Production Runtime Verification

**Date:** 2026-12-15  
**Workspace:** `D:\NINU\NINU_5\NINU_5_1\Intelligent Recommendation system\Project\cloud_recommendation_pro\cloud_recommendation_pro` (`master`, `HEAD` `593a14f76cd043dd7a8d718627a9f18f204efe0b`)  
**Scope:** Docker build, isolated Compose runtime verification, Playwright E2E testing, resource profiling, and cloud VM sizing. No cloud accounts/resources created, no billing activated, no commits/pushes, original datasets and host `data/bookwise.db` untouched.

---

## 1. Docker Environment

- **Docker Engine:** Docker Desktop `28.3.2` (build `578ccf6`), Linux container mode (`OSType: linux`, WSL2 kernel `6.6.87.2-microsoft-standard-WSL2`, `x86_64`)
- **Docker Compose:** `v2.39.1-desktop.1`
- **Host Virtual Resources:** 24 CPUs, `23.36 GiB` RAM
- **Base Images Used:**
  - Backend: `python:3.11-slim` (`requirements.txt` installed cleanly with zero compatibility issues — no Python version upgrade needed)
  - Frontend build stage: `node:22-alpine` (`npm ci` + `npm run build` running `tsc --noEmit && vite build`)
  - Frontend runtime stage: `nginx:1.27-alpine`
- **Isolation:** Stack ran under isolated project `-p bookwise-phase4`, network `bookwise-phase4-network`, containers `bookwise-phase4-backend` and `bookwise-phase4-frontend`, and volume `bookwise-phase4-data` (`/var/lib/bookwise/bookwise.db`). Host `data/bookwise.db` (`49,152 bytes`, `12/15/2026 3:37:45 AM`) was excluded via `.dockerignore` and never modified.

---

## 2. Docker Architecture

```text
Browser (same origin: http://localhost:8080)
   │
   ▼
bookwise-phase4-frontend (nginx:1.27-alpine, 0.0.0.0:8080 -> :80)
   ├── GET /assets/*        -> immutable static Vite bundle
   ├── GET /api/*           -> proxy_pass http://bookwise-backend:8000 (Docker DNS alias)
   ├── GET /health*         -> proxy_pass http://bookwise-backend:8000
   └── GET /*               -> SPA fallback (/index.html for React Router routes)
                                    │
                                    ▼
bookwise-phase4-backend (python:3.11-slim, 0.0.0.0:8010 -> :8000, single Uvicorn worker)
   ├── User: bookwise (uid 10001, non-root)
   ├── Env: OPENBLAS_NUM_THREADS=1, BOOK_CROSSING_ACCOUNT_DB=/var/lib/bookwise/bookwise.db
   ├── /app/data/processed/ (immutable CSVs + manifest baked in image)
   └── Volume bookwise-phase4-data -> /var/lib/bookwise/bookwise.db (SQLite persistence)
```

- `frontend` startup is gated on `backend` `condition: service_healthy` (`GET http://127.0.0.1:8000/health/ready` returning HTTP 200 only after all recommenders finish initializing).
- Backend runs as a **single Uvicorn worker** (`CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]`), avoiding duplicate ~1.5 GiB in-memory model snapshots and SQLite write contention.

---

## 3. Confirmed Issues and Fixes

| # | Issue Confirmed | Root Cause | Fix Applied | Verification |
|---|---|---|---|---|
| 1 | **`GET /api/v1/catalog/books` returned `title: null`, `author: null`, `publication_year: null`, `cover_url: null`** (caught by updated Docker verification & confirmed via live API JSON; previously masked by frontend `'Untitled book'` fallback) | `src/api/service.py` line 192 iterated `frame.iloc[start:end].itertuples(index=False)` into `_catalog_item()` (`row._asdict()`). Pandas `itertuples()` renames hyphenated columns (`Book-Title`, `Book-Author`, `Publication-Year-Clean`, `Image-URL-M`) to `_1`, `_2`, etc., so `d.get("Book-Title")` returned `None`. | Added TDD failing test `test_catalog_books_preserves_hyphenated_metadata_fields` in `tests/test_backend.py` (RED -> GREEN), and changed line 192 of `src/api/service.py` to `frame.iloc[start:end].to_dict(orient="records")`. | Unit test passed (`0.068s`), Docker verification `71/71` passed, and browser screenshot `08-catalog.png` shows real titles, authors, years, and publishers. |
| 2 | **`tests/run_docker_verification.py` failed against Phase 2–3 application contracts** | Still asserted `len(schema["paths"]) == 15` (now 16), omitted `/catalog` SPA fallback and `/api/v1/catalog/books` checks, and submitted/asserted `rating: 8` (rejected under 1–5 star `AppRating`). | Updated `tests/run_docker_verification.py` to check all 16 required endpoint paths + HTTP methods, add `/catalog` SPA fallback, test catalog pagination & title/author/ISBN search, verify invalid ratings (`0`, `6`, `10` -> 422) and valid 1–5 star updates + history sync, verify `collaborative` & `matrix_factorization` contributors, and use `rating: 4` in persistence checks. | `71 passed, 0 failed` (`all`), `5/5` (`create`), `6/6` (`verify-persist`). |
| 3 | **Tight healthcheck `start_period: 150s` for slower cloud VMs** | Local Windows startup took `140.75 s`; `150s` left <10s margin before failed probe retries started. | Increased `start_period` from `150s` to `240s` (`interval=15s`, `timeout=5s`, `retries=6`) in `Dockerfile` and `docker-compose.yml`. | Container started in `26.28 s` on 24-core Linux WSL2; `240s` gives wide margin for 1–2 vCPU cloud VMs without delaying healthy transitions. |
| 4 | **Excess files in Docker build contexts & rigid Compose isolation** | `.dockerignore` did not exclude `.venv.broken-*`, `Book Recommendation Dataset/`, `tmp_*`, `BOOKWISE_*.md/pdf`, `README.md`, `*.db*`; `docker-compose.yml` hardcoded container/network/volume names without network alias. | Updated `.dockerignore` and `frontend/.dockerignore`; parameterized `BOOKWISE_DATA_VOLUME`, `BOOKWISE_NETWORK`, `BOOKWISE_BACKEND_CONTAINER`, `BOOKWISE_FRONTEND_CONTAINER` in `docker-compose.yml` with `bookwise-backend` network alias so Nginx `proxy_pass` always resolves. | Isolated `bookwise-phase4` stack ran with zero interference to host DB or default volume names. |

---

## 4. Modified Files

- `src/api/service.py` — fix `browse_catalog()` record extraction (`to_dict(orient="records")`) so catalog titles, authors, years, and cover URLs serialize properly.
- `tests/test_backend.py` — add `test_catalog_books_preserves_hyphenated_metadata_fields` regression test.
- `tests/run_docker_verification.py` — update to Phase 2–4 contracts (16 required path/method checks, `/catalog` SPA + API pagination/search, 1–5 star validation/persistence, 1–5 star persistence phase, configurable URLs).
- `Dockerfile` — increase `HEALTHCHECK --start-period` to `240s`.
- `docker-compose.yml` — increase `start_period` to `240s`; parameterize container/network/volume names with safe defaults and `bookwise-backend` network alias.
- `.dockerignore` — exclude `.venv.broken-*`, `Book Recommendation Dataset/`, `BOOKWISE_*`, `PROJECT_PROGRESS.md`, `README.md`, `tmp_*`, `*.db*`.
- `frontend/.dockerignore` — exclude `playwright-report`, `test-results`, `tmp*`.
- `BOOKWISE_PHASE_4_DOCKER_REPORT.md` & `reports/phase4/*` — Phase 4 verification report, sanitized logs, resource CSVs, and 21 Playwright screenshots.

---

## 5. Image Build Results and Sizes

| Build Step | Command | Duration | Outcome & Notes |
|---|---|---|---|
| Compose config check | `docker compose -p bookwise-phase4 config --quiet` | <1 s | Exit 0 (`Compose config VALID`). |
| Initial full stack build | `docker compose -p bookwise-phase4 build --progress=plain` | **87.11 s** | Exit 0. Backend context `243.05 MB` (includes `data/` + `src/`), frontend context `169.32 kB`. Only minor pip root warning inside build container and compose flag placement note (`--progress` before `build`). |
| Backend rebuild (after `service.py` fix) | `docker compose -p bookwise-phase4 --progress=plain build backend` | **7.86 s** | Exit 0. `requirements.txt` layer cached; `11.57 kB` incremental context. |

| Image | Tag | Size | Base |
|---|---|---|---|
| `bookwise-backend` | `12` | **975 MB** | `python:3.11-slim` + pinned `requirements.txt` + `src/` + `data/` |
| `bookwise-frontend` | `12` | **74.1 MB** | `nginx:1.27-alpine` + compiled Vite `dist/` |

---

## 6. Container Startup and Health Status

- **Cold-start readiness (`/health/ready=200`):** **26.28 s** (observed in `reports/phase4/coldstart-stats.csv` on 24-CPU WSL2 host).
- **Full Compose stack healthy (`backend` + `frontend`):** **35.55 s**.
- **Restart readiness (`docker compose -p bookwise-phase4 restart`):** **29.51 s**.
- **Final `docker compose -p bookwise-phase4 ps`:**
  - `bookwise-phase4-backend`: `Up (healthy)` (`0.0.0.0:8010->8000/tcp`)
  - `bookwise-phase4-frontend`: `Up (healthy)` (`0.0.0.0:8080->80/tcp`)

---

## 7. Docker-Served Application URL

- **Web Application (Nginx same-origin entry point):** `http://localhost:8080/`
- **Proxied API & Health:** `http://localhost:8080/api/v1/...`, `http://localhost:8080/health`, `http://localhost:8080/health/ready`
- **Direct Backend Swagger / OpenAPI:** `http://localhost:8010/docs`, `http://localhost:8010/openapi.json`

---

## 8. Docker Verification Script Results

Executed `.\.venv\Scripts\python.exe -B tests\run_docker_verification.py all` against `http://localhost:8080` and `http://localhost:8010`:

- **Result:** **71 passed, 0 failed** (`reports/phase4/docker_verification_all.log`).
- **Covered Sections:**
  - **A. Infrastructure (14 checks):** `/health/ready`, `/health`, `/` shell, SPA fallback for all 8 routes including `/catalog`, Swagger UI, all 16 required OpenAPI paths/methods, and all 6 loaded models (`knowledge_based`, `content_tfidf`, `explicit_item_cf`, `demographic`, `hybrid_rrf`, `explicit_matrix_factorization`).
  - **B. Authentication (14 checks):** Register 201, app-scoped user IDs, `new_user` state, case-insensitive duplicate email 409, login 200, wrong/unknown credentials 401, protected endpoints 401, logout invalidation 200 -> 401, re-login 200.
  - **C. Recommendation Architecture (29 checks):** New-user `cold_start` popularity fallback, anonymous S3 hybrid, onboarding preference -> `knowledge` matching & `no_candidates`, demographic S2 switching, `query_isbn` content-based matching, title metadata query, verified reader 8 linking -> `hybrid` with RRF explanations, `collaborative` + `matrix_factorization` contributions, read-book exclusion, and `unknown_isbn` 404.
  - **C2. Catalog & 1–5 Star Ratings (11 checks):** Page 1 (`total=271360`), Page 2 pagination, title search (`Clara Callan`), author search (`Ann Beattie`), ISBN search (`0002005018`), rejection of invalid ratings (`0`, `6`, `10` -> 422), 5-star save, update to 3 stars, and sync in both `ratings` and `history`.
  - **D. Rating Prediction (2 checks):** Reader 8 + ISBN `0002005018` -> `6.536913670925195` (`explicit_matrix_factorization`).

---

## 9. Browser E2E Results (Playwright Chromium Headless)

Executed full Playwright suite against Docker-served `http://localhost:8080` (`reports/phase4/playwright_e2e.log`):

- **Result:** **31 passed, 0 failed** across **21 screenshots** in `reports/phase4/screenshots/` (`01-landing.png` through `21-mobile-dashboard.png`).
- **Verified Flows:**
  - Landing page + `Connected` badge; protected route redirects (`/catalog`, `/history`, `/profile`, `/recommend` -> `/login`).
  - Cold-start `new_user` dashboard prompt + `/recommend` -> `/onboarding` guard; onboarding (`Agatha Christie`) -> 10 knowledge-based recommendations.
  - `/catalog`: 12 real book cards (`Classical Mythology` by `Mark P. O. Morford`, etc.), title/author/ISBN search, 5-star submit (`Saved 5/5`), 3-star update (`Saved 3/5`), Page 1 -> Page 2 pagination.
  - `/history`: **Phase 3 async form reset bug regression verified PASS** — submitting ISBN `0060973129` with 4 stars displays `"Rating saved. You can find it in My Profile."`, resets the ISBN input, and shows 0 error alerts (`14-history-saved.png`).
  - `/profile`: Displays email, `3/5` & `4/5` ratings, links verified dataset reader, predicts internal 1–10 model estimate (`8.00 / 10 Internal model estimate (not a 1-5 star review)`).
  - `/recommend`: Linked reader receives 10 hybrid recommendations (`17-recommend-hybrid.png`).
  - Logout -> invalid login error -> valid re-login -> persisted history & ratings.
  - Mobile responsiveness (`390x844`): `/catalog` and `/dashboard` render with `overflow=False` (`20-mobile-catalog.png`, `21-mobile-dashboard.png`).
  - Network/console hygiene: 0 cross-origin API calls, 0 HTTP 5xx responses, 0 uncaught page errors, 0 unexpected console errors (only expected 401/409 browser resource logs from deliberate negative tests).
  - *Visual note:* Some external Book-Crossing `images.amazon.com` cover URLs fail to load in 2026 because those third-party Amazon URLs are defunct in the original dataset; metadata cards remain readable and functional.

---

## 10. Persistence and Restart Results

- **Write Phase (`create`):** **5/5 passed** (`docker-persist@example.com`, preference `Agatha Christie`, history `0002005018`, 4-star rating on `0060973129`, state `returning_user`).
- **Stack Restart:** Executed `docker compose -p bookwise-phase4 restart` -> ready in `29.51 s`.
- **Verify Phase (`verify-persist`):** **6/6 passed** — login, saved preference, reading history, 4-star rating, `returning_user` state, and knowledge-based recommendations all survived intact on volume `bookwise-phase4-data`.
- **Legacy Migration Idempotency (inside `python:3.11-slim` container):** Tested via isolated `/tmp` SQLite DB inside `bookwise-phase4-backend` (`8, 10, 1` -> `4, 5, 1` across 3 repeated `UserStore` opens: `CONTAINER_MIGRATION_IDEMPOTENT_OK`).

---

## 11. Actual Peak and Steady-State Resource Measurements

All container measurements below are **actual observed readings** from `docker stats --no-stream` (`reports/phase4/coldstart-stats.csv`, `active-request-stats.txt`, and idle checks):

| Metric | Measured Value | Scope / Condition |
|---|---|---|
| **Backend Peak RAM (cold-start init)** | **1.527 GiB** (`~1,564 MiB`) | Sampled at `20.15 s` during model fitting (`coldstart-stats.csv`) |
| **Backend Steady-State RAM (idle)** | **1.469 – 1.504 GiB** | Post-readiness (`26.28 s`) and post-E2E idle (`1.504 GiB`) |
| **Backend RAM Under Active Requests** | **1.469 – 1.519 GiB** | During 10 sequential hybrid requests & test suite |
| **Frontend Steady-State RAM** | **17.57 – 18.35 MiB** | Nginx Alpine serving compiled bundle |
| **Combined Stack Peak RAM** | **~1.545 GiB** (estimated sum: 1.527 GiB backend peak + ~18 MiB frontend) | Backend init peak + running frontend |
| **Combined Stack Steady-State RAM** | **~1.522 GiB** (`1.504 GiB + 18.35 MiB`) | Measured idle after E2E |
| **Backend CPU During Init** | **105.13% – 106.56%** | Single worker saturates ~1 vCPU (`OPENBLAS_NUM_THREADS=1`) |
| **Backend CPU During Requests** | **18.62%** (sampled) | Burst of `POST /api/v1/recommendations/hybrid` requests |
| **Backend CPU Idle** | **0.15% – 0.17%** | Idle post-ready |
| **Frontend CPU** | **0.00% idle / 0.22%–1.37% active** | Under proxy/verification traffic |
| **Backend Readiness Time (Container)** | **26.28 s** (29.51 s on full stack restart) | 24-CPU WSL2 host (vs. `140.75 s` previously on local Windows Python 3.13.5) |
| **Docker Image Sizes** | **975 MB** (`backend`) + **74.1 MB** (`frontend`) = **1,049.1 MB** | `docker images` |
| **Dataset Disk Footprint** | **~129.52 MB** processed CSVs / **~231.57 MB** `data/` total | `books_clean.csv` + `users_clean.csv` + `ratings_clean.csv` (SHA-256 unchanged) |
| **Persistent Volume (`bookwise.db`)** | **~50 KB – <5 MB** (estimated for academic demo scale; local DB `49,152 bytes`) | SQLite accounts/sessions/preferences/history/ratings |

---

## 12. Minimum and Recommended Linux VM Specifications (Phase 5 Sizing)

*Note: Container images + Ubuntu OS + Docker Engine/logs + swap/build cache drive disk requirements; runtime RAM is driven by the ~1.53 GiB backend initialization peak.*

| Tier | RAM | vCPU | Disk (SSD) | Expected Cold-Start | Notes |
|---|---|---|---|---|---|
| **Minimum Viable VM** | **2 GB RAM + 2 GB swap** (or **4 GB RAM** without swap) | **2 vCPU** | **15–20 GB** | **~60–120 s** (est.) | 1 GB RAM VMs will **OOM-kill** the backend (~1.53 GiB peak). Swap is strongly advised on 2 GB VMs, especially if building images on-VM. |
| **Comfortable Recommended VM** | **4 GB RAM** | **2 vCPU** | **25–30 GB** | **~40–90 s** (est.) | Leaves ~2.0+ GB headroom for Ubuntu OS, Docker daemon, Nginx, and concurrent demo users without swap thrashing. |
| **Recommended Health-Check Config** | — | — | — | `start_period: 240s`, `interval: 15s`, `timeout: 5s`, `retries: 6` | Already configured in `Dockerfile` and `docker-compose.yml` (~330 s max failure tolerance). |

**Disk Breakdown Estimate:** Ubuntu OS + Docker Engine (`~4–6 GB`) + BookWise images (`~1.05 GB`) + BuildKit cache/layers (`~2–3 GB` if building on server) + persistent SQLite & logs (`<1 GB`) + safety headroom = **15 GB minimum / 25–30 GB comfortable**.

---

## 13. Exact Build and Startup Commands

**Standard production-style Compose run (uses default `bookwise` project & `bookwise-data` volume):**
```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

**Isolated Phase 4 verification stack (currently running; keeps host/default volumes untouched):**
```powershell
$env:BOOKWISE_DATA_VOLUME = "bookwise-phase4-data"
$env:BOOKWISE_NETWORK = "bookwise-phase4-network"
$env:BOOKWISE_BACKEND_CONTAINER = "bookwise-phase4-backend"
$env:BOOKWISE_FRONTEND_CONTAINER = "bookwise-phase4-frontend"
docker compose -p bookwise-phase4 up -d --build
docker compose -p bookwise-phase4 ps
```

**Safe shutdown command (preserves `bookwise-phase4-data` volume; does NOT delete unrelated resources):**
```powershell
docker compose -p bookwise-phase4 down
```

---

## 14. Remaining Deployment Blockers (for Phase 5 Linux Cloud)

1. **VM RAM Sizing:** Do **not** provision a 1 GB RAM instance — actual container peak RSS (`1.527 GiB`) requires **>= 2 GB RAM (+ 2 GB swap)** minimum or **4 GB RAM** recommended.
2. **Firewall & Reverse Proxy / CORS:** Cloud security group / UFW must open the web port (`8080` or mapped `80`), and if direct API access to `:8010` from a non-localhost origin is ever used, `BOOK_CORS_ORIGINS` must be set in `.env` (same-origin `/api/` via Nginx works out of the box on `http://<SERVER_IP>:8080`).
3. **Production Hardening (Academic Scope Note):** HTTP only (no TLS termination configured in Nginx), single backend replica (`uvicorn` 1 worker with SQLite), and external Book-Crossing Amazon image URLs may 404/broken-img depending on upstream Amazon availability.

---

## 15. Final Regression Checks & Cloud Deployment Readiness Verdict

### Final Regressions Executed After Final Code Edit
- **Python Unit & Integration Suite:** `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v` -> **Ran 164 tests in 3.509s — OK** (`reports/phase4/unittest.log`).
- **Frontend Typecheck & Production Build:** `npm run typecheck` & `npm run build` -> **PASS** (`112 modules transformed`, `755ms`).
- **Docker Verification Script:** `71 passed, 0 failed` (`all`), `5/5` (`create`), `6/6` (`verify-persist`).
- **Playwright Browser E2E (Docker-served):** **31 passed, 0 failed**.
- **Dataset SHA-256 Verification:** `books_clean.csv` (`46D97F2E...AFEBE7`), `users_clean.csv` (`48CAC6C1...5B330A4C`), `ratings_clean.csv` (`23EC1EED...1A5AF192F9`) — **all unchanged**.

### Cloud Deployment Readiness Verdict
**READY FOR PHASE 5 (LINUX CLOUD DEPLOYMENT)** — provided the target Linux VM has **at least 2 GB RAM + 2 GB swap (4 GB RAM recommended)** and **15–30 GB SSD**. The verified `bookwise-phase4` stack has been left running at `http://localhost:8080` (stop safely with `docker compose -p bookwise-phase4 down`).

