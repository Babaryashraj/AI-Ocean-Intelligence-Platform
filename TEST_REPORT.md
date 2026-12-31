# Verified Test Report

## Reconciled Status Matrix — Batch 2 Final Audit + Batch 3 Implementation (2026-12-30)

This matrix reconciles earlier chronological sections and strictly separates **implemented code**, **checks executed in this imported container**, **historical live runs recorded on the author's Windows machine**, **checks blocked/unverified here**, and **not implemented** vision items. No live test results are fabricated.

| Area / Capability | Status | Evidence / Exact Measurement |
| --- | --- | --- |
| Identity & RBAC backend (`/api/v1/identity`) | **Implemented + Locally syntax-checked** | `identity_router.py` hardened (privilege escalation fix on `PUT /organizations/{id}/jurisdiction`, GeoJSON ring validation + hole exclusion, officer `PATCH` update + `POST /activate`). `python3 -m py_compile` PASS. Historical author run: `test_identity.py` 14/14 PASS (mocked). |
| Public/Researcher Portal (`/api/v1/portal` + `PublicResearcherPortalPage.jsx`) | **Implemented + Locally syntax-checked** | Wired into `/portal` via `ProtectedPortalPage`; auto-routing on submit, public timeline sync (assigned org, officer, public remarks, actions taken, field/before-after evidence badges, resolution/rejection reasons), internal remarks hidden from reporters. `py_compile` PASS. |
| Government Portal (`/api/v1/government` + `GovernmentPortalPage.jsx` + `/admin/organizations`) | **Implemented + Locally syntax-checked** | Dashboard KPIs, case queue filters, evidence verification, field/before-after uploads, AI report PDF review, acknowledge, officer assignment, priority justification, official remarks (`public_visible`), action taken, mandatory resolve/reject reasons, resolution role guard, GeoJSON editor, manual routing queue, org-scoped audit logs. `py_compile` PASS. |
| GeoJSON Polygon/MultiPolygon validation & hole exclusion | **Locally tested (stdlib Python)** | 8/8 pure-stdlib assertions extracted via `ast` from `identity_router.py` passed (`Polygon` with hole, `MultiPolygon`, unclosed ring 400, out-of-range WGS84 400, boolean coord 400). |
| Lifecycle test suite (`ai_service/tests/test_government_portal.py`) | **Implemented; pytest NOT run in this container** | `py_compile` PASS; container `/usr/bin/python3` has no `pip`/`pytest`/`fastapi`. Must be executed in deployment/author venv. |
| MongoDB Atlas live connectivity & persistence | **Live tested (historical only); NOT verified in this container** | No `.env` or `MONGODB_URI` exists in this container. Historical Batch 1 author run reported `ping: {'ok': 1}`, 18 collections, named indexes, and cleaned-up CRUD flows; earlier runs saw transient TLS `ServerSelectionTimeoutError`. |
| SMTP email configuration & delivery | **Live tested (historical only); NOT verified in this container** | No `AUTH_SMTP_*` env vars exist in this container. Historical Batch 1 author run reported Gmail STARTTLS auth (`3,371.0 ms`) and sender-only delivery (`6,203.3 ms`); Atlas CRUD script captured emails in memory. |
| 6 AI models (YOLOv8x, U-Net++, ResNet18, SegFormer, BioCLIP+LoRA, YOLO11x) | **NOT verified in this container** | Checkpoints (`*.pt`, `*.pth`, `*.safetensors`) are `.gitignore`d and absent in this container; only sample files (`debris.jpg`, `fathomnet_benthic_sample.jpg`, `sentinel1_oil_test.tif`, `sentinel2_hab_test.tif`) exist. Historical Windows log noted an upstream PyTorch access violation during non-lazy `load_coral_bleaching_model` (`torch/storage.py:476`). |
| Upload, incident, report generation & PDF API integration | **Live tested (historical Batch 1/report run only); NOT re-run here** | Historical live report/PDF run passed for legacy coral report workflow (see section below). Batch 2/3 `/api/v1/portal` + `/api/v1/government` live integration requires Atlas + Gemini + weights + `pytest`. |
| Public/researcher ownership isolation | **Code verified + test coverage added** | Server-side `_can_view_incident`, `_incident_in_org_scope`, and `public_visible` history/remarks filtering checked in code; automated `pytest` assertions live in `test_identity.py` and `test_government_portal.py` (awaiting execution in Python venv). |
| MarineGuide AI location-aware chatbot (`/api/v1/marineguide` + `MarineGuidePage.jsx`) | **Implemented + Locally syntax/logic checked; Live Gemini NOT verified here** | Reuses `gemini_service.py` strict TLS + retries, PII scrubbing (`scrub_pii`), urgency escalation (`detect_urgency`), topic/location/owner-only incident grounding, rate limit, conversation CRUD. `py_compile` + stdlib assertions PASS; live chat returns honest HTTP 503 without `GEMINI_API_KEY`. |
| Location intelligence, reverse geocoding & GeoJSON datasets (`/api/v1/location` + `MarineMapPage.jsx`) | **Implemented + Locally syntax/logic checked** | WGS84 Point/Polygon/MultiPolygon validation, `haversine_km`, configurable reverse geocoding (`none|nominatim|opencage|mapbox`), boundary dataset provenance registry, category/state public GeoJSON search. `py_compile` + stdlib assertions PASS. Official coastline/EEZ/CRZ polygons are NOT bundled. |
| Unified marine data ingestion (`/api/v1/ingestion` + `DataIngestionPage.jsx`) | **Implemented + Locally syntax/logic checked; External connectors blocked without creds** | Covers manual image, GeoTIFF, Sentinel-1/2 CDSE STAC, Copernicus Marine, IMD, GFW; EPSG:4326 bbox normalization, SHA-256 dedup, bounded retries, failure log. `py_compile` + stdlib assertions PASS. No live satellite/CMEMS download or autonomous cron scheduler runs. |
| AI model orchestration & readiness (`/api/v1/models` + `DataIngestionPage.jsx` + `SettingsPage.jsx`) | **Implemented + Locally syntax-checked; Weights absent in container** | Real-time checkpoint audit & optional cached SHA-256 for 6 models, separate honest `coral_disease_module_9` status, combined external service readiness, admin load probe. |
| Assisted government submission adapters, resolution report & notification retry | **Implemented + Locally syntax/logic checked** | `cpgrams_manual`, `cpcb_pwm_manual`, `state_pcb_manual` (`api_supported: false`, `official_submission_performed: false`); structured resolution report; fixed `send_email_safe(send_email, ...)` signature in notification retry. `py_compile` + stdlib assertions PASS. |
| Multi-worker rate limiter & security headers | **Implemented + Locally syntax/logic checked** | `rate_limits.py` supports `RATE_LIMIT_BACKEND=auto|mongodb|memory` with TTL counter & `SlidingWindowLimiter` fallback; `Cache-Control: no-store` extended to `/api/v1/government`, `/api/v1/marineguide`, `/api/v1/ingestion`; CORS defaults include port `3000`. |
| Consolidated test suite (`ai_service/tests/test_consolidated_platform.py`) | **Implemented; pytest NOT run in container** | `py_compile` PASS; container `/usr/bin/python3` lacks `pip`/`pytest`/`fastapi`/`requests`/`certifi`/`dotenv`. Core pure-logic assertions executed directly via Python stdlib (`ALL_STDLIB_ASSERTIONS_PASSED`). |
| MFA/SSO, object-storage uploads, EXIF/GeoTIFF extraction, live gov submission APIs | **Not implemented** | Uploads remain local under `ai_service/outputs/portal_uploads/`; official submission stays assisted manual only. |

**Consolidated Final Implementation bug fixes caught during verification:**
1. Fixed `retry_notification_delivery` in `ai_service/government_router.py` to call `send_email_safe(send_email, ...)` and inspect its returned status string (`'sent'|'failed'|'not_configured'`) instead of unpacking a nonexistent tuple.
2. Fixed `AUTHORITY_DIRECTORY` category filtering in `ai_service/routers/location_router.py` to match the string `category` field instead of nonexistent `categories` list.
3. Exposed `token: session?.access_token || null` on `IdentityContext.jsx` so `GovernmentPortalPage.jsx` and `PlatformAdminConsolePage` (`IdentityPages.jsx`) receive the live bearer token.
4. Fixed readiness boolean evaluation precedence for `rate_limiter` and `reverse_geocode` in `SettingsPage.jsx` and `DataIngestionPage.jsx`.

