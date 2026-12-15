# BookWise â€” Hybrid Book Recommendation System

## Complete Technical Documentation

**Project:** BookWise â€” Hybrid Book Recommendation System  
**Course:** Recommender Systems  
**Document type:** Technical documentation for project defense and analysis  
**Date:** December 15, 2026  
**Audience:** University examiners, project team, and a second AI assistant for deep technical understanding  

---

> **Documentation-only task.** This document explains the existing BookWise source code. No source code was modified, fixed, refactored, deleted, or replaced. No credentials or secrets are exposed. Dataset files (`data/processed/*.csv`) are absent from this workspace; where statistics depend on them, the absence is clearly noted.

---

## Table of Contents

1. Project Overview  
2. Complete Repository Structure  
3. System Architecture  
4. Dataset and Data Preprocessing  
5. Demographic Filtering  
6. Knowledge-Based Filtering  
7. Content-Based Filtering  
8. Collaborative Filtering  
9. Matrix Factorization  
10. Hybrid Recommendation System  
11. End-to-End Recommendation Execution  
12. Backend and API  
13. Database and Persistence  
14. Frontend  
15. Evaluation and Metrics  
16. Testing  
17. Docker and Deployment  
18. Complete Source Code Walkthrough  
19. Libraries and Technologies  
20. Current Limitations and Missing Requirements  
21. Project Defense Preparation  
22. Glossary and Technical Reference  

---



---\n

# Chapter 1 â€” Project Overview

## Project Name and Purpose

**Project:** BookWise â€” Hybrid Book Recommendation System

BookWise is a containerized web application that recommends books to registered users. It combines five distinct recommendation approaches â€” demographic filtering, knowledge-based filtering, content-based filtering, collaborative filtering, and matrix factorization â€” into a single hybrid recommendation system. The application is built around the Book-Crossing dataset and delivered as a FastAPI backend, a React/TypeScript frontend, SQLite persistence, and Docker-based deployment.

## Problem Statement

Students face a common problem: choosing which book to read next without reliable, personalized guidance. A catalog of tens of thousands of books is overwhelming when a user has no trusted signal about what matches their taste, reading history, or preferences. BookWise addresses this by learning from a public book-rating dataset and from each user's own ratings and preferences, then producing ranked recommendations that adapt as the user interacts with the system.

## Target Users

- Students and casual readers who want personalized book suggestions.
- New users with no reading history, who need cold-start recommendations based on demographics, preferences, or popularity.
- Existing users who have rated books and want recommendations shaped by their history.
- Users with a known Book-Crossing reading-history ID, who can link their past dataset reading history to their account.



---\n

## Project Objectives

1. Deliver a hybrid recommendation web application combining five recommendation approaches.
2. Support user registration, login, book browsing, book rating (1â€“5 scale per the assignment; the current implementation uses 1â€“10), and personalized recommendations.
3. Handle cold-start problems for new users and new items.
4. Evaluate recommendation quality using Precision@K, Recall@K, NDCG@K, RMSE, and MAE.
5. Containerize the application with Docker and Docker Compose for deployment on a Linux server.
6. Produce a complete academic report with documentation, evaluation results, and screenshots.

## Official University Assignment Requirements

The project is submitted for a Recommender Systems course. The official requirements include:

- Team size: exactly 8 students.
- Use a public dataset such as Goodbooks-10k or another suitable dataset (the project uses Book-Crossing).
- Users must be able to register, browse items, rate items using a 1â€“5-star scale, and receive personalized recommendations.
- Implement all five approaches: Demographic Filtering, Knowledge-Based Filtering, Content-Based Filtering, Collaborative Filtering, Matrix Factorization.
- Combine approaches through switching, weighting, or both.
- Handle cold-start for new users and new items.
- Create Dockerfiles and Docker Compose configuration.
- Deploy and run containers on a Linux server (such as an Ubuntu VM).
- Make the application accessible through a browser using the server IP address or hostname.
- Provide clear build, configuration, and execution instructions.
- Evaluate recommendation quality using suitable metrics (Precision@K, Recall@K, NDCG@K, RMSE, MAE).
- Produce a PDF report containing dataset description, system design, explanation of each approach, hybrid strategy, Docker and deployment steps, evaluation results, and screenshots.
- Complete source code and a functional deployed live demonstration lasting 10â€“15 minutes.

## Existing Application Features

- User registration with email and password.
- User login and logout with bearer-token sessions stored in localStorage.
- Account profile viewing with user state (new_user, returning_user, existing_dataset_reader).
- Saved author/title preferences for cold-start knowledge-based recommendations.
- Reading-history management (mark books as read, add ratings).
- Rating persistence in SQLite (currently 1â€“10 scale).
- Rating prediction for linked dataset readers (matrix factorization).
- Reader linking: attach a verified Book-Crossing reading-history ID to an account.
- State-routed recommendations: hybrid, knowledge-based, or cold-start popularity fallback.
- Direct hybrid endpoint accepting demographics, seed ISBN, constraints, or history.
- FastAPI backend with OpenAPI documentation at /docs.
- Docker Compose stack: backend + frontend (Nginx).
- SQLite persistence with PBKDF2 password hashing and SHA-256 session digests.
- 161 passing unit and integration tests.



---\n

## Current Implementation Status

| Area | Status | Notes |
|------|--------|-------|
| Five recommendation algorithms | Implemented | All five have real source code in src/recommenders/. |
| Hybrid engine | Implemented | Scenario switching + RRF/Borda/weighted-score fusion in src/recommenders/hybrid.py. |
| Backend API | Implemented | FastAPI with auth, recommendations, ratings, history, preferences endpoints. |
| Frontend | Implemented | React/TypeScript Vite app with signup/login/onboarding/recommend/history/profile pages. |
| Docker packaging | Configured | Dockerfiles and docker-compose.yml present; runtime build not verified in this environment. |
| Linux deployment | Not verified | No live server/IP/hostname evidence available. |
| Evaluation | Implemented (code) | Metrics code exists in src/evaluation/comparison.py; results not reproducible here due missing dataset files. |
| Tests | Passing | 161 tests pass via `python -m unittest discover -s tests -v`. |
| Academic PDF report | Present but unverified | `Recommendation System & cloud Project.pdf` exists; required sections/screenshot completeness not validated. |
| Dataset files | Missing | `data/raw/` empty; `data/processed/` contains only `export_manifest.json`. |

## Why a Hybrid Recommendation System Was Selected

No single recommendation approach handles all user states well:

- New users with no history benefit from demographic cues or popularity.
- Users with explicit preferences benefit from knowledge-based filtering.
- Users with reading history benefit from content-based similarity and collaborative filtering.
- Users with enough ratings benefit from matrix-factorization rating predictions.
- A book seed (new/low-interaction book) benefits from content-based metadata matching.

Hybridization lets BookWise switch strategies based on what information is available and fuse candidate lists across sources, so recommendations remain relevant across cold-start, warm-user, and seed-book scenarios.

## Example User Journey

1. **Registration.** A student visits `http://<server-ip>:8080`, clicks "Create Account," and registers with full name, email, and a password (at least 8 characters). The frontend calls `POST /api/v1/auth/register`. On success, the user receives a bearer token and is redirected to `/onboarding`.
2. **Onboarding.** The user enters a favorite author or title fragment (e.g., "Agatha Christie"). The frontend calls `PUT /api/v1/users/me/preferences`, then `POST /api/v1/users/me/recommendations`. The account state becomes `returning_user`, and knowledge-based recommendations are returned.
3. **Reading history and ratings.** The user goes to `/history`, enters an ISBN, optionally selects a rating (UI currently 1â€“10), and submits. The frontend calls `POST /api/v1/users/me/ratings`. The rating is stored in SQLite and the book is added to history.
4. **Recommendations.** The user returns to `/recommend`. Because the account has activity, recommendations are routed based on saved state (knowledge if preferences exist; hybrid if a dataset reader is linked; cold-start popularity otherwise).
5. **Rating prediction (optional).** On `/profile`, if the user has linked a Book-Crossing reader ID, they can enter an ISBN and see a matrix-factorization predicted rating via `POST /api/v1/predictions/rating`.
6. **Logout.** The user signs out via `POST /api/v1/auth/logout`, clearing the local token.



---\n

# Chapter 2 â€” Complete Repository Structure

## Repository Directory Tree

```
BookWise-Hybrid-Recommendation-System-master/
â”œâ”€â”€ README.md
â”œâ”€â”€ PROJECT_PROGRESS.md
â”œâ”€â”€ requirements.txt
â”œâ”€â”€ Dockerfile
â”œâ”€â”€ docker-compose.yml
â”œâ”€â”€ .env.example
â”œâ”€â”€ .dockerignore
â”œâ”€â”€ .gitignore
â”œâ”€â”€ Recommendation System & cloud Project.pdf
â”œâ”€â”€ BOOKWISE_PROJECT_AUDIT.md
â”‚
â”œâ”€â”€ data/
â”‚   â”œâ”€â”€ DATA_DICTIONARY.md
â”‚   â”œâ”€â”€ processed/
â”‚   â”‚   â””â”€â”€ export_manifest.json
â”‚   â””â”€â”€ raw/              (empty in this workspace)
â”‚
â”œâ”€â”€ docker/
â”‚   â””â”€â”€ healthcheck.py
â”‚
â”œâ”€â”€ frontend/
â”‚   â”œâ”€â”€ package.json
â”‚   â”œâ”€â”€ package-lock.json
â”‚   â”œâ”€â”€ tsconfig.json
â”‚   â”œâ”€â”€ vite.config.ts
â”‚   â”œâ”€â”€ nginx.conf
â”‚   â”œâ”€â”€ Dockerfile
â”‚   â”œâ”€â”€ index.html
â”‚   â”œâ”€â”€ style.css
â”‚   â””â”€â”€ src/
â”‚       â”œâ”€â”€ App.tsx
â”‚       â”œâ”€â”€ main.tsx
â”‚       â”œâ”€â”€ auth.tsx
â”‚       â”œâ”€â”€ api.ts
â”‚       â”œâ”€â”€ components.tsx
â”‚       â””â”€â”€ pages/
â”‚           â”œâ”€â”€ Landing.tsx
â”‚           â”œâ”€â”€ Login.tsx
â”‚           â”œâ”€â”€ Signup.tsx
â”‚           â”œâ”€â”€ Dashboard.tsx
â”‚           â”œâ”€â”€ Onboarding.tsx
â”‚           â”œâ”€â”€ Recommend.tsx
â”‚           â”œâ”€â”€ History.tsx
â”‚           â””â”€â”€ Profile.tsx
â”‚
â”œâ”€â”€ src/
â”‚   â”œâ”€â”€ api/
â”‚   â”‚   â”œâ”€â”€ main.py
â”‚   â”‚   â”œâ”€â”€ config.py
â”‚   â”‚   â”œâ”€â”€ schemas.py
â”‚   â”‚   â”œâ”€â”€ service.py
â”‚   â”‚   â”œâ”€â”€ accounts.py
â”‚   â”‚   â””â”€â”€ store.py
â”‚   â”œâ”€â”€ recommenders/
â”‚   â”‚   â”œâ”€â”€ demographic.py
â”‚   â”‚   â”œâ”€â”€ knowledge_based.py
â”‚   â”‚   â”œâ”€â”€ content_based.py
â”‚   â”‚   â”œâ”€â”€ collaborative.py
â”‚   â”‚   â”œâ”€â”€ matrix_factorization.py
â”‚   â”‚   â””â”€â”€ hybrid.py
â”‚   â””â”€â”€ evaluation/
â”‚       â””â”€â”€ comparison.py
â”‚
â”œâ”€â”€ tests/
â”‚   â”œâ”€â”€ test_demographic.py
â”‚   â”œâ”€â”€ test_knowledge_based.py
â”‚   â”œâ”€â”€ test_content_based.py
â”‚   â”œâ”€â”€ test_collaborative.py
â”‚   â”œâ”€â”€ test_matrix_factorization.py
â”‚   â”œâ”€â”€ test_hybrid.py
â”‚   â”œâ”€â”€ test_comparison.py
â”‚   â”œâ”€â”€ test_backend.py
â”‚   â”œâ”€â”€ test_accounts.py
â”‚   â”œâ”€â”€ run_auth_smoke.py
â”‚   â”œâ”€â”€ run_backend_smoke.py
â”‚   â”œâ”€â”€ run_data_audit.py
â”‚   â”œâ”€â”€ run_docker_verification.py
â”‚   â”œâ”€â”€ run_popularity_benchmark.py
â”‚   â””â”€â”€ __init__.py (may be absent)
â”‚
â”œâ”€â”€ notebooks/
â”‚   â”œâ”€â”€ 01_data_understanding.ipynb
â”‚   â”œâ”€â”€ 02_data_preprocessing_eda.ipynb
â”‚   â”œâ”€â”€ 03_demographic_recommendation.ipynb
â”‚   â”œâ”€â”€ 04_knowledge_based_recommendation.ipynb
â”‚   â”œâ”€â”€ 05_content_based_recommendation.ipynb
â”‚   â”œâ”€â”€ 06_collaborative_filtering.ipynb
â”‚   â”œâ”€â”€ 07_matrix_factorization.ipynb
â”‚   â”œâ”€â”€ 08_hybrid_recommendation.ipynb
â”‚   â””â”€â”€ 09_evaluation_comparison.ipynb
â”‚
â””â”€â”€ reports/
    â”œâ”€â”€ 01_data_understanding.md
    â”œâ”€â”€ 02_preprocessing_preview.md
    â”œâ”€â”€ 03_demographic_recommendation.md
    â”œâ”€â”€ 04_knowledge_based_recommendation.md
    â”œâ”€â”€ 05_content_based_recommendation.md
    â”œâ”€â”€ 06_collaborative_filtering.md
    â”œâ”€â”€ 07_matrix_factorization.md
    â”œâ”€â”€ 08_hybrid_recommendation.md
    â”œâ”€â”€ 09_evaluation_comparison.md
    â”œâ”€â”€ 10_backend_development.md
    â”œâ”€â”€ 12_docker_deployment.md
    â”œâ”€â”€ phase_01_02_audit.md
    â”œâ”€â”€ serving_reliability_fixes.md
    â”œâ”€â”€ final_independent_audit.md
    â””â”€â”€ project_handover_status.md
```



---\n

## Root Configuration and Documentation Files

| File | Responsibility |
|------|----------------|
| `README.md` | Entry point: local run, frontend run, Docker run, port table, troubleshooting. |
| `PROJECT_PROGRESS.md` | Phase status tracker table for all 12 phases plus implementation/execution/testing/documentation/review columns. |
| `requirements.txt` | Python dependencies: pandas, numpy, matplotlib, seaborn, jupyter, fastapi, pydantic, uvicorn, httpx. |
| `Dockerfile` | Backend image: python:3.11-slim, installs requirements, copies src/ and data/, non-root user, healthcheck, uvicorn on :8000. |
| `docker-compose.yml` | Two-service Compose stack (backend, frontend), named network/volume, env defaults, health-gated startup. |
| `.env.example` | Documented env defaults: BOOKWISE_WEB_PORT, BOOKWISE_API_PORT, BOOK_CROSSING_ACCOUNT_DB, BOOK_CORS_ORIGINS. |
| `.dockerignore` | Excludes .venv, caches, logs, reports, notebooks, tests, local DBs from build context. |
| `.gitignore` | Excludes local env, caches, datasets, account DB. |
| `BOOKWISE_PROJECT_AUDIT.md` | Previous audit report (this documentation source). |
| `Recommendation System & cloud Project.pdf` | Academic report PDF (content not verified for completeness). |

## Data Directory

| Path | Responsibility |
|------|----------------|
| `data/DATA_DICTIONARY.md` | Raw and processed field definitions, dtypes, row counts, provenance notes for Books/Users/Ratings. |
| `data/processed/export_manifest.json` | Manifest with SHA-256 fingerprints, source filenames, column lists, dtypes, row counts for Books/Users/Ratings processed exports. |
| `data/processed/` | Expected to contain `books_clean.csv`, `users_clean.csv`, `ratings_clean.csv` (missing in this workspace). |
| `data/raw/` | Expected to contain original `Books.csv`, `Users.csv`, `Ratings.csv` (empty in this workspace). |

**Important:** The processed CSV files are absent from this workspace. Only `export_manifest.json` is present. The backend cannot start without them because `service.load_processed()` reads them at startup.

## Docker Directory

| Path | Responsibility |
|------|----------------|
| `docker/healthcheck.py` | Backend readiness probe: exits 0 only when `GET /health/ready` returns HTTP 200. Uses stdlib urllib, no extra dependency. |

## Frontend Directory

| Path | Responsibility |
|------|----------------|
| `frontend/package.json` | Vite/React/TypeScript/Tailwind project with axios, react-router-dom, Playwright dev deps. Scripts: dev, typecheck, build, preview, test:e2e. |
| `frontend/vite.config.ts` | Vite dev server config: React + Tailwind plugins, proxies `/api/v1` and `/health` to `http://127.0.0.1:8000` (override via `BOOK_API_PROXY_TARGET`). |
| `frontend/tsconfig.json` | TypeScript strict config, ES2022 target, React JSX, noEmit. |
| `frontend/nginx.conf` | Nginx config: SPA fallback (`try_files ... /index.html`), immutable `/assets/` caching, reverse proxies `/api/` and `/health` to `bookwise-backend:8000`. |
| `frontend/Dockerfile` | Multi-stage: Node 22 alpine build (`npm ci`, `npm run build`), then Nginx 1.27 alpine serving `dist/`. |
| `frontend/index.html` | Vite HTML entry with `#root` div. |
| `frontend/style.css` | Tailwind directives and base styles. |

### Frontend Source Files

| Path | Responsibility | Main Exports |
|------|----------------|--------------|
| `frontend/src/App.tsx` | React Router route definitions with ProtectedRoute/PublicOnlyRoute guards. | `App` |
| `frontend/src/main.tsx` | React entry point: `createRoot`, BrowserRouter, AuthProvider wrapper. | â€” |
| `frontend/src/auth.tsx` | AuthContext: token bootstrap, signIn/signUp/signOut, refreshProfile, ProtectedRoute, PublicOnlyRoute, 401 interceptor. | `AuthProvider`, `useAuth`, `setUnauthorizedHandler` |
| `frontend/src/api.ts` | Axios client with bearer-token interceptor, API client functions (register, login, logout, me, preferences, linkReader, addHistory, addRating, myRecommendations, hybrid, knowledge, rating, ready). | `api`, `setToken`, `getToken`, `errorMessage` |
| `frontend/src/components.tsx` | Shared UI: Shell header/footer, BackendStatus pill, RecommendationCard, BookList, ErrorNote, stateCopy, explanation helper. | `Shell`, `BookList`, `RecommendationCard`, `ErrorNote`, `BackendStatus`, `stateCopy` |

### Frontend Pages

| Path | Purpose |
|------|---------|
| `frontend/src/pages/Landing.tsx` | Public landing: sign-up/sign-in links, feature bullets. |
| `frontend/src/pages/Login.tsx` | Login form: email/password, calls `api.login`, redirects to `/dashboard`. |
| `frontend/src/pages/Signup.tsx` | Registration form: full name/email/password (min 8), calls `api.signUp`, redirects to `/onboarding`. |
| `frontend/src/pages/Dashboard.tsx` | Welcome dashboard: state copy, cards for recommendations/history/profile, onboarding link for new users. |
| `frontend/src/pages/Onboarding.tsx` | Preferences form: author/title inputs, saves preferences, loads recommendations. |
| `frontend/src/pages/Recommend.tsx` | State-routed recommendations display: loads `api.myRecommendations`, renders BookList. |
| `frontend/src/pages/History.tsx` | Reading history + rating form: ISBN input, rating select (1â€“10), calls `api.addHistory`/`api.addRating`, lists entries. |
| `frontend/src/pages/Profile.tsx` | Account profile: details, preferences, reader linking, rating history, rating prediction form, sign out. |



---\n

## Backend Source Files

| Path | Responsibility | Main Classes | Main Functions |
|------|----------------|--------------|----------------|
| `src/api/main.py` | FastAPI app factory, lifespan, routes, error handlers, CORS setup. | `create_app` | lifespan, ready_service, ready_accounts, bearer_token, current_user, register, login, logout, me, save_preferences, link_reader, add_history, add_rating, my_recommendations, hybrid, knowledge, rating, system_info |
| `src/api/config.py` | Settings dataclass: processed_dir, enable_rating_model, cors_origins, database_path; from_environment() resolver. | `Settings` | from_environment |
| `src/api/schemas.py` | Pydantic v2 request/response schemas, validators, type aliases. | Constraints, HybridQuery, KnowledgeQueryBody, RatingQuery, Book, HybridBook, KnowledgeBook, HybridResults, KnowledgeResults, RatingResult, SystemInfo, RegisterRequest, LoginRequest, PreferencesRequest, ReaderLinkRequest, HistoryRequest, AppRatingRequest, RoutedQuery, AccountUser, AuthResult, AccountProfile, RoutedResults, etc. | â€” |
| `src/api/service.py` | RecommendationService: loads processed data, builds all recommenders, orchestrates hybrid/knowledge/rating queries, enforces validation invariants. | `RecommendationService`, `ServiceError` | load, recommend_hybrid, recommend_knowledge, predict_rating, info, knowledge_query |
| `src/api/accounts.py` | AccountService: registration, login, authenticate, profile, preferences, reader linking, history, ratings, state detection, recommendation routing. | `AccountService` | register, login, authenticate, logout, detect_state, profile, save_preferences, link_reader, add_history, save_rating, recommend |
| `src/api/store.py` | UserStore: thread-safe SQLite CRUD for users/sessions/preferences/history/ratings, PBKDF2 hashing, session digests. | `UserStore`, `EmailTaken` | create_user, user_by_id, user_by_email, create_session, session_user, revoke_session, set_preferences, get_preferences, add_history, list_history, save_rating, list_ratings, hash_password, verify_password, new_session_token |

## Recommender Source Files

| Path | Responsibility | Main Classes | Main Functions |
|------|----------------|--------------|----------------|
| `src/recommenders/demographic.py` | Demographic cohort recommender: age-band/location popularity with shrinkage, evaluation. | `DemographicConfig`, `DemographicRecommender`, `RankedBook` | load_processed, user_profiles, split_users, catalog_explicit, rank, recommend, evaluate |
| `src/recommenders/knowledge_based.py` | Knowledge-based constraint/preference matching over book metadata. | `KnowledgeQuery`, `KnowledgeBasedRecommender` | from_processed, recommend, match_key |
| `src/recommenders/content_based.py` | Content-based TF-IDF cosine similarity over title/author/publisher/decade tokens. | `ContentBasedRecommender` | from_processed, similar_books, recommend_for_history, cold_start, feature_terms |
| `src/recommenders/collaborative.py` | Item-based collaborative filtering, explicit/implicit signals, popularity fallback. | `CollaborativeRecommender` | split_interactions, recommend, predict_rating, similar_items, similar_users, popularity |
| `src/recommenders/matrix_factorization.py` | Explicit biased MF + SGD; implicit HKV ALS; save/load round-trip. | `InteractionMatrix`, `ExplicitMatrixFactorization`, `ImplicitMatrixFactorization` | fit, predict_rating, recommend, preference, save, load |
| `src/recommenders/hybrid.py` | Hybrid engine: scenario routing, candidate generation, RRF/Borda/weighted-score fusion, fallback. | `HybridConfig`, `HybridRequest`, `HybridRecommender` | route_scenario, has_constraints, recommend |

## Evaluation Source Files

| Path | Responsibility | Main Functions |
|------|----------------|----------------|
| `src/evaluation/comparison.py` | Paired warm/cold ranking benchmarks, Precision/Recall/NDCG/MAP, RMSE/MAE. | ranking_metrics, measure_rankers, rating_metrics, run_warm, run_cold_users |

## Test Files

| Path | Purpose |
|------|---------|
| `tests/test_demographic.py` | Unit tests for demographic grouping, scoring, fallback, leakage controls. |
| `tests/test_knowledge_based.py` | Unit tests for constraints, preferences, missing metadata, result order. |
| `tests/test_content_based.py` | Unit tests for content-based similarity and cold-start. |
| `tests/test_collaborative.py` | Unit tests for item-based CF explicit/implicit. |
| `tests/test_matrix_factorization.py` | Unit tests for MF fit/predict/save-load/determinism. |
| `tests/test_hybrid.py` | Unit tests for hybrid routing, fusion, constraints, fallbacks, serving reliability. |
| `tests/test_comparison.py` | Unit tests for ranking metric denominators and empty results. |
| `tests/test_backend.py` | FastAPI HTTP contract tests against real fitted recommenders (fixture data). |
| `tests/test_accounts.py` | Account/session/state/cold-start/persistence tests (fixture data). |
| `tests/run_auth_smoke.py` | Live auth smoke test against a running Uvicorn server with real dataset. |
| `tests/run_backend_smoke.py` | Live backend smoke test against Uvicorn over loopback. |
| `tests/run_data_audit.py` | Strict CSV checks and fresh-kernel validation of Phases 01â€“09. |
| `tests/run_docker_verification.py` | End-to-end checks against the running Docker stack. |
| `tests/run_popularity_benchmark.py` | Popularity benchmark comparison on frozen holdout. |



---\n

# Chapter 3 â€” System Architecture

## 3.1 Overall Architecture Diagram (text-based)

```
Browser (same origin only)
     |
     | HTTPS/HTTP over port 8080 (or configured BOOKWISE_WEB_PORT)
     v
+-----------------------------------------------+
|  bookwise-frontend (Nginx, :80)               |
|  - React SPA served from /usr/share/nginx/html|
|  - SPA fallback: every route -> /index.html   |
|  - /api/*  ->  proxy to backend:8000          |
|  - /health ->  proxy to backend:8000          |
+-----------------------------------------------+
     | (Compose network: bookwise-network)
     | internal DNS: bookwise-backend:8000
     v
+-----------------------------------------------+
|  bookwise-backend (Python 3.11, :8000)        |
|  - Uvicorn serving src.api.main:app           |
|  - Lifespan: load processed CSVs + fit models |
|  - FastAPI routes: /api/v1/* + /health        |
|  - SQLite DB on volume: /var/lib/bookwise/... |
+-----------------------------------------------+
     | named volume: bookwise-data
     v
+-----------------------------------------------+
|  Persistence: bookwise.db (SQLite)            |
|  - users, sessions, preferences, history,     |
|    ratings tables                             |
+-----------------------------------------------+
```

