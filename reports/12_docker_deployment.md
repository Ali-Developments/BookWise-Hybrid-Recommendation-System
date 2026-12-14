# Phase 12 — Docker and Linux deployment

Date: 2026-12-14 · Branch `master`, HEAD `254f9a7` (unchanged; nothing staged or committed)

Phase 12 packages the already-validated BookWise application as a two-container Docker stack. No recommendation algorithm, auth flow, schema or frontend route was modified: the images run the same code that passed the 161-test suite and the Phase 11-B browser validation. Every command and result below was executed against this workspace.

## 1. Architecture

```
Browser (same origin only)
        │
        ▼
┌─────────────────────────── bookwise-network ───────────────────────────┐
│  bookwise-frontend (nginx:1.27-alpine)      bookwise-backend (python) │
│  host :8080 ──► container :80                host :8010 ──► :8000     │
│    │  GET /            → SPA shell (React)     │  uvicorn              │
│    │  /assets/*        → static files          │  src.api.main:app     │
│    │  /api/*  ─────────────────────────────────►  FastAPI + models    │
│    │  /health ────────────────────────────────►  /health,/health/ready│
│    └─ SPA fallback: every other path → /index.html                    │
│                                                                       │
│  volume bookwise-data → /var/lib/bookwise/bookwise.db (SQLite, writable)│
│  /app/data (processed Book-Crossing CSVs) is baked into the image, read-only in practice
└───────────────────────────────────────────────────────────────────────┘
```

- **Single browser origin.** The React app is built with `VITE_API_BASE_URL` unset, so axios calls go to `/api/v1/...` on whatever origin serves the page. Nginx proxies `/api` and `/health` to the internal Docker DNS name `bookwise-backend:8000`. The browser never sees `127.0.0.1`, `8010`, or any internal service name, and no CORS is needed in normal use.
- **Switching + Weighting recommendation architecture (unchanged).** Routing by available information, exactly as implemented and verified: (1) a new account with **saved preferences** → knowledge-based matching (`returning_user` → method `knowledge`); (2) request-level **demographic information** (`age`/`location`, only when actually supplied by the caller — accounts never carry demographics and none are ever invented) → scenario `S2_new_user_demographics` on the hybrid endpoint, chosen only when nothing more specific (constraints, seed, history or user id) is supplied; (3) **no user information** → popularity cold pool with an explicit popularity explanation (method `cold_start`, scenario S3, never asks for a Reader id); (4) an **existing user with a verified, usable dataset reading history** → hybrid (`existing_dataset_reader` → method `hybrid`, scenario S1); (5) a **book seed or new/low-interaction books** → content-based metadata similarity (`query_isbn` → scenario `S7_new_book`, title/author/publisher). Hybrid candidates are fused with **Reciprocal Rank Fusion (RRF)** over per-source ranks — `HybridConfig.strategy` defaults to `"rrf"`, the API reports `hybrid_strategy: rrf`, and the serving model is registered as `hybrid_rrf` — rank-based fusion, **not** numerical weighted-score fusion; the per-source `weights` configuration and the `borda`/`weighted_score` strategies exist in the engine but are not the serving default. `fallback_level="popularity"` marks only appended fallback items; popularity as a cold-pool source contributes normally. Implemented mechanisms were verified as-is; no algorithm was touched for deployment.
- **Models are fitted at startup**, not shipped as files: the backend reads `data/processed/{books,users,ratings}_clean.csv` + `export_manifest.json` (validated against the manifest) and fits the serving snapshot in ~90 s on each boot. Raw CSVs are notebook-only but included in the image context per the dataset-preservation rule.

## 2. Files created

| File | Purpose |
| --- | --- |
| `Dockerfile` | Backend image: `python:3.11-slim`, pinned `requirements.txt`, `src/` + `data/`, non-root user, health check, Uvicorn on `0.0.0.0:8000`. |
| `docker-compose.yml` | Project `bookwise`: `backend` + `frontend`, network `bookwise-network`, volume `bookwise-data`, health-gated `depends_on`, restart policies, env defaults. |
| `.dockerignore` | Excludes `.git`, `.venv`, `__pycache__`, caches, logs, `data/*.db`, `frontend/` (separate context), `notebooks/`, `reports/`, `tests/` — keeps `src/`, `data/` (raw **and** processed), `requirements.txt`. |
| `.env.example` | Documented, secret-free defaults: `BOOKWISE_WEB_PORT=8080`, `BOOKWISE_API_PORT=8010`, `BOOK_CROSSING_ACCOUNT_DB=/var/lib/bookwise/bookwise.db`, `BOOK_CORS_ORIGINS`. No invented variables. |
| `docker/healthcheck.py` | Probe: exits 0 only when `GET /health/ready` returns 200 (i.e. models are fitted). Uses stdlib `urllib`, no extra dependency. |
| `frontend/Dockerfile` | Multi-stage: `node:22-alpine` runs `npm ci` + `npm run build` (existing `tsc --noEmit && vite build`), then `nginx:1.27-alpine` serves `dist/`. |
| `frontend/nginx.conf` | SPA fallback (`try_files … /index.html`), immutable `/assets/` caching, reverse proxy for `/api` and `/health` to `bookwise-backend:8000`. |
| `frontend/.dockerignore` | Excludes `node_modules`, `dist`, `.env`, logs from the frontend build context. |
| `tests/run_docker_verification.py` | End-to-end verification against the running stack (sections A–E below). |