**Windows 3-failure investigation & fixes (`34 passed, 3 failed` — 2026-12-30):**
1. **`test_health_and_root_endpoints` (Root cause: `LAZY_LOAD_MODELS=true` misreported as `degraded`, and DB health omitted from `/api/health`):** Updated `ai_service/main.py` to distinguish `"loaded"`, `"not_loaded"` (lazy mode with present assets), `"checkpoint_missing"`, and `"unavailable (...)"` (actual load failure); added `ready_lazy` status when all checkpoints are present with zero failures and DB healthy/unconfigured; always reports `degraded` when configured MongoDB is unreachable or any model fails/is missing. Added `core_models_ready`, `extended_models_ready`, `models_failed`, `models_missing_assets`, `mongodb_connected`, `mongodb_status`, and `database` to `/api/health` (`?check_db=true` re-pings live).
2. **`test_module5_coral_bleaching` & `test_module10_marine_animals` (Root cause: tests called `GET .../health` expecting `"loaded"` BEFORE calling `POST .../detect` to trigger lazy load, and per-module health returned `"unavailable"` for unloaded lazy models):** Updated `/api/v1/coral-bleaching/health` and `/api/v1/marine-animals/health` to report `"not_loaded"` / `"checkpoint_missing"` / `"unavailable"` / `"loaded"` honestly. Updated `test_api_and_models.py` to check pre-inference readiness strictly, run real inference, and then assert strict post-inference health (`status == "loaded"`, `386/386` tensors, `32` MHA layers, `29` classes). Added full traceback logging in `_record_failed` and strict 29-class validation in `load_marine_animals_model()`.
3. **MongoDB `StorageUnavailable` diagnostics:** Added `_sanitize_mongo_error()` and `check_mongo_health()` in `ai_service/storage.py` (no TLS weakening, no SQLite identity fallback), switched `lifespan()` to a single startup ping before index init (skipping 3× redundant 5s timeouts when unreachable and recording exact index status in `DB_STATUS`), and upgraded `ai_service/scripts/audit_connectivity.py` with dual `.env` loading, safe temporary `_connectivity_probes` CRUD, public IPv4 check, and Module 5/10 SHA-256 verification.
4. **Cross-file test pollution fix (`ai_service/tests/test_intelligence.py:16`):** Removed module-level `os.environ["LAZY_LOAD_MODELS"] = "true"` (which poisoned `config.LAZY_LOAD_MODELS` / `main.LAZY_LOAD_MODELS` across the 37-test pytest session: `8 + 14 + 15 = 37`) and scoped it strictly inside the `client` fixture via `monkeypatch.setattr(main, "LAZY_LOAD_MODELS", True)`.
5. **Isolated Windows model loader diagnostics (`ai_service/scripts/audit_connectivity.py --load-models`):** Added `--load-models` CLI flag to print ML dependency versions (`torch`, `torchvision`, `open-clip-torch`, `peft`, `safetensors`, `ultralytics`, `transformers`, `timm`, `pymongo`, `fastapi`), checkpoint sizes/SHA-256, and run direct isolated loading of Module 5 (`load_coral_bleaching_model`) and Module 10 (`YOLO`) with full `traceback.print_exc()` on failure.
6. **Verification split & sync requirement:** Container-verified: `py_compile` PASS (`storage.py`, `main.py`, `test_api_and_models.py`, `test_intelligence.py`, `audit_connectivity.py`), pure-stdlib assertions PASS (error sanitizer + 6 health matrix scenarios), frontend `compile_applet` build PASS. **Host-required (NOT run in this cloud Linux container — no `.env`, weights, or `pytest`/`torch` here):** edits made in AI Studio (`/app/applet`) are NOT automatically present on Windows (`C:\Users\YASHRAJ\Desktop\AI_Ocean_Intelligence_Development`), which explains why the latest Windows run still printed the old `expected healthy, got degraded` and `expected loaded, got unavailable` assertions. Sync/export the updated files to Windows before running `--load-models` and the 37-test `pytest` suite.

**Batch 3 bug fixes caught during audit & testing:**
1. Fixed privilege escalation in `PUT /api/v1/identity/organizations/{id}/jurisdiction` (previously allowed any government role; now restricted to `platform_admin` or same-org `government_admin`).
2. Fixed GeoJSON point-in-polygon hole handling and added WGS84 ring closure/type validation.
3. Fixed payload mismatch between frontend/tests and `JurisdictionGeojson` (`{ type, coordinates, source_note }`).
4. Enforced `resolution_verifier`/`government_admin`/`platform_admin` role guard for `resolved` status in `portal_router.py` as well as `government_router.py`.
5. Filtered `public_visible === False` internal remarks/history entries out of public/researcher responses and synced field inspection uploads to timeline + owner notifications.

---

## Reporting implementation and live integration run (2026-12-30 — Historical Author Machine)

The implementation adds an explicit human confirmation guard for manual acknowledgement recording, a protected evidence-package ZIP, visible PDF report title and missing-location text, preserved JSON `null` evidence values, extra India authority directory entries with official source links, and real dashboard incident/category/pending-approval counts. No government portal was contacted.

| Test | Mode | Result | Response time / details |
| --- | --- | --- | --- |
| Atlas adapter and ping | Live | PASS | HTTP 200, MongoDB selected and connected, 7,706 ms |
| Unauthorized protected action | Live | PASS | HTTP 401, 933 ms |
| TEST ONLY incident creation | Live | PASS | HTTP 201, 1,274 ms |
| Gemini assessment and structured report | Live | PASS | HTTP 201, 18,176 ms end-to-end; actual model `gemini-3.5-flash-lite`; provider logged 12,489 ms generation; all required report sections validated |
| Fresh report retrieval | Live | PASS | HTTP 200, 1,316 ms |
| Report edit / version 2 | Live | PASS | HTTP 200, 2,018 ms; two MongoDB report versions read back |
| PDF generation and inspection | Live | PASS | HTTP 200, 3,262 ms; opened with pypdf, four pages; report title, explicit coordinates/field-verification text, sections 1 and 14 present |
| Evidence-package ZIP | Live | PASS | HTTP 200, 1,364 ms; ZIP signature verified |
| Approval without token | Live | PASS | HTTP 401, 905 ms |
| Protected report approval | Live | PASS | HTTP 200, 1,425 ms |
| Draft case, status transition, history | Live | PASS | HTTP 201 / 200 / 200; 2 status-history entries persisted |
| Atlas persistence | Live | PASS | Incident, model evidence, report, case, 2 report versions, and 2 history entries read from MongoDB |
| Test-only cleanup | Live | PASS | Incident, report, case and associated evidence/version/history/audit rows deleted; generated PDF removed |
| Focused pytest | Mocked provider | PASS | 13 passed in 36.05 s; 1 upstream deprecation warning |
| Python syntax | Local | PASS | `compileall` on project Python files, excluding vendored `.venv` |
| Frontend production build | Local | PASS | Final build: Vite 6, 2,226 modules, 14.06 s |

Browser verification: Opera rendered AI Report Center, Government Submissions, Case Tracking, and Dashboard at `localhost:5173`. The government pages showed manual-only routing, actual-acknowledgement safeguards, the expanded source-referenced directory, and protected action-token inputs. Dashboard rendered live MongoDB connection plus zero counts after test cleanup. No action token was entered into the browser.

## Location-first implementation batch (2026-12-30)

- Incident creation now accepts optional user-selected coordinates and source/accuracy/hierarchy metadata. Coordinates are range-validated; GeoJSON requires EPSG:4326 and stores `[longitude, latitude]`. New locations remain unverified and restricted by default.
- Added a MongoDB `2dsphere` index initializer and `GET /api/v1/incidents/nearby`. The route returns only explicitly public incident points; restricted locations are excluded. The map has an explicit nearby search, and the incident form lets users enter coordinates and select visibility.
- Focused tests cover GeoJSON order, CRS validation, public/restricted filtering, and index shape. Existing model code, Gemini code, and checkpoints were not changed.
- Final location-batch checks: scoped Python `compileall` passed; `pytest ai_service/tests/test_intelligence.py -q` passed **15 tests** in 39.66 s (one upstream AnyIO deprecation warning); final `npm run build` passed with 2,226 modules (13.31 s).
- Browser review confirmed the incident form’s optional coordinate fields and restricted-by-default visibility, plus the map’s explicit nearby-public-point search controls.
- **Current live Atlas state during this batch:** effective adapter remained MongoDB (`configured=true`, backend=`mongodb`), but connection failed with sanitized `ServerSelectionTimeoutError`. The app did not fall back to SQLite. Nearby search returned HTTP 503 and the index could not be confirmed in Atlas. No live test incident was inserted in this batch.
- Official source discovery is recorded in `docs/MASTER_PLATFORM_PHASE_PLAN.md`. It did not create or run ingestion connectors.
- Identity/authentication, separate role-bound portals, file storage and EXIF, verified jurisdiction boundaries, ingestion jobs, government officer/field operations, resolution verification, notifications, and MarineGuide remain unimplemented; see that phase plan.