## 3.2 Frontend Architecture

The frontend is a single-page React application built with Vite, TypeScript, React Router DOM, and Tailwind CSS v4. Axios is the HTTP client.

**Key architectural decisions:**
- Same-origin communication: the Nginx proxy forwards `/api/` and `/health` to the backend, so the browser never calls `127.0.0.1:8000` directly in production. This avoids CORS in normal use.
- Authentication state: bearer token stored in `localStorage` (`bookwise_token` key), managed by `AuthContext` in `auth.tsx`.
- Route protection: `ProtectedRoute` guards `/dashboard`, `/onboarding`, `/recommend`, `/history`, `/profile`; `PublicOnlyRoute` guards `/login`, `/signup`.
- API client: `api.ts` exports typed functions wrapping axios calls to `/api/v1/*` endpoints.
- State management: React context (`AuthContext`) for auth; local component state (`useState`) for form data and results.

**Communication flow:**
1. User submits a form (e.g., signup).
2. Page handler calls `api.signUp(...)` -> axios POST to `/api/v1/auth/register`.
3. Backend validates, creates user, returns `{ token, user }`.
4. `auth.tsx` stores token in localStorage and updates `user` state.
5. Protected routes become accessible.

## 3.3 Backend Architecture

The backend is a single FastAPI application created by `create_app()` in `src/api/main.py`.

**Application lifecycle (`lifespan`):**
1. On startup: read settings from environment; create `UserStore` (SQLite); create `AccountService`; load `RecommendationService` (fits all models from processed CSVs); store both on `app.state`.
2. On shutdown: clear `app.state.service`/`app.state.accounts`; close the store.

**Readiness:**
- `GET /health` returns `{"status": "ok"}` immediately (liveness).
- `GET /health/ready` returns 200 only after models are fitted; 503 while loading (~90s on real data).
- Docker healthcheck probes `/health/ready` with a 150s start period.

**Error handling:**
- `ServiceError` exceptions are mapped to JSON error responses with `{"error": {"code": ..., "message": ...}}`.
- Validation errors return 422; unexpected errors return 500 (sanitized, no raw details).

## 3.4 Recommendation Engine Architecture

The engine lives in `src/recommenders/` and is orchestrated by `RecommendationService` (`src/api/service.py`).

**Service construction (`RecommendationService.load` / `__init__`):**
1. `load_processed(processed_dir)` reads `books_clean.csv`, `users_clean.csv`, `ratings_clean.csv` plus `export_manifest.json`; validates schema and row counts.
2. Builds user profiles (age, location) from `users_clean.csv`.
3. Splits ratings into known-user interactions and explicit matched ratings.
4. Constructs five recommender instances:
   - `CollaborativeRecommender(explicit)` â€” item-based CF
   - `ExplicitMatrixFactorization(explicit, factors=16, lr=.005, reg=.1, epochs=30, seed=42)` â€” then `.fit()`
   - `KnowledgeBasedRecommender(books)`
   - `ContentBasedRecommender(books)`
   - `DemographicRecommender(books, users, matched)`
5. Wraps them in `HybridRecommender(catalog=books, knowledge=..., content=..., collaborative=..., matrix_factorization=..., demographic=...)`.

**Serving contract:**
- All ISBN/user lookups validated against loaded catalog/profiles; unknowns raise 404.
- Seen items (user history + exclusions) are removed from results.
- Output invariant check (`_check_output`) rejects excluded/unknown/duplicate ISBNs.



---\n

## 3.5 Data Storage

Two distinct storage concerns:

1. **Account/application data** (SQLite):
   - Default path: `data/bookwise.db` (local) or `/var/lib/bookwise/bookwise.db` (Docker volume).
   - Tables: `users`, `sessions`, `preferences`, `history`, `ratings`.
   - Thread-safe via `threading.RLock`; connection with `check_same_thread=False`.
   - Passwords: PBKDF2-HMAC-SHA256 with 16-byte salt, 150,000 iterations, stored as `pbkdf2_sha256$<iterations>$<salt>$<hash>`.
   - Session tokens: 256-bit `secrets.token_urlsafe(32)`, stored as SHA-256 digest, 30-day expiry, stale-session sweep at startup.

2. **Dataset/model data** (immutable CSVs baked into image):
   - `data/processed/books_clean.csv`, `users_clean.csv`, `ratings_clean.csv`, `export_manifest.json`.
   - Read once at backend startup; models fitted in-memory; no persisted model artifacts.

**Important:** Application ratings (submitted via `/users/me/ratings`) are stored per-account in SQLite and used to exclude already-read books, but they do **not** retrain the CF/MF/hybrid models (models are fitted once at startup from the processed CSV).

## 3.6 Dataset Pipeline

1. Raw Book-Crossing CSVs (`Books.csv`, `Users.csv`, `Ratings.csv`) are preprocessed in notebooks 01â€“02.
2. Processed exports are written to `data/processed/` with a manifest recording SHA-256 fingerprints, column lists, dtypes, and row counts.
3. Backend loads processed exports via `demographic.load_processed()` at startup.
4. The manifest is validated: column order and declared pandas types are checked; row counts must match.

**Expected processed schemas** (from `export_manifest.json`):

Books: ISBN, Book-Title, Book-Author, Year-Of-Publication, Publisher, Image-URL-S/M/L, Publication-Year-Clean, Publication-Year-Review-Required, Metadata-Alignment-Suspect (11 columns, 271,360 rows).

Users: User-ID, Location, Age, Age-Clean (4 columns, 278,858 rows).

Ratings: User-ID, ISBN, Book-Rating, Feedback-Type, User-Match-Status, Book-Match-Status (6 columns, 1,149,780 rows).

**Missing in this workspace:** The actual processed CSV files are absent; only `export_manifest.json` exists.

## 3.7 Model Initialization and Training

Models are **not** shipped as files. They are fitted at every backend startup:

| Model | File | Hyperparameters (serving) | Training trigger |
|-------|------|--------------------------|------------------|
| Item-based CF | `collaborative.py` | min_item_support=5, min_pair_count=2, max_history=100, seed=42 | `CollaborativeRecommender(explicit)` in `__init__` |
| Explicit MF | `matrix_factorization.py` | factors=16, lr=0.005, reg=0.1, epochs=30, seed=42 | `.fit()` called in `service.py` |
| Implicit MF | `matrix_factorization.py` | factors=16, alpha=40.0, reg=0.1, iterations=15, seed=42 | Class exists; **not** instantiated in serving |
| Content-based | `content_based.py` | min_df=2 | `ContentBasedRecommender(books)` |
| Knowledge-based | `knowledge_based.py` | â€” | `KnowledgeBasedRecommender(books)` |
| Demographic | `demographic.py` | min_cohort_users=20, min_cohort_ratings=30, min_book_ratings=2, prior_strength=10.0 | `DemographicRecommender(books, users, matched)` |
| Hybrid | `hybrid.py` | strategy="rrf", rrf_k=60, pool_per_source=50 | `HybridRecommender(...)` |

Training details:
- Explicit MF: minibatch SGD on `r_hat = mu + b_u + b_i + p_u^T q_i`, fixed-seed shuffling, duplicate-index scatter accumulation, optional validation-based early stopping (best epoch restored).
- Implicit MF: confidence-weighted ALS (Hu-Koren-Volinsky), preference=1 for observed touches, confidence=1+alpha, missing pairs keep confidence 1/preference 0.

**Concurrency note:** Prior independent audit flagged shared scratch arrays in `content_based.py` as a potential concurrent-request issue; this was not fixed in this audit.

## 3.8 Evaluation Pipeline

Evaluation code: `src/evaluation/comparison.py`.

- `ranking_metrics(rankings, targets, catalog_size, k=10)`: computes Precision@K, Recall@K, NDCG@K, MAP@K, catalog coverage, request coverage, mean count. Macro-averaged over requests, including empty rankings as zero.
- `rating_metrics(heldout, cf, factorizer, mean)`: computes RMSE and MAE for Training mean, Item CF, Explicit MF; available-pair and shared-pair coverage.
- `run_warm(books, matched, content, sample=240)`: compares Popularity/Content/Item CF/MF/Hybrid RRF on explicit and implicit tracks with seed-42 per-reader splits.
- `run_cold_users(books, users, matched, content, sample=240)`: compares Popularity/Demographic/Hybrid RRF on user-disjoint cold-reader split.

**Note:** Evaluation cannot be reproduced in this workspace because the processed CSV files are missing.

## 3.9 Docker Architecture

Two services defined in `docker-compose.yml` (project name `bookwise`):

**backend service:**
- Build: root context, `Dockerfile`, image `bookwise-backend:12`.
- Port: `BOOKWISE_API_PORT:8000` (default 8010:8000).
- Volume: `bookwise-data:/var/lib/bookwise` (account DB only).
- Env: `OPENBLAS_NUM_THREADS=1`, `BOOK_CROSSING_ACCOUNT_DB`, `BOOK_CORS_ORIGINS`.
- Healthcheck: `python /usr/local/bin/healthcheck.py` (probes `/health/ready`), interval 15s, timeout 5s, retries 6, start period 150s.
- Restart: unless-stopped.
- User: non-root `bookwise` (uid 10001).
- Networks: `bookwise-network`.

**frontend service:**
- Build: `frontend` context, `frontend/Dockerfile`, image `bookwise-frontend:12`.
- Port: `BOOKWISE_WEB_PORT:80` (default 8080:80).
- Depends on backend: `condition: service_healthy`.
- Healthcheck: `wget http://127.0.0.1/`, interval 15s, timeout 5s, retries 5, start period 20s.
- Restart: unless-stopped.
- Networks: `bookwise-network`.

**Networking:** `bookwise-network` is the only channel between services. Backend port 8000 is published to host only via the 8010 mapping (for docs/health); browser traffic goes through Nginx on 8080.

## 3.10 Component Communication

**Frontend -> Backend (production, via Nginx):**
- Browser -> `http://<host>:8080/api/v1/...` -> Nginx reverse proxy -> `http://bookwise-backend:8000/api/v1/...`
- Browser -> `http://<host>:8080/health` -> Nginx -> backend `/health`
- No CORS needed in production (same origin).

**Frontend -> Backend (development, via Vite):**
- Vite dev server proxies `/api/v1` and `/health` to `http://127.0.0.1:8000` (configurable via `BOOK_API_PROXY_TARGET`).
- CORS allowlist in FastAPI defaults to Vite origins (`http://127.0.0.1:5173`, `http://localhost:5173`); overridable via `BOOK_CORS_ORIGINS`.

**Backend internal:**
- `main.py` routes delegate to `service.py` methods.
- `service.py` calls recommender methods and enforces validation.
- `accounts.py` calls `store.py` for SQLite CRUD and `service.py` for model-backed recommendations.

## 3.11 Architecture Diagrams (mermaid)

### Diagram 1: Complete system architecture

```mermaid
flowchart TB
    subgraph Browser["Browser (same origin)"]
        UI[React SPA on port 8080]
    end
    subgraph Nginx["Nginx reverse proxy (:80)"]
        Proxy[/api/* and /health -> backend:8000]
        SPA[SPA fallback -> /index.html]
    end
    subgraph Backend["FastAPI backend (:8000)"]
        API[FastAPI routes /api/v1/*]
        Svc[RecommendationService]
        Models[5 recommenders + Hybrid]
    end
    subgraph DB["SQLite on volume bookwise-data"]
        Tables[users, sessions, preferences, history, ratings]
    end
    UI -->|HTTP same-origin| Proxy
    Proxy --> API
    API --> Svc
    Svc --> Models
    Svc -.->|account CRUD| Tables
    Models -.->|read-only| ProcessedCSVs["data/processed/*.csv"]
```

### Diagram 2: Frontend-to-backend communication

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend (React)
    participant A as Axios client
    participant N as Nginx proxy
    participant B as FastAPI backend
    participant S as RecommendationService
    participant M as Recommenders
    U->>F: clicks "Get Recommendations"
    F->>A: api.myRecommendations({top_n: 10})
    A->>N: POST /api/v1/users/me/recommendations + Bearer token
    N->>B: forward to :8000
    B->>S: accounts.recommend(user, service, top_n)
    S->>M: hybrid.recommend(request) / knowledge.recommend / popularity
    M-->>S: ranked items
    S-->>B: {method, state, items, reason}
    B-->>N: 200 JSON
    N-->>A: 200 JSON
    A-->>F: RoutedResults
    F-->>U: render BookList cards
```

### Diagram 3: Recommendation pipeline

```mermaid
flowchart TB
    Request[HybridQuery / RoutedQuery]
    Route[route_scenario: S1-S8]
    Gen[_generate: candidate generation]
    CF[Collaborative CF]
    MF[Matrix Factorization]
    CB[Content-Based TF-IDF]
    KB[Knowledge-Based]
    Demo[Demographic]
    Pop[Popularity]
    Fuse[_fuse: RRF / Borda / weighted_score]
    Rank[Final ranking: score desc, source count, ISBN asc]
    Exclude[Exclude seen/history/query ISBNs]
    Fallback[Popularity fill if needed]
    Response[{items, scenario, strategy, diagnostics}]
    Request --> Route
    Route --> Gen
    Gen --> CF & MF & CB & KB & Demo & Pop
    CF & MF & CB & KB & Demo & Pop --> Fuse
    Fuse --> Rank
    Rank --> Exclude
    Exclude --> Fallback
    Fallback --> Response
```

### Diagram 4: Dataset processing pipeline

```mermaid
flowchart TB
    Raw["Raw CSVs: Books.csv, Users.csv, Ratings.csv"]
    NB1[Notebook 01: data understanding]
    NB2[Notebook 02: preprocessing + EDA]
    Clean["Processed CSVs: books_clean.csv, users_clean.csv, ratings_clean.csv"]
    Manifest[export_manifest.json: fingerprints, schema, row counts]
    Backend[Backend loads at startup via load_processed()]
    Raw --> NB1 --> NB2 --> Clean --> Manifest --> Backend
```

### Diagram 5: Model initialization and inference

```mermaid
flowchart TB
    Start[Backend startup / lifespan]
    Load[load_processed: read CSVs + validate manifest]
    Fit[Fit all 5 recommenders from explicit ratings]
    Snapshot[In-memory serving snapshot]
    Req[Request arrives]
    Valid[Validate user/ISBN/exclusions]
    Rec[Generate recommendations via hybrid engine]
    Resp[Return JSON response]
    Start --> Load --> Fit --> Snapshot
    Req --> Valid --> Rec --> Resp
```

### Diagram 6: User registration and authentication

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend
    participant A as FastAPI /auth routes
    participant Ac as AccountService
    participant St as UserStore (SQLite)
    U->>F: submit register (name, email, password)
    F->>A: POST /api/v1/auth/register
    A->>Ac: register(...)
    Ac->>St: create_user (PBKDF2 hash)
    St-->>Ac: user row
    Ac->>St: create_session (token -> digest)
    St-->>Ac: token
    Ac-->>A: {token, user}
    A-->>F: 201 {token, user}
    F-->>U: store token in localStorage, redirect to /onboarding
```

### Diagram 7: Rating submission and persistence

```mermaid
sequenceDiagram
    participant U as User
    participant F as Frontend (/history)
    participant A as FastAPI /users/me/ratings
    participant Ac as AccountService
    participant St as UserStore (SQLite)
    U->>F: enter ISBN + rating (1-10 UI)
    F->>A: POST /api/v1/users/me/ratings {isbn, rating}
    A->>Ac: save_rating(user, isbn, rating, service)
    Ac->>St: save_rating (INSERT/ON CONFLICT)
    Ac->>St: add_history (INSERT OR IGNORE)
    St-->>Ac: created_at
    Ac-->>A: RatingEntry {isbn, title, author, rating, created_at}
    A-->>F: 201 RatingEntry
    F-->>U: show "Rating saved"
```

### Diagram 8: Docker deployment architecture

```mermaid
flowchart TB
    subgraph Host["Host (Linux server)"]
        subgraph Compose["docker-compose: project bookwise"]
            direction TB
            subgraph BackendC["backend container"]
                Uvicorn[Uvicorn :8000]
                Health[healthcheck: /health/ready]
            end
            subgraph FrontendC["frontend container"]
                Nginx[Nginx :80]
                FHealth[healthcheck: /]
            end
            Vol[bookwise-data volume: /var/lib/bookwise/bookwise.db]
        end
    end
    Browser[Browser: http://<host-ip>:8080]
    Browser -->|same-origin| Nginx
    Nginx -->|proxy /api/*| Uvicorn
    Uvicorn -->|account DB| Vol
    BackendC -.->|depends_on healthy| FrontendC
```



---\n

# Chapter 4 â€” Dataset and Data Preprocessing

## 4.1 Dataset Identity

**Dataset name:** Book-Crossing (book ratings dataset).

**Source:** Public book-rating dataset commonly used in recommender-systems coursework and research. The repository references it throughout (manifest source filenames: `Books.csv`, `Users.csv`, `Ratings.csv`; data dictionary describes all fields).

**Original rating scale:** The source `Book-Rating` field uses `0` for implicit feedback (a touch / view with no explicit rating) and `1â€“10` for explicit ratings. **Note:** The university assignment requires a 1â€“5-star scale for user-submitted ratings; the current implementation persists ratings on a 1â€“10 scale. This is a known requirement mismatch (see Chapter 20).

## 4.2 Raw Data Files (expected, not present in this workspace)

| File | Expected location | Status in workspace |
|------|-------------------|---------------------|
| `Books.csv` | `data/raw/Books.csv` | Missing (directory empty) |
| `Users.csv` | `data/raw/Users.csv` | Missing |
| `Ratings.csv` | `data/raw/Ratings.csv` | Missing |

**Missing data impact:** Because the raw and processed CSVs are absent, the backend cannot start (`load_processed()` would fail), evaluation cannot be reproduced, and no runtime statistics can be verified locally.

## 4.3 Dataset Columns and Meanings

### Books.csv

| Column | Meaning | Notes |
|--------|---------|-------|
| ISBN | Book/edition identifier | Leading zeros and case preserved; string type |
| Book-Title | Catalog title | May repeat across ISBNs (different editions) |
| Book-Author | Catalog author | String |
| Year-Of-Publication | Publication year as text | May include 0 and unexpected text |
| Publisher | Catalog publisher | A URL value flags metadata misalignment |
| Image-URL-S / M / L | Cover image URLs (small/medium/large) | String |
| Publication-Year-Clean | Cleaned whole year, 1450â€“2026 | Nullable Int64; 0 = unknown |
| Publication-Year-Review-Required | Nonempty nonzero year failing provisional rule | bool |
| Metadata-Alignment-Suspect | Publisher begins with HTTP(S) URL | bool |

### Users.csv

| Column | Meaning | Notes |
|--------|---------|-------|
| User-ID | Positive-integer user identifier (encoded as text) | String |
| Location | Self-reported location (free text) | String |
| Age | Original age text | String |
| Age-Clean | Whole age 5â€“100 under provisional rule | Nullable Int64; missing if invalid |

### Ratings.csv

| Column | Meaning | Notes |
|--------|---------|-------|
| User-ID | User associated with interaction | String |
| ISBN | Book involved in interaction | String |
| Book-Rating | 0 = implicit touch; 1â€“10 = explicit rating | Int64 |
| Feedback-Type | `implicit` or `explicit` | Derived from Book-Rating |
| User-Match-Status | User-ID exists in Users.csv | bool |
| Book-Match-Status | ISBN exists in Books.csv | bool |

**Interaction key:** `(User-ID, ISBN)`. No timestamps, genres, categories, or book descriptions are present.

## 4.4 Processed Export Manifest

`data/processed/export_manifest.json` records:

- Export timestamp: `2026-12-13T20:33:58.966185+00:00`
- Transformations per table (Books: preserve metadata/ISBNs, add clean year + review flags; Users: preserve ages/locations, add whole ages 5â€“100; Ratings: keep all interactions, label implicit/explicit, flag exact matches).
- Per-table metadata: source filename, raw SHA-256, export filename, export SHA-256, input/output row counts, column count, column list, dtypes.

**Manifest row counts:**
- Books: 271,360 rows (input = output), 11 columns.
- Users: 278,858 rows (input = output), 4 columns.
- Ratings: 1,149,780 rows (input = output), 6 columns.

**Hash verification:** Prior audit confirmed all six raw/processed CSV SHA-256 digests match the manifest.

## 4.5 Data Preprocessing (per notebooks/reports)

Notebooks 01â€“02 document the preprocessing:

1. **Data understanding (Notebook 01):** Source schema inspection, quality checks, reference fingerprints.
2. **Preprocessing + EDA (Notebook 02):**
   - Cleaned analytical fields: `Publication-Year-Clean`, `Age-Clean`.
   - Sparsity audit, EDA, permanent export validation.
   - `Age-Clean`: whole ages from 5 to 100; invalid/missing preserved as null.
   - `Publication-Year-Clean`: years 1450â€“2026; 0 = unknown; nonconforming flagged for review.
   - `Metadata-Alignment-Suspect`: true when Publisher starts with http(s) URL.
   - Export refuses to overwrite existing CSVs or manifest (protects reproducibility).

**Missing-value handling:**
- `Age-Clean`: missing when original age is outside 5â€“100 or unparseable.
- `Publication-Year-Clean`: missing (null) for 0 or invalid years; `Publication-Year-Review-Required` flags review cases separately.
- `Metadata-Alignment-Suspect`: boolean flag on suspect publisher URLs.

**Duplicate handling:** The interaction key `(User-ID, ISBN)` is treated as unique; training code raises on duplicated keys (`demographic.catalog_explicit` checks `explicit.duplicated(["User-ID","ISBN"])`).

**Feature extraction:**
- Demographic: age bands (5â€“17, 18â€“24, ..., 65â€“100) + normalized 3-part location key.
- Content-based: title/author/publisher/decade tokens with TF-IDF.
- Collaborative: explicit (1â€“10) and implicit (0) interaction separation.
- Matrix factorization: explicit ratings 1â€“10 only.

**Data transformation:** All identifier strings preserved exactly (leading zeros, case). Processed files written with validated pandas dtypes per manifest.

## 4.6 Processed Files (expected structure)

| File | Source | Expected columns | Expected rows |
|------|--------|------------------|---------------|
| `books_clean.csv` | `Books.csv` | 11 (per DATA_DICTIONARY) | 271,360 |
| `users_clean.csv` | `Users.csv` | 4 | 278,858 |
| `ratings_clean.csv` | `Ratings.csv` | 6 | 1,149,780 |
| `export_manifest.json` | generated | manifest structure | â€” |

**Unavailable statistics:** Actual rating distributions, user-item matrix sparsity, and per-column missing-value counts cannot be verified because the CSVs are missing from this workspace. These are documented in the phase reports but were not re-computed here.

## 4.7 Training and Testing Splits

Split logic exists in code (user-disjoint, no leakage):

- `demographic.split_users(users, test_fraction=0.2, seed=42)`: returns disjoint train/test user ID sets; permutation with fixed seed.
- `collaborative.split_interactions(interactions, seed=42, holdout=0.2, min_train=2)`: per-user split; users with >= min_train+1 interactions lose up to `round(holdout*n)` rows to test, capped to keep >= min_train in training; train/test never share a (User-ID, ISBN) pair.
- `matrix_factorization`: optional validation frame drives early stopping (best epoch restored); held-out test set never influences training or hyperparameter selection.
- `evaluation.run_warm`: 20% holdout, min_train=2, eligible users need >=5 interactions + nonempty relevant holdout; 240 sampled per track.
- `evaluation.run_cold_users`: user-disjoint split; cold readers have no training interactions; profile inputs only.

**Leakage controls:** Held-out rows never enter support counts, similarity statistics, factors, or popularity baselines. The CF `has_interaction()` and MF `has()` methods support leakage checks.



---\n

# Chapter 5 â€” Demographic Filtering

## 5.1 Theoretical Background

Demographic filtering recommends items based on the aggregated preferences of users who share demographic attributes (age, location, etc.) with the target user. It assumes that people in the same demographic group tend to like similar items. It is particularly useful for cold-start users who have no rating history but whose demographic attributes are known.

## 5.2 Actual Implementation

**File:** `src/recommenders/demographic.py`

**Main classes/functions:**
- `DemographicConfig` â€” configuration dataclass (age bands, support thresholds, prior strength).
- `location_key(value)` â€” normalizes a location string into a 3-part key.
- `load_processed(folder)` â€” loads books/users/ratings processed CSVs using manifest types.
- `user_profiles(users, config)` â€” builds age-group and location-key columns.
- `split_users(users, test_fraction, seed)` â€” user-disjoint train/test split.
- `catalog_explicit(books, users, ratings)` â€” filters valid explicit ratings.
- `DemographicRecommender` â€” the core recommender class.
- `evaluate(model, books, test_users, test_ratings, k, relevance)` â€” holdout evaluation.

## 5.3 Demographic Attributes Used

Two attributes drive grouping:

1. **Age group:** Computed from `Age-Clean` (whole age 5â€“100). Mapped to contiguous age bands:
   - (5â€“17), (18â€“24), (25â€“34), (35â€“44), (45â€“54), (55â€“64), (65â€“100).

2. **Location:** Normalized from `Location` free text. A valid location key requires exactly 3 comma-separated parts (e.g., "city, state, country"), casefolded and trimmed. Placeholders (`""`, `"null"`, `"n/a"`, `"na"`, `"unknown"`, `"none"`) are rejected.

## 5.4 How Demographic Groups Are Constructed

Code flow (`DemographicRecommender.__init__`):

1. `catalog_explicit(books, users, training_ratings)` keeps only rows where `Book-Rating` is in 1â€“10, ISBN matches catalog, User-ID matches users.
2. `user_profiles(users, config)` maps each user to `Age-Group` and `Location-Key`.
3. Explicit ratings are merged with user profiles on `User-ID`.
4. Global ranking: all ISBNs with >= `min_book_ratings` (default 2) are scored with Bayesian shrinkage toward the global mean.
5. Cohorts are fitted for three groupings:
   - `age_location`: (Age-Group, Location-Key)
   - `age`: (Age-Group)
   - `location`: (Location-Key)
