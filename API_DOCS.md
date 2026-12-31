# AI Ocean Intelligence API Documentation

Base URL (local development): `http://127.0.0.1:8000`
Interactive OpenAPI Docs: `http://localhost:8000/docs`

Inference routes execute model work in a serialized worker thread. Responses carry `X-Request-ID`; backend logs include request duration and per-model inference duration. Coral reef and bleaching uploads use a 90-second browser timeout; marine animals uses 45 seconds. Other routes use `VITE_API_TIMEOUT_MS` (the checked-in local frontend config uses 120 seconds).

On CPU-only systems, run one model-serving process at a time. Loading the full BioCLIP and SegFormer checkpoints in multiple processes can exhaust available RAM and cause severe paging. A client timeout does not cancel a PyTorch call already running in the server worker; use its `X-Request-ID` log entry to check completion before retrying.

Start command (Python 3.11 venv):
```powershell
cd ai_service
.\.venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000
```

## Platform & Health

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Service metadata, version, device, model status map, registered routers |
| `GET` | `/api/health` | Overall health (`healthy`/`partial`/`degraded`), per-model load details, env credential readiness booleans (no secrets exposed) |

## Core AI Inference Modules (1–4)

| Module | Method & Path | Input | Optional Query Params | Output Summary |
| --- | --- | --- | --- | --- |
| **1. Marine Debris** | `POST /api/marine-debris/detect` | Multipart `file` (RGB image) | `conf` (`0.01–0.99`, default `0.25`), `include_annotated` (`bool`) | `model`, `image_size`, `detections` (`class_id`, `class_name`, `confidence`, `bbox`), `detection_count`, `inference_time_ms`, optional `annotated_image` (PNG data URL) |
| **Output Artifact** | `GET /api/outputs/{filename}` | Path `oil_mask_<8hex>.tif` | — | Safely serves generated oil spill GeoTIFF masks (strict regex blocks path traversal) |
| **2. Oil Spill** | `POST /api/oil-spill/detect` | Multipart `file` (2-band Sentinel-1 GeoTIFF) | `include_mask` (`bool`), `save_geotiff` (`bool`) | `model`, `classes`, `tile_count`, `valid_pixels`, `nodata_pixels`, `predicted_look_alike_pixels`, `predicted_oil_pixels`, `predicted_oil_percent`, `mean_oil_probability`, `geospatial` (CRS + WGS84 bounds), `warning`, optional `mask_image` & `saved_mask_geotiff` |
| **3. HAB Detection** | `POST /api/hab/detect` | Multipart `file` (10-band, 256×256 Sentinel-2 GeoTIFF) | — | `model`, `prediction` (`HAB`/`NON-HAB`), `hab_probability`, `non_hab_probability`, `input_bands`, `image_size`, `geospatial`, `inference_time_ms`, `warning` |
| **4. Coral Reef** | `POST /api/coral-reef/segment` | Multipart `file` (RGB image) | `include_mask` (`bool`) | `model`, `image_size`, `mask_size`, `unique_predicted_classes`, `segmentation` (`class_id`, `class_name`, `pixel_count`, `percentage`, `color`), `timing_ms` (preprocessing, model forward, postprocessing), `inference_time_ms`, `warning`, optional `mask_image` |

## Additional Module Routers (5–10)