The exact Coral Bleaching fixture contained `healthy hard coral` (85.59%), `bleached hard coral` (14.41%), 41.069 seconds, image `coral-bleach.jpg`, and null location/observation/inference timestamps. The saved report preserved missing location and separated model predictions from verified facts. The PDF test was run against the live generated report; focused tests assert all 14 printed section headings. No submission attempt or government acknowledgement was made. The API workflow was verified end to end; a browser session was not used to expose the protected action token.

## Frontend–Backend Integration Audit (2026-12-30)

### Root cause and fixes

- At audit start neither `127.0.0.1:8000` nor `localhost:5173` had a listening application process. The configured frontend base URL (`http://127.0.0.1:8000`) and backend default CORS origins were correct; the earlier browser network error was therefore caused by the backend not running, not a wrong API prefix or CORS mismatch.
- `EnvironmentalIntelligencePage` used one `Promise.all` for module readiness, provider capability, and persisted incidents. A MongoDB 503 rejected the entire refresh and hid successful backend/Gemini status. It now loads those independently and reports storage failures separately.
- Vite previously allowed an automatic port change when 5173 was occupied. It now binds to `localhost:5173` with `strictPort`, so a stale tab/alternate origin does not silently become the development server.
- Development API configuration now falls back to `http://127.0.0.1:8000` only in Vite development; production still requires explicit configuration. The example env file matches the local URL and 120-second general request timeout.
- AI Report Center and Government Submissions now select actual reports from the protected list or use the report ID passed from incident creation. They no longer invite arbitrary free-form report IDs.

### Verified results

| Check | Result | Measurement / details |
| --- | --- | --- |
| Python syntax | PASS | `compileall` for backend main/config/storage/provider/reporting modules and routers. |
| Focused backend tests | PASS | `pytest tests/test_intelligence.py -q`: 12 passed, 1 upstream Starlette/AnyIO deprecation warning, 52.68 s. Provider tests are mocked; live request is reported separately below. |
| Vite production build | PASS | Final `npm run build`: 2,226 modules, 12.11 s. |
| FastAPI health / module endpoints | PASS | Browser reached `/api/health`, `/api/v1/intelligence/modules`, and `/api/v1/intelligence/health`; HTTP 200. Test process used lazy model loading and honestly reported 0/6 loaded. |
| Browser CORS | PASS | `OPTIONS /api/v1/intelligence/assess` from `http://localhost:5173`: HTTP 200 and matching `Access-Control-Allow-Origin`. |
| Environmental Intelligence page | PASS, partial data | Browser displayed actual modules, backend connected, Gemini configured (`gemini-3.5-flash-lite`), and MongoDB unavailable independently. `GET /api/v1/incidents` returned HTTP 503. |
| AI Report Center / Government Submissions / Dashboard | PASS, page/API wiring | Browser pages rendered. Dashboard summary returned HTTP 200 and surfaced storage unavailable; authority directory returned HTTP 200. Persistence-dependent controls require Atlas. |
| Live Gemini through backend assessment route | PASS | Authenticated `POST /api/v1/intelligence/assess`: HTTP 200, model `gemini-3.5-flash-lite`, provider generation 8,370.6 ms, end-to-end 13,668.5 ms, zero retries, structured response validated. The small connectivity input contained no environmental evidence. |
| Action-token gate | PASS | Assessment without bearer token returned HTTP 401. With the configured token, the live assessment returned HTTP 200. Token value was not printed or stored. |
| Atlas ping and test-only probe CRUD | BLOCKED | 7,812.8 ms; `ServerSelectionTimeoutError`, TLS `UNEXPECTED_EOF_WHILE_READING` on Atlas shard handshakes. No test document was inserted, so there was no probe to delete. No SQLite fallback was used. |
| TEST ONLY coral incident/report/PDF/edit workflow | BLOCKED before incident creation | Not run because Atlas ping failed. No test incident, evidence, report, version, PDF, approval, or submission was created. No government portal was contacted. |

### Current blocker

MongoDB Atlas is still rejecting the configured network connection during TLS handshake. Gemini works live with the current backend configuration. Once Atlas is reachable, rerun the full persistence-backed coral TEST ONLY workflow; no local SQLite substitution was made. The test backend was started with lazy model loading to avoid loading the full CPU model set just for reporting/UI checks; all model code and checkpoint files were left unchanged.

### Restart commands

From the project root, use `start_all.bat` to launch FastAPI and Vite in separate windows. Equivalent PowerShell commands:

```powershell
# Terminal 1
cd ai_service
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000

# Terminal 2
cd frontend
npm run dev
```

The test-only backend process used `LAZY_LOAD_MODELS=true`; the command above uses the normal configured startup behavior.

Date: `2026-12-29`

## Follow-up engineering audit

This section records changes made after the original measurements below. The original values are historical and are not evidence of post-change performance. Re-run the commands in the final audit summary to produce refreshed inference timings. The workspace does not contain labeled debris positive/negative samples or a known-label evaluation set for the turtle image, so those cases cannot be called accurate from HTTP status alone.

- Inference calls are moved to a serialized worker thread; requests include `X-Request-ID`, and logs record request and module inference durations. The model registry is protected during lazy initialization so concurrent first requests cannot load duplicate checkpoints.
- CPU PyTorch threads are capped at eight by default (`OCEAN_TORCH_NUM_THREADS` override). This is a resource bound; speed gains are not assumed without measurement.
- Coral bleaching now reports preprocessing, feature extraction/classifier, and postprocessing times. Coral reef returns preprocessing, model-forward, and postprocessing timing fields.
- Marine animal responses preserve raw low-confidence boxes with `accepted=false`, exclude them from `detection_count`, and return an out-of-scope warning for the 29-class benthic taxonomy. Default abstention threshold is 0.65; this is a conservative UI rule, not a calibrated probability threshold.
- Existing checkpoint names, weights, label maps, and oil/HAB input constraints are unchanged. HAB training-time band order / normalization could not be independently confirmed because no training config is bundled; current inference assumes file order and `/10000` scaling.
- Marine debris false-negative cause remains undetermined: model uses its configured checkpoint names and default `conf=0.25`, but no labeled positive sample matching the reported accumulation is bundled. Dataset-domain mismatch remains plausible and should be checked with the original uploaded file and training-domain examples.

## Batch 2 — TLS trust bundle & Gemini SDK 3.12.0 upgrade (2026-12-30)

- **Root causes verified:**
  1. **Avast Web/Mail Shield TLS inspection vs. `certifi`:** Active Avast Antivirus re-signs outbound TLS on ports `443` and `27017` with `CN=Avast Web/Mail Shield Root` (SHA-1 `6079EBB6E1BE1AA5650B29770BB4CE942D9094CF`, valid `2010-01-01` to `2040-01-01`), trusted in Windows Root stores but absent from `certifi`.
  2. **Legacy Gemini SDK schema:** `google-genai 1.75.0` sent a deprecated Interactions API schema rejected with HTTP `400` (`invalid_request`).
  3. **Dynamic ISP IP rotation (MongoDB Atlas):** Public IPv4 rotated from `152.58.33.143` (10:11 IST, Atlas ping + CRUD passed) to `152.58.33.221` / IPv6 `2409:40c2:102f:3c29:4503:c52:3e3d:a5fa` (10:34 IST, Atlas closed TLS with `UNEXPECTED_EOF_WHILE_READING` on all 3 shard nodes).
- **Fixes applied:**
  - Added `ai_service/scripts/build_ca_bundle.py` to export the Windows root CA only after verifying exact SHA-1 thumbprint, subject CN, validity window, and X.509 `BasicConstraints(ca=True)` (+ `KeyUsage.key_cert_sign`), appending it to `certifi.where()` outside the repo at `%LOCALAPPDATA%\AI_Ocean_Intelligence\certs\ocean_ca_bundle.pem` (`228,989` bytes).
  - Added `OCEAN_CA_BUNDLE`, `get_ca_bundle_path()` (raises clear `FileNotFoundError` if set to a missing file), `configure_tls_environment()`, and `create_strict_ssl_context()` (`CERT_REQUIRED` + `check_hostname=True`) in `ai_service/config.py`. Wired into `main.py` lifespan, `storage.py` (`tlsCAFile`), and `gemini_service.py` (`HttpOptions.client_args={"verify": ssl_context}`). Zero insecure TLS flags used.
  - Upgraded venv to `google-genai==3.12.0` (`httpx2==2.18.4`, `pydantic==2.14.4`) and pinned `google-genai==3.12.0` and `pydantic>=2.12.5,<3.0.0` in `ai_service/requirements.txt`.
  - Updated `gemini_service.py` for v3 Interactions API (`output_text` + `steps` fallback), disabled internal SDK retries (`HttpRetryOptions(attempts=1)`), and implemented bounded exponential backoff + jitter + capped `Retry-After` (max `30 s`) for temporary `503`/`429` errors with explicit non-credential error messaging for exhausted `503`s.
  - Added `.gitignore` guards for `ocean_ca_bundle.pem` and `*.local.pem`.
