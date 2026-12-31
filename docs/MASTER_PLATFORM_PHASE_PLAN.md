# Master Platform Architecture and Phase Status

## Shared architecture

The existing React/Vite frontend and FastAPI service remain the shared application. MongoDB Atlas remains the configured persistence adapter; the existing `DocumentStore` selects MongoDB whenever `MONGODB_URI` is set and reports a storage error instead of switching to SQLite. Existing model routes, the serialized model worker, Gemini provider, strict TLS configuration, and report/case collections remain in place.

```mermaid
flowchart TD
  Public[Public / researcher portal foundation] --> API[Shared FastAPI API]
  Government[Government workflow foundation] --> API
  Admin[Platform administration: not implemented] --> API
  API --> Identity[Identity and RBAC: prerequisite, not implemented]
  API --> Location[GeoJSON incident locations and radius search]
  API --> Models[Existing model registry and evidence]
  API --> Gemini[Existing Gemini reporting]
  API --> Cases[Existing report and manual case workflow]
  API --> Mongo[(MongoDB Atlas)]
```

The frontend still runs one React application and has no login-backed, role-specific route guards. The current report/case protection is the existing backend action-token gate, not user identity, organization verification, or RBAC. The diagram names intended boundaries; it does not claim the two authenticated portals are complete.

## Identity, registration, verification, and permission matrix

| Account type | Current state | Required before activation |
| --- | --- | --- |
| Public user | No account registration/login | Email verification delivery, password/session configuration, account ownership checks |
| Researcher | No separate registration or researcher workspace | Email verification and optional affiliation review; no affiliation is assumed |
| Government organization administrator | No organization account workflow | Verified organization request, administrator approval, and jurisdiction scope |
| Government officer | No invitation or officer account workflow | Invitation from an approved organization administrator and role/jurisdiction assignment |
| Platform administrator | No super-administrator identity | Secure bootstrap, MFA/recovery policy, and audited admin tooling |

Current permissions are narrow service-level bearer token checks on report and government-case operations. They do not identify individual users. Do not use this token as a substitute for portal authentication or attribute its actions to a named actor.

## Location intelligence

Incident create requests may provide an explicit user-selected point. Latitude and longitude are range-validated, persisted as `location`, and mirrored into GeoJSON `location_geojson` with longitude first. Source and optional accuracy/hierarchy metadata are retained. Public display is opt-in; visibility defaults to `restricted`. Submitted coordinates are always stored as unverified by this API.

On startup, when MongoDB is configured, FastAPI attempts to create the `incidents.location_geojson` `2dsphere` index. `GET /api/v1/incidents/nearby?latitude=…&longitude=…&radius_km=…` searches only points explicitly marked public. It returns incident IDs and evidence categories, never invents a location, and excludes restricted/missing points. The public incident-list response redacts restricted coordinates. In local SQLite test mode the nearby API uses a bounded Haversine calculation over stored documents.

Not implemented: device GPS permission, EXIF extraction, satellite/GeoTIFF location extraction into incident records, reverse geocoding, verified country/state/district lookup, official jurisdiction boundaries, marine zones, protected-area polygons, or source/license cataloguing for those boundaries. Optional hierarchy fields are metadata only; they are not verified or used to route an authority.

## Upload and data-ingestion inventory

| Input/source | Current status |
| --- | --- |
| User-entered latitude/longitude | Implemented for incident creation; user-selected; restricted by default |
| Existing supported model input routes | Existing on-demand model routes retained; no blanket model fan-out |
| Uploaded evidence object storage and public upload workflow | Not implemented in this phase |
| Sentinel-1, Sentinel-2, Copernicus Marine, NASA Earth observation | No connector or scheduler configured or tested |
| INCOIS and IMD marine products | Existing IMD integration is credential/IP gated; no new ingestion connector; INCOIS not integrated |
| Authorized AIS/fisheries feeds | Existing historical GFW snapshot and screening remain as-is; no new live feed |

### Official source discovery notes