| Module | Method & Path | Status / Notes |
| --- | --- | --- |
| **5. Coral Bleaching** | `GET /api/v1/coral-bleaching/health` | Reports checkpoint presence, base BioCLIP 2.5 weight presence, strict tensor verification (`386/386`), and `CompatibleMultiheadAttention` fix metadata |
| **5. Coral Bleaching** | `POST /api/v1/coral-bleaching/detect` | Multipart `file` (RGB coral image) → returns `model`, `prediction` (`healthy hard coral` / `bleached hard coral`), `confidence`, `probabilities`, `timing_ms` (preprocessing, feature extraction/classifier, postprocessing), `strict_tensors_loaded`, `image_size`, `inference_time_ms`, `warning`. Returns `503` if base weights are unavailable. |
| **6. Weather** | `GET /api/v1/weather/health` | Reports IMD credential configuration state |
| **6. Weather** | `GET /api/v1/weather/forecast` | Queries IMD `cityforecast` API (requires `IMD_JWT_TOKEN`, `IMD_API_KEY`, and IMD IP whitelisting; explicit HTTP `403`, `429`, `502`, `503`, `504` handling) |
| **6. Weather** | `POST /api/v1/weather/assess-risk` | Rule-based risk evaluation on a user-supplied IMD JSON payload (`data_mode: "offline_payload_evaluation"`) |
| **7. Vessels** | `GET /api/v1/vessels/health` | Reports GFW token & saved snapshot availability |
| **7. Vessels** | `GET /api/v1/vessels/fishing-activity` | Historical GFW fishing events (`start_date`, `end_date`, `flag`, `limit`, `offset`, optional `min_lat`/`max_lat`/`min_lon`/`max_lon`). **Not live AIS.** |
| **7. Vessels** | `GET /api/v1/vessels/snapshot` | Paginated view of saved `models/vessel_tracking/gfw_activity_snapshot.json` (`data_mode: "saved_historical_snapshot"`) |
| **7. Vessels** | `GET /api/v1/vessels/history-sample` | Static AIS sample fixture (`vessel_history.json`) |
| **8. Illegal Fishing** | `GET /api/v1/illegal-fishing/health` | Preserved original health route |
| **8. Illegal Fishing** | `POST /api/v1/illegal-fishing/analyze` | Preserved original screening route (returns `illegal_activity_confirmed: false`) |
| **8. Illegal Fishing** | `POST /api/v1/illegal-fishing/save` | MongoDB upsert into `ai_ocean_intelligence.illegal_fishing_assessments` (requires `MONGODB_URI`) |
| **8. Illegal Fishing** | `GET /api/v1/illegal-fishing/history` | MongoDB paginated assessment history (`page`, `page_size`) |
| **8. Illegal Fishing** | `GET /api/v1/illegal-fishing/assessments-snapshot` | Saved historical screening results merged with spatial coordinates |
| **8. Illegal Fishing** | `GET /api/v1/illegal-fishing/mpa-reference` | Paginated search over 17,524 GFW MPA ID/label entries (no polygon geometry) |
| **9. Coral Health** | `GET /api/v1/coral-health/health` | Honest status — Hugging Face API queries confirmed no open standalone multi-class coral disease checkpoint exists without duplicating Module 5 |
| **10. Marine Animals** | `GET /api/v1/marine-animals/health` | Lists architecture, `CC-BY-4.0` license, all 29 supported benthic supercategories, and explicit unsupported fauna limitations |
| **10. Marine Animals** | `POST /api/v1/marine-animals/detect` | Multipart `file` (underwater RGB image), optional `?conf=`, `?abstain_below=0.65` & `?include_annotated=true` → returns checkpoint-mapped labels, confidence, per-box `accepted`, accepted `detection_count`, `raw_detection_count`, optional annotated PNG. Low-confidence boxes are unverified. Sea turtles are outside taxonomy. |

## Environmental Intelligence and Government Reporting

The Gemini API key is backend-only. Current default is `gemini-3.8-flash`, configurable with `GEMINI_MODEL` using `google-genai==3.12.0` (v3 `/v1/interactions` schema); structured JSON is validated against Pydantic contracts (`NarrativeOutput`), with fallback extraction from `interaction.steps` when `output_text` is absent. Both PyMongo (`storage.py`) and Gemini's `httpx2` client (`gemini_service.py`) enforce strict TLS (`CERT_REQUIRED`, hostname validation enabled) using `OCEAN_CA_BUNDLE` when configured (otherwise `certifi.where()`). Missing `OCEAN_CA_BUNDLE` files fail loudly with `FileNotFoundError`. Transient HTTP `503`/`429` responses are retried with bounded exponential backoff, jitter, and capped `Retry-After` (max `30 s`); `400`, `401`, `403`, and `404` are never retried, and exhausted `503` returns an explicit high-demand error rather than a credential error. `POST /api/v1/intelligence/assess` and report generation require `Authorization: Bearer <INTELLIGENCE_API_TOKEN>`. The same token is required for report read/edit/PDF, approval, and manual-submission recording. The token is not stored in the frontend.