- **Verification results:**
  - **Python syntax (`py_compile`):** PASSED (`config.py`, `storage.py`, `gemini_service.py`, `build_ca_bundle.py`, `intelligence_router.py`, `test_intelligence.py`).
  - **Unit tests (`pytest ai_service/tests/test_intelligence.py -v`):** **11 passed**, 1 warning (`48.30 s`), including `OCEAN_CA_BUNDLE` missing-file check, strict `CERT_REQUIRED` + `check_hostname=True` assertions, `503` retry + exhausted non-credential error simulation, `429` `Retry-After` simulation, no-retry on `400`, and v3 `steps` fallback.
  - **Frontend production build (`npm --prefix frontend run build`):** PASSED (`2226` modules, `19.86 s`, exit `0`).
  - **Strict TLS over `OCEAN_CA_BUNDLE`:** PASSED for both `generativelanguage.googleapis.com:443` and MongoDB Atlas (when IP was allowlisted).
  - **MongoDB Atlas live CRUD:** PASSED at `10:11–10:13 IST` under IP `152.58.33.143` (`ping={'ok': 1}`, primary `ac-uvo6px4-shard-00-02.mw9rklg.mongodb.net:27017`, temp insert/read/delete verified and cleaned up). **Blocked at `10:34 IST`** after dynamic IP rotation to `152.58.33.221` (`UNEXPECTED_EOF_WHILE_READING` on default/IPv4/IPv6).
  - **Gemini live request (`google-genai 3.12.0`, `gemini-3.8-flash`):** Reached `POST https://generativelanguage.googleapis.com/v1/interactions` cleanly over strict TLS (no `400` schema error, no `401`/`403`). At `10:31–10:32 IST`, returned upstream **HTTP `503 Service Unavailable`** on all 3 attempts (`Retry-After` honored and capped at `30.00 s`). At `10:43–10:45 IST`, attempt 1 returned HTTP `503` (slept `30.00 s`) and attempt 2 hit client-side `APITimeoutError` (`45 s` deadline) — `gemini_service.py` was then updated to map `APITimeoutError` / `TimeoutException` to HTTP `504` (`Gemini request timed out`).
  - **Final connectivity verification (`2026-12-30 10:52–10:53 IST`):**
    - `OCEAN_CA_BUNDLE` loaded and verified (`228,989` bytes, `CERT_REQUIRED`, `check_hostname=True`, `SSL_CERT_FILE` and `REQUESTS_CA_BUNDLE` aligned).
    - Current public IPv4: **`152.58.33.221`** (IPv6/64: `2409:40c2:102f:3c29:4503:c52:3e3d:a5fa`).
    - **Gemini (`gemini-3.5-flash-lite`, `google-genai 3.12.0`):** **PASSED LIVE** — attempt 1 returned HTTP `503 Service Unavailable`, bounded retry waited `30.00 s` (`Retry-After` cap), attempt 2 returned **HTTP `200 OK`** (`duration_ms=43888.9` inside `generate_narrative`, `45700.4` wall including client init, `retries=1`). Response passed strict Pydantic `NarrativeOutput` validation (`incident_type='Coral Observation Assessment'`, `concerns=1`, `inspection=2`, `actions=2`, `limitations=4`, zero invented coordinates/numbers).
    - **MongoDB Atlas:** **BLOCKED** — `ServerSelectionTimeoutError` (`UNEXPECTED_EOF_WHILE_READING` on all 3 shard nodes) under unallowlisted IPv4 `152.58.33.221`. Earlier at `10:11–10:13 IST`, ping and CRUD passed under `152.58.33.143`.
    - **End-to-end `TEST ONLY — Coral Observation` workflow:** **SKIPPED** (`mongo_ok=False, gemini_ok=True`) — not claimed as passed. Re-run once `152.58.33.221` is allowlisted in Atlas Network Access.
  - **End-to-end Coral Bleaching TEST ONLY report + PDF + edit + approval:** **SKIPPED** (waiting for MongoDB Atlas Network Access allowlist update for `152.58.33.221`).

## Batch 1 — Environmental intelligence and reporting (2026-12-30)

- **Dependency installation:** `google-genai 1.75.0` and `reportlab 4.5.1` installed in the local service venv. The package index required pip's Windows trust store mode in this environment; requirements use bounded compatible ranges.
- **Python syntax:** passed for the new router, schema, provider, incident service, shared storage, modified persistence router, and test module.
- **Focused pytest:** `ai_service\.venv\Scripts\python.exe -m pytest -q ai_service\tests\test_intelligence.py` → **10 passed** in 22.61 s after the final shared-context attestation tests. Cases use mocked Gemini and temporary SQLite; they do not consume Gemini quota or require MongoDB.
- **PDF:** test generated a valid PDF (`%PDF` header and `application/pdf` response) with all report sections.
- **CORS/API health:** new suite verified `GET /api/health` and OPTIONS preflight for the new API route.
- **Database:** temporary SQLite persistence passed; mocked configured-Mongo failure returns a storage-unavailable condition. No live MongoDB URI was tested.
- **Gemini:** SDK client setup and JSON-schema response parsing were tested offline with mocked interactions. `GEMINI_API_KEY` is absent in the test environment, so live Gemini connectivity, real-key authorization, account rate limits, and quota behavior were not tested.
- **Frontend build:** `npm run build` → passed, 2,226 modules, 8.41 s.
- **Government submission:** not implemented as automatic submission. The two source-referenced official channels are manual; testing records a mock user-provided acknowledgement and does not contact government sites.
- **Authorization:** a backend `INTELLIGENCE_API_TOKEN` is required for report/evidence detail, PDF, Gemini generation/assessment, edits, approval, and case/submission actions. The existing application has no user/account authentication; this shared operator token is a local deployment gate, not per-user identity or production-grade role management.

### Post-change verification run

- Python `py_compile`: **passed** for `main.py`, `config.py`, bleaching model, and API test module.
- Frontend `npm run build`: **passed**, 2,222 modules, 24.25 s, exit 0.
- Existing pytest suite: **started and partial**. Health passed with all 6 checkpoints loaded; debris passed (8 detections); oil passed (1,992 predicted oil px, 0.7395%); HAB passed (`NON-HAB`, 0.27954); reef passed (9 predicted classes, output mask aligned to 250×148). The run was interrupted before Module 5 completed after more than six minutes without a response. The original backend was simultaneously loaded and running; measured available physical memory was about 1 GB during this duplicate-model run. No post-change bleaching timing or full pytest pass is claimed.
- Recorded current server latencies in that contended run: debris 19,671 ms; oil 51,519 ms server / 73,162 ms wall; HAB 15,010 ms; reef 29,398 ms. Historical report values above are from a different run and are not a controlled before/after comparison. This run indicates that keeping a second model-serving process active can cause severe paging/latency; benchmark with one backend process and adequate RAM.
- CORS/oversized-upload/repeated-inference checks remain covered by the existing test suite, but were not reached in this interrupted run. No assertion is made that those passed after these changes.
Python runtime: `ai_service\.venv\Scripts\python.exe` (Python `3.11.9`, CPU device)
Key packages: `torch 2.16.0+cpu`, `torchvision 0.29.2+cpu`, `open-clip-torch 4.3.0`, `peft 0.22.0`, `transformers 5.27.1`, `ultralytics 8.4.265`, `timm 1.0.32`, `segmentation-models-pytorch 0.6.0`, `rasterio 1.4.4`, `pymongo 4.12.1`, `fastapi 0.115.12`, `numpy 2.2.6`

## 1. Strict Checkpoint Loading Verification

