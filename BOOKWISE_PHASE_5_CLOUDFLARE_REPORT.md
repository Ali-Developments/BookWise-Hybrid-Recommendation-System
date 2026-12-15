# BOOKWISE ? Phase 5 Cloudflare Tunnel Public Access Report

**Date:** 2026-12-15 06:09:42
**Scope:** Public HTTPS access to the already-verified local Docker Compose BookWise stack via Cloudflare Quick Tunnel. No Modal deployment, no paid services, no domain purchase, no dataset/model/DB changes, no commits/pushes.

## 1. Deployment architecture

**What this is (important):** Cloudflare Quick Tunnel provides **public HTTPS access to locally hosted Docker containers on this machine**. It is **not** a remote cloud VM and not a managed cloud deployment. Availability depends on this computer, Docker Desktop, and the `cloudflared` process remaining running.

**Architecture (unchanged from Phase 4):**
- Browser (public internet) -> `https://<random>.trycloudflare.com` (Cloudflare Quick Tunnel, HTTPS)
- `cloudflared` (local process) -> `http://localhost:8080` (only the Nginx frontend is exposed)
- `bookwise-frontend` (Nginx container, port 8080 host -> 80 container) serves React SPA and **same-origin proxies** `/api/*` and `/health/*` to backend
- `bookwise-backend` (FastAPI/Uvicorn container, port 8010 host -> 8000 container, internal service name `bookwise-backend`) handles API/model inference
- SQLite account DB persisted in Docker named volume `bookwise-phase4-data` mounted at `/var/lib/bookwise` (`/var/lib/bookwise/bookwise.db`)
- Book-Crossing processed data baked into backend image (`/app/data/processed`), read-only

**Security/production posture checked before exposure:**
- `cloudflared` targeted only `http://localhost:8080` (frontend). It did **not** target backend port 8010 directly.
- Backend direct host port 8010 remains bound locally by Docker Compose (existing Phase 4 config) but was not exposed through the tunnel; public access path is frontend same-origin proxy.
- Public `/docs` check through tunnel returned SPA index (not Swagger UI) ? backend docs are not exposed as a public Swagger page through the Nginx SPA route. (`reports/phase5/public_docs_check.txt`)
- Frontend uses same-origin API base (`VITE_API_BASE_URL || '/'`) and bearer auth; no localhost/127.0.0.1 requests observed in browser during public E2E (`reports/phase5/playwright_public_e2e.json`).
- No test credentials/secrets exposed in report artifacts; disposable test account password not logged.
- CORS config inside backend remains explicit (localhost origins) but browser uses same-origin Nginx proxy (no cross-origin browser dependency).

## 2. Public HTTPS URL

- **Public URL:** [EPHEMERAL_CLOUDFLARE_QUICK_TUNNEL_URL]
- Evidence: `reports/phase5/public_url.txt`
- Cloudflared log (sanitized URL capture): `reports/phase5/cloudflared.log`
- Public health check: `reports/phase5/public_health.txt` (HTTP 200, `{"status":"ready"}`)
- Public home check: `reports/phase5/public_home.txt`

> Note: Quick Tunnel URLs are ephemeral and change when the tunnel restarts.

## 3. Actual verification results

### Pre-exposure / runtime checks (real)
- Docker Engine: 28.3.2; Docker Compose: v2.39.1-desktop.1
- Existing Phase 4 stack started/verified: `bookwise-phase4` (backend healthy, frontend healthy)
- Readiness: `GET /health/ready` => 200 `{"status":"ready"}`
- Persistent volume present: `bookwise-phase4-data` mounted to `/var/lib/bookwise`
- Backend DB path confirmed inside container: `/var/lib/bookwise/bookwise.db`; CORS origins explicit (`http://localhost:8080,http://127.0.0.1:8080`)

### Cloudflare tunnel
- `cloudflared` was not installed; downloaded official Windows release (`cloudflared version 2026.12.0`) to temp location and used it.
- Quick Tunnel started against `http://localhost:8080` only.
- Public URL captured: [EPHEMERAL_CLOUDFLARE_QUICK_TUNNEL_URL]

### Public E2E (Playwright, real browser against public HTTPS URL)
Evidence: `reports/phase5/playwright_public_e2e.json`, screenshots in `reports/phase5/screenshots/`.

Passed (22/23 recorded steps; 1 initial selector-miss artifact recorded, then passed with correct selector):
- Landing page loads over public HTTPS URL
- Registration works
- Onboarding/preferences saved and recommendations shown (10 cards)
- Dashboard loads
- Logout redirects to login
- Invalid login shows error
- Valid login works (including after invalid attempt)
- Catalog loads with books (12 cards)
- Catalog search by title (Clara Callan)
- Catalog search by ISBN (0002005018)
- Rating control present (5 stars)
- 5-star rating saved
- Rating updated to 3 stars
- Reading history shows rated book
- History form rating saved
- Profile shows account/preferences/ratings
- Personalized/hybrid recommendations returned (10 cards)
- DB persistence after relogin (history/ratings still present)
- Mobile responsiveness screenshots captured (390x844)
- No localhost/127.0.0.1 browser requests during public run
- Public URL is HTTPS