| Method & path | Behavior |
| --- | --- |
| `GET /api/v1/intelligence/health` | Gemini key configured boolean, provider/model, storage backend, and automatic submission availability. Never returns the key. |
| `GET /api/v1/intelligence/modules` | Readiness/status and limitations for debris, oil, HAB, reef, bleaching, animals, vessels, illegal-fishing screening, and weather. Does not claim the model output is correct. |
| `POST /api/v1/intelligence/assess` | Protected, non-persisting Gemini interpretation of supplied title/description/evidence. Fact fields such as coordinates and observation time are assembled from input records by deterministic code. |
| `POST /api/v1/incidents` | Persist incident plus normalized evidence. Multiple evidence records require coordinates within 25 km, observation times within 72 hours, and a user-supplied explanation of their shared context; otherwise the API rejects the grouping. The context attestation remains unverified. Empty evidence and missing location are preserved explicitly. |
| `GET /api/v1/incidents` | List incidents. |
| `GET /api/v1/incidents/{incident_id}` | Protected incident and source evidence detail. |
| `POST /api/v1/incidents/{incident_id}/generate-report` | Protected Gemini-assisted draft; creates version 1 in review state and preserves evidence references. |
| `GET /api/v1/reports/{report_id}` | Protected current report. |
| `PUT /api/v1/reports/{report_id}` | Protected human edits to narrative sections. Creates a new version and returns the report to review. |
| `GET /api/v1/reports/{report_id}/pdf` | Protected PDF with all 14 report sections. File stays under `ai_service/outputs`. |
| `POST /api/v1/reports/{report_id}/approve` | Protected explicit human approval; approval does not submit. |
| `GET /api/v1/authorities` | Source-referenced CPGRAMS and CPCB plastic-waste manual channels plus broad routing categories. Jurisdiction is not inferred. |
| `POST /api/v1/reports/{report_id}/submit-manual` | Protected record of the date and acknowledgement reference the user actually received. Requires approved report and idempotency key; the platform makes no portal request. |
| `GET /api/v1/government-cases` | Protected list of cases backed by recorded user-supplied acknowledgements only. |
| `POST /api/v1/government-cases/{case_id}/status` | Protected user-entered status; labeled unverified. |

Storage uses the shared cached MongoDB client when `MONGODB_URI` is set. If no URI is set, development storage uses SQLite at `ai_service/outputs/intelligence.sqlite3`. A configured but unavailable MongoDB returns `503` and does not silently fall back. Repositories cover incidents, model evidence, current reports, report versions, government cases, submission attempts, case history, authority directory, and audit logs.

The official CPGRAMS and CPCB PWM grievance pages inspected are browser forms. No public submission API documentation was identified for them. The workflow is assisted manual submission only; no CAPTCHA/authentication automation or automatic government submission is implemented.

### Reporting workflow additions

- `GET /api/v1/reports/{report_id}/evidence-package` returns a protected ZIP with the saved structured report, evidence manifest, and handling notes. It does not resolve arbitrary filesystem references into files.
- `POST /api/v1/reports/{report_id}/submit-manual` requires the authenticated action token, an actual acknowledgement reference, and `human_confirmed_submission: true`. This records a human-reported external event; the platform does not contact a portal.
- `GET /api/v1/dashboard/summary` returns total incidents, incident counts by evidence category, generated reports, pending approvals, acknowledgement-backed submissions, active cases, and resolved cases. Values are `null` when storage is unavailable.
- The PDF route presents “Environmental Incident Report” as its visible title and explicitly marks missing geographic information for field verification.
- `POST /api/v1/incidents` accepts optional `location` metadata. Coordinates are range-validated, `location_geojson` is a GeoJSON Point in `[longitude, latitude]` order, and new locations remain unverified. Visibility defaults to `restricted`.
- `GET /api/v1/incidents/nearby?latitude={lat}&longitude={lon}&radius_km={km}` returns a GeoJSON FeatureCollection for explicitly public incident points only. Radius is limited to 500 km. MongoDB uses a `2dsphere` index when startup can reach Atlas.
- `GET /api/v1/incidents` redacts `location`, `location_geojson`, and `location_source` for restricted locations.