- **Eager Lifespan Startup (`GET /api/health`)**: **`200 OK`**, `status="healthy"`, `device="cpu"`, `core: 4/4`, `extended: 2/2` (`marine_debris`, `oil_spill`, `hab`, `coral_reef`, `marine_animals`, `coral_bleaching` all `"loaded"`).
- **Module 4 — SegFormer MiT-B5 CoralscapesV2**: `1,172 / 1,172` tensors loaded (`local_files_only=True`).
- **Module 5 — BioCLIP 2.5 ViT-H/14 + ReefNet Bleaching LoRA**:
  - Root cause reproduced and fixed: in `open-clip-torch 4.3.0`, `resblocks[i].attn` is `open_clip.transformer.Attention` (batch-first, single-tensor output) rather than `nn.MultiheadAttention`, so naive `isinstance(..., nn.MultiheadAttention)` replaced `0` layers and skipped all `192` `q_proj`/`k_proj`/`v_proj` LoRA targets (`194/386` matched).
  - Fix: `CompatibleOpenCLIPAttention` in `ai_service/models_impl/coral_bleaching_model.py` splits fused `in_proj_weight`/`in_proj_bias` into `q_proj`, `k_proj`, `v_proj` while preserving `open_clip.transformer.Attention`'s forward signature, and streams only `visual.*` tensors via `safetensors.safe_open`.
  - Result: **`replaced_mha_layers=32`**, **`base_visual_tensors_loaded=392`**, **`checkpoint_tensors_total=386`** (`384` LoRA + `2` classifier), **`missing_trained_keys=0`**, **`unexpected_keys=0`**, **`shape_mismatches=0`**.
  - Strict load time on CPU: `17.67 s` standalone / `23.73 s` inside FastAPI lazy load.
- **Module 10 — FathomNet 2025 MBARI Benthic Supercategory Detector (`YOLO11x`)**: `29` classes, `CC-BY-4.0`, loaded in `0.67 s` on CPU.

## 2. Actual Inference & API Integration Results

| Module | Endpoint | Input | Actual Output | HTTP Status | Measured Latency |
| --- | --- | --- | --- | --- | --- |
| **1. Marine Debris** | `POST /api/marine-debris/detect?include_annotated=true` | `ai_service/debris.jpg` (`739×415`) | `8` detections, annotated PNG returned | `200` (`400` invalid txt) | `4,157.3 ms` server / `4,268.8 ms` wall |
| **2. Oil Spill** | `POST /api/oil-spill/detect?include_mask=true&save_geotiff=true` | `models/oil_spill/sentinel1_oil_test.tif` | `4` tiles, `269,361` valid px, `1,992` oil px (`0.7395%`), `mean_oil_prob=0.04845`, `CRS=EPSG:32643`, mask PNG + saved `oil_mask_7adabd4d.tif` | `200` (`400` invalid jpg) | `6,722.1 ms` server / `7,083.9 ms` wall |
| **3. HAB Detection** | `POST /api/hab/detect` | `models/HAB/sentinel2_hab_test.tif` | `NON-HAB` (`hab_prob=0.27954`, `non_hab_prob=0.72046`), `CRS=EPSG:32642` | `200` (`400` invalid png) | `322.3 ms` server / `381.7 ms` wall |
| **4. Coral Reef** | `POST /api/coral-reef/segment?include_mask=true` | `ai_service/debris.jpg` *(smoke)* | `5` classes, `mask_size=[415, 739]`, colorized PNG mask | `200` (`400` invalid txt) | `10,359.3 ms` server / `10,754.9 ms` wall |
| **4. Coral Reef** *(real thumbnails)* | SegFormer direct | `Downloads\coral.jpg` (`195×183`) / `bleach.jpg` (`250×148`) | `coral.jpg`: `5` classes (top: `water surface` `53.64%`, `algae covered substrate` `40.52%`); `bleach.jpg`: `9` classes (top: `porites alive` `41.98%`, `background` `27.51%`, `fish` `7.05%`, `sponge` `5.75%`) | *(direct)* | `1,255.0 ms` / `1,406.6 ms` |
| **5. Coral Bleaching** | `POST /api/v1/coral-bleaching/detect` | `Downloads\coral.jpg` (`195×183`) | **`healthy hard coral`** (`conf=0.91116`, `healthy=0.91116`, `bleached=0.08884`, `tensors=386`) | `200` (`400` invalid txt) | `14,539.9 ms` API / `16,196.1 ms` direct |
| **5. Coral Bleaching** | `POST /api/v1/coral-bleaching/detect` | `Downloads\bleach.jpg` (`250×148`) | **`bleached hard coral`** (`conf=0.88798`, `healthy=0.11202`, `bleached=0.88798`, `tensors=386`) | `200` | `8,389.5 ms` API / `11,371.9 ms` direct |
| **10. Marine Animals** | `POST /api/v1/marine-animals/detect?include_annotated=true` | `fathomnet_benthic_sample.jpg` (`480×252`) | `1` detection: **`Sea Anemones`** (`0.8793`), annotated PNG returned | `200` (`400` invalid txt) | `4,363.3 ms` API (`2,739.5 ms` direct) |
| **10. Marine Animals** | YOLO11x direct | FathomNet `val_batch0_labels.jpg` tile 2 (`480×252`) | `1` detection: **`Soft corals`** (`0.724`) | *(direct)* | `2,057.7 ms` |
| **10. Marine Animals** *(OOD check)* | YOLO11x direct | `coral.jpg`, `bleach.jpg`, `debris.jpg` | `0` detections (expected — shallow thumbnails/debris outside deep-sea ROV training domain) | *(direct)* | `2,254.7–4,825.2 ms` |

## 3. Modules 6–9 API Verification

- **Module 6 (`weather`)**: `/health` → `200`, `/forecast` (no creds) → `503`, `/assess-risk` (`Orange`) → `200` (`overall_risk_level="HIGH"`). Explicit `403`, `429`, `502`, `503`, `504` handlers implemented.
- **Module 7 (`vessels`)**: `/health` → `200`, `/fishing-activity` (no token) → `503`, `/snapshot?page=1&page_size=2` → `200` (`2` paged records out of `5`).
- **Module 8 (`illegal-fishing`)**: `/health` → `200`, `/analyze` → `200` (`illegal_activity_confirmed=false`), `/assessments-snapshot` → `200` (`5` records), `/mpa-reference?q=Burdwood` → `200`.
- **Module 9 (`coral-health`)**: `/health` → `200` (honest status: no standalone multi-class coral disease checkpoint available; overlapping binary bleaching models intentionally not duplicated).

## 4. Frontend Production Build

Command: `cd frontend; npm run build`
Result: **`✓ 2222 modules transformed. built in 18.95s`** (exit code `0`).
- `dist/index.html` — `0.97 kB` (gzip `0.50 kB`)
- `dist/assets/index-DEgnWoAM.css` — `59.64 kB` (gzip `14.46 kB`)
- `dist/assets/map-BKQInqPj.js` — `155.71 kB` (gzip `45.42 kB`)
- `dist/assets/react-vendor-BQS5mojE.js` — `164.78 kB` (gzip `53.91 kB`)
- `dist/assets/index-DNNh-neU.js` — `247.62 kB` (gzip `68.38 kB`)
- `dist/assets/charts-Yervg5Wb.js` — `407.30 kB` (gzip `111.44 kB`)

## 5. Security, Config & Syntax Checks

- `py_compile` across all FastAPI Python modules: **`EXIT=0`**.
- CORS preflight (`OPTIONS /api/marine-debris/detect` from `http://localhost:5173`): **`200`** (`access-control-allow-origin: http://localhost:5173`).
- Module 9 status (`GET /api/v1/coral-health/health`): **`200`** (`status="model_not_selected"`).
- Path traversal guard (`GET /api/outputs/..%2Fmain.py`): **`404 Not Found`**.
- Safe GeoTIFF artifact download (`GET /api/outputs/oil_mask_7adabd4d.tif`): **`200`** (`5,824` bytes).
- Max upload guard (`MAX_UPLOAD_MB=1`, `1.5 MB` upload): **`413 Request Entity Too Large`**.
- Empty upload guard: **`400 Bad Request`**.
- Note: **Browser automation tests were NOT executed** — verification consisted of Python unit/API tests (`TestClient` / `pytest`), direct model inference, security/CORS checks, and `vite build`.

## 6. External Blockers & Untested Live Services

- **IMD live `cityforecast` API**: requires `IMD_JWT_TOKEN`, `IMD_API_KEY`, and IMD IP whitelisting (previous HTTP 403).
- **Global Fishing Watch live API v3**: requires `GFW_API_TOKEN` in `ai_service/.env`.
- **MongoDB persistence (`POST /save`, `GET /history`)**: requires `MONGODB_URI` in `ai_service/.env`.
- **Argentine MPA GeoJSON polygons**: not bundled locally (`gfw_mpa_reference.json` contains 17,524 ID/label entries only).
- **Module 9 multi-class coral disease model**: no open, verified pretrained image classifier for black band / white band / SCTLD without duplicating Module 5 binary bleaching.
- **Node.js / Express backend**: not present in workspace.
# Phase 2 identity implementation verification (2026-12-30)

