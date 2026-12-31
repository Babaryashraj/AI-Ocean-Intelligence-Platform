# AI Ocean Intelligence Platform

**Marine Environment Monitoring and Prediction** — React 18 / Vite 6 frontend + FastAPI Python 3.11 AI service.

## System Architecture

```mermaid
flowchart LR
    UI["React 18 + Vite 6 + Tailwind v4<br/>(localhost:5173)"] --> API["FastAPI Service (Python 3.11)<br/>(127.0.0.1:8000)"]
    API --> M1["Module 1: YOLOv8x<br/>Marine Debris"]
    API --> M2["Module 2: U-Net++<br/>Oil Spill (GeoTIFF)"]
    API --> M3["Module 3: ResNet18<br/>HAB (10-band S2)"]
    API --> M4["Module 4: SegFormer MiT-B5<br/>Coral Reef (95 cls)"]
    API --> M5["Module 5: BioCLIP 2.5 + LoRA<br/>Coral Bleaching (386/386)"]
    API --> M10["Module 10: YOLO11x<br/>MBARI Marine Animals (29 cls)"]
    API --> M6["Module 6: IMD Weather<br/>(env creds + IP whitelist)"]
    API --> M7["Module 7: GFW Vessels<br/>(historical API + snapshot)"]
    API --> M8["Module 8: Illegal Fishing<br/>(screening + MPA ref)"]
    API --> M9["Module 9: Coral Health<br/>(honest unavailable status)"]
    M8 --> DB["MongoDB (optional)<br/>illegal_fishing_assessments"]
    M2 --> OUT["ai_service/outputs/<br/>Safe GeoTIFF downloads"]
```

## Architecture Review: Is Node.js / Express Required?

No Node.js/Express backend exists in the workspace, and **one is not required** for the current system:
- React communicates directly with FastAPI over HTTP (`VITE_API_BASE_URL=http://127.0.0.1:8000`) with explicit `CORSMiddleware`, upload size validation (`MAX_UPLOAD_MB=100`), path-traversal protection, and Pydantic validation.
- MongoDB persistence for Module 8 (`ai_ocean_intelligence.illegal_fishing_assessments`) is already implemented directly in `models/illegal_fishing/illegal_fishing_persistence_routes.py` using `pymongo` with TLS (`certifi`) and unique `event_id` upsert deduplication.
- Adding a Node/Express proxy without existing business logic or authentication requirements would duplicate routing and add operational overhead.

## Quick Start (Windows)

### Option A — One-Click Batch Scripts (Recommended)
- `start_all.bat` — launches FastAPI (`127.0.0.1:8000`) and React (`localhost:5173`) in separate windows.
- `start_ai_service.bat` — starts only the FastAPI backend using `ai_service\.venv\Scripts\python.exe`.
- `start_frontend.bat` — starts only the Vite frontend (`npm run dev`).
- `stop_services.bat` — stops processes listening on ports `8000` and `5173`.

### Option B — Manual Commands
```powershell
# Terminal 1 — FastAPI AI Service (bound to localhost only)
cd ai_service
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000

# Terminal 2 — React Frontend
cd frontend
npm run dev
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`
Frontend UI: `http://localhost:5173`

## Optional Environment Configuration (`ai_service/.env`)