This API does not reverse-geocode, extract GPS/EXIF/GeoTIFF metadata, bundle official government jurisdiction boundaries, or expose restricted incident points via nearby search. User-account authentication and role-based portal access are documented under `/api/v1/identity`, `/api/v1/portal`, and `/api/v1/government` below; legacy service-level report actions continue to use the separate configured action token.

## Local frontend connection and capability status

- React uses one Axios client and one normalized `VITE_API_BASE_URL`; route services provide `/api/...` paths and must not include another base `/api` prefix. Local development uses `http://127.0.0.1:8000` and Vite `http://localhost:5173`.
- FastAPI's default CORS origins include both `localhost:5173` and `127.0.0.1:5173`. The `OPTIONS /api/v1/intelligence/assess` preflight from `http://localhost:5173` returned HTTP 200 in the latest audit.
- `GET /api/v1/intelligence/health` separates API-key configuration from provider state (`not_tested`, reachable, authentication failure, or temporary/request failure). It does not expose credentials. A successful generation updates the in-process provider status; a configured key alone is not reported as a successful request.
- If `GET /api/v1/incidents` returns MongoDB 503, frontend health and module status remain visible because those requests are handled independently. A MongoDB 503 is a storage outage, not an unreachable FastAPI endpoint.
- Latest frontend/backend and live-provider measurements are in `TEST_REPORT.md`. The latest identity/configuration run had MongoDB selected but Atlas returned a sanitized `ServerSelectionTimeoutError`; the separate live Gemini request succeeded.
# Identity and access control (Phase 2 — Batch 1)