| Check | Mode | Result | Notes |
| --- | --- | --- | --- |
| Frontend production build | Local | PASS | `npm run build` completed |
| Python syntax | Local | PASS | `py_compile` for identity service/router, main, storage |
| Identity module import | Local | PASS | Imported under project virtual environment |
| Atlas adapter and ping | Live | BLOCKED | Mongo adapter selected; sanitized `ServerSelectionTimeoutError`; current public IP lookup returned `152.58.17.239` |
| Atlas collections and indexes | Live | BLOCKED | Could not read metadata while Atlas is unreachable; identity and geospatial indexes were not verified this run |
| Registration/login/RBAC tests | Mocked | Pending | Run the focused pytest command below |
| Gemini/report workflow | Not rerun | Not claimed | Existing reporting implementation was left unchanged |
| Government submission | Not tested | Not claimed | No submission was attempted |

Atlas had a fail-closed `StorageUnavailable` response. No SQLite fallback was used for the failed MongoDB request and no production document was inserted, changed, or deleted. New auth routes require `AUTH_SESSION_SECRET` and SMTP settings; these were not present in the environment check, so live account email flows are not enabled. Government organization applications store only a supplied authorization-document reference; secure upload and actual verification review remain limitations.

Run: `ai_service/.venv/Scripts/python.exe -m pytest ai_service/tests/test_identity.py -q` and `npm run build` from `frontend/`.

## Final Phase 2 checks

| Check | Mode | Result | Detail |
| --- | --- | --- | --- |
| Identity registration/login/logout, password hashing, role denial, ownership, researcher status, missing SMTP | Mocked | PASS | 5 auth tests passed; cross-user incident list excludes the other user's record |
| Python syntax | Local | PASS | `py_compile` on changed identity, app, storage, and reporting router files |
| Frontend production build | Local | PASS | Final build: Vite 6.4.6; 2,228 modules; 8.26 s |
| FastAPI route registration | Local | PASS | App import registered 21 `/api/v1/identity` routes, retained `/api/v1/incidents`, and loaded zero models with lazy loading enabled |
| Combined identity + existing reporting suite | Local | BLOCKED | Existing suite's FastAPI lifespan loaded coral bleaching weights and hit a Windows PyTorch native access violation; no full-suite pass is claimed |
| Atlas data/index checks | Live | BLOCKED | Atlas still timed out; no live record or index mutation was attempted |

Exact identity test command: `ai_service/.venv/Scripts/python.exe -m pytest ai_service/tests/test_identity.py -q` (5 passed). The identity test uses an in-memory store and mocked email; it does not claim Atlas or SMTP connectivity.

## Phase 2 finalization (2026-12-30)

| Test | Live or mocked | Result | Detail |
| --- | --- | --- | --- |
| Atlas authenticated ping | Live | BLOCKED | MongoDB selected; `MongoDB is unavailable (ServerSelectionTimeoutError)`; public IP lookup `152.58.17.222` |
| User/session/token/org/audit persistence on Atlas | Live | NOT RUN | Blocked before any write by failed ping; no test records were attempted |
| SMTP delivery (verification/reset/org notice/officer invitation) | Live | NOT RUN | `AUTH_SMTP_HOST`, user, password, and sender are absent; real delivery is not claimed |
| Pending-state, hashed tokens, reset single use, session revocation, role/bootstrap/org/officer flows | Mocked | PASS | Final `pytest ai_service/tests/test_identity.py -q`: 10 passed |
| Reporting and location logic | Mocked/local | PASS | `$env:LAZY_LOAD_MODELS='true'; python -m pytest ai_service/tests/test_intelligence.py -q`: 15 passed; avoids checkpoint startup |
| Python syntax | Local | PASS | `py_compile` for config, identity, storage, main, and reporting router |
| Frontend build | Local | PASS | Final Vite 6.4.6 build, 2,228 modules, 14.66 seconds |
| Browser UI | Local browser | STOPPED | Computer Use was stopped by Escape before page navigation or form interaction; no registration data was submitted |
| Heavy model startup regression | Local | KNOWN FAILURE | Earlier non-lazy combined test on Python 3.11.9 / PyTorch 2.16.0+cpu hit Windows fatal access violation at `torch/storage.py:476::__getitem__`, called by `models_impl/coral_bleaching_model.py:311` during `load_coral_bleaching_model`; lazy reporting tests passed without loading any model |

Configuration audit: `AUTH_SESSION_SECRET` is generated and `AUTH_PUBLIC_BASE_URL=http://localhost:5173` is set in the ignored local `.env`. `AUTH_SMTP_HOST`, `AUTH_SMTP_PORT` (defaults to 587), `AUTH_SMTP_USER`, `AUTH_SMTP_PASSWORD`, `AUTH_EMAIL_FROM`, and `PLATFORM_ADMIN_EMAILS` are unset. Exact setup and safe regeneration instructions: [Phase 2 identity setup](docs/PHASE2_IDENTITY_SETUP.md).

Mocked/local commands:

```powershell
& 'ai_service/.venv/Scripts/python.exe' -m pytest ai_service/tests/test_identity.py -q
$env:LAZY_LOAD_MODELS='true'
& 'ai_service/.venv/Scripts/python.exe' -m pytest ai_service/tests/test_intelligence.py -q
& 'ai_service/.venv/Scripts/python.exe' -m py_compile ai_service/config.py ai_service/identity_service.py ai_service/identity_router.py ai_service/storage.py ai_service/main.py ai_service/routers/intelligence_router.py
cd frontend
npm run build
```

## Latest live identity verification (2026-12-30)

This section supersedes the earlier Atlas-unavailable result above. The current live test used the existing API on port 8000 and MongoDB Atlas. Temporary entries were prefixed `TEST ONLY` and removed afterward.

| Test | Mode | Result | Details |
| --- | --- | --- | --- |
| Atlas ping and TLS | Live | PASS | Authenticated ping returned `ok=1`; strict TLS remained enabled |
| Location index | Live | PASS | `incidents_location_2dsphere` present after API startup |
| Public registration | Live | PASS | API returned pending state; user and password hash read back from MongoDB |
| Researcher registration | Live | PASS | User and `researcher_profiles` record read back from MongoDB |
| Platform-admin bootstrap | Live, process allowlist | PASS | Temporary allowlisted email only; verified and logged in; API restarted without the temporary allowlist afterward |
| Organization application and approval | Live | PASS | Test application persisted pending and was approved by the temporary platform-admin test account |
| Email verification and login | Live API + hashed test token | PASS | Verification endpoint consumed a temporary token hash; public, researcher, and admin login succeeded. This did not test email delivery. |
| Session persistence / revocation | Live | PASS | Session read back from MongoDB and fresh `/me` succeeded; reset revoked it. Session survival across a separate API restart was not tested. |
| Password-reset email | Live | BLOCKED | API returned 503 because SMTP is unconfigured; no reset token was created by that request |
| Password-reset token flow | Live API + hashed test token | PASS | Test token persisted as a hash, reset succeeded once, and second use was rejected; this did not test email delivery |
| Government administrator / officer / field officer / resolution verifier | Live API + hashed test invitation tokens | PASS | Invitation records stayed pending without SMTP; activation endpoints passed using test token fixtures. Government-admin and government-officer login succeeded; field-officer and resolution-verifier login were not separately tested. No invitation email was delivered. |
| Ownership and access | Live | PASS | Cross-user incident listing, public/researcher government-role denial, unverified organization denial, cross-organization invitation denial, and public case-status denial |
| Jurisdiction and assignment | Live | PASS | Government admin received the matching test jurisdiction record only; government officer received its assigned test record only |
| Restricted coordinate privacy | Live | PASS | Test-owned restricted incidents were absent from the public incident list |
| Cleanup | Live | PASS | Test users, organizations, sessions, tokens, incidents, case, and associated audit records removed; zero matching test records remained |
| Audit-log persistence | Live | PASS | A temporary registration audit row was read from Atlas and then deleted with its test user |
| SMTP connectivity/delivery | Live | NOT CONFIGURED | SMTP host and sender are absent; no real mail was sent |
| Frontend build | Local | PASS | Vite 6.4.6, 2,228 modules, final build 17.64 s |
| Browser interaction | Browser | NOT VERIFIED | Computer Use was stopped by Escape before navigating to the local app or submitting forms |
| Six model routes | Live API OpenAPI | PASS | Marine debris, oil spill, HAB, coral reef, coral bleaching, and marine animals routes present; no checkpoint was loaded |
| Reporting/location suite | Mocked/local | PASS | 15 tests passed with `LAZY_LOAD_MODELS=true`; existing PDF extraction test asserts missing text includes `Not provided` and `Coordinates` |