Copy `ai_service/.env.example` to `ai_service/.env` to enable external services (never commit `.env` files):
- `GFW_API_TOKEN` — live Global Fishing Watch historical queries (Module 7)
- `IMD_JWT_TOKEN`, `IMD_API_KEY` — live IMD `cityforecast` API (Module 6; also requires IMD IP whitelisting)
- `MONGODB_URI`, `MONGODB_DB_NAME` — MongoDB persistence for Module 8 `/save` & `/history`
- `MAX_UPLOAD_MB` — upload size limit (default `100`)
- `LAZY_LOAD_MODELS` — `false` (eager) or `true` (load each model on first request to reduce startup RAM)
- `GEMINI_API_KEY`, `GEMINI_MODEL` — backend-only Gemini credential and model (`gemini-3.8-flash` default; this workspace's configured model is supplied by `ai_service/.env`; requires `google-genai==3.12.0` v3 Interactions API schema)
- `GEMINI_TIMEOUT_SECONDS`, `GEMINI_MAX_RETRIES` — provider request deadline and bounded transient retry count (exponential backoff with jitter + `Retry-After` capped at 30 s for HTTP 503/429)
- `OCEAN_CA_BUNDLE` — optional path to a local PEM CA bundle for strict TLS verification (raises a clear `FileNotFoundError` if configured to a missing file; falls back to `certifi.where()` when unset). On Windows machines running Avast SSL/TLS scanning, generate an untracked bundle outside the repo using `ai_service\.venv\Scripts\python.exe ai_service\scripts\build_ca_bundle.py`, which verifies the exact SHA-1 thumbprint, subject CN, validity window, and X.509 `CA=True` flag before writing `%LOCALAPPDATA%\AI_Ocean_Intelligence\certs\ocean_ca_bundle.pem`. Never commit the generated bundle or disable TLS verification.
- `INTELLIGENCE_API_TOKEN` — backend bearer token required for report access/PDF, Gemini assessment/report generation, approval, and submission/case recording

The reporting subsystem saves to the shared MongoDB database when `MONGODB_URI` is configured. With no URI, local development uses SQLite in `ai_service/outputs/intelligence.sqlite3`. Gemini credentials are never sent to the browser. Current official CPGRAMS and CPCB plastic-waste grievance pages are assisted manual channels; this project has no authorized government submission API adapter.

### Location-first & two-portal expansion status

Incident creation accepts explicitly user-selected coordinates and stores a GeoJSON point (longitude first) with source and visibility metadata. Locations default to restricted and unverified, and radius search returns only explicitly public incident points. Implemented modules now include Identity & RBAC (`/api/v1/identity`), Public/Researcher Portal (`/api/v1/portal` + `/portal`), Government Case Management Portal (`/api/v1/government` + `/government` + assisted manual submission packages & resolution report), Location Intelligence (`/api/v1/location` + enhanced `/marine-map` with reverse geocoding, dataset provenance, and category/state filtering), MarineGuide AI (`/api/v1/marineguide` + `/marine-guide`), Unified Data Ingestion (`/api/v1/ingestion` + `/data-ingestion`), AI Model Orchestration (`/api/v1/models`), and MongoDB-backed rate limiting (`RATE_LIMIT_BACKEND`). Still **not implemented**: device GPS permission, EXIF/GeoTIFF metadata extraction into incident records, official bundled coastal/EEZ/CRZ jurisdiction polygons, object-storage uploads (local disk is used), autonomous cron scheduler / live CDSE/Copernicus downloads, multi-class coral disease checkpoint (Module 9), MFA/SSO, and live government portal submission APIs (assisted manual only). See [the reconciled phase plan](docs/MASTER_PLATFORM_PHASE_PLAN.md), [API_DOCS.md](API_DOCS.md), and [TEST_REPORT.md](TEST_REPORT.md) for exact verification status.

### Environmental intelligence workflow

- `/environmental-intelligence` lists existing module readiness and accepts user-supplied model output as evidence. Existing inference routes do not persist historical outputs automatically.
- `/ai-report-center` opens, edits, previews, downloads and approves versioned reports.
- `/government-submissions` opens an official channel and records a user-provided acknowledgement only after an external submission is completed.
- `/case-tracking` lists acknowledgement-backed cases and their manually entered status.

Evidence records keep model predictions separate from verified input facts. Evidence is grouped only when coordinates are within 25 km, observation timestamps within 72 hours, and the user supplies a shared-context explanation; the explanation remains unverified. Missing location stays missing and is flagged. Authority categories are routing suggestions and need manual jurisdiction review.

### Frontend/API integration notes

- The central browser API base is `VITE_API_BASE_URL` in `frontend/.env` (local default `http://127.0.0.1:8000`, with no `/api` suffix). Vite listens on `http://localhost:5173` and now fails at startup if that port is taken instead of silently moving to a port the backend may not allow.
- The API base and default CORS origins were verified for the local frontend. Both backend and Vite must be running; `start_all.bat` starts both. After editing `frontend/.env`, restart Vite.
- `/environmental-intelligence` loads module status, Gemini/backend capability, and incidents independently. If Atlas returns 503, the page preserves healthy API/Gemini status and reports the database issue separately.
- Report IDs are selected from the protected saved-report list or passed by the incident creation workflow. The browser action token stays in component memory and is sent only as a bearer header to protected routes.
- The latest reporting implementation and live integration measurements are recorded at the top of `TEST_REPORT.md`. The live test used MongoDB Atlas and Gemini, created and removed only TEST ONLY coral records, inspected the generated PDF, and did not contact a government portal.
- Government submissions remain assisted manual only. Report approval is protected; recording an acknowledgement requires explicit human confirmation and an actual reference supplied by the user. The downloadable evidence package includes structured report data and an evidence manifest; it does not pull arbitrary files from disk.

## 10-Module Status Matrix

| # | Module | Route | Backend Endpoint | Status |
| --- | --- | --- | --- | --- |
| 1 | Marine Debris | `/debris-detection` | `POST /api/marine-debris/detect` | Verified |
| 2 | Oil Spill | `/oil-spill` | `POST /api/oil-spill/detect` | Verified (predictions not confirmed spills) |
| 3 | HAB Detection | `/hab-detection` | `POST /api/hab/detect` | Verified (field validation required) |
| 4 | Coral Reef | `/coral-reef` | `POST /api/coral-reef/segment` | Verified (95 benthic classes) |
| 5 | Coral Bleaching | `/coral-bleaching` | `POST /api/v1/coral-bleaching/detect` | Verified (`386/386` strict LoRA tensors) |
| 6 | Cyclone & Weather | `/weather` | `GET /api/v1/weather/forecast` | Wired; live IMD blocked by creds/IP whitelist |
| 7 | Vessel Tracking | `/vessels` | `GET /api/v1/vessels/fishing-activity` | Wired; snapshot verified, live GFW needs token |
| 8 | Illegal Fishing | `/illegal-fishing` | `POST /api/v1/illegal-fishing/analyze` | Wired; snapshot & MPA ref verified, MongoDB needs URI |
| 9 | Coral Health | `/coral-health` | `GET /api/v1/coral-health/health` | Honest unavailable (no open multi-class disease checkpoint) |
| 10 | Marine Animals | `/marine-animals` | `POST /api/v1/marine-animals/detect` | Verified (29 benthic supercategories, `CC-BY-4.0`) |

## Running Tests

```powershell
ai_service\.venv\Scripts\python.exe -m pytest ai_service\tests\test_api_and_models.py -v -s
cd frontend; npm run build
```

## Inference behavior and validation limits

Large model calls run in one serialized worker thread. This keeps health checks and CORS handling responsive while bounding concurrent CPU/RAM demand. CPU PyTorch uses at most 8 threads by default; set `OCEAN_TORCH_NUM_THREADS` in `ai_service/.env` to tune for the host. Coral reef and bleaching browser requests allow 90 seconds, and marine animal requests allow 45 seconds, based on local CPU measurements; other requests use `VITE_API_TIMEOUT_MS` (120 seconds in the local frontend `.env`).

Run one model-serving process at a time on CPU-only machines. A verification run with the existing server plus a second pytest process loaded both full model sets and left about 1 GB RAM free; the concurrent run showed severe paging and could not complete BioCLIP inference in six minutes. This is a host-capacity limit, not evidence that loading occurs per request.

CoralscapesV2 reports its actual 96 taxonomy IDs and requires field validation. HAB output is a 256×256 patch classification, not bloom-boundary segmentation; its checkpoint does not include training preprocessing metadata, so verify band order and normalization against the training source before operational use. Marine animal detection is restricted to 29 deep-sea benthic supercategories; it does not detect sea turtles, seabirds, or marine mammals. Module 9 remains unavailable without an independent multiclass coral disease checkpoint.

## Security Notes

- Backend binds to `127.0.0.1` by default (not publicly exposed).
- `.gitignore` excludes `.env`, `.venv/`, `node_modules/`, checkpoints (`*.pt`, `*.pth`, `*.safetensors`), backups, and generated GeoTIFF outputs.
- Safe upload reading enforces `MAX_UPLOAD_MB` (`413`) and rejects empty files (`400`).
- `/api/outputs/{filename}` enforces strict regex `oil_mask_[a-f0-9]{8}\.tif` to block path traversal.
- Secrets are never logged or returned by `/api/health` (boolean readiness flags only).
# Phase 2 identity foundation (Batch 1 completed)

The backend exposes `/api/v1/identity` for public and researcher registration, email verification (with resend), account login/logout, password reset, profile updates (`PATCH /me`), organization applications (with applicant acknowledgement and admin notifications), platform-admin manual organization approval/rejection (with decision emails and state guards), organization-scoped officer invitations/resend/suspension, incident ownership and jurisdiction-scoped assignment, and platform-admin audit logs.

Security hardening in Batch 1:
- Sliding-window rate limiting enforced across all sensitive endpoints (`login`, `register/*`, `verify-email`, `verification/resend`, `password-reset/*`, `organizations/apply`, `officers/activate`, `platform-admin/bootstrap`).
- Non-enumerating duplicate registration responses (HTTP 202) and constant-time dummy `scrypt` verification on unknown-email logins.
- Atomic single-use token claim helper on MongoDB (`find_one_and_update`), CRLF header-injection guard in SMTP delivery, HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Cache-Control: no-store` on `/api/v1/identity/*`), and explicit CORS methods/headers.
- `create_owned_incident` now writes exclusively through the fail-closed MongoDB identity store (never SQLite or `intelligence_router.store`).

The React app wraps identity pages inside `AppShell`, uses `VITE_API_BASE_URL` via `frontend/src/config/env.js` (fixing the previous `VITE_API_URL` mismatch), persists opaque session tokens in `sessionStorage` with `/me` validation on refresh, enforces `<RequireAuth>` route guards, shows role-based sidebar/topbar navigation, and provides live portals for public/researcher owned incidents & reports, government officers/jurisdiction assignment, and platform-admin organization review + audit logs.

Configure `AUTH_SESSION_SECRET` (at least 32 characters), `AUTH_SMTP_HOST`, `AUTH_EMAIL_FROM`, optional `AUTH_SMTP_PORT`/`AUTH_SMTP_USER`/`AUTH_SMTP_PASSWORD`, `AUTH_PUBLIC_BASE_URL`, and comma-separated `PLATFORM_ADMIN_EMAILS` in `ai_service/.env`. Identity routes require MongoDB and return 503 when MongoDB is unavailable; they refuse SQLite even if `MONGODB_URI` is absent. Government organization accounts are pilot-labelled; manual approval does not imply an official government partnership. See [Phase 2 identity setup](docs/PHASE2_IDENTITY_SETUP.md), [API_DOCS.md](API_DOCS.md), [TEST_REPORT.md](TEST_REPORT.md), and [docs/MASTER_PLATFORM_PHASE_PLAN.md](docs/MASTER_PLATFORM_PHASE_PLAN.md).

Latest verification (2026-12-30 Batch 1 final run):
- Mocked backend identity suite (`pytest ai_service/tests/test_identity.py -v`): **14 passed** (`11.92 s`).
- Reporting/location regression suite (`LAZY_LOAD_MODELS=true pytest ai_service/tests/test_intelligence.py -v`): **15 passed** (`82.05 s`).
- Frontend production build (`npm --prefix frontend run build`): **PASS** (`2,228` modules, `27.51 s`).
- FastAPI check: **33** `/api/v1/identity` routes, `401` + security headers (`no-store`, `nosniff`, `DENY`, `strict-origin-when-cross-origin`), CORS allowed `localhost:5173` (`200`) and rejected `evil.example` (`400`).
- Live Gmail SMTP STARTTLS auth (`3,371.0 ms`) and test email delivery (`6,203.3 ms`): **PASS** (configured sender address only).
- Live MongoDB Atlas (`152.59.63.103`): **PASS** — `ping: {'ok': 1}` (`18` collections, `6,383.4 ms`), all 10 collections' named indexes verified, and live public / researcher / password-reset / government flows all passed with exact before/after cleanup (`0` leftover test records). (Email dispatch inside the Atlas CRUD script was captured in memory; live SMTP delivery was tested separately.)

# Phase 2 Batch 2 & Batch 3 (Public/Researcher + Government Portals)

- **`/api/v1/portal`** (`ai_service/portal_router.py`): public/researcher dashboard, incident CRUD/submit with automatic single-match GeoJSON jurisdiction routing (`manual_routing_required` otherwise), SHA-256/magic-byte file uploads (including government `field_inspection` / `before_evidence` / `after_evidence` roles with captions), on-demand 6-model inference hooks, Gemini draft report generation, versioned report editing, PDF export, in-app notifications, and filtered public timeline (internal remarks hidden from reporters).
- **`/api/v1/government`** (`ai_service/government_router.py`): organization-scoped dashboard KPIs (incoming, pending acknowledgement, assigned, active investigations, action taken, resolved, rejected, category/location/priority breakdowns, recent activity), case queue filtering, manual `platform_admin` routing, acknowledgement, officer assignment, priority justification, evidence verification, official remarks (`public_visible` toggle), recorded field actions taken, additional evidence requests, mandatory reasons on `resolved`/`rejected`, resolution role enforcement (`resolution_verifier`/`government_admin`/`platform_admin`), and organization-scoped audit logs.
- **GeoJSON jurisdiction & officer admin** (`ai_service/identity_router.py`): validated WGS84 GeoJSON `Polygon`/`MultiPolygon` storage with closed-ring validation and hole-aware ray-casting, privilege-escalation fix on `PUT /organizations/{id}/jurisdiction`, officer role/jurisdiction updates (`PATCH /organizations/{id}/officers/{user_id}`), and officer reactivation (`POST /organizations/{id}/officers/{user_id}/activate`).
- **Frontend wiring:** `/portal` now renders `PublicResearcherPortalPage` (for `public_user`/`researcher`) or `GovernmentPortalPage` (for government roles); `/government` provides a dedicated role-guarded government portal route; `/admin/organizations` adds GeoJSON jurisdiction verification and a manual incident routing queue.
- **Imported-container verification note (2026-12-30):** No `.env`, MongoDB Atlas/SMTP credentials, `pip`/`pytest`, or `.pt`/`.pth`/`.safetensors` model checkpoints are present in this container. Python syntax (`py_compile`), pure-stdlib GeoJSON validation/hole-exclusion assertions (8 checks), and the React/Vite production build & lint are verified here; live Atlas, SMTP, 6-model inference, and `pytest` suites require the deployment/author environment. See [TEST_REPORT.md](TEST_REPORT.md).