## 3. Files modified

| File | Change |
| --- | --- |
| `README.md` | New "Run the whole stack with Docker (Phase 12)" section (prerequisites, startup, URLs, stop/restart, DB location, backup/restore, troubleshooting, local-dev unchanged) + Docker rows in the file tables. |
| `PROJECT_PROGRESS.md` | Phase 12 row added as Implemented / Executed / Tested / Documented, awaiting user review; Phase 12 narrative paragraph. |
| `reports/project_handover_status.md` | Phase 12 checkpoint appended. |

No file under `src/`, `frontend/src/`, `data/`, or the existing test suite was changed.

## 4. Dockerfiles

**Backend** (root `Dockerfile`): base `python:3.11-slim` (verified: Python 3.11.18, `useradd` present); `pip install --no-cache-dir -r requirements.txt` with the exact pins (fastapi 0.115.12, uvicorn 0.34.3, pydantic 2.11.7, pandas 2.3.3, numpy 2.2.6, …); `ENV OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1` (same single-threaded BLAS as the validated local run); copies `requirements.txt` → `src/` → `data/` (dependency layer invalidated only by requirement changes); creates system user `bookwise` (uid 10001) owning `/var/lib/bookwise`; `USER bookwise`; `ENV BOOK_CROSSING_ACCOUNT_DB=/var/lib/bookwise/bookwise.db`; `EXPOSE 8000`; `HEALTHCHECK … --start-period=150s --retries=6` running `python /usr/local/bin/healthcheck.py`; `CMD uvicorn src.api.main:app --host 0.0.0.0 --port 8000`. No `.venv`, no `__pycache__`, no SQLite file, no Windows paths (defaults in `config.py` resolve from `__file__` and stay relative to `/app`).

**Frontend** (`frontend/Dockerfile`): stage 1 `node:22-alpine`, `npm ci` from the committed lockfile, `npm run build` = `tsc --noEmit && vite build` (type check enforced at build time; build succeeded, 111 modules); stage 2 `nginx:1.27-alpine` with `nginx.conf` + `COPY --from=build /app/dist /usr/share/nginx/html`, `HEALTHCHECK` on `/`. The Vite dev server is not present in the image and the local `npm run dev` environment is untouched.

## 5. Compose services, networking, volumes, environment

- **`backend`**: build context `.`, image `bookwise-backend:12`, container `bookwise-backend`, publishes `${BOOKWISE_API_PORT:-8010}:8000`, volume `bookwise-data:/var/lib/bookwise`, network `bookwise-network`, `restart: unless-stopped`, health check (15 s interval, 5 s timeout, 6 retries, 150 s start period).
- **`frontend`**: build context `frontend`, image `bookwise-frontend:12`, container `bookwise-frontend`, publishes `${BOOKWISE_WEB_PORT:-8080}:80`, `depends_on: backend: condition: service_healthy`, same network, `restart: unless-stopped`, health check on `/`.
- **`bookwise-network`** (explicit name) — the only channel between the services; `bookwise-backend` is reachable only here, its port 8000 is not published to the host by any other means than the documented 8010 mapping for docs/health.
- **`bookwise-data`** (explicit name) → `/var/lib/bookwise`. Deliberately **not** mounted over `/app/data`, so the writable SQLite file can never shadow or delete the immutable datasets/models directory.
- **Environment**: `OPENBLAS_NUM_THREADS=1`, `BOOK_CROSSING_ACCOUNT_DB` (default `/var/lib/bookwise/bookwise.db`), `BOOK_CORS_ORIGINS` (default `http://localhost:8080,http://127.0.0.1:8080`). All values are optional; the stack starts with no `.env` at all. `.env.example` contains no secrets, and the existing `.env` (absent here) is never overwritten by any step.

`docker compose config --quiet` → **valid**; rendered services `backend`, `frontend`; rendered volumes `bookwise-data`; networks `bookwise-network`; published ports `8010` and `8080`; `condition: service_healthy` confirmed.

## 6. Health checks