Current settings by name only: `AUTH_SESSION_SECRET` and `AUTH_PUBLIC_BASE_URL` are configured. `AUTH_SMTP_HOST` and `AUTH_EMAIL_FROM` are required and missing; `AUTH_SMTP_USER` and `AUTH_SMTP_PASSWORD` are missing (only optional for a server that permits unauthenticated relay). `PLATFORM_ADMIN_EMAILS` is missing. `AUTH_SMTP_PORT` is unset and defaults to `587`. The session secret was preserved. Startup warnings name missing settings without printing values. The development process was restarted without the temporary admin allowlist. The temporary allowlist used for bootstrap testing was process-only and is not configured permanently.

## Final live configuration and browser test (2026-12-30)

This is the latest run and supersedes the earlier configuration and Atlas results above. No secrets or configured email addresses are included here.

| Test | Mode | Result | Response time / detail |
| --- | --- | --- | --- |
| Session secret configuration | Local config inspection | PASS | `AUTH_SESSION_SECRET` present; value not read into output or changed |
| SMTP host, port, sender and credentials | Local config inspection | BLOCKED | `AUTH_SMTP_HOST`, `AUTH_EMAIL_FROM`, `AUTH_SMTP_USER`, and `AUTH_SMTP_PASSWORD` absent; port unset, effective default 587 |
| SMTP connectivity / test email delivery | Live | BLOCKED | Service returned `not_configured`; no recipient setting was found, no email was attempted, and receipt is not claimed |
| Platform admin allowlist configuration | Local config inspection | PASS | `PLATFORM_ADMIN_EMAILS` present; values not printed |
| Atlas persistence and live identity workflows | Live | BLOCKED | Runtime selected MongoDB; sanitized error: `MongoDB is unavailable (ServerSelectionTimeoutError)`. No test account or test record was created in this run. |
| Admin bootstrap/login, public/researcher registration/login, verification/reset, organization approval, officer invitation, role/jurisdiction | Live | NOT RUN | SMTP is absent and Atlas is unavailable; earlier live token-fixture tests are documented above but do not establish current connectivity or mail delivery |
| Gemini assessment | Live | PASS | Actual configured Gemini service returned HTTP 200 with schema-valid structured assessment; model `gemini-3.5-flash-lite`; provider generation 10,056.7 ms, endpoint elapsed 14,200 ms. No response text or secret logged. |
| API route and health surface | Live | PASS | OpenAPI exposed 24 identity routes; health reports MongoDB selected/configured and Gemini key configured, with provider initially `not_tested` before the live generation |
| Unauthorized identity access | Live | PASS | Anonymous `/api/v1/identity/me` request returned HTTP 401 |
| Frontend production build | Local | PASS | Vite 6.4.6, 2,228 modules, 17.31 s |
| Browser dashboard and public registration UI | Browser | PASS | Dashboard and registration form rendered at localhost. A temporary form was prepared then left unsubmitted; no browser account was created. |
| Identity unit tests | Mocked | PASS | 10 passed, 1 upstream Starlette/AnyIO deprecation warning, 5.42 s |

The configured backend `.env` observed in this run contains `AUTH_SESSION_SECRET`, `AUTH_PUBLIC_BASE_URL`, and `PLATFORM_ADMIN_EMAILS`, but no SMTP variables and no test-recipient variable. Startup reports missing SMTP settings by name only. The browser form’s consent control was left unchecked and no registration request was submitted. Existing six model implementations/checkpoints were not modified. Government submission was not tested.

## Gmail SMTP live configuration test (2026-12-30)

This section supersedes the SMTP configuration rows above. The Gmail sender was selected as the test recipient. No address or credential value is recorded here.

| Test | Mode | Result | Response time / detail |
| --- | --- | --- | --- |
| SMTP setting presence | Local config inspection | PASS | Host, port, sender, SMTP username, and SMTP password are configured. Host matched Gmail SMTP and port matched 587. Values were not printed. |
| STARTTLS and certificate verification | Live | PASS | Existing service completed STARTTLS using `ssl.create_default_context()` certificate and hostname verification. |
| SMTP authentication | Live | PASS | Gmail accepted authentication with the configured app password; credential was not logged. |
| SMTP test email | Live | PASS | Existing `send_email` service returned after SMTP accepted one TEST ONLY message to the configured sender address; 5,397 ms. |
| Inbox receipt | Gmail inbox search | PASS | The uniquely titled test message was found with both `INBOX` and `SENT` labels. |
| Public-user verification email | Live SMTP + isolated in-memory API test | PASS | Existing registration handler returned 202 / `sent`; Gmail accepted the message and inbox search found it. Test-only link was explicitly marked nonfunctional after the isolated run. |
| Researcher verification email | Live SMTP + isolated in-memory API test | PASS | Existing registration handler returned 202 / `sent`; Gmail accepted the message and inbox search found it. Test-only link was explicitly marked nonfunctional after the isolated run. |
| Password-reset email | Live SMTP + isolated in-memory API test | PASS | Existing reset handler returned 202; Gmail accepted the message and inbox search found it. Test-only link was explicitly marked nonfunctional after the isolated run. |
| Public URL in email links | Live SMTP + isolated in-memory API test | PASS | All three generated links used `http://localhost:5173`. No token value was printed. |
| Token hashing and expiry | Isolated in-memory API test | PASS | Storage held only token digests. Verification-token expiry was within the 24-hour window; reset-token expiry was within the 30-minute window. |
| Atlas-backed identity persistence | Live | BLOCKED | Adapter remains MongoDB; latest access returned sanitized `MongoDB is unavailable (ServerSelectionTimeoutError)`. No test identity data was written to Atlas or SQLite. |
| Frontend secret scan | Local | PASS | No SMTP configuration references found in frontend source/build inputs. |
| Identity test suite | Mocked | PASS | 12 passed, 1 upstream Starlette/AnyIO deprecation warning, 3.37 s. Includes email-link hashing, URL/expiry windows, and rejection of expired verification/reset tokens. |

The three identity-message tests used an isolated in-memory store because Atlas was unavailable. Each email was prefixed with an explicit TEST ONLY warning and its token was not usable after the test process ended. They verify live Gmail transport and existing handler message construction, not production registration persistence or successful account verification/reset against Atlas. SMTP settings remain only in backend configuration; no app, registration, or reset data was persisted to production.

## MongoDB Atlas connectivity and browser identity follow-up (2026-12-30)

This is the latest Atlas verification. No MongoDB URI, credentials, cluster hostname, test address, or tokens are included.

| Test | Result | Evidence / detail |
| --- | --- | --- |
| Current public IPv4 lookup | PASS | `152.59.63.105` returned by public IPv4 lookup. |
| Atlas access-list membership | BLOCKED | This workspace has no Atlas Administration API credentials or access-list data; membership of the current address cannot be confirmed. If absent, add `152.59.63.105/32` to the Atlas project Network Access list. |
| MongoDB SRV lookup | PASS | `_mongodb._tcp` SRV lookup returned 3 records. |
| Atlas node DNS | PASS | All 3 SRV target names resolved. |
| TCP reachability | PASS | TCP sockets connected to all 3 resolved Atlas targets. |
| Strict TLS handshake | FAIL | Certificate bundle exists and strict hostname/certificate verification stayed enabled; each Atlas target closed the handshake with `SSLEOFError` before certificate verification completed. |
| Authenticated Atlas ping | BLOCKED | PyMongo returned `ServerSelectionTimeoutError`; the connection did not reach MongoDB authentication. |
| Atlas CRUD | BLOCKED | Not attempted after TLS failed. No Atlas documents were inserted, updated, or deleted. |
| Public registration persistence | BLOCKED | No test account was submitted because Atlas connectivity failed. |
| Public verification via actual delivered link | BLOCKED | Gmail delivery was verified in the previous section, but no Atlas-backed account/token could be created for a usable link. |
| Researcher registration and verification | BLOCKED | No Atlas-backed researcher account was created. |
| Login/logout, password reset and session revocation | BLOCKED | No current live Mongo-backed identity session could be established. Earlier in-memory email workflow tests are not a live persistence result. |
| Role and organization restrictions | BLOCKED | Could not run against live Atlas identity records. |
| Browser public/researcher registration and login pages | PASS | Public registration, researcher registration, and login pages rendered in the local browser. |
| Browser account submission/login workflows | BLOCKED | No form was submitted because Atlas TLS was failing; no account was created. |
| Test-account cleanup | PASS | No MongoDB test accounts or records were created in this run; no production data was changed. |

