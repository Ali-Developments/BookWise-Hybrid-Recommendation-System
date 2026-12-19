# BookWise — Hybrid Book Recommendation System

[![Cloudflare Production](https://img.shields.io/badge/Production-Cloudflare%20Free-F38020?logo=cloudflare&logoColor=white)](https://bookwise.alimostafaalimahmoud.workers.dev)
[![API Status](https://img.shields.io/badge/API-bookwise--api%20Worker-F38020?logo=cloudflare&logoColor=white)](https://bookwise-api.alimostafaalimahmoud.workers.dev/health/ready)
[![Docker Fallback](https://img.shields.io/badge/Local%20Fallback-Docker%20Compose-2496ED?logo=docker&logoColor=white)](#docker-compose-local-fallback)
[![Branch](https://img.shields.io/badge/Active%20Branch-main-2ea44f)](https://github.com/Ali-Developments/BookWise-Hybrid-Recommendation-System/tree/main)

**BookWise** is a full-stack hybrid book recommendation system built on the **Book-Crossing** dataset. It implements and compares **five core recommendation approaches**—Demographic, Knowledge-Based, Content-Based (TF-IDF), Item-Based Collaborative Filtering, and Matrix Factorization—unified through a scenario-aware **Hybrid Reciprocal Rank Fusion (RRF)** engine.

## Live Production Deployment (Cloudflare Free Plan)

- **Frontend (HTTPS):** https://bookwise.alimostafaalimahmoud.workers.dev
- **Backend API (HTTPS):** https://bookwise-api.alimostafaalimahmoud.workers.dev
- **Health Checks:** [`/health`](https://bookwise-api.alimostafaalimahmoud.workers.dev/health) · [`/health/ready`](https://bookwise-api.alimostafaalimahmoud.workers.dev/health/ready) · [`/api/v1/system/info`](https://bookwise-api.alimostafaalimahmoud.workers.dev/api/v1/system/info)

> Always online independently of any local laptop, running strictly on the **Cloudflare Free plan** with zero paid subscriptions, zero billing, and no R2 usage.

---

## Table of Contents

1. [Project Overview & Objectives](#project-overview--objectives)
2. [Architecture & Technology Stack](#architecture--technology-stack)
3. [Production vs Local Fallback](#production-vs-local-fallback)
4. [Cloudflare Production Architecture & Limits](#cloudflare-production-architecture--limits)
5. [Docker Compose Local Fallback](#docker-compose-local-fallback)
6. [Recommendation Algorithms](#recommendation-algorithms)
7. [Dataset & Preprocessing](#dataset--preprocessing)
8. [Authentication, Accounts & User Features](#authentication-accounts--user-features)
9. [Screenshots](#screenshots)
10. [Testing & Verification Results](#testing--verification-results)
11. [Local Python & Notebook Development](#local-python--notebook-development)
12. [Project Structure & Documentation Index](#project-structure--documentation-index)

---

## Project Overview & Objectives

BookWise solves both **warm-start** (existing readers with rating histories) and **cold-start** (brand-new accounts, anonymous visitors, or unrated books) recommendation challenges through a clean, reproducible pipeline:

- End-to-end **Book-Crossing** data auditing, cleaning, and immutable processed exports.
- Fair comparison of five distinct recommender families alongside a popularity baseline.
- Scenario-aware **Hybrid RRF** routing that never mixes incompatible raw score scales.
- Full-stack web application supporting account registration, salted PBKDF2 authentication, onboarding preferences, catalog browsing/search, **1–5 star** user ratings, reading history, and state-routed recommendations.
- **Two independent runtimes:** serverless **Cloudflare Free** for permanent public hosting and **Docker Compose** for full-dataset local execution and offline fallback.

---

## Architecture & Technology Stack

```mermaid
flowchart TB
    subgraph CF["Primary Production — Cloudflare Free Plan"]
        U1["Public Browser (HTTPS)"] --> FE_CF["Cloudflare Workers Static Assets<br/>bookwise (React + Vite SPA)"]
        FE_CF -->|"CORS REST API"| BE_CF["Cloudflare Worker<br/>bookwise-api (TypeScript)"]
        BE_CF --> D1["Cloudflare D1 (SQLite)<br/>bookwise-db (64.75 MB / 500 MB)<br/>512-bucket model artifacts + 18k catalog"]
    end

    subgraph DK["Independent Local Fallback — Docker Compose"]
        U2["Local Browser (HTTP)"] --> NGX["Nginx Container (:8080)<br/>bookwise-frontend (SPA + Reverse Proxy)"]
        NGX -->|"/api, /health"| API_PY["FastAPI Container (:8010)<br/>bookwise-backend (Python 3.11)"]
        API_PY --> CSV["Immutable CSV Exports<br/>data/processed/ (271,360 books)"]
        API_PY --> VOL["Named Volume: bookwise-data<br/>/var/lib/bookwise/bookwise.db"]
    end
```

| Layer | Cloudflare Production | Docker Compose Local Fallback |
| --- | --- | --- |
| **Frontend** | React 19, TypeScript, Vite 7, Tailwind CSS 4 on **Workers Static Assets** (`not_found_handling: "single-page-application"`) | Same React/Vite build served by **Nginx** with SPA fallback and same-origin proxy |
| **Backend API** | TypeScript **Cloudflare Worker** (`bookwise-api`) implementing the full 16-endpoint REST contract | Python 3.11 **FastAPI** (`src/api/main.py`) with single-worker in-memory model fitting |
| **Database** | **Cloudflare D1** (`bookwise-db`, region `EEUR`, SQLite-compatible) | Local **SQLite** on Docker named volume `bookwise-data` (`/var/lib/bookwise/bookwise.db`) |
| **Recommendation Data** | Precomputed real Python model artifacts packed into `512` deterministic D1 buckets (`64.75 MB`) | Full `data/processed/` Book-Crossing exports (`271,360` books) fitted at container startup |
| **Authentication** | WebCrypto PBKDF2-HMAC-SHA256 (`50,000` iterations) + SHA-256 session token digests | Python `hashlib` PBKDF2-HMAC-SHA256 (`150,000` iterations) + SHA-256 session token digests |

---

## Production vs Local Fallback

BookWise maintains **two deliberately independent runtimes**:

- **Cloudflare is the primary public deployment.** Use the public HTTPS URLs above for normal access, demonstrations, and sharing. It stays online even when your computer is turned off.
- **Docker Compose is the independent local fallback.** Use it on your own machine when Cloudflare is unavailable, when you want to work offline, or when you need the full `271,360`-book Python catalog and live FastAPI Swagger UI (`/docs`).

> [!IMPORTANT]
> **Data Separation Warning — Separate Databases**
>
> **Cloudflare D1 (`bookwise-db`) and local Docker SQLite (`bookwise-data`) are completely separate databases.**
>
> Switching to local Docker **does NOT** automatically include production users, sessions, preferences, reading history, or ratings stored in Cloudflare D1 — and local Docker actions **do NOT** sync back to Cloudflare.
>
> There is **no automatic synchronization** and **no implemented/tested production-to-local backup or restore pipeline** between Cloudflare D1 and local Docker SQLite. Treat each environment as its own isolated account store.

**How to switch to local operation:**
1. Follow the [Docker Compose Local Fallback](#docker-compose-local-fallback) quick-start below.
2. Open `http://localhost:8080` in your browser (or `http://localhost:8010/docs` for the FastAPI docs).
3. Create a local account (or sign into an existing local account stored in your Docker volume).
4. When finished, stop the stack safely with `docker compose down` (without `-v`) to keep local data intact.

---

## Cloudflare Production Architecture & Limits

The serverless deployment runs real precomputed artifacts exported directly from the fitted Python `RecommendationService` (`cloudflare/scripts/export_d1_artifacts.py`) — **no mock or hardcoded demo recommendations**.

### Components
- **Frontend (`frontend/wrangler.jsonc`):** Worker `bookwise` using **Cloudflare Workers Static Assets** with `"assets": { "not_found_handling": "single-page-application" }` for native React Router SPA fallback (no `_redirects` file needed).
- **Backend (`cloudflare/worker/`):** Worker `bookwise-api` (`48.72 KiB` raw / `10.92 KiB` gzip) serving all 16 REST endpoints with explicit CORS allowlisting (`BOOK_CORS_ORIGINS`).
- **Database (`cloudflare/schema.sql`):** D1 database `bookwise-db` (`EEUR`) containing:
  - **Account tables:** `users`, `sessions`, `preferences`, `history`, `ratings` (`CHECK (rating BETWEEN 1 AND 5)`), plus `sessions_user` index.
  - **Compact catalog & metadata:** `catalog`, `system_meta`, `json_artifacts`, `demographic_rankings`.
  - **512-bucket model tables:** `mf_users_buckets`, `mf_items_buckets`, `item_cf_buckets`, `reader_profiles_buckets`, `reader_history_buckets`, `content_similar_buckets` (bucketed by `user_id % 512` or `fnv1a(isbn) % 512` to keep every SQL statement under `60 KB`, well below D1's `100 KB` statement cap).

### Exported Artifact Coverage & Honest Limits
Source: [cloudflare/data/artifact_manifest.json](cloudflare/data/artifact_manifest.json) (exported from the full fitted Python models).

| Metric | Full Python / Docker | Cloudflare D1 Free |
| --- | ---: | ---: |
| **Searchable catalog books** | `271,360` | **`18,000`** *(most popular + guaranteed test/seed + `637` Agatha Christie books)* |
| **MF user factors** | `68,091` | `68,091` *(exact factors, 512 buckets)* |
| **MF / CF item coverage** | `149,836` | `149,836` *(top-25 CF neighbors per item, 512 buckets)* |
| **Demographic cohorts** | Full fitted cohorts | `251` *(global, age bands, top location & age+location cohorts)* |
| **Content-based `similar_books`** | Full TF-IDF index | **`264`** seed/popular books *(precomputed)* |
| **D1 storage used** | N/A | **`64.75 MB` / `500 MB`** Free limit (`12.95%`) |
| **Initial seed writes** | N/A | `21,038` `INSERT OR REPLACE` statements (`0` writes to user tables) |

**Fallback behavior for unsupported seeds:**
- When a `query_isbn` is **not** among the `264` precomputed content-similarity seeds, the Worker checks the book's author in the `18,000`-book D1 catalog and falls back to same-author knowledge-based results fused with popularity ranking.
- Catalog search covers the `18,000`-book D1 subset rather than all `271,360` source records to stay comfortably within D1 Free's `100,000` row-writes/day limit.

**Relevant Cloudflare Free-Plan Limits:**
- **Workers Free:** `100,000` requests/day, `10 ms` CPU time/invocation, `128 MB` memory.
- **D1 Free:** `500 MB` per database, `5,000,000` row reads/day, `100,000` row writes/day, `100 KB` max SQL statement size.
- **No R2 enabled:** All precomputed artifacts live directly in D1 so no payment card or R2 billing activation is required.

---

## Docker Compose Local Fallback

Use the existing production-oriented Compose stack (`docker-compose.yml`) to run the complete Python FastAPI backend + React/Nginx frontend locally.

**Prerequisites:** Docker Desktop (or Docker Engine) with the Compose plugin, and the processed exports present under `data/processed/`.

### Windows PowerShell Quick-Start

```powershell
Copy-Item .env.example .env
docker compose up -d --build
docker compose ps
```

Wait until both services report `healthy` (fitting the recommendation models from `data/processed/` typically takes ~1–2.5 minutes depending on hardware; the health check uses a `240s` `start_period`).

| Service / Endpoint | Local URL |
| --- | --- |
| **Frontend (React + Nginx)** | http://localhost:8080 |
| **Backend Readiness Health** | http://localhost:8080/health/ready |
| **API Docs (Swagger UI)** | http://localhost:8010/docs |
| **OpenAPI Schema** | http://localhost:8010/openapi.json |

### Logs, Stop & Restart

```powershell
docker compose logs -f backend      # watch startup and model fitting
docker compose logs -f frontend     # watch Nginx logs
docker compose restart backend      # restart API (data preserved)
docker compose down                 # stop & remove containers (volume preserved)
```

> [!WARNING]
> **Protect Your Persistent Volume**
>
> **Never** run `docker compose down -v` or `docker volume prune` if you want to keep your local users, sessions, preferences, reading history, and ratings.
>
> If you already have a running BookWise stack on ports `8080`/`8010` (for example, `bookwise-phase4-frontend` / `bookwise-phase4-backend` using `bookwise-phase4-data`), inspect existing resources first (`docker ps -a`, `docker volume ls`) and override ports/names in `.env` rather than colliding with or removing existing volumes.

### Persistent Storage & Backup (Local Docker Only)

Docker stores the local SQLite database inside the named volume `bookwise-data` at `/var/lib/bookwise/bookwise.db` — separate from the immutable `/app/data/processed` datasets.

```powershell
# Backup local Docker SQLite volume to ./bookwise-backup.tar.gz
docker run --rm -v bookwise-data:/data -v ${PWD}:/backup alpine `
  tar czf /backup/bookwise-backup.tar.gz -C /data .

# Restore local Docker SQLite volume from ./bookwise-backup.tar.gz
docker run --rm -v bookwise-data:/data -v ${PWD}:/backup alpine `
  tar xzf /backup/bookwise-backup.tar.gz -C /data
```

*(These commands back up only the local Docker SQLite volume — they do **not** export or import Cloudflare D1 data.)*

---

## Recommendation Algorithms

| Algorithm | Source Module | What It Solves | Key Details |
| --- | --- | --- | --- |
| **Demographic Filtering** | `src/recommenders/demographic.py` | Cold-start users with optional age/location | Bayesian weighted rating across cohort fallback chain: `age_location` → `age` → `location` → `global`. |
| **Knowledge-Based** | `src/recommenders/knowledge_based.py` | Explicit user constraints (author, title, year, publisher) | Hard metadata filters applied first, then ranked by optional preferences. Works for zero-interaction books. |
| **Content-Based (TF-IDF)** | `src/recommenders/content_based.py` | New/unrated books and book-seed similarity (`S7`) | Metadata TF-IDF cosine similarity over book title, author, and publisher; cold-start distinctive metadata ranking. |
| **Item-Based Collaborative Filtering** | `src/recommenders/collaborative.py` | Personalized recommendations from co-rating behavior | Separate explicit (`1–10`) and implicit variants; cosine neighbor graph with mean-centered scoring. |
| **Matrix Factorization** | `src/recommenders/matrix_factorization.py` | Rating prediction & latent-factor personalization | Biased explicit SGD (`factors=16`, `lr=0.005`, `reg=0.1`, `epochs=30`, `seed=42`) predicting `clip(mu + b_u + b_i + dot(p_u, q_i), 1.0, 10.0)`; HKV implicit ALS in research notebooks. |
| **Hybrid RRF** | `src/recommenders/hybrid.py` | Unified scenario-aware serving engine | Routes requests across 8 scenarios (`S1`–`S8`), deduplicates, excludes read items, applies hard constraints, and fuses per-source ranks using **Reciprocal Rank Fusion** (`k=60`, tie-break: descending score, descending source count, ascending ISBN). |

### Hybrid Routing Scenarios (`S1`–`S8`)
Evaluated in priority order (first match wins):
1. **`S5_explicit_preferences`** — Knowledge constraints supplied.
2. **`S7_new_book`** — Seed ISBN (`query_isbn`) supplied.
3. **`S8_no_usable_history`** — History supplied, but no item exists in scoring components (falls back to popularity).
4. **`S4_liked_books`** — Usable reading history supplied.
5. **`S1_existing_user`** — Known Book-Crossing `user_id`.
6. **`S6_incomplete_information`** — Unknown `user_id` supplied (falls back safely).
7. **`S2_new_user_demographics`** — No user ID/history, but `age` or `location` supplied.
8. **`S3_new_user_without_demographics`** — Anonymous cold-start request.

---

## Dataset & Preprocessing

BookWise uses the **Book-Crossing** dataset stored under `data/raw/` and exported as validated CSVs under `data/processed/` (excluded from Git via `.gitignore`; `data/processed/export_manifest.json` is committed for reproducibility):

| Entity | Records | Notes |
| --- | ---: | --- |
| **Books** | `271,360` | ISBN, title, author, publisher, cleaned publication year (`Publication-Year-Clean`), cover URLs (`Image-URL-M`). |
| **Users** | `278,858` | Canonical positive `User-ID`, cleaned age (`Age-Clean`), normalized `Location`. |
| **Interactions / Ratings** | `1,149,780` | Explicit ratings on the original **`1–10`** scale; implicit feedback represented by **`0`**. |

**Important Rating-Scale Distinction:**
- **Original Book-Crossing dataset:** explicit **`1–10`**, implicit **`0`**.
- **Internal Matrix Factorization `predict_rating` API:** diagnostic **`1–10`** scale.
- **User-facing web application ratings:** **`1–5` stars** (validated strictly in both backend APIs and SQLite/D1 `CHECK (rating BETWEEN 1 AND 5)`). Application ratings are saved to account history and excluded from recommendations; they do **not** retrain the fitted models online.

---

## Authentication, Accounts & User Features

Both backends expose the same 16-endpoint REST contract:

| Endpoint | Purpose |
| --- | --- |
| `GET /health` · `GET /health/ready` | Process liveness and model/artifact readiness |
| `GET /api/v1/system/info` | Loaded models, catalog counts, hybrid strategy |
| `POST /api/v1/auth/register` · `/login` · `/logout` | Account creation, sign-in, and session revocation |
| `GET /api/v1/auth/me` | Profile, detected `UserState`, preferences, history, and ratings |
| `PUT /api/v1/users/me/preferences` | Save cold-start author/title preferences |
| `POST /api/v1/users/me/reader-link` | Optionally link a verified Book-Crossing reader ID |
| `POST /api/v1/users/me/history` | Mark a catalog book as read |
| `POST /api/v1/users/me/ratings` | Submit/update a **1–5 star** rating (also added to history) |
| `POST /api/v1/users/me/recommendations` | State-routed recommendations (`hybrid` / `knowledge` / `cold_start`) |
| `POST /api/v1/recommendations/hybrid` | Direct scenario-aware Hybrid RRF recommendations |
| `POST /api/v1/recommendations/knowledge-based` | Direct constraint-filtered knowledge recommendations |
| `POST /api/v1/predictions/rating` | Diagnostic `1–10` explicit MF rating prediction |
| `GET /api/v1/catalog/books` | Paginated catalog browsing and title/author/ISBN search |

**Frontend Routes:** `/` (landing), `/signup`, `/login`, and protected routes `/dashboard`, `/onboarding`, `/recommend`, `/catalog`, `/history`, `/profile`.

---

## Screenshots

Verified UI captures from the production-oriented Docker stack (`reports/phase4/screenshots/`):

| Landing Page | Catalog & 1–5 Star Rating |
| :---: | :---: |
| ![Landing](reports/phase4/screenshots/01-landing.png) | ![Catalog](reports/phase4/screenshots/11-catalog-rated-5.png) |

| Reading History | Hybrid Recommendations |
| :---: | :---: |
| ![History](reports/phase4/screenshots/14-history-saved.png) | ![Hybrid](reports/phase4/screenshots/17-recommend-hybrid.png) |

| Mobile Catalog (`390×844`) | Mobile Dashboard (`390×844`) |
| :---: | :---: |
| ![Mobile Catalog](reports/phase4/screenshots/20-mobile-catalog.png) | ![Mobile Dashboard](reports/phase4/screenshots/21-mobile-dashboard.png) |

---

## Testing & Verification Results

### Live Cloudflare Production Verification
Executed directly against `https://bookwise.alimostafaalimahmoud.workers.dev` and `https://bookwise-api.alimostafaalimahmoud.workers.dev`:

- **API, Auth, D1 Persistence & Recommendation Parity** ([`cloudflare/scripts/verify_cloudflare_parity.py`](cloudflare/scripts/verify_cloudflare_parity.py)): **`25/25 PASS`**
  - `GET /health` & `GET /health/ready`: `200`
  - `GET /api/v1/system/info`: `catalog_size=18000`, `source_catalog_size=271360`, `runtime=cloudflare-workers-d1`
  - **MF `predict_rating(8, "0002005018")`:** `worker=6.536913`, `python=6.536914` (`abs_diff=0.000000`)
  - **Hybrid `S1` reader `8` top-5:** **5/5 exact match** with Python reference
  - **Hybrid `S7` seed `044990671X` (content-based TF-IDF):** **5/5 exact match** with Python reference
  - Hybrid `S2` (demographics), `S3` (cold-start), `S4` (item-based CF), Knowledge-Based (Agatha Christie & empty impossible filter), Catalog Search (`639` Agatha Christie books), Auth register/logout/invalidation, invalid ratings (`0`, `6`, `10` → `422`), `5`-star rating & preferences persistence, and SPA routes (`/`, `/catalog`, `/login`) all passed.
- **Playwright Chromium E2E** ([`cloudflare/scripts/verify_cloudflare_e2e.py`](cloudflare/scripts/verify_cloudflare_e2e.py)): **`11/11 PASS`**
  - HTTPS landing, UI registration (`201`), Catalog search, 5-star rating submission (`200`), History page, Recommendations page, Profile page, mobile `390×844` horizontal-overflow check, `0` console errors, `0` uncaught page errors, `0` unexpected HTTP ≥ `400` responses.

*Verification scope note:* Parity checks compare the Worker against a fixed set of reference cases in [`cloudflare/data/parity_cases.json`](cloudflare/data/parity_cases.json). They do not imply full `271,360`-book catalog coverage or precomputed TF-IDF similarity beyond the `264` seeded items on Cloudflare D1 Free.

### Previous Local & Docker Verification
- Python test suite, FastAPI backend, React frontend build, Docker Compose runtime (`bookwise-phase4-*`), and database restart persistence were verified in Phases 1–4. See the reports in `reports/` for detailed historical evidence.

---

## Local Python & Notebook Development

For running the research notebooks or FastAPI backend without Docker (from repo root, Python 3.11+):

```powershell
# Backend API
.venv/Scripts/python.exe -m pip install -r requirements.txt
$env:OPENBLAS_NUM_THREADS = '1'
.venv/Scripts/python.exe -B -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000

# Frontend dev server (in a second terminal)
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Run the automated Python tests with:

```powershell
.venv/Scripts/python.exe -B -m unittest discover -s tests -v
```

---

## Project Structure & Documentation Index

| Path | Description |
| --- | --- |
| `cloudflare/worker/` | TypeScript Cloudflare Worker API (`bookwise-api`), `wrangler.jsonc`, auth & recommender modules |
| `cloudflare/schema.sql` | Cloudflare D1 schema (account tables + 512-bucket artifact tables) |
| `cloudflare/scripts/` | D1 artifact exporter, safe idempotent seeder, live parity & Playwright E2E scripts |
| `cloudflare/data/` | `artifact_manifest.json` and `parity_cases.json` (generated SQL dumps are git-ignored) |
| `frontend/` | React 19 + TypeScript + Vite SPA + `wrangler.jsonc` (Static Assets) + `Dockerfile` & `nginx.conf` |
| `src/recommenders/` | Python implementations of all five algorithms + Hybrid RRF |
| `src/api/` | FastAPI backend, SQLite `UserStore`, authentication, schemas, and `RecommendationService` |
| `docker-compose.yml` | Local fallback stack (`bookwise-backend`, `bookwise-frontend`, `bookwise-data`) |
| `Dockerfile` · `.dockerignore` · `.env.example` | Backend image definition, build context exclusions, and documented Compose settings |
| `notebooks/` | Phases 01–09 research, preprocessing, modeling, and evaluation notebooks |
| `reports/` | Phase-by-phase technical reports and verification screenshots |
| `tests/` | Automated unit tests, data audit runner, smoke tests, and Docker verification suite |
| [Data Dictionary](data/DATA_DICTIONARY.md) | Raw and processed Book-Crossing field definitions |
| [Progress Tracker](PROJECT_PROGRESS.md) | Academic phase status and review gates |
| [Phase 01–09 Notebooks](notebooks/01_data_understanding.ipynb) | Step-by-step data understanding through evaluation comparison |