6. For each cohort key, books with enough cohort support (`min_cohort_users` >= 20 users, `min_cohort_ratings` >= 30 ratings) are ranked.

## 5.5 Mathematical Formula

**Global mean:** `mu = mean of all explicit training ratings`.

**Cohort book score (Bayesian shrinkage):**
```
score = (count * mean + prior_strength * mu) / (count + prior_strength)
```
where `count` = number of ratings for that ISBN in the cohort, `mean` = average rating in the cohort, `prior_strength` = 10.0 (default).

This shrinks low-support items toward the global mean, preventing books with few ratings from dominating.

## 5.6 How Candidates Are Selected and Ranked

`DemographicRecommender.rank(age, location, user_id, top_n, exclude_seen)`:

1. If `user_id` is known in the model, use that user's stored age/location as defaults (overridable by explicit `age`/`location` params).
2. Compute `age_group = config.age_group(age)` and `place = location_key(location)`.
3. Try candidate levels in order:
   - `("age_location", (age_group, place))`
   - `("age", (age_group,))`
   - `("location", (place,))`
   - `("global", ())` â€” fallback to global ranking
4. Skip any level where a group component is `None`.
5. For each level, look up the precomputed ranking, filter out seen books (if `exclude_seen` and user has history), take top `top_n`.
6. Return the first level that yields results, plus the group label and selected books.

`rank()` returns `(level, group_label, ranking)` where `ranking` is a tuple of `RankedBook(isbn, score, supporting_ratings, mean_rating)`.

`recommend(**request)` converts `RankedBook` entries to catalog metadata dicts (title, author, publication_year, score, mean_rating, supporting_ratings, demographic_group, fallback_level).

## 5.7 Handling Missing Demographic Information

- If `age` is missing/invalid -> `age_group` is None -> skip age-based levels.
- If `location` is missing/invalid -> `place` is None -> skip location-based levels.
- If both missing -> falls through to `("global", ())` popularity ranking.
- If no cohort has enough support at any level -> returns `("none", None, [])`.

## 5.8 Cold-Start Handling

Demographic filtering is inherently a cold-start strategy: it needs no per-user rating history, only age/location. New users receive cohort-based or global popularity recommendations. In the hybrid engine, demographic participates in scenarios S2 (new user with demographics) and cold/incomplete scenarios (S3/S6/S8).

## 5.9 Strengths and Limitations

**Strengths:**
- Works for brand-new users with no history.
- Deterministic and interpretable (cohort label + score).
- Bayesian shrinkage prevents overfitting to small cohorts.
- Graceful fallback chain (age_location -> age -> location -> global -> none).

**Limitations:**
- Requires age/location; accounts in BookWise do not store demographics (only supplied per-request via the hybrid API).
- Coarse granularity (age bands, 3-part location) may not reflect individual taste.
- No personalization beyond group membership.
- Dependent on demographic data quality in Users.csv.

## 5.10 Connection to Hybrid Engine

Built in `service.py` (`DemographicRecommender(books, users, matched)`) and passed to `HybridRecommender(..., demographic=...)`. In `hybrid.py._generate`, demographic participates only in cold/incomplete scenarios (S2/S3/S6/S8) and only when a demographic signal (age/location or known user id) exists; it is skipped for S1/S4/S5/S7.

## 5.11 Worked Numerical Example

Assume:
- Global mean `mu = 7.0`, `prior_strength = 10`.
- Cohort "25-34 | london, england, united kingdom" has ISBN "0001" with mean=8.0, count=5.

Score:
```
score = (5 * 8.0 + 10 * 7.0) / (5 + 10) = (40 + 70) / 15 = 110 / 15 = 7.33
```

A competing ISBN "0002" in the same cohort with mean=9.0, count=2:
```
score = (2 * 9.0 + 10 * 7.0) / (2 + 10) = (18 + 70) / 12 = 88 / 12 = 7.33
```

Tie broken by count (desc) then ISBN (asc): "0001" (count 5) ranks above "0002" (count 2).

If the user is age 30, location "london, england, united kingdom", the `age_location` cohort is tried first. If it yields results, they are returned; otherwise the fallback chain proceeds.



---\n

# Chapter 6 â€” Knowledge-Based Filtering

## 6.1 Theoretical Background

Knowledge-based filtering recommends items by matching user-specified requirements and preferences against item metadata using domain knowledge (rules/constraints). Unlike collaborative or content-based approaches, it does not require user-item interaction history. It is ideal for cold-start users who can state preferences (e.g., "books by Agatha Christie published after 1990").

## 6.2 Actual Implementation

**File:** `src/recommenders/knowledge_based.py`

**Main classes/functions:**
- `match_key(value)` â€” normalizes text for matching (casefold, collapse whitespace).
- `KnowledgeQuery` â€” frozen dataclass holding required constraints and optional preferences.
- `KnowledgeBasedRecommender` â€” filters catalog by hard constraints, then ranks by optional preferences.

## 6.3 User Preferences and Requirements

A `KnowledgeQuery` accepts:

**Required constraints (hard filters):**
- `author` â€” exact author match (normalized).
- `publisher` â€” exact publisher match (normalized).
- `title_contains` â€” literal substring match in title (normalized, non-regex).
- `year_from` â€” inclusive earliest publication year.
- `year_to` â€” inclusive latest publication year.

**Optional preferences (soft ranking):**
- `preferred_authors` â€” tuple of author names; matching books get +1 score.
- `preferred_publishers` â€” tuple of publisher names; matching books get +1 score.

At least one constraint or preference must be provided (validated in `__post_init__`).

## 6.4 Knowledge Representation

The catalog is represented as a pandas DataFrame with columns:
`ISBN, Book-Title, Book-Author, Publisher, Publication-Year-Clean` (plus a suspect flag used internally).

Rows where `Metadata-Alignment-Suspect` is True or `Book-Title` is empty are excluded from the searchable catalog (`self.catalog`).

Normalized lookup arrays are built:
- `self.titles` â€” match_key of Book-Title.
- `self.authors` â€” match_key of Book-Author.
- `self.publishers` â€” match_key of Publisher.

## 6.5 Rules, Constraints, and Matching Logic

`KnowledgeBasedRecommender.recommend(query, top_n, exclude_isbns)`:

1. Start with `matches = ~catalog.ISBN.isin(exclude_isbns)` (exclude already-seen).
2. Apply hard constraints conjunctively (AND):
   - `author` -> `authors.eq(match_key(expected))`
   - `publisher` -> `publishers.eq(match_key(expected))`
   - `title_contains` -> `titles.str.contains(match_key, regex=False)`
   - `year_from` -> `years.ge(year_from)`
   - `year_to` -> `years.le(year_to)`
3. Candidates = catalog rows where all hard constraints hold.
4. Optional preferences: set `preferred_author`/`preferred_publisher` boolean flags; `preference_score` = sum of hits (0, 1, or 2).
5. If no hard constraints were given, require `preference_score > 0` (at least one preference must match).
6. Rank by `preference_score` descending, then ISBN ascending; take `top_n`.
7. Return results with `matched_constraints` and `matched_preferences` lists.

## 6.6 Feature Importance and Scoring

- Hard constraints are binary (pass/fail); they filter the candidate set completely.
- Optional preferences contribute additively: +1 for author match, +1 for publisher match.
- Ranking is by `preference_score` first, then ISBN as deterministic tie-break.
- No weighting between author and publisher preferences; both equal weight.

## 6.7 Candidate Filtering and Ranking

Filtering order: exclusions -> hard constraints -> preference scoring -> sort -> limit.

Results include: isbn, title, author, publisher, publication_year, preference_score, matched_constraints, matched_preferences.

## 6.8 Cold-Start Handling

Knowledge-based filtering is a natural cold-start strategy: it needs no interaction history, only user-stated constraints/preferences. It is used in the hybrid engine for scenario S5 (explicit preferences/constraints present) and in account routing for `returning_user` accounts with saved preferences.

## 6.9 Strengths and Limitations

**Strengths:**
- No training data or user history required.
- Transparent, rule-based; easy to explain why a book was recommended.
- Exact constraint satisfaction (hard filters guaranteed).

**Limitations:**
- Requires user to know/state preferences; empty or unsatisfiable constraints yield no results.
- No personalization beyond stated constraints/preferences.
- Literal title phrase matching (no fuzzy/semantic search).
- Author/publisher exact match after normalization (no partial name matching beyond title).

## 6.10 Connection to Hybrid Engine

Built in `service.py` (`KnowledgeBasedRecommender(books)`) and passed to `HybridRecommender(..., knowledge=...)`. Also exposed directly via `POST /api/v1/recommendations/knowledge-based`. In the hybrid engine, knowledge participates only in scenario S5 (constraints present); in account routing, it serves `returning_user` accounts with saved author/title preferences.

## 6.11 Worked Example

Query: `author="Agatha Christie", year_to=2000, top_n=5`

1. Filter catalog to rows where `authors == match_key("agatha christie")` AND `years <= 2000`.
2. Suppose matches: ISBN "0001" (Murder on the Orient Express, 1934), ISBN "0002" (The ABC Murders, 1936).
3. No preferences given, so `preference_score` = 0 for both; since hard constraints exist, both are eligible.
4. Rank by score (tie 0), then ISBN asc: ["0001", "0002"].
5. Return both with `matched_constraints=["author", "latest year"]`, `matched_preferences=[]`.

If constraints were impossible (e.g., author "Nonexistent Author"), `candidates` is empty and the result is `[]` with `reason="no_candidates"`.



---\n

# Chapter 7 â€” Content-Based Filtering

## 7.1 Theoretical Background

Content-based filtering recommends items similar to those a user has liked, based on item features (metadata). Similarity is computed between item feature vectors; the user profile is an aggregation of liked items' vectors. No other users' data is needed.

## 7.2 Actual Implementation

**File:** `src/recommenders/content_based.py`

**Main class:** `ContentBasedRecommender`

**Main methods:**
- `from_processed(folder, min_df=2)` â€” classmethod to load books_clean.csv.
- `__init__(books, min_df=2)` â€” build TF-IDF index.
- `similar_books(isbn, top_n, exclude_isbns)` â€” cosine similarity to one seed book.
- `recommend_for_history(history, top_n, exclude_isbns)` â€” aggregate profile of liked books.
- `cold_start(rated_isbns, top_n, exclude_isbns)` â€” metadata-distinctiveness ranking for cold catalog.
- `feature_terms(isbn, limit)` â€” strongest retained terms for one record.
- `is_indexable(isbn)` â€” whether an ISBN has usable content features.

## 7.3 Book Features Used

Features are derived only from verified Book-Crossing metadata (no genre/description invented):

- **Title:** tokenized on alphanumeric runs, stopwords removed (unless that empties the title), prefixed `t:`.
- **Author:** plain tokenization, prefixed `a:`.
- **Publisher:** plain tokenization, prefixed `p:`.
- **Publication year:** one decade token, e.g. `d:1990s`, prefixed `d:`.

Rows flagged `Metadata-Alignment-Suspect` or with empty titles are not indexed.

## 7.4 Text Preprocessing

- `_title_tokens(text)`: `re.findall(r"[a-z0-9]+", text.casefold())`, drop English stopwords unless that empties the token list (then keep raw tokens).
- `_plain_tokens(text)`: same regex, no stopword removal.
- Field prefixes (`t:`, `a:`, `p:`, `d:`) keep vocabularies distinct so title tokens never collide with author/publisher tokens.

## 7.5 Feature Representation and Vectorization

**TF-IDF (custom implementation, not sklearn):**

- Term frequency: sublinear `1 + log(tf)`.
- Inverse document frequency: smoothed `log((1 + N) / (1 + df)) + 1`.
- Rows are L2-normalized, so cosine similarity = dot product in [0, 1].
- `min_df=2`: terms occurring in exactly one document are dropped (they cannot link two documents and only inflate norm).
- Storage: CSR-like sparse arrays (`_data`, `_indices`, `_indptr`) plus inverted index (`_post_rows`, `_post_data`, `_token_ptr`) for fast scoring.
- All arrays float32; ties broken by ascending ISBN; deterministic.

Index construction:
1. For each non-suspect book with a nonempty title, build a token counter.
2. Compute document frequency across all candidate documents.
3. Retain tokens with `df >= min_df`.
4. Build IDF vector.
5. For each document, compute weighted term vectors, L2-normalize, store in CSR format.
6. Build inverted index: for each term, contiguous posting range of (doc_index, weight).

## 7.6 User Profile Construction

`recommend_for_history(history, ...)`:
- `history` is a mapping ISBN->weight or a sequence of ISBNs (equal weight 1.0).
- Profile = L2-normalized weighted mean of liked books' TF-IDF vectors (weights > 0 contribute; weight 0 keeps exclusion but no evidence).
- Ranking = cosine similarity to this profile (equivalent to mean cosine to liked books).
- Every known history entry is excluded from results regardless of weight.
- Entries without usable content features are ignored.

## 7.7 Similarity Calculation

Cosine similarity between query/document vectors. Since rows are L2-normalized, similarity is a plain dot product.

- `_score_row(index, excluded)`: for a seed row, accumulate `weight * post_data` across its terms into an accumulator over all docs; zero out excluded.
- `_score_profile(profile, excluded)`: for a profile vector, accumulate over nonzero terms using the inverted index.
- `_top_positions(acc, limit)`: select top scores; ties broken by ISBN via `np.lexsort`.

Explanation strings include shared fields (title/author/publisher/decade) and top overlapping terms.

## 7.8 Recommendation Score Generation

- `similar_books(isbn)`: similarity of every indexed book to the seed book; returns top_n with similarity, explanation.
- `recommend_for_history(history)`: profile-weighted similarities; returns top_n.
- `cold_start(rated_isbns)`: metadata distinctiveness (total TF-IDF mass) for books with recorded author and no interactions; similarity reported as 0.0 (no query exists).

Scores are in [0, 1] for similarity-based methods; 0.0 for cold_start.

## 7.9 Handling Previously Rated Books

- `exclude_isbns` parameter: known history entries are zeroed out in the accumulator and excluded from `_top_positions`.
- `recommend_for_history` additionally excludes all history positions explicitly.
- `cold_start` excludes `rated_isbns`.

## 7.10 Handling New Books

- `cold_start()` ranks unrated catalog books with metadata by TF-IDF mass (distinctiveness).
- `similar_books(isbn)` works for any indexable ISBN, including books with no interactions (metadata-only).
- `is_indexable(isbn)` reports whether a book carries usable content features.

## 7.11 Strengths and Limitations

**Strengths:**
- No user history needed for item-item similarity (seed-based).
- Transparent explanations (shared fields/terms).
- Handles new/low-interaction books via metadata.
- Deterministic and reproducible.

**Limitations:**
- Only metadata features available (no genre/description); limited semantic richness.
- `min_df=2` drops rare terms, which can reduce specificity for niche books.
- Prior independent audit noted shared scratch buffers (`_acc`, `_profile`) as a potential concurrent-request issue; not fixed in this audit.
- No personalization beyond history aggregation.

## 7.12 Connection to Hybrid Engine

Built in `service.py` (`ContentBasedRecommender(books)`) and passed to `HybridRecommender(..., content=...)`. In `hybrid.py._generate`, content participates:
- S7 (seed ISBN): `content.similar_books(query_isbn)`.
- S4 (usable history): `content.recommend_for_history(history_map)`.
- Cold scenarios (S2/S3/S6/S8): `content.cold_start()`.

## 7.13 Worked Numerical Example

Simplified: 3 documents, 2 terms after min_df filtering.

Doc A (ISBN "0001"): title "Mystery House", author "Ada Gray".
Tokens: t:mystery, t:house, a:ada, a:gray.

Suppose IDF weights: t:mystery=0.5, t:house=0.6, a:ada=0.7, a:gray=0.7.
TF (sublinear): each token appears once -> 1 + log(1) = 1.0.

Doc A vector (normalized): [t:mystery: 0.5, t:house: 0.6, a:ada: 0.7, a:gray: 0.7] / norm.
norm = sqrt(0.25+0.36+0.49+0.49) = sqrt(1.59) â‰ˆ 1.261.
Normalized: [0.397, 0.476, 0.555, 0.555].

Doc B (ISBN "0002"): title "Mystery at Sea", author "Ada Gray".
Tokens: t:mystery, t:at, t:sea, a:ada, a:gray.
Suppose shared: t:mystery, a:ada, a:gray.

Doc B normalized: [t:mystery: 0.4, t:at: 0.3, t:sea: 0.4, a:ada: 0.5, a:gray: 0.5] (norm=1).