**Artifact note:** The JSON includes one early failed check (`catalog loads with books - cards=0`) caused by a Playwright selector mismatch (`.book-card, article` vs actual `.catalog-card`) during the scripted run; the immediately following check with the correct selector passed (`cards=12`). Captured screenshots confirm catalog loaded.

## 4. Modified files

- `scripts/start-bookwise-public.ps1` (new) ? starts Docker stack, waits for readiness, downloads official cloudflared if missing, starts Quick Tunnel to localhost:8080, captures URL/PID/logs.
- `scripts/stop-bookwise-public.ps1` (new) ? stops only the recorded BookWise cloudflared PID (if it matches) and runs `docker compose -p bookwise-phase4 down`; **does not remove volumes**; does not stop unrelated processes.
- `BOOKWISE_PHASE_5_CLOUDFLARE_REPORT.md` (new)
- `reports/phase5/*` (new evidence/screenshots/logs; sanitized)

No application code, dataset, model, Docker app config, or DB schema changes.

## 5. Startup and shutdown instructions

### Start (public access)
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-bookwise-public.ps1
```
What it does: `docker compose -p bookwise-phase4 up -d`, waits for `http://localhost:8080/health/ready`, starts Cloudflare Quick Tunnel to `http://localhost:8080`, writes URL to `reports/phase5/public_url.txt` and PID to `reports/phase5/cloudflared.pid`.

### Stop (preserve DB)
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\stop-bookwise-public.ps1
```
What it does: stops only the recorded BookWise cloudflared tunnel PID (if matching), then `docker compose -p bookwise-phase4 down`. **Preserves `bookwise-phase4-data` volume (DB/users/ratings/history/preferences).** Does not stop unrelated cloudflared processes.

### Manual equivalents
```powershell
docker compose -p bookwise-phase4 up -d
C:\Users\alimo\AppData\Local\Temp\cloudflared\cloudflared.exe tunnel --url http://localhost:8080
# stop:
docker compose -p bookwise-phase4 down   # keeps volume
```

## 6. Screenshots and evidence

Screenshots (`reports/phase5/screenshots/`):
- `01-landing.png`, `02-signup-filled.png`, `03-after-signup.png`, `04-onboarding-filled.png`, `05-onboarding-results.png`
- `06-dashboard.png`, `07-after-logout.png`, `08-invalid-login.png`, `09-after-login.png`
- `10-catalog.png`, `11-search-title.png`, `12-search-isbn.png`
- `13-five-stars-selected.png`, `14-rated-5.png`, `15-updated-to-3.png`
- `16-history.png`, `17-history-form-rated.png`, `18-profile.png`, `19-recommendations.png`
- `21-history-after-relogin.png`, `22-mobile-landing.png`, `23-mobile-catalog.png`, `24-mobile-dashboard.png`

Logs/artifacts:
- `reports/phase5/public_url.txt`
- `reports/phase5/public_health.txt`
- `reports/phase5/public_home.txt`
- `reports/phase5/public_docs_check.txt`
- `reports/phase5/cloudflared.log`
- `reports/phase5/cloudflared.pid`
- `reports/phase5/playwright_public_e2e.json` (sanitized)

## 7. Hosting limitations

- **Not a remote VM/cloud host.** Runs on this local machine; public URL works only while Docker + tunnel process + machine/network stay up.
- **Quick Tunnel URL is ephemeral** (changes on restart); no stable custom domain.
- **No uptime/SLA/scaling guarantees**; single-machine, single-compose deployment.
- Local machine sleep/shutdown/network changes will break access.
- Cloudflare Quick Tunnel is suitable for demo/evaluation, not production hosting.
- Backend port 8010 is still published on localhost by the existing compose file (not tunneled); acceptable for local dev but should be removed/firewalled for stricter exposure.

## 8. Academic requirement compliance assessment

- Dockerized deployment: **Yes** (existing verified Docker Compose stack used).
- Public accessibility over HTTPS: **Yes** (Cloudflare Quick Tunnel public HTTPS URL verified).
- Real Linux-containerized app behavior preserved: **Yes** (same Phase 4 images/stack).
- Persistent DB across restarts: **Yes** (named volume; relogin/history persistence verified; shutdown script preserves volume).
- No paid services/card/domain required: **Yes**.
- **Caveat vs "remote cloud VM" requirement:** this is **not** a remote cloud VM; it is public access to locally hosted Docker containers. If the grader requires an actual remote Linux VM, use the Phase 5A VM comparison and deploy the same Docker Compose stack there.

## Final status

- App + tunnel left running.
- Public URL: [EPHEMERAL_CLOUDFLARE_QUICK_TUNNEL_URL]
- No commits/pushes made.