Diagnosis: public-IP lookup and DNS SRV/node resolution succeed, and TCP connections open. The first observed failure is remote closure during the strict TLS handshake. The configured custom CA bundle exists; certificate verification was not disabled or weakened. An Atlas Network Access mismatch or another remote edge/network policy remains possible, but cannot be confirmed from the available credentials because the Atlas access list is not readable here. The effective adapter remains MongoDB and does not fall back to SQLite. Gmail SMTP configuration and code were not modified.

## Phase 2 Batch 1 completion & verification (2026-12-30)

This section supersedes earlier Phase 2 identity results. No secrets, credentials, email addresses, or tokens are printed here.

| Check | Mode | Result | Evidence / details |
| --- | --- | --- | --- |
| Identity unit & workflow suite (`test_identity.py`) | Mocked | PASS | **14 passed**, 1 upstream AnyIO deprecation warning, `17.00 s`. Covers public/researcher registration, verification, duplicate non-enumeration, expired/invalid/replayed tokens, session expiry/revocation, password reset (revokes all sessions, old password rejected), full government lifecycle (ack/approve/reject emails, state guards, jurisdiction enforcement, incident assignment), `PATCH /me` mass-assignment guard, login rate limit (`429` + `Retry-After`), CRLF header-injection guard, audit logs, and no-SQLite enforcement. |
| Intelligence & reporting regression (`test_intelligence.py`, `LAZY_LOAD_MODELS=true`) | Mocked / local | PASS | **15 passed**, 1 upstream warning, `118.65 s`. Confirms reporting/location workflows remain unbroken. |
| Python syntax (`py_compile`) | Local | PASS | Compiled `config.py`, `identity_service.py`, `identity_router.py`, `main.py`, `rate_limits.py`, `storage.py`, `test_identity.py`. |
| Frontend production build (`npm --prefix frontend run build`) | Local | PASS | Vite `6.4.6`, **2,228 modules**, `30.10 s`, exit `0`. Includes `IdentityContext` fix (`VITE_API_BASE_URL` + `sessionStorage` + `/me` refresh validation), `<RequireAuth>`, themed portals, and `/admin/organizations`. |
| Gmail SMTP STARTTLS handshake & auth | Live | PASS | `verify_smtp_connection()` returned `{"status": "connected", "authentication": "authenticated"}`. |
| Gmail SMTP test email delivery | Live | PASS | `send_email()` accepted one `TEST ONLY` message to configured sender address in `5,729.2 ms`. No credentials or tokens included. |
| MongoDB Atlas ping (initial probe, `17:47:17Z`) | Live | PASS | `ping: {'ok': 1}`; listed all 18 collections including all 9 identity collections. |
| MongoDB Atlas live CRUD & index script (`17:59:35Z` & `18:00:18Z`) | Live | BLOCKED | Intermittent `ServerSelectionTimeoutError` (`UNEXPECTED_EOF_WHILE_READING` on all 3 shard nodes) under dynamic public IPv4 `152.59.63.103`. Zero test documents were inserted, modified, or deleted in Atlas or SQLite. |
| Security bug caught during testing | Local | FIXED | `IncidentCreate.location.location_source` Literal expects `"user_selected"` (not `"user_entered"`). Fixed in both `ai_service/tests/test_identity.py` and `frontend/src/pages/IdentityPages.jsx`, then rebuilt and re-verified. |

### Final Batch 1 Verification Run (2026-12-30, supersedes blocked Atlas row above)

No secrets, credentials, email addresses, or tokens are printed here. Note clearly which workflows used live MongoDB Atlas / Gmail SMTP versus mocked email capture or mocked stores.

| Check | Mode | Result | Evidence / details |
| --- | --- | --- | --- |
| Identity unit & workflow suite (`pytest ai_service/tests/test_identity.py -v`) | Mocked | PASS | **14 passed**, 1 upstream AnyIO deprecation warning, **`11.92 s`**. |
| Intelligence & reporting regression (`LAZY_LOAD_MODELS=true pytest ai_service/tests/test_intelligence.py -v`) | Mocked / local | PASS | **15 passed**, 1 upstream AnyIO deprecation warning, **`82.05 s`**. |
| Frontend production build (`npm --prefix frontend run build`) | Local | PASS | Vite `6.4.6`, **2,228 modules**, **`27.51 s`**, exit `0`. |
| FastAPI route inventory (`LAZY_LOAD_MODELS=true`) | Local | PASS | **33** `/api/v1/identity` routes registered. |
| Security headers (`GET /api/v1/identity/me`, unauthenticated) | Local | PASS | HTTP **`401`**, `Cache-Control: no-store`, `Pragma: no-cache`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Request-ID` present. |
| CORS preflight (allowed origin `http://localhost:5173`) | Local | PASS | HTTP **`200`**, `Access-Control-Allow-Origin: http://localhost:5173`, `Access-Control-Allow-Credentials: true`, `Access-Control-Allow-Methods: GET, POST, PUT, PATCH, DELETE, OPTIONS`. |
| CORS preflight (disallowed origin `https://evil.example`) | Local | PASS | HTTP **`400`**, `Access-Control-Allow-Origin: None`. |
| Gmail SMTP STARTTLS handshake & auth | Live | PASS | `{"status": "connected", "authentication": "authenticated"}`, **`3,371.0 ms`**. |
| Gmail SMTP test email delivery (configured sender address only) | Live | PASS | `send_email()` accepted `TEST ONLY` message in **`6,203.3 ms`** (and again inside `live_verify_phase2.py`). Note: inbox receipt was not re-queried via IMAP/Gmail API in this run. |
| MongoDB Atlas ping (`152.59.63.103`) | Live | PASS | Attempt 1: `ping: {'ok': 1}`, **18 collections**, **`6,383.4 ms`**, strict TLS (`OCEAN_CA_BUNDLE`) preserved. |
| MongoDB Atlas identity & incident indexes (`ensure_identity_indexes()`) | Live | PASS | All 10 collections verified: `users` (`users_email_unique`), `researcher_profiles` (`researcher_profiles_user_id_unique`), `user_sessions` (`sessions_token_hash_unique`, `sessions_user_id`), `identity_tokens` (`identity_tokens_hash_unique`, `identity_tokens_user_purpose`), `organizations` (`organizations_official_email`, `organizations_verification_status`), `organization_verification_requests` (`org_verification_requests_org_id`), `government_officers` (`officers_org_user_unique`), `role_assignments` (`role_user_role_unique`), `audit_logs` (`audit_created_at`), `incidents` (`incidents_assignment`, `incidents_jurisdiction`, `incidents_location_2dsphere`, `incidents_owner_user_id`). |
| Live Atlas public flow (register → verify → replay rejected → login → `/me` → private incident → logout → rejected) | Live Atlas + captured email | PASS | `live_public_flow: PASS`; `scrypt$` hash confirmed in Atlas; single-use verification token claimed atomically; post-logout `/me` returned `401`. |
| Live Atlas researcher flow (register → unverified profile → verify → login → cross-user `404`) | Live Atlas + captured email | PASS | `live_researcher_flow: PASS`; `researcher_profiles.verification_status == "unverified"` persisted in Atlas. |
| Live Atlas password reset flow (request → complete → old password `401` → new password `200`) | Live Atlas + captured email | PASS | `live_password_reset_flow: PASS`. |
| Live Atlas government flow (admin bootstrap → org apply → approve → org admin invite/activate → officer invite/activate → jurisdiction filter → assign → officer visibility) | Live Atlas + captured email | PASS | `live_government_flow: PASS`; 9 email subjects captured cleanly (verification, reset, org acknowledgement, admin notice, org approval, admin invite, officer invite). |
| Live Atlas test-data cleanup | Live | PASS | Remaining `TEST ONLY` docs: `users=0`, `organizations=0`, `incidents=0`. Collection counts matched before/after exactly (`users=0`, `organizations=0`, `user_sessions=0`, `identity_tokens=0`, `incidents=0`, `audit_logs=2`). |
| Unverified / not executed in this run | — | NOT CLAIMED | Live end-to-end browser click-through of authenticated login/portal forms; Gmail inbox receipt check via IMAP; real external user email delivery; `reject_organization` / `suspend_user` / `suspend_officer` against live Atlas (verified in mocked `test_identity.py`). |