Cosine similarity A vs B = 0.397*0.4 + 0.555*0.5 + 0.555*0.5 = 0.159 + 0.278 + 0.278 = 0.715 (other terms don't overlap).

Result: "0002" is similar to "0001" with score 0.715, explanation mentioning shared fields (title, author).



---\n

# Chapter 8 â€” Collaborative Filtering

## 8.1 Approach Verified from Code

**File:** `src/recommenders/collaborative.py`

The implementation is **item-based collaborative filtering** (not user-based as the primary method), with two separate feedback signals:

- **Explicit:** ratings from 1 to 10. Supports rating prediction via item-mean-centered adjusted cosine similarity.
- **Implicit:** zero-valued Book-Crossing rows (a touch/view, never a negative rating). Uses plain binary cosine similarity; makes no rating predictions.

The two signals are never merged onto one scale.

## 8.2 Data Consumed

Input: a DataFrame with columns `(User-ID, ISBN, Book-Rating)`.

- Explicit signal: `ratings >= 1`.
- Implicit signal: `ratings == 0`.
- Only rows where both `User-Match-Status` and `Book-Match-Status` are true are used (from `from_processed`).

## 8.3 Similarity Calculations

**Explicit (adjusted cosine / item-mean-centered):**
For item pair (i, j) over shared readers:
```
sim(i,j) = sum((r_ui - m_i)(r_uj - m_j)) / sqrt(sum((r_ui - m_i)^2) * sum((r_uj - m_j)^2))
```
where `m_i` is item i's training mean rating. Zero denominator -> 0.

**Implicit (binary cosine):**
```
sim(i,j) = count(i,j) / sqrt(support(i) * support(j))
```
where `count(i,j)` is co-occurrence count and `support(i)` is item i's interaction count.

**Support thresholds:**
- `min_item_support` (default 5): items with fewer interactions never enter the similarity index.
- `min_pair_count` (default 2): pairs with fewer co-occurrences are dropped.
- Zero-similarity pairs are dropped.

## 8.4 Neighborhood Selection

For each user, supported items (from their history) are considered. Pairs are built from triples of items per user, capped at `max_history` (default 100) items per user sampled with a fixed per-user seed `(seed, user_id)` to bound memory for power readers.

Pair statistics are accumulated across all users, sorted by key, deduplicated, and filtered by `min_pair_count`. The result is a symmetric CSR adjacency structure: for every indexed item, its neighbors with similarity and co-occurrence count.

## 8.5 Rating Prediction Formula

`predict_rating(user_id, isbn)` (explicit only):

```
mean_u = mean of user's full training history ratings
prediction = mean_u + sum(sim * (r_uj - mean_u)) / sum(|sim|)
```
over the user's supported training history, clamped to [1, 10].

Returns `None` for unknown users, unknown/unsupported items, or pairs with no collaborative evidence (`absolute == 0`). Never substitutes popularity.

## 8.6 Recommendation Generation

`recommend(user_id=None, history=None, top_n, exclude_isbns, fallback)`:

Exactly one of `user_id` or `history`.

For explicit signal:
- `mean_user = mean of history ratings` (1â€“10).
- For each supported history item, walk its adjacency (similar items).
- Accumulate `weighted += sim * (rating - mean_user)` and `absolute += |sim|` per candidate neighbor.
- `prediction = mean_user + weighted / absolute`, clipped to [1, 10].
- Sort by score desc, ISBN asc; take top_n.

For implicit signal:
- Weighted sum of similarities (weight 1 per touched book).
- No rating prediction.

**Fallback:** Users/histories with no collaborative signal receive training-interaction popularity (`_fallback`), flagged `fallback_level="popularity"`. Collaborative results carry `fallback_level=None`.

**Exclusions:** Every known history entry is excluded from results regardless of value. Unknown history ISBNs are ignored.

## 8.7 Handling Sparse Data, Unknown Users/Items

- Unknown user (not in `_user_pos`) -> fallback (popularity) or empty list if `fallback=False`.
- Unknown ISBN (not in `_item_to_index`) -> ignored in history; `predict_rating` returns None.
- Unsupported item (below `min_item_support`) -> excluded from scoring; `predict_rating` returns None.
- No supported items in history -> fallback.

## 8.8 Cold-Start Limitations

- Brand-new users with no history: no collaborative signal -> popularity fallback.
- New items (no interactions): not in index -> cannot be recommended by CF.
- Sparsity: many item pairs have no co-occurrence -> limited neighborhood coverage.

## 8.9 Computational Complexity

- Pair building: O(users * max_history^2) bounded by per-user history cap.
- Adjacency: O(n_pairs) storage.
- Recommendation: O(history_size * avg_neighbors) per user.
- Memory: reported via `memory_bytes` property (arrays for support, sums, means, pairs, adjacency, postings).

## 8.10 Connection to Hybrid Engine

Built in `service.py` (`CollaborativeRecommender(explicit)` from explicit matched ratings) and passed to `HybridRecommender(..., collaborative=...)`. In `hybrid.py._generate`, CF participates when a user signal or known user exists; it recommends from supplied history or user_id with `fallback=False` (no standalone popularity; hybrid provides fill).

Only the **explicit** CF instance is wired into serving. The implicit CF capability exists in the class but is not instantiated in `RecommendationService`.

## 8.11 Worked Numerical Example

Training data (explicit ratings 1-10):

| User | ISBN | Rating |
|------|------|--------|
| 1 | A | 10 |
| 1 | B | 8 |
| 2 | A | 8 |
| 2 | B | 9 |
| 3 | A | 7 |
| 3 | C | 8 |

Item means: m_A = (10+8+7)/3 = 8.33, m_B = (8+9)/2 = 8.5, m_C = 8.0.

Pair (A,B): shared users {1,2}.
- User 1: (10-8.33)*(8-8.5) = 1.67 * -0.5 = -0.835
- User 2: (8-8.33)*(9-8.5) = -0.33 * 0.5 = -0.165
- xy = -1.0
- xx = (1.67^2) + (-0.33^2) = 2.79 + 0.11 = 2.90
- yy = (-0.5^2) + (0.5^2) = 0.25 + 0.25 = 0.50
- sim(A,B) = -1.0 / sqrt(2.90 * 0.50) = -1.0 / 1.204 = -0.83

Pair (A,C): shared user {3}.
- User 3: (7-8.33)*(8-8.0) = -1.33 * 0 = 0
- xy = 0 -> dropped (zero similarity).

So only pair (A,B) survives with sim = -0.83.

Predict rating for user 1 on item C (not in history, no pair with C): `absolute == 0` -> returns None. CF cannot predict C for user 1.

Recommend for user 1 (history: A=10, B=8): mean_user = 9.0.
- From A (sim to B = -0.83): deviation B = 8 - 9 = -1. weighted += -0.83 * -1 = 0.83. absolute += 0.83.
- From B (sim to A = -0.83): deviation A = 10 - 9 = 1. weighted += -0.83 * 1 = -0.83. absolute += 0.83.
- Candidate A: already in history -> excluded.
- Candidate B: already in history -> excluded.
- No candidates remain -> popularity fallback.



---\n

# Chapter 9 â€” Matrix Factorization

## 9.1 Method Verified from Code

**File:** `src/recommenders/matrix_factorization.py`

Two models share this module but never share a signal or rating scale:

1. **`ExplicitMatrixFactorization`** â€” biased matrix factorization trained with minibatch SGD. This is the model wired into serving.
2. **`ImplicitMatrixFactorization`** â€” confidence-weighted ALS (Hu-Koren-Volinsky). Implemented but **not** used in the serving backend.

**Base class:** `_FactorizationBase` (shared contract: validation, exclusion, popularity fallback, save/load).

**Supporting class:** `InteractionMatrix` â€” CSR sparse store with stable reader/ISBN mappings.

## 9.2 User-Item Matrix and Latent Factors

For the explicit model, the user-item matrix `R` contains explicit ratings (1â€“10) only. The factorization approximates:

```
r_hat(u, i) = mu + b_u + b_i + p_u^T q_i
```

where:
- `mu` = global training mean (fixed).
- `b_u` = user bias, `b_i` = item bias.
- `p_u` = user latent factor vector (length k), `q_i` = item latent factor vector (length k).
- `k` = number of latent factors (default 16).

Latent factors are initialized from `rng.normal(0.0, 0.01, (n, k))` with fixed seed 42; biases start at zero.

## 9.3 Objective Function and Loss

**Loss:**
```
L = sum_{(u,i) in Omega} (r_ui - r_hat(u,i))^2
    + lambda * (||p_u||^2 + ||q_i||^2 + b_u^2 + b_i^2)
```

where `Omega` holds only explicit training rows (ratings 1â€“10). Regularization `lambda` (default 0.1) is charged per sampled observation.

**Gradient (per batch, parameters current at batch start):**
```
error = r_ui - prediction
grad_b_u = error - reg * b_u
grad_b_i = error - reg * b_i
grad_p_u = error * q_i - reg * p_u
grad_q_i = error * p_u - reg * q_i
```

Updates applied via `_scatter_add` (stable sort + segment reduction) so repeated identifiers accumulate exactly, avoiding `np.add.at` duplicate-index path.

## 9.4 Training Process

`fit(train=None, validation=None, epochs=30, patience=3, ...)`:

1. If `train` provided, rebuild index from that frame (refit on wider training set).
2. Initialize `mu`, `b_u`, `b_i`, `P`, `Q` from fixed seed.
3. For each epoch:
   - Shuffle rows with fixed-seed RNG.
   - Walk minibatches (batch_size=8192).
   - Compute prediction, error, gradients from batch-start parameters.
   - Apply updates via `_scatter_add`.
   - Compute train RMSE.
   - If validation provided, compute validation RMSE; track best epoch; restore best state on early stopping (patience=3).
4. Return history (train_rmse, val_rmse) plus summary (epochs_run, best_epoch, final_train_rmse, best_val_rmse, seconds, factors, lr, reg).

**Determinism:** Fixed seed for initialization and shuffling; `_scatter_add` ensures exact accumulation. `test_training_is_deterministic` passes.

## 9.5 Hyperparameters (serving configuration)

| Parameter | Value | Meaning |
|-----------|-------|---------|
| factors | 16 | latent dimension k |
| lr | 0.005 | learning rate |
| reg | 0.1 | regularization lambda |
| epochs | 30 | max training epochs |
| batch_size | 8192 | minibatch size |
| seed | 42 | RNG seed |
| patience | 3 | early stopping patience |

## 9.6 Rating Prediction

`predict_rating(user_id, isbn)`:

```
score = mu + b_u[u] + b_i[i] + dot(P[u], Q[i])
return clip(score, 1.0, 10.0)
```

Returns `None` for unknown users or unknown books. Never substitutes popularity.

**Exposed via API:** `POST /api/v1/predictions/rating` for dataset readers.

## 9.7 Inference / Recommendations

`recommend(user_id=None, history=None, top_n, exclude_isbns, fallback)`:

For a known user: use stored `b_u[u]`, `P[u]`; exclude user's training history.
For supplied history: solve closed-form ridge for bias and factors:
```
bias = sum(ratings - mu - b_i[indices]) / (len(values) + reg)
centered = ratings - mu - bias - b_i[indices]
system = Q[indices].T @ Q[indices]; system[diag] += reg * len(values)
factors = solve(system, Q[indices].T @ centered)
```

Scores for all items: `scores = mu + bias + b_i + Q @ factors`, clipped to [1, 10]. Top-N selected with stable sort, ISBN tie-break, exclusions applied.

Unknown reader or empty history -> popularity fallback (flagged `fallback_level="popularity"`).

## 9.8 Handling Unknown Users and Items

- Unknown user -> `_user_parameters` returns None -> fallback.
- Unknown ISBN -> not in `_item_to_index` -> excluded from history; cannot be predicted.
- `predict_rating` returns None for unknown user/book or unsupported pairs.

## 9.9 Model Limitations

- Only explicit MF is wired into serving; implicit MF (ALS) exists but unused in API.
- Scores are clipped to [1, 10], which can erase distinctions for top-K ranking and create ISBN-dependent ties.
- Item bias tends to dominate ranking (prior audit found 0.999167 top-100 overlap after removing factor scores).
- Training is O(epochs * n_rows) per fit; ~90s on full data at startup.
- No online/incremental updates: models are refit at startup only; app ratings do not retrain.

## 9.10 Save/Load Round-Trip

`save(path)` / `load(path)`: serializes user_ids, item_isbns, indptr, indices, values, biases, factors (P, Q or X, Y), popularity, and meta (class, signal, factors, seed, hyperparameters, training summary). `load` restores every parameter and mapping needed for inference; no retraining required.

## 9.11 Connection to Hybrid Engine

Built in `service.py` (`ExplicitMatrixFactorization(explicit, factors=16, lr=.005, reg=.1, epochs=30, seed=42)` then `.fit()`) and passed to `HybridRecommender(..., matrix_factorization=...)`. Used for:
- `POST /api/v1/predictions/rating` (rating prediction).
- Hybrid candidate generation (S1/S4 scenarios via model.recommend(user_id)).

## 9.12 Worked Numerical Example (simplified)

Suppose 2 users, 3 items, k=2, mu=7.0.

After training:
- b_u = [0.5, -0.2], b_i = [0.3, -0.1, 0.0]
- P = [[0.1, 0.2], [-0.1, 0.05]]
- Q = [[0.2, -0.1], [0.0, 0.3], [-0.2, 0.1]]

Predict for user 0, item 1:
```
score = 7.0 + 0.5 + (-0.1) + dot([0.1, 0.2], [0.0, 0.3])
      = 7.4 + (0.0 + 0.06) = 7.46
clip(7.46, 1, 10) = 7.46
```

Recommend for user 0 (history: item 0 rated 9):
- mean_user = 9.0.
- scores = 7.0 + 0.5 + b_i + Q @ P[0].
- item 0 excluded (in history).
- items 1, 2 ranked by score desc, ISBN tie-break.



---\n

# Chapter 10 â€” Hybrid Recommendation System

## 10.1 Overview

The hybrid engine lives in `src/recommenders/hybrid.py` and is orchestrated by `RecommendationService` (`src/api/service.py`) with account-state routing in `src/api/accounts.py`. It combines all five recommendation approaches through **switching** (scenario-based algorithm selection) and **fusion** (RRF/Borda/weighted-score combination of candidate lists).

**Key design principle:** Heterogeneous raw scales (cosine [0,1], predicted rating [1,10], latent preference, popularity counts) are never mixed directly. Fusion operates on per-source ranks or normalized scores.

## 10.2 Configuration (`HybridConfig`)

```python
@dataclass(frozen=True)
class HybridConfig:
    strategy: str = "rrf"           # "rrf", "borda", or "weighted_score"
    rrf_k: int = 60                 # RRF constant
    weights: dict = field(default_factory=dict)  # per-source weights, default 1.0
    pool_per_source: int = 50       # candidates per source
    popularity_in_cold_pool: bool = True
```

Serving default: `strategy="rrf"`, confirmed by `service.info()` returning `hybrid_strategy: "hybrid_rrf"`.

## 10.3 Request (`HybridRequest`)

Fields: `user_id`, `history` (dict ISBN->rating or list), `age`, `location`, `knowledge_query`, `query_isbn`, `top_n` (default 10), `seen_isbns`.

Validation: user_id must be int; age 5â€“100; location nonempty string; query_isbn nonempty; top_n 1â€“50; history ISBNs nonempty strings; history values numbers.

## 10.4 Scenario Routing (`route_scenario`)

Pure function mapping validated facts to one of 8 scenarios (first match wins):

| Order | Scenario | Condition |
|-------|----------|-----------|
| 1 | S5_explicit_preferences | has_constraints (author/publisher/title/years/preferences) |
| 2 | S7_new_book | query_isbn supplied |
| 3 | S8_no_usable_history | history supplied but not usable by any component |
| 4 | S4_liked_books | usable history supplied |
| 5 | S1_existing_user | user known to CF or MF model |
| 6 | S6_incomplete_information | user_id supplied but unknown to models |
| 7 | S2_new_user_demographics | age or location supplied |
| 8 | S3_new_user_without_demographics | nothing but the request |

## 10.5 Candidate Generation (`_generate`)

For each scenario, specific components are activated:

**Collaborative & Matrix Factorization:** active when user_signal (supplied history) or known user. Recommends from history or user_id with `fallback=False`. Skipped with "no_user_signal" otherwise.

**Content:** mode depends on signal:
- seed (`query_isbn`): `content.similar_books(query_isbn)`
- profile (`history_map`): `content.recommend_for_history(history_map)`
- cold (S2/S3/S6/S8): `content.cold_start()`
- otherwise skipped ("no_signal").

**Demographic:** participates only in cold/incomplete scenarios (S2/S3/S6/S8), only when age/location or known user id exists. Skipped for S1/S4/S5/S7 ("not_in_scenario") or "no_demographic_signal".

**Knowledge:** only in S5 (constraints present); otherwise skipped.

**Popularity:** cold-pool source in cold scenarios (if `popularity_in_cold_pool`); elsewhere "fallback_only".

Each source's candidates are deduplicated by ISBN, validated against the catalog, and exclusions applied. Statuses recorded (ok/absent/unavailable/no_signal/not_in_scenario/no_demographic_signal/fallback_only).

## 10.6 Knowledge Constraint Filtering (S5 only)

In S5, the full knowledge result is computed first to derive `knowledge_allowed` (set of ISBNs satisfying constraints). After fusion, any candidate not in `knowledge_allowed` is removed. This guarantees hard constraints hold on every returned item.

## 10.7 Score Normalization and Fusion (`_fuse`)

Three strategies, all normalizing weights over active sources (sum to 1.0):

**RRF (Reciprocal Rank Fusion, default):**
```
score(i) = sum_m w_m / (k + rank_m(i))
```
where k = rrf_k (60), rank_m(i) is item i's rank in source m's list, w_m is source weight.

**Borda:**
```
score(i) = sum_m w_m * (N_m - rank_m(i) + 1) / N_m
```
where N_m is the number of candidates from source m.

**Weighted Score:**
```
score(i) = sum_m w_m * minmax(S_m(i))
```
per-source min-max normalization of raw scores to [0, 1], then weighted sum.

**Important:** No raw cross-source scale mixing. Each source's scores are used only within its own normalization/ranking.

## 10.8 Final Ranking

1. Fused scores computed per ISBN.
2. Sort by: `(-score, -len(contributing_sources), isbn)` â€” descending score, then more contributing sources, then ascending ISBN.
3. Apply exclusions (seen/history/query) and knowledge-allowed filter (S5).
4. Assemble results with per-source contributions, explanations, and fallback flags.

## 10.9 Fallback Fill

If `len(ranked) < top_n` and a popularity provider exists, remaining slots are filled from `popularity.popularity()` excluding already-selected items. Appended fallback items are flagged `fallback_level="popularity"`; popularity-as-cold-pool-source items are not flagged this way.

## 10.10 Duplicate Handling

Within each source, ISBNs are deduplicated (first occurrence kept). Across sources, the same ISBN can appear from multiple sources; its records are merged into `by_source` for fusion. Final output has unique ISBNs.

## 10.11 Previously Rated Items

`seen` = history_map keys + request.seen_isbns + all model training histories for the user + demographic history. These are excluded from candidates and final results via `excluded` set and the final `if isbn in excluded: continue` guard.

## 10.12 Cold-Start Handling

**New user, no info (S3):** anonymous hybrid -> popularity cold pool; method `cold_start`.
**New user with demographics (S2):** age/location -> demographic + content cold_start + popularity pool.
**New item / seed book (S7):** `query_isbn` -> content `similar_books` (metadata-based).

## 10.13 Behavior When an Algorithm Cannot Produce Recommendations

- Source skipped with status reason (e.g., "no_user_signal", "no_signal", "unavailable: <error>").
- If no candidates remain after fusion and fallback, result is `[]` with `reason="no_candidates"`.
- `_check_output` rejects any invalid ISBN (RuntimeError -> 500 sanitized by API).

## 10.14 Account-State Routing (`accounts.recommend`)

`POST /api/v1/users/me/recommendations` routes by persisted account state:

| State | Condition | Method | Algorithm |
|-------|-----------|--------|-----------|
| existing_dataset_reader | verified, usable linked reader | `hybrid` | Hybrid (S1, user_id=dataset_reader_id) |
| returning_user | saved preferences or activity | `knowledge` | Knowledge-based (saved author/title) |
| new_user | nothing saved | `cold_start` | Anonymous hybrid (popularity pool) |

Exclusions = account's reading history (capped at 200).

## 10.15 Algorithms Implemented vs. Actively Used

| Algorithm | Implemented in file | Used in serving? | Used in hybrid? |
|-----------|---------------------|------------------|-----------------|
| Demographic | demographic.py | Yes (built in service.py) | Yes (cold/incomplete scenarios) |
| Knowledge-based | knowledge_based.py | Yes (dedicated endpoint + routing) | Yes (S5) |
| Content-based | content_based.py | Yes (built in service.py) | Yes (S4/S7/cold) |
| Collaborative | collaborative.py | Yes (explicit, built in service.py) | Yes (S1/S4) |
| Matrix Factorization | matrix_factorization.py | Yes (explicit MF, built in service.py) | Yes (S1/S4) |
| Implicit MF | matrix_factorization.py | **No** (not instantiated) | No |
| Implicit CF | collaborative.py | **No** (not instantiated) | No |

## 10.16 Worked Numerical Example (RRF fusion)

Scenario S1 (existing user), top_n=3, rrf_k=60, equal weights.

Source results:
- Collaborative: [A(rank1), B(rank2), C(rank3)]
- Matrix Factorization: [B(rank1), D(rank2), A(rank3)]
- Content: [C(rank1), E(rank2), F(rank3)]
- Demographic: skipped (S1)
- Knowledge: skipped (S1)
- Popularity: not in S1 (fallback_only)

Weights all 1.0, normalized to 1/3 each.

Fused scores:
- A: (1/3)/(60+1) + (1/3)/(60+3) = 0.005435 + 0.005376 = 0.010811, sources [cf, mf]
- B: (1/3)/(60+2) + (1/3)/(60+1) = 0.005405 + 0.005435 = 0.010840, sources [cf, mf]
- C: (1/3)/(60+3) + (1/3)/(60+1) = 0.005376 + 0.005435 = 0.010811, sources [cf, content]
- D: (1/3)/(60+2) = 0.005405, sources [mf]
- E: (1/3)/(60+2) = 0.005405, sources [content]
- F: (1/3)/(60+3) = 0.005376, sources [content]

Ranking by (-score, -source_count, isbn):
1. B: 0.010840 (2 sources)
2. A: 0.010811 (2 sources, "0001" < "0003")
3. C: 0.010811 (2 sources)

Final top-3: [B, A, C] with contributing sources and explanations.



---\n

## 10.17 Complete Hybrid Source Code Walkthrough (key excerpts)

### Scenario routing (pure function)

```python
def route_scenario(facts: dict) -> str:
    if facts.get("has_constraints"):
        return "S5_explicit_preferences"
    if facts.get("query_isbn"):
        return "S7_new_book"
    if facts.get("history_supplied") and not facts.get("history_usable"):
        return "S8_no_usable_history"
    if facts.get("history_supplied"):
        return "S4_liked_books"
    if facts.get("user_known"):
        return "S1_existing_user"
    if facts.get("user_supplied"):
        return "S6_incomplete_information"
    if facts.get("has_demographics"):
        return "S2_new_user_demographics"
    return "S3_new_user_without_demographics"
```

### RRF fusion formula (from `_fuse`)

```python
if strategy == "rrf":
    score = sum(
        weights[source] / (self.config.rrf_k + record["rank"])
        for source, record in by_source.items() if source in weights
    )
```

### Final ranking sort

```python
ranked = sorted(
    scores,
    key=lambda isbn: (-scores[isbn][0], -len(scores[isbn][1]), isbn),
)
```

### Fallback fill

```python
if len(ranked) < request.top_n and self._popularity is not None:
    already = set(ranked) | excluded
    filler = self._popularity.popularity(
        top_n=request.top_n + len(already), exclude_isbns=already,
    )
    ...
    scores[isbn] = (0.0, ["popularity"])
    ranked.append(isbn)
    fallback_added.add(isbn)
```

## 10.18 Hybrid Diagnostics Output

`recommend()` returns:
- `items`: list of {isbn, title, author, score, rank, contributing, explanation, fallback_level}
- `scenario`: str (S1-S8)
- `strategy`: str (rrf/borda/weighted_score)
- `diagnostics`: {sources, candidates_generated, history_excluded, constraint_applied, fallback_items, ignored_inputs, latency_ms}

## 10.19 Mermaid Diagram: Hybrid Pipeline

```mermaid
flowchart TB
    Req[HybridRequest]
    Facts[Build facts: has_constraints, query_isbn, history_supplied, history_usable, user_known, user_supplied, has_demographics]
    Route[route_scenario -> S1..S8]
    Gen[_generate: per-scenario candidate gen]
    CF[Collaborative CF]
    MF[Matrix Factorization]
    CB[Content-Based]
    KB[Knowledge-Based]
    Demo[Demographic]
    Pop[Popularity]
    KnowledgeAllowed[S5: knowledge_allowed set]
    Fuse[_fuse: RRF/Borda/weighted_score]
    Rank[Final sort: -score, -source_count, isbn]
    Exclude[Apply exclusions + knowledge_allowed]
    Fallback[Popularity fill if needed]
    Out[{items, scenario, strategy, diagnostics}]
    Req --> Facts --> Route --> Gen
    Gen --> CF & MF & CB & KB & Demo & Pop
    Route -.->|S5 only| KnowledgeAllowed
    CF & MF & CB & KB & Demo & Pop --> Fuse
    Fuse -.->|S5 filter| KnowledgeAllowed
    Fuse --> Rank --> Exclude --> Fallback --> Out
```



---\n

# Chapter 11 â€” End-to-End Recommendation Execution

## 11.1 Trace: State-Routed Recommendations (`POST /api/v1/users/me/recommendations`)

This is the primary personalized recommendation path used by the frontend `/recommend` page.

### Stage 1: Frontend event
**File:** `frontend/src/pages/Recommend.tsx`
- User clicks "Get My Recommendations" button.
- `load()` callback calls `api.myRecommendations(10)`.
- `api.ts`: `POST /api/v1/users/me/recommendations` with body `{"top_n": 10}`, bearer token in `Authorization` header.

### Stage 2: API request
**File:** `src/api/main.py` (route `my_recommendations`, ~L263-280)
- `my_recommendations(query: RoutedQuery, user=Depends(current_user), service=Depends(ready_service), accounts=Depends(ready_accounts))`
- `current_user` resolves the bearer token via `accounts.authenticate(token)` -> `store.session_user(token)`.
- Calls `accounts.recommend(user, service, query.top_n)`.

### Stage 3: Authentication
**File:** `src/api/accounts.py`
- `bearer_token(authorization)` extracts token from `Authorization: Bearer <token>` header; raises 401 `not_authenticated` if missing/invalid.
- `accounts.authenticate(token)` -> `store.session_user(token)` joins `sessions` + `users`, checks `expires_at > now`; returns user row or raises 401.

### Stage 4: User profile retrieval
- `accounts.recommend()` calls `accounts.detect_state(user, service)` to classify state.
- `detect_state`:
  - If `user.dataset_reader_id` is not None AND `_usable_reader(reader_id, service)` (reader has interactions matching served catalog ISBNs) -> `existing_dataset_reader`.
  - Else if `dataset_reader_id` is not None OR `store.has_activity(user.id)` (preferences/history/ratings) -> `returning_user`.
  - Else -> `new_user`.

### Stage 5: User rating history retrieval
- `accounts.recommend()` builds `excluded = [row["isbn"] for row in store.list_history(user.id)][:MAX_APP_EXCLUSIONS]` (max 200).

### Stage 6: User-state classification (same as Stage 4)
State determines routing branch.

### Stage 7: Algorithm selection
Branch by state:

**A) `existing_dataset_reader`:**
```python
result = service.recommend_hybrid(HybridQuery(
    user_id=user["dataset_reader_id"], exclude_isbns=excluded, top_n=top_n,
))
method = "hybrid"
```

**B) `returning_user` with preferences:**
```python
preferences = store.get_preferences(user.id)
result = service.recommend_knowledge(KnowledgeQueryBody(
    constraints=Constraints(author=author, title_contains=title),
    exclude_isbns=excluded, top_n=top_n,
))
method = "knowledge"
```

**C) `new_user` or returning without preferences:**
```python
result = service.recommend_hybrid(HybridQuery(exclude_isbns=excluded, top_n=top_n))
method = "cold_start"
```

### Stage 8: Individual recommender execution (inside service)