Base path: `/api/v1/identity`. All responses include `Cache-Control: no-store`, `Pragma: no-cache`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`. User sessions are opaque random bearer tokens (`secrets.token_urlsafe(48)`); only HMAC-SHA-256 digests keyed by `AUTH_SESSION_SECRET` are stored in `user_sessions`. Passwords use salted `scrypt(n=16384, r=8, p=1)` and reject blank/whitespace-only inputs. Session lifetime is 12 hours; logout revokes the individual session. Password reset invalidates all unused reset tokens and revokes all active sessions for that user. Sensitive endpoints enforce process-local sliding-window rate limits returning HTTP `429` with `Retry-After`. Duplicate registrations return non-enumerating HTTP `202` responses without modifying existing accounts; unknown-email logins perform constant-time dummy `scrypt` verification.

| Method | Route | Access | Notes |
| --- | --- | --- | --- |
| POST | `/register/public` | Public (rate limited) | Non-enumerating `202`; creates `public_user` only; sends verification email |
| POST | `/register/researcher` | Public (rate limited) | Non-enumerating `202`; creates unverified `researcher_profiles` record |
| POST | `/platform-admin/bootstrap` | Allowlisted email only (rate limited) | Email verification required |
| POST | `/verify-email` | Single-use token (rate limited) | Atomic claim on MongoDB; 24 h expiry |
| POST | `/verification/resend` | Public (rate limited) | Generic `202`; SMTP required |
| POST | `/login` | Public (rate limited) | Timing-safe dummy check; rejects unverified/suspended (`403`) |
| POST | `/logout` | Active account session | Revokes session and audits |
| GET | `/me` | Active account session | Includes `researcher_profile` / `organization` summary when applicable |
| PATCH | `/me` | Active account session | Updates only `country`, `state`, `district`, `preferred_language`, `monitoring_areas` |
| POST | `/password-reset/request` | Public (rate limited) | Generic `202`; invalidates prior unused reset tokens |
| POST | `/password-reset/complete` | Single-use token (rate limited) | 30 min expiry; rejects suspended users; revokes all sessions |
| POST | `/organizations/apply` | Public (rate limited) | Validates `http(s)` URL; blocks duplicate pending email (`409`); sends applicant acknowledgement & admin notices |
| GET | `/organizations` | `platform_admin` | Optional `?status=pending_review\|verified\|rejected` |
| GET | `/organizations/pending` | `platform_admin` | Pending review queue |
| GET | `/organizations/my` | Government roles | Returns linked organization |
| GET | `/organizations/{id}` | `platform_admin` or same org government role | Organization detail |
| POST | `/organizations/{id}/approve` | `platform_admin` | Pending-only guard (`409`); optional review note; sends approval email; keeps `pilot_label: true` |
| POST | `/organizations/{id}/reject` | `platform_admin` | Pending-only guard (`409`); reason required; sends rejection email |
| GET | `/organizations/{id}/officers` | `platform_admin` or same org `government_admin` | Lists officers & invitation statuses |
| POST | `/organizations/{id}/admins/invite` | `platform_admin` | Verified org only; audited |
| POST | `/organizations/{id}/officers/invite` | Same verified org `government_admin` | Enforces exact organization jurisdiction (`403` mismatch); audited |
| POST | `/organizations/{id}/officers/{user_id}/resend-invitation` | `platform_admin` or same org `government_admin` | Pending invitations only |
| POST | `/organizations/{id}/officers/{user_id}/suspend` | Same verified org `government_admin` | Cannot self-suspend or suspend another `government_admin`; revokes sessions |
| POST | `/officers/activate` | Single-use invitation token (rate limited) | 48 h expiry; activates account & records role assignment |
| POST | `/users/{id}/suspend` | `platform_admin` | Cannot self-suspend (`409`); revokes all sessions |
| POST / GET | `/incidents` | Authenticated (`public_user`/`researcher` create; any active user lists own) | Writes directly to MongoDB identity store with `ownership_visibility: "private"` |
| GET | `/incidents/{id}` | Owner, matching-jurisdiction `government_admin`, or assigned officer | Returns `404` outside scope |
| GET | `/government/incidents` | Verified government role & org scope | Admin: jurisdiction match; officers: explicit assignment |
| POST | `/government/incidents/{id}/assign` | Verified `government_admin` | Incident must match org jurisdiction; target must be active officer in same org |
| GET | `/reports`, `/reports/{id}` | Authenticated user | Only reports linked to owned incidents (`404` otherwise) |
| GET | `/audit-logs` | `platform_admin` | Optional `?action=&limit=100` (max `500`) |

Roles: `public_user`, `researcher`, `government_admin`, `government_officer`, `field_officer`, `resolution_verifier`, `platform_admin`.

Identity collections & indexes created by `ensure_identity_indexes()`: `users` (`users_email_unique`), `researcher_profiles` (`researcher_profiles_user_id_unique`), `organizations` (`organizations_official_email`, `organizations_verification_status`), `organization_verification_requests` (`org_verification_requests_org_id`), `government_officers` (`officers_org_user_unique`), `user_sessions` (`sessions_token_hash_unique`, `sessions_user_id`), `identity_tokens` (`identity_tokens_hash_unique`, `identity_tokens_user_purpose`), `role_assignments` (`role_user_role_unique`), `audit_logs` (`audit_created_at`), and `incidents` (`incidents_owner_user_id`, `incidents_jurisdiction`, `incidents_assignment`).

Notes:
- The rate limiter (`ai_service/rate_limits.py`) is process-local (sufficient for single-worker deployment; multi-worker production needs a shared store such as Redis).
- Government authorization document uploads currently store a reference string only; secure binary file storage is future work.
- See [docs/PHASE2_IDENTITY_SETUP.md](docs/PHASE2_IDENTITY_SETUP.md) for environment setup and [TEST_REPORT.md](TEST_REPORT.md) for latest test evidence.

# Identity additions & Public/Government Portal APIs (Batch 2 & Batch 3)

### Updated `/api/v1/identity` routes
| Method | Route | Access | Notes |
| --- | --- | --- | --- |
| PUT | `/organizations/{id}/jurisdiction` | `platform_admin` (sets `jurisdiction_verified: true`) or same-org `government_admin` (sets `jurisdiction_verified: false`) | Flat payload `{ type, coordinates, source_note? }`; validates WGS84 closed rings (`Polygon`/`MultiPolygon`); hole-aware ray-casting |
| PATCH | `/organizations/{id}/officers/{user_id}` | `platform_admin` or same-org `government_admin` | Updates officer `role`, `state`, `district`, `assigned_jurisdiction_note` within org scope |
| POST | `/organizations/{id}/officers/{user_id}/activate` | `platform_admin` or same-org `government_admin` | Reactivates a suspended officer account |

### Public / Researcher Portal (`/api/v1/portal`)
Implemented in `ai_service/portal_router.py` (fail-closed MongoDB identity store):
- `GET /categories`, `GET /dashboard`, `GET /location/lookup` (returns `geojson_polygon_matched`, `metadata_match_only`, or `manual_verification_required` honestly)
- `POST /incidents`, `GET /incidents`, `GET /incidents/nearby`, `GET /incidents/{id}` (internal remarks filtered out for non-reviewers), `PATCH /incidents/{id}`, `POST /incidents/{id}/submit` (triggers auto-routing via `find_matching_organizations`), `POST /incidents/{id}/status` (enforces mandatory reason on `resolved`/`rejected` and resolution role guard)
- `POST /incidents/{id}/uploads` (optional `evidence_role`: `reporter_evidence`, `field_inspection`, `before_evidence`, `after_evidence`; non-reporter roles restricted to government/platform_admin; writes timeline + notification), `GET /attachments/{id}/download`, `POST /incidents/{id}/attachments/{att_id}/analyze`
- `POST /incidents/{id}/generate-report`, `GET /reports`, `GET /reports/{id}`, `GET /reports/{id}/versions`, `PUT /reports/{id}`, `POST /reports/{id}/review-confirm`, `GET /reports/{id}/pdf`
- `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all`

### Government Case Management Portal (`/api/v1/government`)
Implemented in `ai_service/government_router.py` (strict org-level and officer-level RBAC over MongoDB identity store):

| Method | Route | Access | Notes |
| --- | --- | --- | --- |
| GET | `/dashboard` | Verified gov roles / `platform_admin` | Scoped KPIs, `by_category`, `by_location`, `by_priority`, `recent_activity`, `organization` |
| GET | `/incidents` | Verified gov roles / `platform_admin` | Filters: `status`, `category`, `priority`, `assigned`, `routing_status`, `q` |
| GET | `/incidents/{id}` | In-scope gov admin, assigned officer, or `platform_admin` | Includes attachments, model evidence, reports, full history (incl. internal remarks), `allowed_next_statuses` |
| POST | `/incidents/{id}/route` | `platform_admin` | Manual routing to a verified organization when boundaries are unavailable |
| POST | `/incidents/{id}/acknowledge` | In-scope gov / `platform_admin` | Transitions `submitted`/`under_review` → `acknowledged`, notifies owner |
| POST | `/incidents/{id}/assign` | Same-org `government_admin` / `platform_admin` | Assigns to active officer in same org; updates history & notifies officer + owner |
| POST | `/incidents/{id}/status` | In-scope gov / `platform_admin` | Enforces `ALLOWED_TRANSITIONS`, mandatory >=4 char reason for `resolved`/`rejected`, role guard for `resolved` |
| POST | `/incidents/{id}/priority` | `government_admin`, `government_officer`, `platform_admin` | Sets `low`/`medium`/`high`/`critical` with justification |
| POST | `/incidents/{id}/evidence/{att_id}/verify` | In-scope gov / `platform_admin` | Marks `verified`/`needs_review`/`rejected` with note; notifies owner |
| POST | `/incidents/{id}/remarks` | In-scope gov / `platform_admin` | `public_visible: bool`; internal remarks never exposed to public/researcher callers |
| POST | `/incidents/{id}/actions` | In-scope gov / `platform_admin` | Records official field action taken; optionally advances status to `action_taken` |
| POST | `/incidents/{id}/request-evidence` | In-scope gov / `platform_admin` | Logs request and notifies incident owner |
| GET | `/audit-logs` | `government_admin` (org-scoped) / `platform_admin` (all) | Up to 500 entries |
| GET | `/submission-adapters` | Verified gov roles / `platform_admin` | Lists assisted manual portal adapters (`cpgrams_manual`, `cpcb_pwm_manual`, `state_pcb_manual`) |
| POST | `/incidents/{id}/submission-package` | In-scope gov / `platform_admin` | Query `adapter_id`; builds JSON export with `official_submission_performed: false` |
| GET | `/incidents/{id}/resolution-report` | In-scope gov / `platform_admin` | Structured resolution summary separating AI predictions from official field findings |
| POST | `/notifications/{id}/retry` | `government_admin`, `platform_admin` | Retries SMTP notification delivery using `send_email_safe(send_email, ...)` and tracks `attempt_count` |

### Location Intelligence (`/api/v1/location`)
Implemented in `ai_service/location_service.py` and `ai_service/routers/location_router.py`:
- `GET /health` — CRS (`EPSG:4326`), reverse geocoding config status, `official_boundaries_bundled: false`
- `GET /reverse-geocode?latitude=&longitude=` — configurable provider (`none|nominatim|opencage|mapbox`), strict TLS, TTL cache; honest `not_configured` / `credentials_required`
- `POST /validate-geojson` — validates `Point`, `Polygon`, `MultiPolygon` WGS84 coordinates and ring closure
- `GET /datasets` — provenance registry (`gfw_mpa_reference`, admin-supplied org GeoJSON, unbundled official EEZ/CRZ)
- `GET /authorities/nearby` — matches verified org GeoJSON/metadata + reference authority directory channels
- `POST /route-preview` — returns `auto_route_geojson` only when exactly one verified polygon matches
- `GET /incidents/geojson` — explicitly public incident GeoJSON `FeatureCollection` with radius/category/state filters

### MarineGuide AI (`/api/v1/marineguide`)
Implemented in `ai_service/marineguide_router.py` (reuses `gemini_service.py` strict TLS & retry logic):
- `GET /health` — provider config & persistence mode (`mongodb` or `ephemeral_memory`)
- `POST /chat` — PII scrubbing (`scrub_pii`), urgency escalation (`detect_urgency`), topic/location grounding, owner-scoped incident/report status (public remarks only), rate limit (25 / 300s), honest HTTP 503 if `GEMINI_API_KEY` missing
- `GET /conversations`, `GET /conversations/{id}`, `DELETE /conversations/{id}` — authenticated owner-only conversation management

### Unified Marine Data Ingestion (`/api/v1/ingestion`)
Implemented in `ai_service/ingestion_router.py`:
- `GET /sources` — readiness for `manual_image_upload`, `geotiff_upload`, `sentinel1_sar`, `sentinel2_optical`, `copernicus_marine`, `imd_weather`, `gfw_vessels`
- `POST /jobs` (`researcher|government_admin|platform_admin`) — EPSG:4326 bbox normalization, SHA-256 deduplication, bounded retry config; honestly marks `failed` when external credentials are missing
- `GET /jobs`, `GET /jobs/{id}`, `GET /failures` (`researcher|government_admin|platform_admin`)
- `POST /jobs/{id}/retry` (`government_admin|platform_admin`)

### AI Model Orchestration (`/api/v1/models`)
Implemented in `ai_service/routers/model_orchestration_router.py`:
- `GET /inventory?verify_sha256=false` — live checkpoint presence, byte size, optional cached SHA-256 check across all 6 models, plus separate honest `coral_disease_module_9` row
- `GET /readiness` — combined environment flags (MongoDB, SMTP, Gemini, IMD, GFW, reverse geocode, rate limiter backend) without exposing secrets
- `POST /{model_key}/probe` (`platform_admin`) — invokes lazy model load check and reports runtime status

### Security Headers & Rate Limiting
- `ai_service/main.py` applies `Cache-Control: no-store` on `/api/v1/government`, `/api/v1/marineguide`, `/api/v1/ingestion`, and existing identity/portal routes.
- `ai_service/rate_limits.py` supports `RATE_LIMIT_BACKEND=auto|mongodb|memory` with atomic MongoDB TTL buckets (`rate_limit_buckets`) and local sliding-window fallback.
- Default `CORS_ORIGINS` in `ai_service/config.py` includes `http://localhost:3000,http://127.0.0.1:3000`.