- Backend: `docker/healthcheck.py` → `GET http://127.0.0.1:8000/health/ready`, exit 0 only on HTTP 200. During the ~90 s model refit the endpoint answers 503, so the container stays `starting`/`unhealthy` and is never reported ready early. Start period 150 s covers a valid boot.
- Frontend: `wget http://127.0.0.1/` inside the Nginx container; plus Compose gates its start on the backend being **healthy**, not merely started.

## 7. Build results (executed)

```
docker compose build --progress plain        → exit 0
  bookwise-backend:12   975 MB   (python:3.11-slim + pinned wheels + 232 MB data/)
  bookwise-frontend:12  74.1 MB  (node build stage discarded; nginx + dist only)
docker compose config --quiet                → valid
```

Build context transfers stayed small (158 kB for the root metadata; the large transfer is the `data/` layer itself) — `.git`, `.venv`, `node_modules`, reports, notebooks, tests and local DBs are excluded, while `src/`, `data/raw`, `data/processed` and required config are preserved.

## 8. Deployment verification (executed)

```
docker compose up -d
  Network bookwise-network Created
  Volume bookwise-data Created
  bookwise-backend Started → Waiting → Healthy     (models fitted)
  bookwise-frontend Started (only after service_healthy)

docker compose ps
  bookwise-backend | Up (healthy) | 0.0.0.0:8010->8000/tcp
  bookwise-frontend | Up (healthy) | 0.0.0.0:8080->80/tcp

GET http://localhost:8080/health/ready  → 200 {"status":"ready"}   (via Nginx proxy)
GET http://localhost:8080/              → 200 (application shell)
GET http://localhost:8010/docs          → 200 (Swagger UI)
GET http://localhost:8010/openapi.json  → 15 paths (unchanged)
GET /api/v1/system/info                 → knowledge_based, content_tfidf,
                                          explicit_item_cf, demographic,
                                          hybrid_rrf, explicit_matrix_factorization
```

Container config inspection: `User=bookwise` (non-root), health check `CMD python /usr/local/bin/healthcheck.py`, start period 150 s. Inside the image: `/app/data` = 232 MB with all four processed artifacts; `/app/data/*.db` does not exist; the account DB is only at `/var/lib/bookwise/bookwise.db` on the volume.

## 9. Functional test results (executed against the live stack)

`tests/run_docker_verification.py` (all traffic through the published ports; application calls via the Nginx origin `http://localhost:8080`, docs directly on `:8010`):

| Section | Unique checks | Executions |
| --- | --- | --- |
| A. Infrastructure — readiness/liveness via proxy, shell on `/`, SPA fallback for `/signup /login /dashboard /onboarding /recommend /history /profile`, Swagger, 15 OpenAPI paths, loaded models | 13 | 13 PASS (×2 runs) |
| B. Authentication — suite-account registration or documented repeat-run reuse, fresh registration 201, app-id account, new-user state with empty history, duplicate 409 `email_taken` (case-insensitive), login 200, wrong password 401, unknown email 401, no token 401, bad token 401, anonymous state-route 401, logout 200, post-logout 401, re-login | 14 | 14 PASS (×2 runs) |
| C. Recommendation architecture — new account → `cold_start` popularity with explanations and no Reader-id request; anonymous hybrid scenario S3 with popularity-sourced rank 1; preferences → `knowledge` honouring the saved author; impossible preference → explicit `no_candidates` empty state; `age`/`location` → scenario S2; book seed → content contributors; title metadata matching; linked reader routed as an existing user; reader known to the models → scenario S1 with fused candidates; hybrid items RRF-fused with explanations; no duplicate ISBNs (knowledge and hybrid); read-book exclusion; known exclusion applied; unknown exclusion → 404 `unknown_isbn`; recommended ISBNs exist in the catalog | 29 | 29 PASS (×2 runs) |
| D. Rating prediction — reader 8 + ISBN `0002005018` → **6.536913670925195** exactly (`explicit_matrix_factorization`) | 2 | 2 PASS (×2 runs) |
| **Subtotal — sections A–D (the "58 acceptance checks")** | **58** | **58/58 PASS in each of two clean runs**: once against the initially deployed stack, and again after the full `down`/`up` container recreation |
| E. Persistence (separate invocations, not part of the 58) | 11 (5 write + 6 verify) | write 5/5 once; verify **6/6 after restart** and **6/6 after recreation** (12 executions) |

**Unique test cases vs. total executions.** The `all` mode of `tests/run_docker_verification.py` runs sections **A–D only: 58 unique checks**, and it reported `58 passed, 0 failed` (exit 0) in **two separate clean runs** — before the persistence phase and again after container recreation. Persistence (section E) runs as separate invocations: **5 unique write-phase checks** executed once, and **6 unique verify-phase checks** executed **twice** (once after `docker compose restart backend`, once after full recreation). So the final validation comprises **69 unique test cases (58 + 5 + 6)** and **133 total executions (58×2 + 5 + 6×2)**, all passing; the "58" figure never includes the persistence checks. Earlier development iterations of the same A–D suite (51/52, 40/44, 55/56, 55/58) had failures that were traced to the test harness itself — repeat-run account state, one wrong `fallback_level` expectation, and one thin-reader scenario expectation — and were fixed in the verification script only; **no application defect was found at any point**.