`service.recommend_hybrid(query)`:
1. Resolve saved age/location from `self._profile(query.user_id)` (demographic profile; accounts don't store demographics, so typically None).
2. Validate ISBNs in `history` and `exclude_isbns` against `self.isbns` (404 `unknown_isbn` if not in catalog).
3. Build `excluded = self.history.get(user_id, frozenset()) | set(query.exclude_isbns)` (dataset reader's training history + app exclusions).
4. Call `self.hybrid.recommend(HybridRequest(...))`.
5. `_check_output(items, final_exclusions)` validates every returned ISBN is in catalog, not excluded, and unique (RuntimeError -> 500 if violated).

Inside `HybridRecommender.recommend()`:
- Build `histories` = per-component user_history for user_id (CF, MF, demographic).
- Determine `user_known` (CF or MF knows the user).
- Build `history_map` from supplied history + training history.
- Compute `facts` and call `route_scenario(facts)`.
- Build `seen`/`excluded` set from history_map + request.seen_isbns + all component histories.
- Call `_generate(request, scenario, history_map, histories, excluded, pool)`.
- `_generate` runs per-scenario components (CF, MF, content, demographic, knowledge, popularity) and returns `merged` {isbn: [records]} + `statuses` + `knowledge_allowed`.
- `_fuse(merged, knowledge_allowed)` computes scores via RRF/Borda/weighted_score.
- Final ranking, fallback fill, output assembly.

### Stage 9: Hybrid fusion
Described in Chapter 10 (RRF default, weights normalized, per-source ranks).

### Stage 10: Final ranking
Sort by `(-score, -len(contributing), isbn)`; cap at `top_n`.

### Stage 11: API response
Returns `RoutedResults`:
```json
{
  "method": "hybrid" | "knowledge" | "cold_start",
  "state": "new_user" | "returning_user" | "existing_dataset_reader",
  "items": [{isbn, title, author, score, rank, contributing, explanation, fallback_level}, ...],
  "reason": null | "no_candidates"
}
```

### Stage 12: Frontend rendering
**File:** `frontend/src/pages/Recommend.tsx`
- `setResult(routed)`; `refreshProfile()` to update state.
- Renders `BookList` with `RecommendationCard` per item.
- `components.tsx.explanation(book)`: prefers content explanation, then popularity/collaborative/MF wording, falls back to `book.explanation`.
- Shows rank, title, author, ISBN, explanation.

## 11.2 Trace: Direct Hybrid Endpoint (`POST /api/v1/recommendations/hybrid`)

**File:** `src/api/main.py` (`hybrid`, ~L250-261) -> `service.recommend_hybrid(query)`.

Accepts request-level `user_id`, `age`, `location`, `query_isbn`, `history`, `constraints`, `exclude_isbns`, `top_n`. No authentication required. Returns `HybridResults`:
```json
{
  "items": [...],
  "scenario": "S1..S8",
  "strategy": "rrf",
  "reason": null | "no_candidates"
}
```

## 11.3 Trace: Knowledge-Based Endpoint (`POST /api/v1/recommendations/knowledge-based`)

**File:** `src/api/main.py` (`knowledge`, ~L238-247) -> `service.recommend_knowledge(query)`.

Accepts `constraints`, optional `user_id`, `exclude_isbns`, `top_n`. Validates user exists (404 `unknown_user`). Returns `KnowledgeResults`.

## 11.4 Trace: Rating Prediction (`POST /api/v1/predictions/rating`)

**File:** `src/api/main.py` (`rating`, ~L263) -> `service.predict_rating(query)`.

Requires `user_id`, `isbn`. Validates user (404) and ISBN (404 `unknown_isbn`). Calls `rating_model.predict_rating(user_id, isbn)` (explicit MF). Returns `RatingResult`:
```json
{"user_id": ..., "isbn": ..., "rating": 6.54, "model": "explicit_matrix_factorization"}
```
Returns 404 `rating_unavailable` if model cannot score the pair; 503 `prediction_disabled` if MF disabled.

## 11.5 Trace: Rating Submission (`POST /api/v1/users/me/ratings`)

**File:** `src/api/main.py` (`add_rating`, ~L249-261) -> `accounts.save_rating(user, isbn, rating, service)`.

1. Validate ISBN in catalog (404).
2. `store.save_rating(user_id, isbn, rating)` â€” INSERT/ON CONFLICT into `ratings` table (1â€“10 constraint).
3. `store.add_history(user_id, isbn)` â€” INSERT OR IGNORE into `history` (rated book marked as read).
4. Return `RatingEntry` {isbn, title, author, rating, created_at}.

**Important:** The submitted rating is persisted but does NOT retrain the MF/CF/hybrid models (models are fit once at startup). It only affects future recommendations via history exclusion.

## 11.6 Sequence Diagram (text)

```
User -> Frontend: click "Get Recommendations"
Frontend -> Axios: POST /api/v1/users/me/recommendations {top_n:10} + Bearer
Axios -> Nginx: forward to backend:8000
Nginx -> FastAPI: same route
FastAPI -> current_user: authenticate token (store.session_user)
FastAPI -> accounts.recommend: route by state
accounts -> detect_state: existing_dataset_reader / returning_user / new_user
accounts -> service.recommend_hybrid OR service.recommend_knowledge
service -> hybrid.recommend(HybridRequest)
hybrid -> route_scenario(facts) -> S1..S8
hybrid -> _generate: CF/MF/content/knowledge/demographic/popularity
hybrid -> _fuse: RRF/Borda/weighted_score
hybrid -> rank + fallback + exclusions
hybrid -> service: {items, scenario, strategy}
service -> _check_output: validate ISBNs
service -> FastAPI: RoutedResults
FastAPI -> Nginx: 200 JSON
Nginx -> Frontend: 200 JSON
Frontend -> User: render BookList cards
```

## 11.7 Example Request/Response Payloads

**Request (routed, existing user):**
```
POST /api/v1/users/me/recommendations
Authorization: Bearer <token>
Body: {"top_n": 10}
```

**Response:**
```json
{
  "method": "hybrid",
  "state": "existing_dataset_reader",
  "items": [
    {
      "isbn": "0002005018",
      "title": "Some Book Title",
      "author": "Some Author",
      "score": 0.010840,
      "rank": 1,
      "contributing": [
        {"source": "collaborative", "rank": 1, "score": 8.5, "explanation": "Predicted rating 8.50..."},
        {"source": "matrix_factorization", "rank": 2, "score": 0.005405, "explanation": "Matrix-factorization prediction 7.46..."}
      ],
      "explanation": "Fused by rrf (score 0.010840) from collaborative rank 1, matrix_factorization rank 2. ...",
      "fallback_level": null
    }
  ],
  "reason": null
}
```

**Request (knowledge-based):**
```
POST /api/v1/recommendations/knowledge-based
Body: {"constraints": {"author": "Agatha Christie", "year_to": 2000}, "top_n": 5}
```

**Response:**
```json
{
  "items": [
    {
      "isbn": "0001",
      "title": "Murder on the Orient Express",
      "author": "Agatha Christie",
      "publisher": "Some Publisher",
      "publication_year": 1934,
      "preference_score": 0,
      "matched_constraints": ["author", "latest year"],
      "matched_preferences": []
    }
  ],
  "reason": null
}
```

**Request (rating prediction):**
```
POST /api/v1/predictions/rating
Body: {"user_id": 8, "isbn": "0002005018"}
```

**Response:**
```json
{"user_id": 8, "isbn": "0002005018", "rating": 6.536913670925195, "model": "explicit_matrix_factorization"}
```



---\n

# Chapter 12 â€” Backend and API

## 12.1 FastAPI Application Initialization

**File:** `src/api/main.py`

`create_app(settings=None, *, loader=RecommendationService.load) -> FastAPI`:
- Creates a FastAPI app with title "Book-Crossing Recommendation API", version "1.0.0".
- Lifespan: on startup, resolves settings, creates `UserStore(database_path)`, creates `AccountService(store)`, loads `RecommendationService` via `run_in_threadpool(loader, config)`; stores all on `app.state`. On shutdown, clears state and closes store.
- CORS middleware: `allow_origins` from `Settings.cors_origins` (defaults to Vite origins), methods GET/POST/OPTIONS, header Content-Type.
- Exception handlers: `ServiceError` -> JSON error; `RequestValidationError` -> 422; `Exception` -> 500 sanitized.

`app = create_app()` at module import.

## 12.2 Application Lifecycle (lifespan)

```python
@asynccontextmanager
async def lifespan(app):
    app.state.service = None
    app.state.accounts = None
    store = None
    try:
        config = settings if settings is not None else Settings.from_environment()
        store = UserStore(config.database_path)
        app.state.accounts = AccountService(store)
        app.state.service = await run_in_threadpool(loader, config)
    except Exception:
        logger.exception("Recommendation service startup failed.")
    try:
        yield
    finally:
        app.state.service = None
        app.state.accounts = None
        if store is not None:
            store.close()
```

Startup fits all models (~90s on real data); `/health/ready` returns 503 until complete.

## 12.3 API Routing Table

| Method | Endpoint | Auth | Purpose | Responsible function |
|--------|----------|------|---------|---------------------|
| GET | /health | No | Process liveness | `liveness` |
| GET | /health/ready | No | Model readiness | `readiness` |
| POST | /api/v1/auth/register | No | Register account | `register` |
| POST | /api/v1/auth/login | No | Start session | `login` |
| POST | /api/v1/auth/logout | Yes (Bearer) | End session | `logout` |
| GET | /api/v1/auth/me | Yes | Account profile | `me` |
| PUT | /api/v1/users/me/preferences | Yes | Save cold-start preferences | `save_preferences` |
| POST | /api/v1/users/me/reader-link | Yes | Link dataset reader ID | `link_reader` |
| POST | /api/v1/users/me/history | Yes | Mark book as read | `add_history` |
| POST | /api/v1/users/me/ratings | Yes | Submit 1â€“10 rating | `add_rating` |
| POST | /api/v1/users/me/recommendations | Yes | State-routed recommendations | `my_recommendations` |
| POST | /api/v1/recommendations/hybrid | No | Direct hybrid recommendations | `hybrid` |
| POST | /api/v1/recommendations/knowledge-based | No | Knowledge-based recommendations | `knowledge` |
| POST | /api/v1/predictions/rating | No | MF rating prediction | `rating` |
| GET | /api/v1/system/info | No | Loaded models + counts | `system_info` |

OpenAPI documents 15 paths. `/docs` (Swagger UI) and `/openapi.json` available on backend port.

## 12.4 Request Validation

Pydantic v2 schemas in `src/api/schemas.py`:
- `Input` base: `ConfigDict(extra="forbid")` â€” unknown fields rejected.
- `UserID`: int, ge=1.
- `ISBN`: strict string, min 1, max 128, nonblank validator.
- `Rating`: float, ge=1, le=10 (for prediction query); `AppRatingRequest.rating`: int, ge=1, le=10.
- `TopN`: int, ge=1, le=50.
- `Constraints`: author/publisher/title_contains (Text), year_from/year_to (Year 1450â€“2026), preferred_authors/publishers lists; model_validator ensures at least one constraint/preference and year_from <= year_to.
- `HybridQuery`: user_id, age (5â€“100), location, query_isbn, history (dict ISBN->Rating), exclude_isbns, constraints, top_n; validator: cannot combine query_isbn and constraints.
- `KnowledgeQueryBody`: constraints (required), user_id, exclude_isbns, top_n.
- `RatingQuery`: user_id, isbn.
- `RegisterRequest`: full_name (2â€“100), email (validated pattern), password (8â€“128).
- `LoginRequest`: email, password (1â€“128).
- `PreferencesRequest`: author/title_contains (blankable).
- `ReaderLinkRequest`: reader_id (UserID).
- `HistoryRequest`: isbn.
- `AppRatingRequest`: isbn, rating (int 1â€“10).
- `RoutedQuery`: top_n.

`bearer_token` dependency: extracts `Authorization: Bearer <token>`, raises 401 `not_authenticated` if missing/invalid.

## 12.5 Response Schemas

- `AuthResult`: {token, user: AccountUser}
- `AccountUser`: {id, full_name, email, registered_at}
- `AccountProfile`: {user, state, dataset_reader_id, preferences, history, ratings}
- `HistoryEntry`: {isbn, title, author, added_at, rating, source}
- `RatingEntry`: {isbn, title, author, rating, created_at}
- `HybridBook`: {isbn, title, author, score, rank, contributing, explanation, fallback_level}
- `Contribution`: {source, rank, score, explanation}
- `HybridResults`: {items: [HybridBook], scenario, reason}
- `KnowledgeBook`: {isbn, title, author, publisher, publication_year, preference_score, matched_constraints, matched_preferences}
- `KnowledgeResults`: {items: [KnowledgeBook], reason}
- `RatingResult`: {user_id, isbn, rating, model}
- `SystemInfo`: {catalog_size, registered_users, observed_interactions, models, rating_prediction, hybrid_strategy}
- `RoutedResults`: {method, state, items, reason}
- `ErrorResponse`: {error: {code, message}}

## 12.6 Authentication

- Registration: `POST /api/v1/auth/register` -> `store.create_user` (PBKDF2 hash) -> `store.create_session` (token digest) -> returns `{token, user}`. 409 `email_taken` on duplicate (case-insensitive).
- Login: `POST /api/v1/auth/login` -> `verify_password` (constant-time `hmac.compare_digest`) -> `create_session` -> `{token, user}`. 401 `invalid_credentials`.
- Logout: `POST /api/v1/auth/logout` -> `store.revoke_session(token)`. 401 if invalid.
- `GET /api/v1/auth/me` -> `accounts.profile(user, service)` -> full profile with state, preferences, history, ratings.
- Bearer token stored in frontend `localStorage`; 401 interceptor clears token and redirects to `/login`.

## 12.7 Password Handling

**File:** `src/api/store.py`
- `PASSWORD_SCHEME = "pbkdf2_sha256"`, `PASSWORD_ITERATIONS = 150_000`.
- `hash_password(password)`: 16-byte random salt, `hashlib.pbkdf2_hmac("sha256", ...)`, returns `pbkdf2_sha256$<iterations>$<salt_hex>$<digest_hex>`.
- `verify_password(password, stored)`: constant-time comparison via `hmac.compare_digest`.
- Plaintext password never stored or logged.

## 12.8 User Profiles, Preferences, Ratings, History

- Profile: `GET /auth/me` returns state, dataset_reader_id, preferences, history (app + bookcrossing sources), ratings.
- Preferences: `PUT /users/me/preferences` {author, title_contains}; stored in `preferences` table; used for knowledge-based routing.
- Reader link: `POST /users/me/reader-link` {reader_id}; verified against `service.profiles` and `service.history` (must have catalog interactions); 404/409 on failures.
- History: `POST /users/me/history` {isbn}; `INSERT OR IGNORE` into `history`.
- Ratings: `POST /users/me/ratings` {isbn, rating}; `INSERT/ON CONFLICT` into `ratings` (CHECK rating BETWEEN 1 AND 10); also adds to history.

## 12.9 Error Handling

- `ServiceError(status, code, message)` raised by service/accounts; mapped to `{"error": {"code": code, "message": message}}` with the given status.
- Common codes: `not_authenticated` (401), `email_taken` (409), `invalid_credentials` (401), `unknown_user` (404), `unknown_isbn` (404), `unknown_reader` (404), `unusable_reader` (409), `reader_linked` (409), `invalid_request` (422), `not_ready` (503), `prediction_disabled` (503), `rating_unavailable` (404), `internal_error` (500).
- Validation errors -> 422 `invalid_request`.
- Unexpected exceptions -> 500 `internal_error` (sanitized, logged server-side).

## 12.10 Configuration

**File:** `src/api/config.py`
- `Settings` (frozen dataclass): `processed_dir`, `enable_rating_model` (default True), `cors_origins` (default Vite origins), `database_path` (default `data/bookwise.db`).
- `Settings.from_environment()`: reads `BOOK_CROSSING_PROCESSED_DIR`, `BOOK_CROSSING_ENABLE_MF` (0/1), `BOOK_CROSSING_ACCOUNT_DB`, `BOOK_CORS_ORIGINS`. Validates origin format (http(s), no trailing slash).

## 12.11 Model Initialization and Serving

`RecommendationService.load(settings)` -> `cls(*load_processed(settings.processed_dir), enable_rating_model=...)`.
- Loads books, users, ratings from processed CSVs via `demographic.load_processed()`.
- Builds user profiles, interaction history, explicit matched ratings.
- Constructs `CollaborativeRecommender`, fits `ExplicitMatrixFactorization` (if enabled), builds `KnowledgeBasedRecommender`, `ContentBasedRecommender`, `DemographicRecommender`, wraps in `HybridRecommender`.
- Models are reused across requests (read-only snapshots); no refit per request.
- `service.info()` returns catalog size, user count, interaction count, model list, rating_prediction flag, hybrid_strategy.

## 12.12 Mermaid: Backend request lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant N as Nginx (/api proxy)
    participant F as FastAPI (main.py)
    participant D as Dependency (current_user/ready_service)
    participant A as AccountService
    participant S as RecommendationService
    participant H as HybridRecommender
    participant St as UserStore (SQLite)
    C->>N: HTTP request + Bearer
    N->>F: forward route
    F->>D: resolve dependencies
    D->>St: session lookup / store ready
    D-->>F: user / service
    F->>A or S: business logic
    A->>St: CRUD (users/sessions/prefs/history/ratings)
    S->>H: recommend / predict
    H-->>S: items / rating
    S-->>F: validated response
    F-->>N: JSON
    N-->>C: JSON
```



---\n

# Chapter 13 â€” Database and Persistence

## 13.1 Database Technology

**Technology:** SQLite (via Python `sqlite3` standard library).

**File:** `src/api/store.py` â€” `UserStore` class.

**Connection:** `sqlite3.connect(str(path), check_same_thread=False)` with `row_factory = sqlite3.Row`; protected by `threading.RLock` (`self._lock`) for thread safety.

**Default path:** `data/bookwise.db` (local) or `/var/lib/bookwise/bookwise.db` (Docker, on `bookwise-data` volume).

**Initialization:** `UserStore.__init__` executes `SCHEMA` (CREATE TABLE IF NOT EXISTS for all 5 tables) and sweeps expired sessions (`DELETE FROM sessions WHERE expires_at <= now`).

**Close:** `store.close()` called in FastAPI lifespan `finally` block.

## 13.2 Schema (SCHEMA constant)

```sql
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    dataset_reader_id INTEGER
);
CREATE TABLE IF NOT EXISTS sessions (
    token_digest TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS preferences (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    author TEXT,
    title_contains TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS history (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    isbn TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (user_id, isbn)
);
CREATE TABLE IF NOT EXISTS ratings (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    isbn TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 10),
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, isbn)
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
```

**Note:** The `ratings` CHECK constraint enforces 1â€“10, not 1â€“5. This is the rating-scale mismatch (see Chapter 20).

## 13.3 Tables and Stored Entities

| Table | Primary Key | Entities stored |
|-------|-------------|-----------------|
| `users` | id | Application accounts (full_name, email, password_hash, created_at, dataset_reader_id) |
| `sessions` | token_digest | Sessions (SHA-256 digest of token, user_id FK, created_at, expires_at) |
| `preferences` | user_id | Cold-start preferences (author, title_contains, updated_at) |
| `history` | (user_id, isbn) | Reading history (user_id FK, isbn, added_at) |
| `ratings` | (user_id, isbn) | Submitted ratings (user_id FK, isbn, rating 1â€“10, created_at) |

**Relationships:** `sessions.user_id`, `preferences.user_id`, `history.user_id`, `ratings.user_id` all reference `users.id` with `ON DELETE CASCADE`. `dataset_reader_id` on users is a loose reference to a Book-Crossing reader ID (not FK to dataset, which is not in SQLite).

## 13.4 Data Validation

- Email: normalized (strip, lowercase), unique constraint.
- Password: PBKDF2-HMAC-SHA256 hash stored (never plaintext).
- Session token: 256-bit `secrets.token_urlsafe(32)`, stored as SHA-256 digest, 30-day expiry.
- Rating: `CHECK (rating BETWEEN 1 AND 10)` at SQL level; `AppRatingRequest.rating` int 1â€“10 at schema level.
- ISBN: validated against catalog before writing (404 `unknown_isbn` if not in `service.isbns`).

## 13.5 Persistence Mechanism (CRUD)

**Accounts:** `create_user`, `user_by_id`, `user_by_email`.
**Sessions:** `create_session` (returns token), `session_user` (validates expiry), `revoke_session`.
**Preferences:** `set_preferences` (upsert via ON CONFLICT), `get_preferences`.
**History:** `add_history` (INSERT OR IGNORE), `list_history` (ordered by added_at DESC).
**Ratings:** `save_rating` (INSERT/ON CONFLICT update), `list_ratings` (ordered by created_at DESC).
**Reader linking:** `set_dataset_reader`, `dataset_reader_owner` (checks if reader already linked to another account).
**Utility:** `has_activity(user_id)` (true if any row in preferences/history/ratings), `transaction()` context manager.

## 13.6 How Submitted Ratings Are Stored

`POST /api/v1/users/me/ratings` -> `accounts.save_rating`:
1. `store.save_rating(user_id, isbn, rating)` â€” inserts or replaces the rating row.
2. `store.add_history(user_id, isbn)` â€” marks the book as read (INSERT OR IGNORE).
3. Returns `RatingEntry` with title/author looked up from catalog.

## 13.7 Rating Persistence vs. Model Retraining

**Important distinction:**
- Submitted ratings **are persisted** to SQLite (`ratings` table) and used to exclude already-read books from future recommendations.
- Submitted ratings do **NOT** retrain the CF/MF/hybrid models. Models are fitted once at backend startup from the processed CSV (`ratings_clean.csv`) and held in memory as a read-only snapshot.
- The rating-prediction endpoint (`/predictions/rating`) speaks only for dataset readers (via the fitted MF model), not for application accounts' submitted ratings.

## 13.8 Entity Relationship Diagram (text/mermaid)

```mermaid
erDiagram
    users ||--o{ sessions : owns
    users ||--| preferences : has
    users ||--o{ history : records
    users ||--o{ ratings : submits
    users {
        int id PK
        string full_name
        string email UK
        string password_hash
        datetime created_at
        int dataset_reader_id
    }
    sessions {
        string token_digest PK
        int user_id FK
        datetime created_at
        datetime expires_at
    }
    preferences {
        int user_id PK FK
        string author
        string title_contains
        datetime updated_at
    }
    history {
        int user_id FK
        string isbn
        datetime added_at
        PK(user_id, isbn)
    }
    ratings {
        int user_id FK
        string isbn
        int rating CHECK 1-10
        datetime created_at
        PK(user_id, isbn)
    }
```

## 13.9 Data Retrieval and Updates

- Retrieval: `list_history`, `list_ratings`, `get_preferences`, `profile()` (aggregates history + ratings + catalog titles/authors).
- Updates: `save_rating`, `set_preferences`, `set_dataset_reader`, `create_user`, `create_session`.
- Expiry sweep at startup removes expired sessions.
- No migration/versioning system beyond the `CREATE TABLE IF NOT EXISTS` schema script.

## 13.10 Limitations

- Single local SQLite file; no client-server RDBMS.
- No password-reset, email verification, rate limiting, or account-deletion flow.
- Sessions are bearer tokens in browser `localStorage` (not HttpOnly cookies) â€” acceptable for a local academic demo, not production.
- Dataset histories carry no timestamps; linked reader entries ordered by ISBN, capped at 50 rows, labeled "Added earlier".
- Account DB is separate from dataset CSVs (Docker volume `bookwise-data` at `/var/lib/bookwise`, never mounted over `/app/data`).



---\n

# Chapter 14 â€” Frontend

## 14.1 Frontend Architecture

**Stack:** React 19, TypeScript, Vite 7, Tailwind CSS v4, React Router DOM 7, Axios 1.13.

**File:** `frontend/vite.config.ts`
- Plugins: `@vitejs/plugin-react`, `@tailwindcss/vite`.
- Dev server: host 127.0.0.1, strictPort, proxies `/api/v1` and `/health` to `http://127.0.0.1:8000` (override via `BOOK_API_PROXY_TARGET` env var).
- Build: `tsc --noEmit && vite build` emits to `dist/`.

**File:** `frontend/package.json`
- Dependencies: axios, react, react-dom, react-router-dom.
- Dev deps: @playwright/test, @tailwindcss/vite, @types/node, @types/react, @types/react-dom, @vitejs/plugin-react, tailwindcss, typescript, vite.
- Scripts: `dev`, `typecheck`, `build`, `preview`, `test:e2e`.

## 14.2 Routing

**File:** `frontend/src/App.tsx`
- `BrowserRouter` with `Routes`:
  - `/` -> `Landing` (public)
  - `/login`, `/signup` -> inside `PublicOnlyRoute` (redirect to `/dashboard` if signed in)
  - `/dashboard`, `/onboarding`, `/recommend`, `/history`, `/profile` -> inside `ProtectedRoute` (redirect to `/login` if not signed in)
  - `*` -> `Navigate to="/"`

**File:** `frontend/src/auth.tsx`
- `AuthContext`: `user`, `profile`, `bootstrapping`, `busy`, `error`, `signIn`, `signUp`, `signOut`, `refreshProfile`, `setProfile`, `clearError`.
- Token bootstrap: on mount, if `localStorage` has token, call `api.me()` to restore profile.
- `setUnauthorizedHandler`: on 401 `not_authenticated`, clears token/user/profile and navigates to `/login`.
- `ProtectedRoute` / `PublicOnlyRoute`: render `BootNotice` while bootstrapping, then route or redirect.
- API client `api.ts`: axios instance with baseURL `VITE_API_BASE_URL || '/'`, request interceptor adds `Authorization: Bearer <token>`, response interceptor handles 401.

## 14.3 Page-by-Page Breakdown

### Landing (`frontend/src/pages/Landing.tsx`)
- Public. Shows `user` state; if signed in, redirects to `/dashboard`.
- Hero: "Find your next great read", feature bullets, "Create Account" / "Sign In" links.

### Login (`frontend/src/pages/Login.tsx`)
- Public. Form: email (type=email), password (type=password).
- Calls `api.signIn(email, password)`; on success redirects to `/dashboard`.
- Validation: both fields required.

### Signup (`frontend/src/pages/Signup.tsx`)
- Public. Form: full_name (min 2), email, password (min 8).
- Calls `api.signUp(fullName, email, password)`; on success navigates to `/onboarding`.
- Validation: name length, email present, password >= 8 chars.

### Dashboard (`frontend/src/pages/Dashboard.tsx`)
- Protected. Shows `stateCopy(profile?.state)` title/text.
- Cards: "Get My Recommendations" (`/recommend`), "My Reading History" (`/history`), "My Profile" (`/profile`).
- New users see a link to `/onboarding`.

### Onboarding (`frontend/src/pages/Onboarding.tsx`)
- Protected. Form: favourite author (optional), title you enjoyed (optional).
- `submit()`: calls `api.savePreferences({author, title_contains})`, `refreshProfile()`, then `api.myRecommendations(10)`.
- At least one of author/title required (validation).
- Displays `BookList` of results.

### Recommend (`frontend/src/pages/Recommend.tsx`)
- Protected. Calls `api.myRecommendations(10)` on mount (if not new_user) and on refresh button.
- New users are redirected to `/onboarding`.
- Renders method copy ("Picked from books like...", "Based on the preferences you saved", "Popular with readers right now").
- Renders `BookList` or empty state.

### History (`frontend/src/pages/History.tsx`)
- Protected. Form: ISBN input (required), rating select (optional, 10 down to 1, label "value / 10").
- `submit()`: if rating given, calls `api.addRating({isbn, rating})`; else `api.addHistory(isbn)`.
- `refreshProfile()` after save.
- Lists history entries with title, author, date, rating badge ("X / 10"), source label ("A from your linked reading history" for bookcrossing entries).
- **Note:** Rating UI is 1â€“10, not 1â€“5 (requirement mismatch, see Chapter 20).

### Profile (`frontend/src/pages/Profile.tsx`)
- Protected. Sections: account details (name, email, member since, status, reading history linked/not), preferences (edit via `/onboarding`), reader linking form (reader_id input, calls `api.linkReader`), ratings submitted list, rating prediction form (ISBN input, calls `api.rating({user_id: dataset_reader_id, isbn})`, shows "X.XX / 10 Model prediction"), sign-out button.
- Rating prediction only available if `dataset_reader_id` is linked.

## 14.4 Reusable Components (`frontend/src/components.tsx`)

- `Shell({children})`: header with brand, BackendStatus pill, user name, sign-out button; main content area.
- `BackendStatus`: polls `api.ready()` every 8s; shows Connected/Checking/Offline pill with Retry button.
- `BookList({books})`: ordered list of `RecommendationCard`.
- `RecommendationCard({book, position})`: rank badge, title, author, explanation, ISBN.
- `ErrorNote({message})`: error paragraph (role="alert").
- `stateCopy(state)`: maps `user_state` to friendly title/text.
- `explanation(book)`: derives human-readable reason from `matched_constraints`, `contributing` sources, `fallback_level`, or `book.explanation`.

## 14.5 State Management

- Auth state: `AuthContext` (React context) â€” token, user, profile, bootstrapping, busy, error.
- Form state: local `useState` per page.
- Results state: local `useState` in Recommend/Onboarding pages.
- No external state library (Redux/Zustand) used.

## 14.6 Frontend-to-Backend Integration

All API calls go through `api.ts` typed functions:
- `api.ready(signal)` -> GET /health/ready
- `api.register(payload)` -> POST /auth/register
- `api.login(payload)` -> POST /auth/login
- `api.logout()` -> POST /auth/logout
- `api.me()` -> GET /auth/me
- `api.savePreferences(payload)` -> PUT /users/me/preferences
- `api.linkReader(readerId)` -> POST /users/me/reader-link
- `api.addHistory(isbn)` -> POST /users/me/history
- `api.addRating(payload)` -> POST /users/me/ratings
- `api.myRecommendations(topN)` -> POST /users/me/recommendations
- `api.hybrid(payload)` -> POST /recommendations/hybrid
- `api.knowledge(payload)` -> POST /recommendations/knowledge-based
- `api.rating(payload)` -> POST /predictions/rating

Base URL is same-origin (`/`), so in production Nginx proxies to backend; no CORS needed.

## 14.7 Loading and Error States

- `busy` flags on forms during submission.
- `bootstrapping` shows "Loading..." while auth state initializes.
- `ErrorNote` renders validation or API error messages.
- `errorMessage(error)` maps known error codes to user-friendly strings (`email_taken`, `invalid_credentials`, `not_authenticated`, `unknown_user`, `unknown_isbn`, `unknown_reader`, `unusable_reader`, `reader_linked`, `rating_unavailable`, `prediction_disabled`, `invalid_request`, `not_ready`, default).

## 14.8 Styling

- Tailwind CSS v4 via `@tailwindcss/vite` Vite plugin.
- `frontend/style.css`: Tailwind directives (`@import "tailwindcss"`) and base styles.
- Design: white/light background, dark navy primary, one subtle accent, responsive layouts, friendly copy.

## 14.9 Screenshots

**Not available.** The frontend could not be executed in this audit environment (Node dependencies not installed, backend cannot start without missing processed CSV files). Per documentation principles, no screenshots are fabricated.



---\n

# Chapter 15 â€” Evaluation and Metrics

## 15.1 Evaluation Implementation

**File:** `src/evaluation/comparison.py`

**Main functions:**
- `ranking_metrics(rankings, targets, catalog_size, k=10)`: Precision@K, Recall@K, NDCG@K, MAP@K, catalog coverage, request coverage, mean count.
- `rating_metrics(heldout, cf, factorizer, mean)`: RMSE/MAE for Training mean, Item CF, Explicit MF; available-pair and shared-pair.
- `run_warm(books, matched, content, sample=240)`: warm explicit + implicit track comparison.
- `run_cold_users(books, users, matched, content, sample=240)`: cold-reader comparison.

## 15.2 Evaluation Methodology

**Warm tracks (explicit + implicit):**
- Per-reader split with seed 42, 20% holdout, min_train=2.
- Train/test never share a (User-ID, ISBN) pair (`split_interactions`).
- Learned statistics use only training rows.
- Eligible readers: >=5 interactions in track signal + nonempty relevant holdout.
- 240 sampled from eligible pool (fixed seed).
- Explicit relevance: held-out rating >= 7. Implicit relevance: held-out touch.
- Candidate universe: catalog minus training history.

**Cold-reader track:**
- User-disjoint split (`split_users`, seed 42): train users vs held-out users with no interaction overlap.
- Train on 297,590 catalog-matched explicit ratings.
- 240 cold readers sampled from those with >=1 relevant holdout book.
- Profile inputs only (age, location); no reader history.

**Data leakage controls:**
- Held-out rows never enter support counts, similarities, factors, or popularity.
- CF `has_interaction()` and MF `has()` support leakage checks.
- Validation frame drives early stopping only; test set never influences training/hyperparameters.

## 15.3 Metric Formulas and Implementation

### Precision@K
**Formula:** `precision = (number of relevant items in top-K) / K`

**Implementation** (`ranking_metrics`):
```python
hits = [isbn in relevant for isbn in ranking]  # ranking length <= k
precision = sum(hits) / k
```
Divides by fixed K (not by number returned).

### Recall@K
**Formula:** `recall = (number of relevant items in top-K) / (total relevant items for user)`

**Implementation:**
```python
recall = sum(hits) / len(relevant)
```
Divides by number of distinct relevant ISBNs.

### NDCG@K
**Formula:**
```
DCG = sum(hit_i / log2(i + 2)) for i in 0..K-1
IDCG = sum(1 / log2(i + 2)) for i in 0..min(K, |relevant|)-1
ndcg = DCG / IDCG
```

**Implementation:**
```python
dcg = sum(hit / log2(position + 2) for position, hit in enumerate(hits))
ideal = sum(1 / log2(position + 2) for position in range(min(k, len(relevant))))
ndcg = dcg / ideal
```

### MAP@K
**Formula:** mean of precision at each relevant position, normalized by min(K, |relevant|).

**Implementation:**
```python
average_precision = sum(sum(hits[:i+1]) / (i+1) for i, hit in enumerate(hits) if hit) / min(k, len(relevant))
```

### RMSE
**Formula:** `rmse = sqrt(mean((predicted - actual)^2))`

**Implementation** (`rating_metrics`):
```python
errors = predicted[selection] - actual[selection]
rmse = sqrt(mean(errors**2))
```

### MAE
**Formula:** `mae = mean(|predicted - actual|)`

**Implementation:**
```python
mae = mean(abs(errors))
```

## 15.4 Additional Metrics

- **MAP@K** (Mean Average Precision) â€” computed in `ranking_metrics` in addition to the five assignment-recommended metrics.
- **Catalog coverage** â€” distinct returned ISBNs / catalog size.
- **Request coverage** â€” proportion of requests with at least one result.
- **Mean count** â€” average number of items returned per request.

## 15.5 Worked Numerical Example (Precision/Recall/NDCG@K)

Suppose K=3, user has relevant items {B, D, F}. Recommended ranking: [A, B, C].

- hits = [False, True, False] (A not relevant, B relevant, C not relevant)
- Precision@3 = 1 hit / 3 = 0.333
- Recall@3 = 1 hit / 3 relevant = 0.333
- DCG = 0/log2(2) + 1/log2(3) + 0/log2(4) = 0 + 0.631 + 0 = 0.631
- IDCG (3 relevant, K=3) = 1/log2(2) + 1/log2(3) + 1/log2(4) = 1 + 0.631 + 0.5 = 2.131
- NDCG@3 = 0.631 / 2.131 = 0.296

**Code verification:** `tests/test_comparison.py` checks `ranking_metrics([["hit"], []], [{"hit","miss"}, {"other"}], 10, k=2)`:
- precision = 0.25, recall = 0.25, ndcg â‰ˆ 0.3066, map = 0.25.

## 15.6 Evaluation Results (from reports, not re-verified here)

Results documented in `reports/09_evaluation_comparison.md`. **These could not be re-executed** because processed CSV files are missing from this workspace.

**Warm explicit (240 users):**
| Method | P@10 | R@10 | NDCG@10 | MAP@10 |
|--------|------|------|---------|--------|
| Popularity | 0.002917 | 0.008036 | 0.004606 | 0.001657 |
| Content | 0.009167 | 0.036448 | 0.023126 | 0.012497 |
| Item CF | 0.001250 | 0.003504 | 0.003565 | 0.002153 |
| Matrix factorization | 0.000000 | 0.000000 | 0.000000 | 0.000000 |
| Hybrid RRF | 0.006250 | 0.024423 | 0.013334 | 0.006119 |

**Warm implicit (240 users):**
| Method | P@10 | R@10 | NDCG@10 | MAP@10 |
|--------|------|------|---------|--------|
| Popularity | 0.008750 | 0.013999 | 0.013690 | 0.005735 |
| Content | 0.011250 | 0.033257 | 0.025266 | 0.014933 |
| Item CF | 0.017917 | 0.026934 | 0.029038 | 0.014287 |
| Matrix factorization | 0.008333 | 0.012651 | 0.012471 | 0.005285 |
| Hybrid RRF | 0.017500 | 0.037205 | 0.034451 | 0.018947 |

**Cold readers (240 users):**
| Method | P@10 | R@10 | NDCG@10 | MAP@10 |
|--------|------|------|---------|--------|
| Popularity | 0.003333 | 0.011852 | 0.009227 | 0.005975 |
| Demographic | 0.002500 | 0.003535 | 0.002731 | 0.000902 |
| Hybrid RRF | 0.002083 | 0.005332 | 0.003738 | 0.001588 |

**Rating prediction (900 shared pairs, explicit):**
| Method | Available RMSE | Available MAE | Shared RMSE | Shared MAE |
|--------|---------------|---------------|-------------|------------|
| Training mean | 1.76578 | 1.45827 | 1.76578 | 1.45827 |
| Item CF | 1.69982 | 1.21164 | 1.69982 | 1.21164 |
| Explicit MF | 1.57468 | 1.22503 | 1.47114 | 1.14663 |

**Caveat:** These numbers are from project reports and were not independently re-computed in this audit. They are described as point estimates from a single seed and sample; no confidence intervals.

## 15.7 Strengths and Limitations of Evaluation

**Strengths:**
- All five assignment-recommended metrics implemented (P@K, R@K, NDCG@K, RMSE, MAE) plus MAP.
- User-disjoint splits prevent leakage.
- Paired comparison (same readers, relevance sets, exclusions for each method).
- Cold-start evaluated separately.

**Limitations:**
- Single seed (42) and single split; no confidence intervals or significance testing.
- Partial judgments: unobserved items treated as non-relevant (may favor popular items).
- No intra-list diversity, novelty, or bootstrap uncertainty.
- Cold-item relevance and knowledge-request relevance not directly benchmarked.
- Cannot reproduce here (missing processed CSVs).

## 15.8 Connection to Hybrid

Hybrid RRF is evaluated as one of the compared methods in both warm tracks and the cold-reader track, using the engine's operational configuration (including popularity fill).



---\n

# Chapter 16 â€” Testing

## 16.1 Test Framework

- **Framework:** Python `unittest` (standard library).
- **Runner:** `python -m unittest discover -s tests -v`.
- **HTTP testing:** `fastapi.testclient.TestClient` for backend contract tests; `httpx` for live Docker verification.
- **Verification result (this audit session):** `Ran 161 tests in 3.990s, OK` â€” all tests passed.

## 16.2 Test Files and Coverage

| File | Focus |
|------|-------|
| `tests/test_demographic.py` | Demographic grouping, scoring, fallback, leakage controls. |
| `tests/test_knowledge_based.py` | Constraints, preferences, missing metadata, result order. |
| `tests/test_content_based.py` | Content similarity, history profile, cold-start. |
| `tests/test_collaborative.py` | Item-based CF explicit/implicit. |
| `tests/test_matrix_factorization.py` | MF fit/predict/save-load/determinism/signal separation. |
| `tests/test_hybrid.py` | Hybrid routing, fusion, constraints, fallbacks, serving reliability. |
| `tests/test_comparison.py` | Ranking metric denominators, empty results. |
| `tests/test_backend.py` | FastAPI HTTP contracts against real fitted recommenders (fixture data). |
| `tests/test_accounts.py` | Registration, sessions, state detection, cold-start routing, persistence. |
| `tests/run_auth_smoke.py` | Live auth smoke against running Uvicorn + real dataset. |
| `tests/run_backend_smoke.py` | Live backend smoke over loopback. |
| `tests/run_data_audit.py` | Strict CSV checks + fresh-kernel validation of Phases 01â€“09. |
| `tests/run_docker_verification.py` | End-to-end checks against running Docker stack. |
| `tests/run_popularity_benchmark.py` | Popularity benchmark on frozen holdout. |

## 16.3 Key Test Categories

### 16.3.1 Recommendation algorithm tests
- `test_matrix_factorization.py`: fit determinism, prediction formula match, save/load round-trip, unknown reader fallback, validation restores best epoch, no data leakage against holdout, explicit signal separation.
- `test_collaborative.py`: item-based CF explicit/implicit similarity and recommendations.
- `test_content_based.py`: TF-IDF similarity, history profile, cold-start.
- `test_demographic.py`: age-band grouping, cohort scoring, fallback chain, user-disjoint split.
- `test_knowledge_based.py`: conjunctive constraints, impossible queries, missing metadata, preference ranking.

### 16.3.2 Hybrid engine tests
- `test_hybrid.py`: all 8 scenarios reachable and distinct, first-match-wins precedence, constraint detection, real-component integration (S1â€“S8), history exclusion, knowledge constraint satisfaction, unsatisfiable constraint returns empty, popularity fallback validates catalog, serving reliability (invalid/malformed items dropped, global seen-union).

### 16.3.3 API tests
- `test_backend.py`: health/liveness/ready, hybrid real items + history exclusion, constraints on both hybrid and knowledge routes, anonymous/no-candidates, rating prediction from fitted MF, unknown user/ISBN/prediction errors, request validation, error contract, CORS (preflight + allowlist).

### 16.3.4 Authentication tests
- `test_accounts.py`: registration creates account without dataset identity, duplicate email 409 (case-insensitive), login/password verification, logout, protected routes, new/returning/reader state detection, link validation, cold-start/hybrid routing, read-book exclusion, history/rating persistence, password-storage hygiene.

### 16.3.5 Evaluation tests
- `test_comparison.py`: ranking_metrics fixed-K denominators, empty results as zero, duplicate candidate assertion failure.

### 16.3.6 Data processing tests
- `tests/run_data_audit.py`: strict CSV schema/row-count/hash checks, fresh-kernel notebook validation Phases 01â€“09.

## 16.4 What Is Tested vs. Untested

**Tested:**
- All five recommender algorithms on fixture data (unit level).
- Hybrid routing, fusion, fallback, constraints, exclusions.
- FastAPI endpoint contracts (status codes, schemas, error codes).
- Account registration/login/logout/profile/preferences/history/ratings/reader-link.
- Password hashing and session digest storage.
- Metric formula correctness (P/R/NDCG/MAP).
- Docker verification script exists (requires running stack; not executed here).

**Not tested / gaps:**
- End-to-end browser Playwright E2E (script exists in package.json but not run).
- Real-data backend startup (blocked by missing processed CSVs).
- Concurrent request handling (content recommender scratch-buffer concern flagged in prior audit).
- Cold-start and new-item scenarios on real data (no runtime dataset).
- Tail latency / high-concurrency throughput.
- Linux server deployment (no live environment).

## 16.5 Historical vs. Newly Executed Results

- The 161-test pass (`python -m unittest discover -s tests -v`) was **executed in this audit session** and is current evidence.
- The 58-check Docker verification and 263-check Phase 10 acceptance reported in `PROJECT_PROGRESS.md` / `reports/` are **historical** (from prior sessions); they could not be re-run because Docker daemon was unavailable and processed CSVs are missing.



---\n

# Chapter 17 â€” Docker and Deployment

## 17.1 Deployment-Related Files

| File | Responsibility |
|------|----------------|
| `Dockerfile` | Backend image |
| `frontend/Dockerfile` | Frontend image (multi-stage) |
| `docker-compose.yml` | Compose stack orchestration |
| `frontend/nginx.conf` | Nginx config (SPA + API proxy) |
| `.env.example` | Documented env defaults |
| `.dockerignore` | Build-context exclusions (root) |
| `frontend/.dockerignore` | Build-context exclusions (frontend) |
| `docker/healthcheck.py` | Backend readiness probe |
| `tests/run_docker_verification.py` | End-to-end checks against running stack |

## 17.2 Backend Dockerfile (line-by-line)

```dockerfile
FROM python:3.11-slim
# Base image: Python 3.11 on Debian slim.

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1
# No .pyc files, unbuffered logs, single-threaded BLAS (matches validated local run).

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
# Dependency layer first (cache-friendly); installs fastapi, uvicorn, pandas, numpy, etc.

COPY src/ ./src/
COPY data/ ./data/
# Application source + immutable processed datasets.

RUN useradd --system --create-home --uid 10001 bookwise \
    && mkdir -p /var/lib/bookwise \
    && chown bookwise:bookwise /var/lib/bookwise
# Non-root system user; writable account-DB directory.

COPY docker/healthcheck.py /usr/local/bin/healthcheck.py

USER bookwise
# Drop privileges.

ENV BOOK_CROSSING_ACCOUNT_DB=/var/lib/bookwise/bookwise.db

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=150s --retries=6 \
  CMD ["python", "/usr/local/bin/healthcheck.py"]
# Probes /health/ready; 200 only after models fitted (~90s).

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

## 17.3 Frontend Dockerfile (multi-stage)

**Stage 1 (build):**
```dockerfile
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build   # tsc --noEmit && vite build
```

**Stage 2 (serve):**
```dockerfile
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK ... CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
```

## 17.4 Nginx Configuration (`frontend/nginx.conf`)

- `listen 80; server_name _; root /usr/share/nginx/html; index index.html;`
- `location /assets/`: expires 1y, cache-control public immutable, try_files.
- `location /api/`: proxy_pass http://bookwise-backend:8000; sets Host, X-Real-IP, X-Forwarded-For, X-Forwarded-Proto headers.
- `location /health`: same proxy to backend (liveness/readiness).
- `location /`: SPA fallback `try_files $uri $uri/ /index.html` (React Router direct navigation/refresh).

## 17.5 Docker Compose Configuration

**Services:**
- `backend`: build context `.`, dockerfile `Dockerfile`, image `bookwise-backend:12`, container `bookwise-backend`, publishes `${BOOKWISE_API_PORT:-8010}:8000`, volume `bookwise-data:/var/lib/bookwise`, env `OPENBLAS_NUM_THREADS=1`, `BOOK_CROSSING_ACCOUNT_DB`, `BOOK_CORS_ORIGINS`, network `bookwise-network`, restart `unless-stopped`, healthcheck (15s interval, 5s timeout, 6 retries, 150s start period).
- `frontend`: build context `frontend`, dockerfile `frontend/Dockerfile`, image `bookwise-frontend:12`, container `bookwise-frontend`, publishes `${BOOKWISE_WEB_PORT:-8080}:80`, `depends_on: backend: condition: service_healthy`, same network, restart `unless-stopped`, healthcheck on `/` (20s start period).

**Network:** `bookwise-network` (explicit name) â€” only channel between services.

**Volume:** `bookwise-data` (explicit name) â€” mounted at `/var/lib/bookwise` in backend; holds SQLite account DB only; deliberately NOT mounted over `/app/data` (immutable datasets).

**Environment:** all optional with defaults; stack starts without `.env`.

## 17.6 Health-Check Logic

**Backend:** `docker/healthcheck.py` performs `urllib.request.urlopen("http://127.0.0.1:8000/health/ready", timeout=4)`; exits 0 only on HTTP 200. During ~90s model fit, endpoint returns 503 -> probe fails -> container stays `starting`/`unhealthy`. Start period 150s covers valid boot.

**Frontend:** `wget -q -O /dev/null http://127.0.0.1/` inside Nginx container; Compose gates frontend start on `service_healthy` backend (not merely started).

## 17.7 Communication Within Compose

- Browser -> `http://<host>:8080/` -> Nginx (frontend container).
- Nginx `/api/*` and `/health` -> `http://bookwise-backend:8000` (internal Docker DNS).
- Backend port 8000 published to host as 8010 (for `/docs`, `/openapi.json`, direct health).
- No CORS needed in normal browser flow (same origin via Nginx).

## 17.8 Persistence

- Account DB: `/var/lib/bookwise/bookwise.db` inside backend, on named volume `bookwise-data`. Survives `restart`, `down`/`up` (volume retained). `docker compose down -v` deletes it (destructive).
- Datasets/models: baked into backend image at `/app/data`; read-only in practice; not in volume.

## 17.9 Deployment Status (Verification Classification)

| Item | Status | Evidence |
|------|--------|----------|
| Docker configuration exists | PASS | Dockerfile, frontend/Dockerfile, docker-compose.yml, healthcheck, nginx.conf, .env.example all present. |
| `docker compose config` valid | PARTIAL | `docker compose config --services` returned backend/frontend; full config not fully validated due daemon access. |
| Docker build succeeds | NOT VERIFIED | Docker daemon unavailable (`docker ps` failed: Docker Desktop Linux engine pipe not found). |
| Containers run successfully | NOT VERIFIED | Daemon unavailable. |
| App works inside Docker | NOT VERIFIED | Daemon unavailable. |
| Linux server deployment verified | NOT VERIFIED | No server/IP/hostname/screenshot evidence. |
| Browser access via server IP | NOT VERIFIED | No deployment evidence. |

## 17.10 Commands to Run the Stack

```powershell
# 1. Prepare environment
Copy-Item .env.example .env   # optional; defaults are safe

# 2. Ensure dataset files are present in data/processed/ (MISSING in this workspace)

# 3. Build images
docker compose up -d --build

# 4. Check health
docker compose ps             # both services must be "healthy"
docker compose logs -f backend  # watch startup/model fitting (~90s)

# 5. Access application
# Frontend: http://localhost:8080
# API docs: http://localhost:8010/docs
# Readiness: http://localhost:8080/health/ready

# 6. Stop
docker compose down           # keeps account volume
docker compose down -v        # deletes account database (destructive)
```

## 17.11 Intended Linux Server Deployment

- Provision Ubuntu VM.
- Install Docker Engine + Compose plugin.
- Copy repository (including `data/processed/` CSVs) to VM.
- Run `docker compose up -d --build`.
- Open ports 8080 (frontend) and 8010 (API docs) in firewall/security group.
- Access via `http://<server-ip>:8080` from browser.
- Verify health: `docker compose ps`, `curl http://<server-ip>:8080/health/ready`.

**Not performed:** No external deployment, no paid cloud resources, no live server verification in this audit.



---\n

# Chapter 18 â€” Complete Source Code Walkthrough

## 18.1 Source Coverage Index

| File | Documented in | Key classes/functions |
|------|---------------|----------------------|
| `src/recommenders/demographic.py` | Ch 18.2 | DemographicConfig, location_key, load_processed, DemographicRecommender, evaluate |
| `src/recommenders/knowledge_based.py` | Ch 18.3 | match_key, KnowledgeQuery, KnowledgeBasedRecommender |
| `src/recommenders/content_based.py` | Ch 18.4 | ContentBasedRecommender (similar_books, recommend_for_history, cold_start) |
| `src/recommenders/collaborative.py` | Ch 18.5 | split_interactions, CollaborativeRecommender |
| `src/recommenders/matrix_factorization.py` | Ch 18.6 | InteractionMatrix, ExplicitMatrixFactorization, ImplicitMatrixFactorization |
| `src/recommenders/hybrid.py` | Ch 18.7 | HybridConfig, HybridRequest, HybridRecommender, route_scenario |
| `src/api/store.py` | Ch 18.8 | UserStore, EmailTaken, hash_password, verify_password |
| `src/api/accounts.py` | Ch 18.9 | AccountService (register, login, detect_state, recommend) |
| `src/api/service.py` | Ch 18.10 | RecommendationService, ServiceError |
| `src/api/main.py` | Ch 18.11 | create_app, all route handlers |
| `src/api/schemas.py` | Ch 18.12 | All Pydantic schemas |
| `src/api/config.py` | Ch 18.13 | Settings |
| `src/evaluation/comparison.py` | Ch 18.14 | ranking_metrics, rating_metrics, run_warm, run_cold_users |
| Frontend files | Ch 14 | App, pages, components, auth, api |

## 18.2 Demographic Filtering â€” Source Walkthrough

**File:** `src/recommenders/demographic.py`

### `DemographicConfig` (dataclass, frozen)
```python
@dataclass(frozen=True)
class DemographicConfig:
    age_bands = ((5,17),(18,24),(25,34),(35,44),(45,54),(55,64),(65,100))
    min_cohort_users = 20
    min_cohort_ratings = 30
    min_book_ratings = 2
    prior_strength = 10.0
```
- Validates age bands cover 5â€“100 contiguously (`__post_init__`).
- `age_group(value)`: maps a whole age to band label `"low-high"` or None.

### `location_key(value)`
Splits location on commas; requires exactly 3 non-placeholder parts; returns normalized `", ".join(parts)` or None.

### `load_processed(folder)`
Reads `books_clean.csv`, `users_clean.csv`, `ratings_clean.csv` using manifest dtypes; validates column order and row counts; returns `(books, users, ratings)`.

### `DemographicRecommender`
**`__init__(books, users, ratings, config)`:**
- Sets catalog index (ISBN), users index (User-ID).
- `training_ratings` = ratings filtered to known users.
- `explicit` = catalog_explicit merged with user_profiles; checks no duplicate (User-ID, ISBN).
- `global_mean` = mean of explicit ratings.
- `global_ranking` = `_ranked(groupby ISBN mean/count)` with Bayesian shrinkage.
- `cohorts` = age_location / age / location, each `_fit_cohorts` groups explicit by cohort columns, filters by support thresholds, ranks ISBNs within cohort.

**`_ranked(stats)`:** filters count >= min_book_ratings; score = (count*mean + prior*global_mean)/(count+prior); sorts by score desc, count desc, ISBN asc.

**`_fit_cohorts(explicit, columns)`:** groups explicit by cohort, filters cohorts with >= min_cohort_users and >= min_cohort_ratings, ranks ISBNs per cohort.

**`rank(age, location, user_id, top_n, exclude_seen)`:**
- Resolves age/location from user profile if user_id known.
- Tries levels: age_location -> age -> location -> global.
- Skips levels with None group; filters seen books; returns first non-empty.

**`recommend(**request)`:** wraps rank() into catalog metadata dicts with score, mean_rating, supporting_ratings, demographic_group, fallback_level.

### `evaluate(model, books, test_users, test_ratings, k, relevance)`
Holdout evaluation: requires test users disjoint from model training users; computes precision/recall/ndcg per eligible user; returns macro means plus coverage/fallback stats.

## 18.3 Knowledge-Based Filtering â€” Source Walkthrough

**File:** `src/recommenders/knowledge_based.py`

### `match_key(value)`
`" ".join(value.casefold().split())` for non-strings returns `""`.

### `KnowledgeQuery` (frozen dataclass)
Fields: author, publisher, title_contains, year_from, year_to, preferred_authors (tuple), preferred_publishers (tuple). `__post_init__` validates types/ranges and requires at least one constraint/preference.

### `KnowledgeBasedRecommender`
**`from_processed(folder)`:** classmethod loads books_clean.csv with SCHEMA dtypes.

**`__init__(books)`:** validates ISBN uniqueness/nonempty; validates suspect flag boolean; drops suspect rows and empty-title rows into `self.catalog`; builds `self.titles`, `self.authors`, `self.publishers` (match_key arrays).

**`recommend(query, top_n, exclude_isbns)`:**
1. `matches = ~ISBN.isin(exclude_isbns)`.
2. Apply hard constraints conjunctively (author exact, publisher exact, title substring, year bounds).
3. `candidates = catalog[matches]`.
4. `preferred_author`/`preferred_publisher` boolean flags; `preference_score` = sum (0â€“2).
5. If no hard constraints, require preference_score > 0.
6. Sort by preference_score desc, ISBN asc; head(top_n).
7. Return list of dicts with matched_constraints and matched_preferences.

## 18.4 Content-Based Filtering â€” Source Walkthrough

**File:** `src/recommenders/content_based.py`

### Tokenization
- `_TOKEN_RE = re.compile(r"[a-z0-9]+")`
- `_TITLE_STOPWORDS`: English stopwords frozenset.
- `_title_tokens(text)`: findall, drop stopwords unless empty -> keep raw.
- `_plain_tokens(text)`: findall, no stopword removal.

### `ContentBasedRecommender`
**`__init__(books, min_df=2)`:**
- Validates schema, ISBN uniqueness/nonempty, suspect flag boolean.
- Builds per-document token counters (t:title, a:author, p:publisher, d:decade) for non-suspect rows with nonempty title.
- Computes document frequency; retains tokens with df >= min_df.
- IDF = log((1+N)/(1+df)) + 1.
- Builds CSR arrays (`_data`, `_indices`, `_indptr`), L2-normalized rows.
- Builds inverted index (`_post_rows`, `_post_data`, `_token_ptr`) for fast scoring.
- `_idx_pos` maps catalog position -> indexed row index.

**`similar_books(isbn, top_n, exclude_isbns)`:**
- `_score_row(index, excluded)`: dot product of seed row with all docs via inverted index; zero excluded.
- `_top_positions(acc, limit)`: top scores, ISBN tie-break.
- Returns list with similarity, explanation (shared fields + terms).

**`recommend_for_history(history, top_n, exclude_isbns)`:**
- Profile = L2-normalized weighted mean of liked book vectors (weight>0 contributes).
- `_score_profile(profile, excluded)`: accumulate over nonzero profile terms via inverted index.
- Excludes all history positions.

**`cold_start(rated_isbns, top_n, exclude_isbns)`:**
- Scores = `_idf_mass` where `_author_present` else 0; zero out excluded.
- Top by metadata distinctiveness; similarity 0.0.

**`feature_terms(isbn, limit)`:** strongest retained terms for a record.
**`is_indexable(isbn)`:** whether ISBN has usable content features.

**Concurrency note:** Prior audit flagged shared scratch arrays (`_acc`, `_profile` conceptually) â€” the module uses module-level array buffers during scoring; concurrent requests could interfere. Not fixed in this audit.

## 18.5 Collaborative Filtering â€” Source Walkthrough

**File:** `src/recommenders/collaborative.py`

### `split_interactions(interactions, seed, holdout, min_train)`
Per-user split: users with >= min_train+1 interactions lose up to round(holdout*n) rows to test; train/test never share (User-ID, ISBN). Fixed seed, ascending (User-ID, ISBN) order.

### `CollaborativeRecommender`
**`__init__(interactions, signal, min_item_support, min_pair_count, max_history, seed)`:**
- Selects ratings >= 1 (explicit) or == 0 (implicit).
- `_build_index`: sorted item ISBNs, user/item arrays, support counts, means, user slices, item-to-user postings.
- `_build_pairs`: per-user item triples; explicit -> adjusted cosine deviations; implicit -> binary cosine counts; filter by min_pair_count, zero-similarity drop.
- `_build_adjacency`: symmetric CSR (source+target, similarity duplicated).
- `_build_popularity`: ISBN value_counts sorted by (-count, ISBN).

**`similar_items(isbn, top_n)`:** adjacency neighbors sorted by (-similarity, ISBN).

**`similar_users(user_id, top_n)`:** binary cosine over full supported item sets.

**`recommend(user_id=None, history=None, top_n, exclude_isbns, fallback)`:**
- Exactly one of user_id/history.
- Explicit: mean_user + sum(sim*(r-mean_user))/sum(|sim|), clipped [1,10].
- Implicit: weighted sum of similarities.
- Fallback: popularity (training counts) flagged `fallback_level="popularity"`.
- Exclusions: all known history entries.

**`predict_rating(user_id, isbn)`:** explicit only; mean_u + weighted deviation / absolute; None for unknown/unsupported/no-evidence.

## 18.6 Matrix Factorization â€” Source Walkthrough

**File:** `src/recommenders/matrix_factorization.py`

### `InteractionMatrix`
CSR store: `user_ids`, `item_isbns`, `indptr`, `indices`, `values`, `user_pos`, `item_pos`. Built from frame sorted by (user, item). `from_arrays` round-trip for serialization.

### `_FactorizationBase` (shared)
- `_build(frame)`: install index, popularity.
- `_excluded_indices`, `_require_fitted`, `_fallback`, `_top_results` (stable sort, ISBN tie-break), `save`/`load` round-trip.

### `ExplicitMatrixFactorization`
**`__init__(interactions, factors=16, lr=0.01, reg=0.05, epochs=20, batch_size=8192, seed=42)`:**
- `_signal_frame`: validates, selects ratings >= 1.
- `_build`: InteractionMatrix.

**`fit(train, validation, epochs, patience)`:** minibatch SGD:
- `mu` = row mean; `b_u`, `b_i` zeros; `P`, `Q` ~ N(0, 0.01).
- Per epoch: shuffle, minibatches, prediction = mu + b_u + b_i + PÂ·Q, error, gradients, `_scatter_add` updates.
- Train RMSE per epoch; validation RMSE drives early stopping (best epoch restored).
- `_scatter_add(target, keys, deltas, step)`: stable sort keys, segment reduction via `np.add.reduceat`, apply once per unique key.

**`predict_rating(user_id, isbn)`:** `mu + b_u[u] + b_i[i] + dot(P[u], Q[i])`, clip [1,10]; None if unknown.

**`recommend(...)`:** known user -> stored params; supplied history -> closed-form ridge solve for bias/factors. Scores = mu + bias + b_i + Q @ factors; clip; top-N.

### `ImplicitMatrixFactorization`
ALS (Hu-Koren-Volinsky): `c_ui = 1 + alpha*r_ui`, preference 1 for observed, confidence 1 for missing. `_solve_side` solves normal equations in batches. `preference(user_id, isbn)` returns dot(X[u], Y[i]) (latent scale, not rating).

## 18.7 Hybrid â€” Source Walkthrough

**File:** `src/recommenders/hybrid.py`

### `HybridConfig` / `HybridRequest` (frozen dataclasses)
Config: strategy, rrf_k, weights, pool_per_source, popularity_in_cold_pool.
Request: user_id, history, age, location, knowledge_query, query_isbn, top_n, seen_isbns.

### `route_scenario(facts)` -> S1..S8 (first match wins).

### `HybridRecommender`
**`__init__(components, config, catalog)`:** at least one component required; builds catalog lookup from component catalogs.

**`recommend(request)`:**
1. Validate request; resolve histories per component; compute facts; scenario = route_scenario.
2. Build seen/excluded from history_map + seen_isbns + all component histories + query_isbn.
3. `_generate(request, scenario, history_map, histories, excluded, pool)`:
   - S5: knowledge full result -> knowledge_allowed set.
   - CF/MF: if user_signal or known user; recommend from history or user_id.
   - Content: seed/profile/cold mode by scenario.
   - Demographic: cold scenarios only, if demographic signal.
   - Popularity: cold pool source.
4. `_fuse(merged, knowledge_allowed)`: RRF/Borda/weighted_score with normalized weights.
5. Final rank: `(-score, -source_count, isbn)`.
6. Fallback fill with popularity.
7. Output with contributing sources, explanations, fallback_level.



---\n

## 18.8 Store â€” Source Walkthrough

**File:** `src/api/store.py`

### Constants
`PASSWORD_SCHEME = "pbkdf2_sha256"`, `PASSWORD_ITERATIONS = 150_000`, `SESSION_DAYS = 30`.

### `hash_password(password)` / `verify_password(password, stored)`
PBKDF2-HMAC-SHA256 with 16-byte salt; stored as `scheme$iterations$salt$digest`; constant-time verify via `hmac.compare_digest`.

### `new_session_token()` / `token_digest(token)`
`secrets.token_urlsafe(32)`; SHA-256 hex digest for storage.

### `UserStore`
**`__init__(path)`:** creates parent dir, connects SQLite (check_same_thread=False, row_factory=Row), RLock, executes SCHEMA, sweeps expired sessions.

**Tables CRUD:**
- `create_user(full_name, email, password)`: normalized email, PBKDF2 hash, INSERT; `EmailTaken` on integrity conflict.
- `user_by_id` / `user_by_email`.
- `create_session(user_id)`: token + digest + 30-day expiry; returns raw token.
- `session_user(token)`: join sessions+users, check expiry; returns user row or None.
- `revoke_session(token)`: delete by digest; returns bool.
- `set_preferences(user_id, author, title_contains)`: upsert (ON CONFLICT) or delete if both None.
- `get_preferences(user_id)`.
- `add_history(user_id, isbn)`: INSERT OR IGNORE; returns added_at.
- `list_history(user_id)`: ordered by added_at DESC.
- `save_rating(user_id, isbn, rating)`: INSERT/ON CONFLICT update; CHECK rating 1â€“10.
- `list_ratings(user_id)`: ordered by created_at DESC.
- `has_activity(user_id)`: any row in preferences/history/ratings.
- Reader linking: `set_dataset_reader`, `dataset_reader_owner`.

## 18.9 Accounts â€” Source Walkthrough

**File:** `src/api/accounts.py`

### `AccountService`
**`register(full_name, email, password)`:** `store.create_user` + `store.create_session`; 409 `email_taken` on conflict.

**`login(email, password)`:** `user_by_email` + `verify_password`; 401 `invalid_credentials`; returns token + user.

**`authenticate(token)`:** `store.session_user`; 401 `not_authenticated` if None/expired.

**`logout(token)`:** `store.revoke_session`.

**`detect_state(user, service)`:**
- reader usable (dataset_reader_id set + has catalog interactions) -> `existing_dataset_reader`.
- reader linked OR has_activity -> `returning_user`.
- else -> `new_user`.

**`profile(user, service)`:** state, preferences, history (app + bookcrossing, capped 50 dataset rows), ratings, with catalog titles/authors.

**`save_preferences(user, author, title_contains)`:** requires at least one non-empty; 422 otherwise.

**`link_reader(user, reader_id, service)`:** checks reader in `service.profiles`, usable (catalog interactions), not owned by another account; 404/409 errors.

**`add_history(user, isbn, service)`:** catalog check; `store.add_history`; returns entry.

**`save_rating(user, isbn, rating, service)`:** catalog check; `store.save_rating` + `store.add_history`; returns entry.

**`recommend(user, service, top_n)`:** state-routed:
- `existing_dataset_reader` -> `service.recommend_hybrid` (user_id=dataset_reader_id), method="hybrid".
- `returning_user` with preferences -> `service.recommend_knowledge`, method="knowledge".
- else -> `service.recommend_hybrid` anonymous, method="cold_start".

## 18.10 Service â€” Source Walkthrough

**File:** `src/api/service.py`

### `RecommendationService.load(settings)` / `__init__(books, users, ratings, enable_rating_model=True)`
- `self.isbns = frozenset(books["ISBN"])`.
- `self.profiles` = MappingProxyType of {user_id: (age, location)}.
- `self.history` = MappingProxyType of {user_id: frozenset(isbns)} for known users.
- `explicit` = matched ratings with Book-Rating in 1..10.
- `self.rating_model` = `ExplicitMatrixFactorization(...).fit()` if enabled.
- `self.knowledge`, `self.hybrid` = HybridRecommender(catalog, knowledge, content, collaborative, matrix_factorization, demographic).

### `recommend_hybrid(query)`:
- Resolve saved age/location via `_profile(query.user_id)`.
- Validate query_isbn, history, exclude_isbns against catalog (404 `unknown_isbn`).
- `excluded = self.history.get(user_id) | exclude_isbns`.
- `self.hybrid.recommend(HybridRequest(...))`.
- `_check_output(items, final_exclusions)`: rejects unknown/excluded/duplicate ISBNs (RuntimeError -> 500).

### `recommend_knowledge(query)`:
- Validate user (404 `unknown_user`); validate exclude_isbns.
- `self.knowledge.recommend(...)`; `_check_output`.

### `predict_rating(query)`:
- Validate user + ISBN; 503 if rating_model None; `rating_model.predict_rating`; 404 `rating_unavailable` if None.

### `info()`: catalog_size, registered_users, observed_interactions, models list, rating_prediction, hybrid_strategy.

## 18.11 Main (FastAPI) â€” Source Walkthrough

**File:** `src/api/main.py`

### `create_app(...)`
- Lifespan: store + accounts + service; close store on shutdown.
- CORS middleware from settings.
- Exception handlers for ServiceError / validation / generic.

### Routes (with auth deps):
- `ready_service(request)` / `ready_accounts(request)`: 503 if not ready.
- `bearer_token(authorization)`: 401 if missing/invalid.
- `current_user(request, authorization)`: authenticate via accounts.

### Route handlers (~line references):
- `GET /health` -> `{"status":"ok"}`.
- `GET /health/ready` -> `{"status":"ready"}` (503 if not ready).
- `POST /api/v1/auth/register` (201) -> `accounts.register`.
- `POST /api/v1/auth/login` -> `accounts.login`.
- `POST /api/v1/auth/logout` -> `accounts.logout`.
- `GET /api/v1/auth/me` -> `accounts.profile`.
- `PUT /api/v1/users/me/preferences` -> `accounts.save_preferences`.
- `POST /api/v1/users/me/reader-link` -> `accounts.link_reader`.
- `POST /api/v1/users/me/history` -> `accounts.add_history`.
- `POST /api/v1/users/me/ratings` -> `accounts.save_rating`.
- `POST /api/v1/users/me/recommendations` -> `accounts.recommend`.
- `POST /api/v1/recommendations/hybrid` -> `service.recommend_hybrid`.
- `POST /api/v1/recommendations/knowledge-based` -> `service.recommend_knowledge`.
- `POST /api/v1/predictions/rating` -> `service.predict_rating`.
- `GET /api/v1/system/info` -> `service.info`.

`app = create_app()` at bottom.

## 18.12 Schemas â€” Source Walkthrough

**File:** `src/api/schemas.py`

Pydantic v2, `ConfigDict(extra="forbid")` on `Input` base.

**Type aliases:** `ISBN` (strict str 1â€“128, nonblank), `Text` (1â€“300), `UserID` (int 1â€“2^63-1), `Year` (1450â€“2026), `Rating` (float 1â€“10), `TopN` (1â€“50), `ISBNList` (max 200).

**Key schemas:**
- `Constraints`: author/publisher/title_contains (optional Text), year_from/year_to (optional Year), preferred_authors/publishers (lists); validator: >=1 constraint/preference, year_from <= year_to.
- `HybridQuery`: user_id, age, location, query_isbn, history (dict ISBN->Rating), exclude_isbns, constraints, top_n; validator: not both query_isbn and constraints.
- `KnowledgeQueryBody`: constraints (required), user_id, exclude_isbns, top_n.
- `RatingQuery`: user_id, isbn.
- `Book`: isbn, title, author.
- `HybridBook(Book)`: score, rank, contributing (list[Contribution]), explanation, fallback_level.
- `HybridResults`: items, scenario, reason.
- `KnowledgeBook(Book)`: publisher, publication_year, preference_score, matched_constraints, matched_preferences.
- `RatingResult`: user_id, isbn, rating, model.
- `SystemInfo`: catalog_size, registered_users, observed_interactions, models, rating_prediction, hybrid_strategy.
- Account schemas: RegisterRequest, LoginRequest, PreferencesRequest, ReaderLinkRequest, HistoryRequest, AppRatingRequest (rating int 1â€“10), RoutedQuery, AccountUser, AuthResult, AccountProfile, RoutedResults, etc.

## 18.13 Config â€” Source Walkthrough

**File:** `src/api/config.py`

`Settings` (frozen dataclass): `processed_dir`, `enable_rating_model=True`, `cors_origins`, `database_path`.
`from_environment()`: reads `BOOK_CROSSING_PROCESSED_DIR`, `BOOK_CROSSING_ENABLE_MF` (0/1), `BOOK_CROSSING_ACCOUNT_DB`, `BOOK_CORS_ORIGINS`; validates origin format.

## 18.14 Evaluation â€” Source Walkthrough

**File:** `src/evaluation/comparison.py`

- `ranking_metrics(rankings, targets, catalog_size, k=10)`: precision, recall, ndcg, map; macro-averaged including empty rankings; catalog/request coverage; mean count.
- `rating_metrics(heldout, cf, factorizer, mean)`: RMSE/MAE for Training mean / Item CF / Explicit MF; available-pair and shared-pair.
- `run_warm(...)`: explicit + implicit tracks; splits with `split_interactions`; fits CF + MF; compares Popularity/Content/Item CF/MF/Hybrid RRF; rating_metrics probe for explicit.
- `run_cold_users(...)`: user-disjoint split; compares Popularity/Demographic/Hybrid RRF.
- `_ColdPopularity`: helper popularity provider for cold tests.



---\n

# Chapter 19 â€” Libraries and Technologies

## 19.1 Python Backend Dependencies (`requirements.txt`)

| Library | Version | Purpose | Where used |
|---------|---------|---------|------------|
| pandas | 2.3.3 | Data frames, CSV I/O, vectorized operations | All recommenders, service, evaluation |
| numpy | 2.2.6 | Numerical arrays, linear algebra, random | Recommenders (TF-IDF, CF, MF, hybrid) |
| matplotlib | 3.10.8 | Plotting | Notebooks (analysis) |
| seaborn | 0.13.2 | Statistical visualization | Notebooks (analysis) |
| ipykernel | 6.31.0 | Jupyter kernel | Notebooks |
| jupyter-client | 8.10.0 | Jupyter client | Notebooks |
| fastapi | 0.115.12 | Web framework / API | `src/api/main.py` |
| pydantic | 2.11.7 | Data validation / schemas | `src/api/schemas.py` |
| uvicorn | 0.34.3 | ASGI server | `Dockerfile` CMD, local run |
| httpx | 0.28.1 | HTTP client | Test scripts (docker verification) |

**Standard library only (no extra dependency):** `sqlite3` (database), `hashlib`/`hmac`/`secrets` (auth), `threading` (thread safety), `json`, `pathlib`, `dataclasses`, `re`, `math`, `urllib` (healthcheck), `contextlib`, `typing`.

**Notes:**
- No scikit-learn, scipy, torch, tensorflow, or gensim. All ML algorithms (TF-IDF, CF, MF SGD, ALS) are implemented from scratch with numpy/pandas.
- `implicit` and `surprise` libraries are NOT used.
- The `extras/requirements` beyond `requirements.txt` (Node, Nginx) are handled by Docker/frontend package.json.

## 19.2 Frontend Dependencies (`frontend/package.json`)

| Library | Version | Purpose | Where used |
|---------|---------|---------|------------|
| react | ^19.2.0 | UI framework | All pages/components |
| react-dom | ^19.2.0 | React DOM renderer | `main.tsx` |
| react-router-dom | ^7.9.4 | Client-side routing | `App.tsx` |
| axios | ^1.13.2 | HTTP client | `api.ts` |
| tailwindcss | ^4.1.17 | CSS framework | `style.css`, `vite.config.ts` |
| @tailwindcss/vite | ^4.1.17 | Tailwind Vite plugin | `vite.config.ts` |
| @vitejs/plugin-react | ^5.1.0 | React Vite plugin | `vite.config.ts` |
| vite | ^7.2.2 | Build/dev server | `vite.config.ts` |
| typescript | ~5.9.3 | Type checking | `tsconfig.json`, build |
| @types/react, @types/react-dom, @types/node | â€” | TypeScript types | â€” |
| @playwright/test | ^1.57.0 | E2E testing (script exists, not run) | `test:e2e` script |

## 19.3 Infrastructure / Deployment

| Technology | Purpose | Where used |
|------------|---------|------------|
| Docker | Containerization | `Dockerfile`, `frontend/Dockerfile` |
| Docker Compose | Multi-service orchestration | `docker-compose.yml` |
| Nginx | Web server + reverse proxy + SPA fallback | `frontend/nginx.conf` |
| Python 3.11-slim | Backend runtime | `Dockerfile` |
| Node 22-alpine | Frontend build | `frontend/Dockerfile` stage 1 |
| Nginx 1.27-alpine | Frontend serving | `frontend/Dockerfile` stage 2 |
| SQLite | Account persistence | `src/api/store.py` |

## 19.4 Technologies NOT Used

The following are sometimes assumed in recommender projects but are **not** present in this codebase:
- scikit-learn, scipy, implicit, surprise, lightfm (no external ML libs).
- TensorFlow / PyTorch / Keras (no deep learning).
- PostgreSQL / MySQL / MongoDB (SQLite only).
- Redis (no caching layer).
- Kafka / message queues (no streaming).
- AWS / GCP / Azure services (no cloud vendor lock-in).
- OAuth / JWT libraries (custom bearer tokens + PBKDF2).



---\n

# Chapter 20 â€” Current Limitations and Missing Requirements

## 20.1 Methodology

This chapter uses the previous audit (`BOOKWISE_PROJECT_AUDIT.md`) as a reference but verifies findings against the actual source code inspected for this documentation. Each item is classified into one of five categories:

- **Implemented** â€” working code present.
- **Partially implemented** â€” code exists but incomplete or mismatched.
- **Missing** â€” not present in codebase.
- **Exists but not verified** â€” code present but could not be executed (missing dataset / Docker daemon).
- **Optional improvement** â€” not required by assignment.

## 20.2 Rating Scale Mismatch (Mandatory â€” PARTIALLY IMPLEMENTED / MISMATCH)

**Assignment requirement:** Users rate items using a 1â€“5-star scale.

**Actual implementation:** 1â€“10 scale throughout:
- `src/api/schemas.py`: `AppRatingRequest.rating` = `int, ge=1, le=10`; `Rating` float alias ge=1 le=10.
- `src/api/store.py`: `ratings` table has `CHECK (rating BETWEEN 1 AND 10)`.
- `src/api/main.py`: `add_rating` endpoint persists 1â€“10.
- `frontend/src/pages/History.tsx`: rating select shows options 10 down to 1, labeled "value / 10".

**Classification:** Partially implemented with a mandatory requirement mismatch. Rating persistence works, but on the wrong scale.

**What remains:** Change schema, DB constraint, frontend selector, and tests to 1â€“5 (or a clearly mapped 5-star UI).

## 20.3 Book Catalog Browsing (Mandatory â€” MISSING)

**Assignment requirement:** Users must be able to browse items.

**Actual implementation:** No `/books` listing endpoint in `src/api/main.py`; no browse/catalog page in frontend routes (`App.tsx`) or pages directory. Users can only see books via recommendations, history, or profile cards.

**Classification:** Missing. The "browse items" capability is not clearly satisfied.

**What remains:** Add a catalog list/search API endpoint and a frontend browse page (with optional title/author/year filters and pagination).

## 20.4 Missing Local Dataset Files (Mandatory â€” EXISTS BUT NOT VERIFIED)

**Actual state:** `data/raw/` is empty; `data/processed/` contains only `export_manifest.json`. The processed CSVs (`books_clean.csv`, `users_clean.csv`, `ratings_clean.csv`) are absent.

**Impact:** Backend `load_processed()` would fail on startup; evaluation scripts cannot run; no runtime statistics verifiable locally.

**Classification:** Code references the dataset correctly (manifest, data dictionary, preprocessing reports), but the actual data files are missing from this workspace.

**What remains:** Restore the processed CSVs matching the manifest, or document a download/regeneration path.

## 20.5 Evaluation Reproducibility (Mandatory â€” EXISTS BUT NOT VERIFIED)

**Actual state:** Evaluation code in `src/evaluation/comparison.py` implements P@K, R@K, NDCG@K, RMSE, MAE (+MAP). `tests/test_comparison.py` verifies metric formulas. Reported numeric results exist in `reports/09_evaluation_comparison.md`.

**Impact:** Cannot re-run evaluation because processed CSVs are missing. Results are from reports, not independently re-verified in this audit.

**Classification:** Code is genuine; results not reproducible here.

**What remains:** Restore dataset files and re-run `run_warm`/`run_cold_users` to confirm numbers.

## 20.6 Docker Runtime Verification (Mandatory â€” EXISTS BUT NOT VERIFIED)

**Actual state:** `Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `nginx.conf`, `.env.example`, `docker/healthcheck.py` all present and syntactically coherent. `docker compose config --services` returned `backend, frontend`.

**Impact:** Docker daemon was unavailable during this audit (`docker ps` failed: Docker Desktop Linux engine pipe not found). Build, run, and health verification not performed.

**Classification:** Configuration exists; runtime not verified.

**What remains:** Run `docker compose up -d --build`, verify both containers healthy, run `tests/run_docker_verification.py`.

## 20.7 Linux Server Deployment (Mandatory â€” MISSING / NOT VERIFIED)

**Actual state:** No evidence of deployment to a Linux server (Ubuntu VM). No server IP, hostname, logs, or screenshots.

**Classification:** Missing â€” not implemented/verified in this repository.

**What remains:** Deploy Compose on an Ubuntu VM, open ports 8080/8010, verify browser access via `http://<server-ip>:8080`.

## 20.8 Runtime Model Update Limitation (Design â€” PARTIALLY IMPLEMENTED)

**Actual state:** Models are fitted once at backend startup from processed CSVs and held as read-only snapshots. Application ratings submitted via `/users/me/ratings` are persisted to SQLite but do NOT retrain CF/MF/hybrid models.

**Impact:** User ratings affect future recommendations only via history exclusion, not via model learning.

**Classification:** Exists as designed; not a bug, but a limitation to disclose in the academic report/demo.

## 20.9 Cold-Start Verification (Mandatory â€” EXISTS BUT NOT VERIFIED)

**Actual state:** Cold-start logic exists in code (new-user popularity fallback S3, new-user demographics S2, new-item seed S7, content cold_start). Not executable on real data due missing CSVs.

**Classification:** Exists in code; runtime verification blocked.

## 20.10 Academic PDF Report (Mandatory â€” EXISTS BUT NOT VERIFIED)

**Actual state:** `Recommendation System & cloud Project.pdf` exists (284,035 bytes). Required sections (dataset, design, per-approach "where used", hybrid strategy, Docker/deployment steps, evaluation results, screenshots) were not content-validated in this audit.

**Classification:** File present; completeness unverified.

## 20.11 Team Size (8 students) â€” NOT VERIFIABLE

No way to confirm team size from the repository.

## 20.12 Summary Classification Table

| Item | Category | Detail |
|------|----------|--------|
| Five recommenders implemented | Implemented | Real code in src/recommenders/ |
| Hybrid engine | Implemented | Switching + RRF fusion |
| Backend API | Implemented | FastAPI, 15 endpoints |
| Frontend | Implemented | React/Vite, 8 pages |
| Docker packaging | Implemented (config) | Files present; runtime not verified |
| Linux deployment | Missing | No evidence |
| 1â€“5 star rating | Mismatch | 1â€“10 implemented |
| Book browsing | Missing | No catalog endpoint/page |
| Dataset files | Missing locally | Only manifest present |
| Evaluation code | Implemented | Results not re-verifiable here |
| Tests | Implemented | 161 passing |
| PDF report | Present, unverified | Completeness not validated |

## 20.13 Optional Improvements (Not Required)

- Add book detail pages and richer catalog filters.
- Add online/incremental model retraining after ratings.
- Add password-reset, email verification, rate limiting.
- Add CI pipeline (tests + frontend build + compose config).
- Add intra-list diversity, novelty, confidence-interval evaluation.
- Add HttpOnly secure session cookies.



---\n

# Chapter 21 â€” Project Defense Preparation

## 21.1 Instructions for Use

Below are 50+ project-specific defense questions with detailed answers grounded in the actual implementation. Each question references specific files, functions, and line ranges where applicable. Students should be able to answer these by inspecting the source code.

## 21.2 Project Idea & Overview (Q1â€“Q5)

**Q1. What does BookWise do, and what problem does it solve?**
A: BookWise is a containerized hybrid book recommendation web application. It helps users discover books personalized to their taste by combining five recommendation approaches (demographic, knowledge-based, content-based, collaborative filtering, matrix factorization). It addresses the problem of choice overload in a large book catalog (Book-Crossing, ~271k books) by producing ranked recommendations that adapt as users rate books and save preferences. Key files: `src/recommenders/hybrid.py`, `src/api/main.py`, `frontend/src/pages/Recommend.tsx`.

**Q2. What is the dataset, and what are its key characteristics?**
A: Book-Crossing. Processed exports: Books (271,360 rows, 11 cols), Users (278,858 rows, 4 cols), Ratings (1,149,780 rows, 6 cols). Ratings use 0 for implicit touch and 1â€“10 for explicit. No timestamps, genres, or descriptions. Manifest: `data/processed/export_manifest.json`. Dictionary: `data/DATA_DICTIONARY.md`.

**Q3. Who are the target users?**
A: Students/casual readers; new users needing cold-start recs; existing users with rating history; users with a Book-Crossing reader ID they can link.

**Q4. What are the five mandatory recommendation approaches, and where is each implemented?**
A: (1) Demographic â€” `src/recommenders/demographic.py`; (2) Knowledge-based â€” `src/recommenders/knowledge_based.py`; (3) Content-based â€” `src/recommenders/content_based.py`; (4) Collaborative filtering â€” `src/recommenders/collaborative.py`; (5) Matrix factorization â€” `src/recommenders/matrix_factorization.py`. All wired in `src/api/service.py` and `src/recommenders/hybrid.py`.

**Q5. How does the hybrid system combine approaches?**
A: Switching by scenario (S1â€“S8 in `hybrid.route_scenario`) plus fusion (RRF default, also Borda/weighted_score in `HybridRecommender._fuse`). Serving default is RRF (`service.info` returns `hybrid_strategy: "hybrid_rrf"`).

## 21.3 Dataset & Preprocessing (Q6â€“Q10)

**Q6. What preprocessing was applied to the Book-Crossing data?**
A: Cleaned publication year (1450â€“2026, 0=unknown), cleaned age (5â€“100 whole years), metadata-alignment suspect flag (Publisher starts with http(s)), Feedback-Type derived from Book-Rating, User-Match-Status/Book-Match-Status match flags. Processed via notebooks 01â€“02; manifest validates schema/row counts/hashes.

**Q7. How does `demographic.load_processed()` work?**
A: (`demographic.py`, `load_processed`) Reads `books_clean.csv`, `users_clean.csv`, `ratings_clean.csv` using manifest dtypes; validates column order and row counts match manifest; returns the three frames.

**Q8. What is the interaction key, and how are duplicates prevented?**
A: `(User-ID, ISBN)`. `catalog_explicit` raises if `explicit.duplicated(["User-ID","ISBN"]).any()`. `split_interactions` ensures train/test never share a pair.

**Q9. How is missing data handled?**
A: `Age-Clean` null for ages outside 5â€“100/unparseable; `Publication-Year-Clean` null for 0/invalid years (review-required flag separate); suspect publisher rows flagged but content/demographic handle nulls gracefully.

**Q10. What leakage controls exist in evaluation splits?**
A: `split_users` (user-disjoint), `split_interactions` (per-user, train/test pair-disjoint, min_train=2). MF validation drives early stopping only; test set never influences training.

## 21.4 Demographic Filtering (Q11â€“Q14)

**Q11. What demographic attributes are used, and how are users grouped?**
A: Age (mapped to 7 bands: 5â€“17 â€¦ 65â€“100 via `DemographicConfig.age_group`) and location (normalized 3-part key via `location_key`). Groups: age_location, age, location, global fallback.

**Q12. What is the scoring formula?**
A: `score = (count * mean + prior_strength * global_mean) / (count + prior_strength)` â€” Bayesian shrinkage toward global mean; `prior_strength=10.0`.

**Q13. How are missing demographics handled?**
A: `age_group`/`location_key` return None for invalid/missing; those levels are skipped; falls through to global popularity; returns `("none", None, [])` if no cohort yields results.

**Q14. How does demographic filtering connect to the hybrid engine?**
A: Built in `service.py` (`DemographicRecommender(books, users, matched)`), passed to `HybridRecommender(demographic=...)`. Active only in cold/incomplete scenarios (S2/S3/S6/S8) when a demographic signal exists; skipped for S1/S4/S5/S7 (`hybrid.py._generate`).

## 21.5 Knowledge-Based Filtering (Q15â€“Q18)

**Q15. What constraints does knowledge-based filtering support?**
A: author (exact), publisher (exact), title_contains (literal substring), year_from/year_to (inclusive bounds), plus preferred_authors/preferred_publishers for soft ranking. `KnowledgeQuery` dataclass (`knowledge_based.py`).

**Q16. How are hard constraints vs. soft preferences distinguished?**
A: Hard constraints filter candidates conjunctively (must all match); soft preferences add +1 to `preference_score` each for author/publisher match and are used for ranking. If no hard constraints, require `preference_score > 0`.

**Q17. What happens with unsatisfiable constraints?**
A: Empty candidate set -> returns `[]` with `reason="no_candidates"` (tested in `test_hybrid.py` and `test_knowledge_based.py`).

**Q18. Where is knowledge-based used in the app?**
A: Direct endpoint `POST /api/v1/recommendations/knowledge-based`; hybrid scenario S5 (constraints present); account routing for `returning_user` with saved preferences (`accounts.recommend`, method="knowledge").

## 21.6 Content-Based Filtering (Q19â€“Q22)

**Q19. What features are used, and how are they vectorized?**
A: Title (tokenized, stopwords removed, prefix `t:`), author (`a:`), publisher (`p:`), decade (`d:YYYY0s`). Custom TF-IDF: sublinear TF `1+log(tf)`, smoothed IDF `log((1+N)/(1+df))+1`, L2-normalized rows, `min_df=2`. Stored as CSR + inverted index (`content_based.py`).

**Q20. How is cosine similarity computed efficiently?**
A: Since rows are L2-normalized, cosine = dot product. `_score_row` accumulates via the inverted index (`_post_rows`, `_post_data`, `_token_ptr`). `_top_positions` selects top scores with ISBN tie-break.

**Q21. How does `recommend_for_history` build a user profile?**
A: L2-normalized weighted mean of liked books' TF-IDF vectors (weights > 0 contribute); ranking = cosine to profile; all history entries excluded.

**Q22. How are new/cold items handled?**
A: `cold_start()` ranks unrated books with metadata by TF-IDF mass (similarity 0.0); `similar_books()` works for any indexable ISBN including interaction-free books; `is_indexable()` reports feature availability.

## 21.7 Collaborative Filtering (Q23â€“Q26)

**Q23. Is CF user-based or item-based?**
A: Item-based (verified in `collaborative.py`). Similarity computed between items over shared readers; recommendations generated by walking a target item's neighbors.

**Q24. What are the two feedback signals?**
A: Explicit (ratings 1â€“10, adjusted-cosine similarity, rating prediction) and implicit (rating==0 touches, binary cosine, no rating prediction). Never merged onto one scale.

**Q25. What is the rating prediction formula?**
A: `prediction = mean_u + sum(sim * (r_uj - mean_u)) / sum(|sim|)`, clipped [1,10]. Returns None for unknown/unsupported/no-evidence pairs (`predict_rating`).

**Q26. How are unknown users/items handled?**
A: Unknown user -> popularity fallback; unknown ISBN -> ignored/None; unsupported item (below min_item_support) -> excluded from scoring. `fallback_level="popularity"` flagged.



---\n

## 21.8 Matrix Factorization (Q27â€“Q30)

**Q27. What MF method is implemented, and what is the prediction formula?**
A: Biased matrix factorization with SGD: `r_hat(u,i) = mu + b_u + b_i + p_u^T q_i`. `mu` = fixed global mean. Implemented in `ExplicitMatrixFactorization` (`matrix_factorization.py`).

**Q28. Describe the training process.**
A: Minibatch SGD, fixed-seed initialization (`P,Q ~ N(0,0.01)`), fixed-seed row shuffling, per-batch gradients computed at batch-start params, updates via `_scatter_add` (stable sort + `np.add.reduceat` segment reduction) for exact duplicate-key accumulation. Validation RMSE drives early stopping; best epoch restored. Serving hyperparams: factors=16, lr=0.005, reg=0.1, epochs=30, seed=42.

**Q29. How does `predict_rating` work?**
A: `score = mu + b_u[u] + b_i[i] + dot(P[u], Q[i])`, clipped [1,10]. Returns None for unknown user/book. Exposed at `POST /api/v1/predictions/rating`.

**Q30. How does `recommend` work for a supplied history?**
A: Closed-form ridge solve for bias and factors from supplied ratings, then scores all items `scores = mu + bias + b_i + Q @ factors`, clip, top-N with ISBN tie-break and exclusions.

## 21.9 Hybrid System (Q31â€“Q36)

**Q31. List all 8 hybrid scenarios and their priority order.**
A: S5 explicit_preferences (constraints) > S7 new_book (query_isbn) > S8 no_usable_history > S4 liked_books > S1 existing_user > S6 incomplete_information > S2 new_user_demographics > S3 new_user_without_demographics. (`route_scenario`, first match wins.)

**Q32. What fusion strategies are supported, and what is the default?**
A: RRF (`score = sum w_m / (k + rank_m(i))`, k=rrf_k=60), Borda, weighted_score (per-source min-max normalization). Default = RRF (`HybridConfig.strategy="rrf"`).

**Q33. How are heterogeneous score scales handled?**
A: They are never mixed directly. Fusion operates on per-source ranks (RRF/Borda) or min-max normalized scores (weighted_score). Weights normalized over active sources.

**Q34. How are previously rated items excluded?**
A: `seen` = history_map keys + seen_isbns + all component training histories + query_isbn; applied in `_generate` and final output guard (`if isbn in excluded: continue`).

**Q35. What is the fallback strategy?**
A: Popularity fill for remaining slots when `len(ranked) < top_n`; appended items flagged `fallback_level="popularity"`. Cold scenarios use popularity as a candidate source.

**Q36. How does account-state routing differ from direct hybrid?**
A: `/users/me/recommendations` routes by persisted account state (existing_dataset_reader -> hybrid; returning_user with prefs -> knowledge; new_user -> cold_start). `/recommendations/hybrid` is unauthenticated and uses request-level info only.

## 21.10 Backend & API (Q37â€“Q41)

**Q37. How does the FastAPI lifespan work?**
A: `create_app` lifespan creates `UserStore`, `AccountService`, loads `RecommendationService` (fits models ~90s); stores on `app.state`; closes store on shutdown. `/health/ready` returns 503 until models ready.

**Q38. How is authentication implemented?**
A: Bearer token in `Authorization` header; `store.create_session` returns raw token, stores SHA-256 digest with 30-day expiry; `authenticate` validates via `session_user`; 401 `not_authenticated` on invalid/expired. Passwords hashed PBKDF2-HMAC-SHA256 (150k iterations, 16-byte salt).

**Q39. What are the 15 API endpoints?**
A: GET /health, GET /health/ready, POST /auth/register/login/logout, GET /auth/me, PUT /users/me/preferences, POST /users/me/reader-link/history/ratings/recommendations, POST /recommendations/hybrid, POST /recommendations/knowledge-based, POST /predictions/rating, GET /system/info. (OpenAPI at /docs.)

**Q40. How does rating persistence differ from model retraining?**
A: Ratings are persisted to SQLite (`ratings` table, CHECK 1â€“10) and used for history exclusion, but models are fit once at startup and NOT retrained per rating. Disclosed limitation.

**Q41. How are errors handled?**
A: `ServiceError` mapped to JSON `{"error":{"code","message"}}`; validation -> 422; unexpected -> 500 sanitized. Codes include `not_authenticated`, `unknown_isbn`, `unknown_user`, `rating_unavailable`, `not_ready`, `prediction_disabled`.

## 21.11 Database (Q42â€“Q44)

**Q42. What database technology and schema are used?**
A: SQLite (`src/api/store.py`). Tables: users, sessions, preferences, history, ratings. Thread-safe via RLock; `check_same_thread=False`.

**Q43. How are sessions and passwords secured?**
A: Tokens = `secrets.token_urlsafe(32)`, stored as SHA-256 digest; passwords = PBKDF2-HMAC-SHA256 salted hash; constant-time verify via `hmac.compare_digest`.

**Q44. What are the database limitations?**
A: Single local SQLite file; no password-reset/email-verification/rate-limiting/account-deletion; bearer tokens in localStorage (not HttpOnly cookies); no migration system beyond `CREATE TABLE IF NOT EXISTS`.

## 21.12 Frontend (Q45â€“Q47)

**Q45. How does the frontend communicate with the backend?**
A: Axios client (`api.ts`) with baseURL `VITE_API_BASE_URL || '/'`; bearer token from localStorage added via request interceptor; 401 interceptor clears session and redirects to `/login`. In production, Nginx proxies `/api` and `/health` to backend (same origin, no CORS).

**Q46. What are the frontend routes and guards?**
A: `/` Landing; `/login`, `/signup` (PublicOnlyRoute); `/dashboard`, `/onboarding`, `/recommend`, `/history`, `/profile` (ProtectedRoute). `auth.tsx` manages AuthContext with token bootstrap.

**Q47. What is the rating scale issue in the frontend?**
A: `History.tsx` rating select shows 1â€“10 ("value / 10"), not 1â€“5 as the assignment requires. Mismatch across schema/DB/UI.

## 21.13 Docker & Deployment (Q48â€“Q50)

**Q48. Describe the Docker Compose architecture.**
A: Two services: `backend` (Python 3.11, uvicorn :8000, published :8010) and `frontend` (Nginx :80, published :8080). Named network `bookwise-network`, volume `bookwise-data` for account DB. Frontend depends on backend `service_healthy`. Nginx proxies `/api`/`/health` to `bookwise-backend:8000`.

**Q49. How does the backend healthcheck work?**
A: `docker/healthcheck.py` probes `GET /health/ready`; exits 0 only on HTTP 200 (models fitted). Start period 150s covers the ~90s model fit.

**Q50. What deployment evidence is missing?**
A: No Linux server deployment, no server IP/hostname, no browser-access proof, Docker runtime not verified in this environment (daemon unavailable). These are mandatory assignment requirements not yet satisfied.

## 21.14 Difficult / Source-Code Questions (Q51â€“Q56)

**Q51. Explain `_scatter_add` in `matrix_factorization.py`.**
A: Accumulates `step * deltas` into `target` rows named by `keys`. Stable-sorts keys, uses `np.unique` + `np.add.reduceat` segment reduction, applies once per unique key. Avoids `np.add.at` duplicate-index path for exact accumulation. Used for user/item bias and factor SGD updates.

**Q52. Explain `_scatter_add` avoidance of `np.add.at`.**
A: `np.add.at` on duplicate indices is slow/unbuffered. `_scatter_add` sorts keys, sums once per unique key via reduceat, then applies `target[unique] += step * sums` â€” NumPy's fast unique-index path.

**Q53. Why does the hybrid engine avoid mixing raw score scales?**
A: Cosine [0,1], predicted rating [1,10], latent preference, and popularity counts are incommensurate. Fusion uses ranks (RRF/Borda) or min-max-normalized per-source scores (`_fuse`, `weighted_score`) so no scale dominates.

**Q54. How does `route_scenario` decide between a knowledge query and a seed ISBN when both are present?**
A: Constraints (S5) take precedence over query_isbn (S7) â€” first match wins. So a request with both constraints and a seed ISBN routes to S5.

**Q55. What is `knowledge_allowed` in the hybrid engine, and when is it applied?**
A: In S5 only, the full knowledge result defines an allowed ISBN set; after fusion, candidates not in `knowledge_allowed` are removed, guaranteeing hard constraints hold on every returned item.

**Q56. Why do submitted ratings not change the recommendation model?**
A: Models are fit once at startup from `ratings_clean.csv` and held as immutable snapshots. `store.save_rating` writes to SQLite but no refit is triggered. This is a disclosed design limitation (ratings affect exclusion only).

## 21.15 Summary

Students should be prepared to point to the exact file, function, and logic for each answer. The code is self-consistent; the main defense risks are the 1â€“5 rating mismatch, missing browse feature, missing dataset files in workspace, and unverified Docker/Linux deployment.



---\n

# Chapter 22 â€” Glossary and Technical Reference

## 22.1 Glossary

| Term | Meaning in BookWise |
|------|---------------------|
| Book-Crossing | Public book-rating dataset used by the project (~271k books, ~279k users, ~1.15M interactions). |
| Hybrid recommendation | Combining multiple recommendation approaches (here: demographic, knowledge-based, content-based, collaborative, matrix factorization) via switching and/or fusion. |
| RRF | Reciprocal Rank Fusion: `score(i) = sum_m w_m / (k + rank_m(i))`, k=60 by default. Hybrid serving default. |
| Cold start (new user) | User with no rating history; served via popularity pool / demographics / preferences. |
| Cold start (new item) | Item with no/no-few interactions; served via content-based metadata matching (seed ISBN) or cold_start. |
| Explicit feedback | User-provided rating (1â€“10 in implementation; assignment requires 1â€“5). |
| Implicit feedback | Rating==0 touch/view; treated as positive evidence, never a negative rating. |
| CF | Collaborative filtering (item-based here). |
| MF | Matrix factorization (biased MF + SGD for explicit; ALS for implicit, not served). |
| TF-IDF | Term frequencyâ€“inverse document frequency; content-based feature weighting. |
| PBKDF2 | Password-based key derivation function; used for password hashing (150k iterations). |
| Bearer token | Session token sent as `Authorization: Bearer <token>`. |
| SQLite | File-based relational database for account/session/preference/history/rating storage. |
| `bookwise-data` | Docker named volume holding the SQLite account database. |
| `export_manifest.json` | Manifest with SHA-256 fingerprints, schemas, row counts for processed CSVs. |
| S1â€“S8 | Hybrid scenarios (existing_user, new_user_demographics, new_user_without_demographics, liked_books, explicit_preferences, incomplete_information, new_book, no_usable_history). |

## 22.2 Important Files Reference

| File | Role |
|------|------|
| `src/recommenders/demographic.py` | Demographic cohort recommender + evaluation |
| `src/recommenders/knowledge_based.py` | Knowledge-based constraint/preference matching |
| `src/recommenders/content_based.py` | Content-based TF-IDF cosine recommender |
| `src/recommenders/collaborative.py` | Item-based collaborative filtering |
| `src/recommenders/matrix_factorization.py` | Biased MF (SGD) + implicit ALS + save/load |
| `src/recommenders/hybrid.py` | Hybrid engine: routing, fusion, fallback |
| `src/api/store.py` | SQLite account/session/preference/history/rating store |
| `src/api/accounts.py` | Account use cases, state detection, recommendation routing |
| `src/api/service.py` | RecommendationService: model lifecycle + query orchestration |
| `src/api/main.py` | FastAPI app, lifespan, routes, error handling |
| `src/api/schemas.py` | Pydantic request/response schemas |
| `src/api/config.py` | Settings from environment |
| `src/evaluation/comparison.py` | P@K/R@K/NDCG@K/RMSE/MAE + warm/cold benchmarks |
| `frontend/src/App.tsx` | React Router route definitions + guards |
| `frontend/src/api.ts` | Axios API client |
| `frontend/src/auth.tsx` | AuthContext, guards, 401 interceptor |
| `frontend/src/components.tsx` | Shell, BookList, RecommendationCard, ErrorNote, stateCopy |
| `frontend/src/pages/*.tsx` | Landing, Login, Signup, Dashboard, Onboarding, Recommend, History, Profile |
| `frontend/vite.config.ts` | Vite config + API proxy |
| `Dockerfile` | Backend image |
| `frontend/Dockerfile` | Frontend image (multi-stage) |
| `docker-compose.yml` | Compose stack (backend + frontend + network + volume) |
| `frontend/nginx.conf` | Nginx SPA fallback + API proxy |
| `docker/healthcheck.py` | Backend readiness probe |
| `.env.example` | Documented env defaults |
| `data/processed/export_manifest.json` | Processed dataset manifest |
| `data/DATA_DICTIONARY.md` | Field definitions |

## 22.3 Important Classes Reference

| Class | File | Role |
|-------|------|------|
| `DemographicConfig` | demographic.py | Cohort config (age bands, thresholds, prior) |
| `DemographicRecommender` | demographic.py | Age/location cohort popularity |
| `KnowledgeQuery` | knowledge_based.py | Constraints + preferences dataclass |
| `KnowledgeBasedRecommender` | knowledge_based.py | Constraint filter + preference rank |
| `ContentBasedRecommender` | content_based.py | TF-IDF cosine recommender |
| `CollaborativeRecommender` | collaborative.py | Item-based CF explicit/implicit |
| `InteractionMatrix` | matrix_factorization.py | CSR user-item store |
| `ExplicitMatrixFactorization` | matrix_factorization.py | Biased MF + SGD (served) |
| `ImplicitMatrixFactorization` | matrix_factorization.py | HKV ALS (not served) |
| `HybridConfig` | hybrid.py | Fusion config |
| `HybridRequest` | hybrid.py | Hybrid request dataclass |
| `HybridRecommender` | hybrid.py | Hybrid engine |
| `RecommendationService` | service.py | Model lifecycle + orchestration |
| `AccountService` | accounts.py | Account use cases + routing |
| `UserStore` | store.py | SQLite CRUD + auth hashing |
| `Settings` | config.py | Environment configuration |

## 22.4 Important Functions Reference

| Function | File | Role |
|----------|------|------|
| `route_scenario` | hybrid.py | Map facts to S1â€“S8 |
| `HybridRecommender.recommend` | hybrid.py | Generate + fuse + rank |
| `RecommendationService.load` | service.py | Load CSVs + fit all models |
| `RecommendationService.recommend_hybrid` | service.py | Hybrid endpoint orchestration |
| `RecommendationService.predict_rating` | service.py | MF rating prediction |
| `AccountService.recommend` | accounts.py | State-routed recommendations |
| `AccountService.detect_state` | accounts.py | Classify new/returning/reader |
| `UserStore.create_user` / `create_session` | store.py | Registration + session |
| `UserStore.hash_password` / `verify_password` | store.py | PBKDF2 hashing |
| `ranking_metrics` | comparison.py | P@K/R@K/NDCG@K/MAP |
| `rating_metrics` | comparison.py | RMSE/MAE |
| `run_warm` / `run_cold_users` | comparison.py | Warm/cold benchmarks |

## 22.5 Mathematical Formulas

- **Demographic score:** `(count * mean + prior * global_mean) / (count + prior)`
- **Knowledge preference_score:** sum of author/publisher match flags (0â€“2)
- **Content cosine:** dot product of L2-normalized TF-IDF vectors (in [0,1])
- **CF explicit prediction:** `mean_u + sum(sim*(r-mean_u))/sum(|sim|)`, clipped [1,10]
- **CF implicit:** weighted sum of binary cosine similarities
- **MF prediction:** `mu + b_u + b_i + dot(p_u, q_i)`, clipped [1,10]
- **MF loss:** `sum((r - r_hat)^2) + lambda*(||p_u||^2 + ||q_i||^2 + b_u^2 + b_i^2)`
- **RRF:** `score(i) = sum_m w_m / (k + rank_m(i))`
- **Borda:** `score(i) = sum_m w_m * (N_m - rank_m(i) + 1) / N_m`
- **Weighted score:** `score(i) = sum_m w_m * minmax(S_m(i))`
- **Precision@K:** hits / K
- **Recall@K:** hits / |relevant|
- **NDCG@K:** DCG / IDCG, `DCG = sum(hit_i / log2(i+2))`
- **RMSE:** `sqrt(mean((pred-actual)^2))`
- **MAE:** `mean(|pred-actual|)`

## 22.6 API Endpoints Reference

| Method | Endpoint | Auth | Purpose |
|--------|----------|------|---------|
| GET | /health | No | Liveness |
| GET | /health/ready | No | Readiness (models) |
| POST | /api/v1/auth/register | No | Register |
| POST | /api/v1/auth/login | No | Login |
| POST | /api/v1/auth/logout | Yes | Logout |
| GET | /api/v1/auth/me | Yes | Profile |
| PUT | /api/v1/users/me/preferences | Yes | Save preferences |
| POST | /api/v1/users/me/reader-link | Yes | Link reader ID |
| POST | /api/v1/users/me/history | Yes | Mark read |
| POST | /api/v1/users/me/ratings | Yes | Submit rating (1â€“10) |
| POST | /api/v1/users/me/recommendations | Yes | State-routed recs |
| POST | /api/v1/recommendations/hybrid | No | Hybrid recs |
| POST | /api/v1/recommendations/knowledge-based | No | Knowledge recs |
| POST | /api/v1/predictions/rating | No | MF rating prediction |
| GET | /api/v1/system/info | No | Model info |

## 22.7 Configuration Variables

| Variable | Default | Where used |
|----------|---------|------------|
| `BOOKWISE_WEB_PORT` | 8080 | Frontend host port (compose) |
| `BOOKWISE_API_PORT` | 8010 | Backend host port (compose) |
| `BOOK_CROSSING_ACCOUNT_DB` | `/var/lib/bookwise/bookwise.db` | SQLite path |
| `BOOK_CROSSING_PROCESSED_DIR` | `data/processed` | Dataset dir |
| `BOOK_CROSSING_ENABLE_MF` | "1" | Enable/disable MF |
| `BOOK_CORS_ORIGINS` | Vite origins | CORS allowlist |
| `OPENBLAS_NUM_THREADS` | 1 | BLAS threading |
| `BOOK_API_PROXY_TARGET` | `http://127.0.0.1:8000` | Vite proxy target |
| `VITE_API_BASE_URL` | `/` | Frontend API base |

## 22.8 Execution Commands

**Backend (local):**
```powershell
.venv/Scripts/python.exe -m pip install -r requirements.txt
$env:OPENBLAS_NUM_THREADS='1'
.venv/Scripts/python.exe -B -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

**Tests:**
```powershell
.venv/Scripts/python.exe -B -m unittest discover -s tests -v   # 161 tests
```

**Frontend (local):**
```powershell
cd frontend
npm install
npm run dev          # http://127.0.0.1:5173
npm run build        # tsc --noEmit && vite build
```

**Docker:**
```powershell
Copy-Item .env.example .env   # optional
docker compose up -d --build
docker compose ps
# Frontend: http://localhost:8080
# API docs: http://localhost:8010/docs
docker compose down           # keeps volume
docker compose down -v        # deletes account DB (destructive)
```

## 22.9 Source Files Not / Partially Documented

- `data/processed/books_clean.csv`, `users_clean.csv`, `ratings_clean.csv` â€” missing from workspace (only manifest present); structure documented from manifest/data dictionary.
- `data/raw/Books.csv`, `Users.csv`, `Ratings.csv` â€” missing (directory empty).
- Notebooks (`notebooks/*.ipynb`) â€” referenced but not line-by-line documented; they document preprocessing/experimentation phases.
- `Recommendation System & cloud Project.pdf` â€” exists; content not verified for required sections.
- `frontend/.dockerignore`, `tests/run_*.py` smoke scripts â€” listed but not exhaustively documented.



---\n