- **Copernicus Data Space Ecosystem:** its current STAC catalog is documented at `https://stac.dataspace.copernicus.eu/v1/`; it supports spatial/temporal product discovery. The official docs say the STAC collection set is limited and evolving, and point to OData/SDA for other access patterns. Do not assume every scene is available through STAC or fetch full scenes by default. [STAC docs](https://documentation.dataspace.copernicus.eu/APIs/STAC.html) · [CDSE API overview](https://documentation.dataspace.copernicus.eu/APIs.html)
- **Copernicus Marine:** the official supported programmatic interface is its CLI/Python Toolbox for metadata, subsets, remote dataset access, and file retrieval; its help says the Toolbox is not currently exposed as a REST API. Product-specific service availability and licenses still need checking. [Toolbox introduction](https://help.marine.copernicus.eu/en/articles/7949409-copernicus-marine-toolbox-introduction) · [Data access](https://help.marine.copernicus.eu/en/articles/7969584-copernicus-marine-toolbox-data-access-services)
- **NASA Earthdata:** CMR documents REST search APIs, including STAC; downloading Earth science data requires Earthdata Login, so discovery and asset access need separate handling. [CMR API](https://cmr.earthdata.nasa.gov/search/site/docs/search/api.html) · [Earthdata Login access](https://urs.earthdata.nasa.gov/documentation/what_do_i_need_to_know)
- **IMD:** the current official API reference lists marine endpoints including `portwarning`, `seabulletin`, and `coastalbulletin`. Existing project IMD connectivity remains credentials/IP-whitelist gated; this phase added no connector. [IMD API Reference](https://api.imd.gov.in/public/api_reference.html)
- **INCOIS:** official pages describe Ocean State Forecast layers/products and an INCOIS-GODAS FTP/Live Access Server offering. The reviewed pages do not establish an authorized, stable automation API contract for this project; do not scrape the portal or call it integrated. [Ocean State Forecast](https://incois.gov.in/site/services/osf.jsp) · [GODAS data access](https://www.incois.gov.in/site/datainfo/modelling/godas.jsp)

These sources were reviewed for planning only; no source connector or ingestion job was implemented or run.

No scheduled data discovery is running. No satellite scenes, live AIS, boundaries, or observation totals are fabricated.

## Government, field operations, resolution, and notifications

The current India authority directory and assisted manual report workflow remain available. The platform does not call a government portal. Existing case status history and protected approval work. Government organization verification, department/field officer assignment, jurisdiction-scoped government queues, field inspection records, corrective actions, before/after evidence, independent resolution verification, notifications, and public-resolution publishing are not implemented.

## MarineGuide AI

No chatbot route or session storage exists. The existing Gemini service is used for environmental report drafting only. A grounded chatbot needs identity/ownership policy, retrieval sources with provenance/freshness, and a separate privacy review before it can answer personal case-status queries.

## Next implementation order

1. Establish a supported user identity/session provider and configured email verification delivery; add account ownership and role/jurisdiction dependencies on the backend. Do not expose the action token as a user login.
2. Add separate public/researcher registration experiences and government organization approval/invitation workflows using that identity foundation.
3. Add upload/object-storage validation and EXIF/GeoTIFF metadata extraction while preserving originals and recording provenance.
4. Add sourced geographic boundary datasets, licensing/provenance records, reverse lookup, point-in-polygon jurisdiction resolution, and restricted-location visibility policy.
5. Add authorized ingestion connectors only after verifying current source APIs, access, quotas, and licensing.
6. Add government assignments, inspections, corrective action, and independently verified resolution lifecycle.
7. Add notifications and MarineGuide retrieval after access controls and sources are in place.

## Deployment and configuration

Existing environment variables continue to be read by the backend from `ai_service/.env`. This location batch adds no authentication credentials. Production registration/login cannot be enabled until the platform selects and configures a supported identity/session mechanism and email-verification provider. Preserve strict TLS and the existing MongoDB/Gemini configuration.

Start from the workspace root with `start_all.bat`, or run separately:

```powershell
# Terminal 1
cd ai_service
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000

# Terminal 2
cd frontend
npm run dev
```
# Phase 2 identity and portal foundation — implementation status

Implemented backend identity APIs for public/researcher registration, email verification, login/logout, password reset, opaque expiring sessions, allowlisted platform-admin bootstrap, pending organization applications, platform-admin organization approval, organization-admin/officer invitations, role checks, owner incident listing/creation, and scoped government incident queries. Identity documents use the existing `DocumentStore` Mongo adapter. If an Atlas connection is configured but unavailable, storage raises an error and identity endpoints return 503; they do not use SQLite.

The React app now has separate routes for public registration, researcher registration, government organization application, email verification, login, and protected role portal shells. Existing AI model and reporting code paths were preserved. Existing reporting action-token auth remains separate.

Required deployment configuration: `AUTH_SESSION_SECRET` (32+ chars), SMTP host/from (plus optional credentials), `AUTH_PUBLIC_BASE_URL`, and `PLATFORM_ADMIN_EMAILS`. An initial platform administrator cannot be bootstrapped unless an email is configured in that allowlist. Government organizations require manual platform review; their application accepts a document reference only. Officer/admin portal invitations are pilot-labelled until an actual partnership is confirmed.

Live Atlas verification was blocked on 2026-12-30 with a sanitized `ServerSelectionTimeoutError`; collection/index state could not be inspected and no live writes were made. The location batch's public IP lookup was `152.58.17.239`; the latest lookup is recorded below. Authentication tests and frontend build status are recorded in [TEST_REPORT.md](../TEST_REPORT.md). Research data upload/storage, secure authorization document upload, fine-grained assignment workflow, and actual verified government integration remain future work.

## Phase 2 finalization update

The identity store now refuses SQLite and in-memory persistence unless a test explicitly replaces the store. Missing SMTP leaves public/researcher accounts and officer invitations pending; raw tokens are not returned and resend routes are available after SMTP configuration. Organization applications record notification delivery state and notify allowlisted platform administrators when configured. Login depends on the session secret, not SMTP. Public registration cannot acquire the platform-admin role merely by using an allowlisted address; only the allowlisted bootstrap route assigns it.

## Phase 2 Batch 1 completion update (2026-12-30)

Completed the backend and frontend identity hardening batch:

- **Backend security & completeness:** Enforced sliding-window rate limits across sensitive endpoints; non-enumerating duplicate registration (`202`); constant-time dummy `scrypt` check on unknown-email login; atomic MongoDB single-use token claim helper (`find_one_and_update`); CRLF header-injection guard in SMTP; state guards on organization approve/reject; acknowledgement, approval, and rejection emails for organizations; jurisdiction enforcement on officer invitations; `POST /government/incidents/{id}/assign`; `GET /incidents/{id}` scoped access; `GET /organizations`, `GET /organizations/my`, `GET /organizations/{id}`, `GET /organizations/{id}/officers`; `PATCH /me` profile updates (`PROFILE_FIELDS` only); `GET /audit-logs`; self-suspension guards; direct MongoDB persistence for `create_owned_incident` (no SQLite fallback); additional named MongoDB indexes; security headers (`Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`) and explicit CORS methods/headers.
- **Frontend integration:** Fixed `VITE_API_URL` → `VITE_API_BASE_URL` via `frontend/src/config/env.js`; added `sessionStorage` persistence with `/me` re-validation on refresh; `<RequireAuth>` route guards; FastAPI 422 error formatting; confirm-password validation; resend-verification UI; role-based `Sidebar`/`TopBar` navigation; themed dark-ocean identity pages inside `AppShell`; working `/portal` (owned incidents/reports, profile editor, government jurisdiction/officer panel) and `/admin/organizations` (organization review console + audit logs).
- **Verification:** `test_identity.py` **14/14 passed** (mocked, `11.92 s`); `test_intelligence.py` **15/15 passed** (`LAZY_LOAD_MODELS=true`, `82.05 s`); frontend Vite build **passed** (`2,228` modules, `27.51 s`); FastAPI route/security-header/CORS checks **passed** (`33` routes); live Gmail SMTP STARTTLS auth (`3,371.0 ms`) & test delivery (`6,203.3 ms`) **passed**; live MongoDB Atlas (`152.59.63.103`) **passed** (`ping: {'ok': 1}`, all named indexes verified, live public/researcher/password-reset/government persistence flows passed with exact before/after cleanup). Note: earlier transient Atlas TLS drops occurred before succeeding on the final run.
- **Remaining limitations / future phases:** Process-local rate limiter (replace with shared store for multi-worker deployments); government authorization document uploads store a reference string only (object storage pending); researcher affiliation review UI; MFA/SSO; verified geographic jurisdiction boundaries; live authorized government submission APIs (none exist today).