**Browser verification (deployed frontend, in-app Chromium):** landing renders with `Connected` health badge; direct navigation to all seven routes serves the SPA with **zero console errors**; sign-in as a real account lands on the dashboard showing linked history; `Get My Recommendations` returns ranked books with per-item explanations; refresh keeps the session; history and profile pages render saved data; logout returns to `/login` and a subsequent `/dashboard` visit redirects to `/login`; all captured API calls were same-origin `http://localhost:8080` (none to `127.0.0.1` or `:8010`); responsive viewport meta + `max-width` media rules present; screenshot confirms the production bundle.

**Security checks (executed):** volume DB contains 14 `pbkdf2` hashes and zero occurrences of any test password (`correct horse docker` absent) or raw session token (only the `token_digest` column name); `/app/data` contains no DB; no secrets in `docker-compose.yml`/`.env.example`; backend port 8000 is not published (only 8010 for docs/health); non-root user; no dev server in the production image.

**Regression:** full local suite re-run after all changes → **Ran 161 tests … OK (exit 0)**; code under `src/` and `frontend/src/` untouched.

## 10. Persistence verification (executed)

1. **Write phase** (5 checks, executed once) — registered `docker-persist@example.com`, saved preference (author Agatha Christie), added history (`0002005018`), saved rating (8 for `0060973129`); all visible immediately (state `returning_user`).
2. **`docker compose restart backend`** → healthy again after refit → **verify-persist 6/6 PASS**: login works, preference/history/rating intact, state still `returning_user`, recommendations still route to `knowledge`.
3. **`docker compose down` then `docker compose up -d`** (containers and network destroyed and recreated; volume `bookwise-data` retained) → **verify-persist 6/6 PASS** with identical data.

Backup/restore procedure documented in the README (`alpine` tar against the named volume).

## 11. Known limitations (honest)

- **Not production-grade enterprise deployment**: no TLS termination, no rate limiting, no email verification, no password reset, no external managed database, no orchestrator/replica setup, no log aggregation. Single-node Compose on one machine.
- SQLite on a local volume suits a single backend replica; running multiple backend replicas against it is not supported.
- The image embeds the ~232 MB dataset directory, so rebuilds are needed when processed exports change; image size is 975 MB (pandas/numpy/matplotlib stack — matplotlib/seaborn are notebook dependencies carried by the shared `requirements.txt`).
- Startup takes ~90 s because models refit on every boot (by design: no serialized model artifacts exist); the health gate handles it, but cold starts are slow.
- `BOOK_CORS_ORIGINS` only helps direct cross-origin API calls; the shipped flow is same-origin through Nginx.
- Ports 8080/8010 were verified free on this machine at the time of testing; another process may claim them later — change `.env`.
- The verification suite writes real accounts to the real database and never deletes them; repeated runs reuse/extend existing accounts (idempotent by design).

## 12. Acceptance checklist (27/27 verified)

- [x] Backend image builds from `requirements.txt` with versions preserved
- [x] Frontend image builds with type check + Vite production build
- [x] `docker compose config` validates
- [x] Both containers start and report healthy
- [x] `/health/ready` returns 200 only after models are fitted
- [x] Models load inside the container (system info lists all six)
- [x] Datasets load from the image (manifest-validated processed CSVs)
- [x] Account DB on named volume, outside `/app/data`
- [x] Data survives `docker compose restart`
- [x] Data survives `docker compose down` + `up` (recreation)
- [x] Register / duplicate / login / wrong password / protected 401 / logout / post-logout / re-login
- [x] Onboarding preference → knowledge-based routing
- [x] New user without information → popularity fallback with explanation
- [x] Existing user with history → hybrid (RRF)
- [x] Content-based metadata path verified
- [x] Rating prediction unchanged: `6.536913670925195`
- [x] Frontend ↔ backend through same-origin proxy
- [x] All nine journeys work in the deployed frontend
- [x] Direct navigation + refresh work (SPA fallback)
- [x] Zero critical console errors in browser
- [x] No hardcoded secrets; no plaintext passwords/tokens on disk
- [x] No dev server in production image; non-root; no Windows paths in container config
- [x] `.dockerignore` verified (context excludes junk, keeps datasets/source)
- [x] Docs: README Docker section, PROJECT_PROGRESS, handover, this report
- [x] 161-test local suite still green (no regressions)
- [x] Git safety: HEAD `254f9a7`, index empty, no commits/staging
