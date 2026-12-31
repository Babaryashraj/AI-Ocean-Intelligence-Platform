# AI Ocean Intelligence Platform — Setup & Deployment Guide

## 1. Local Development (8 GB RAM Friendly)

Keep lazy loading and the background ingestion scheduler **disabled by default** on resource-constrained laptops:

```env
LAZY_LOAD_MODELS=true
OCEAN_TORCH_NUM_THREADS=4
INGESTION_SCHEDULER_ENABLED=false
INGESTION_SCHEDULER_INTERVAL_SECONDS=300
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173
```

Start backend and frontend separately:

```powershell
# Backend (FastAPI)
cd ai_service
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000

# Frontend (Vite)
cd frontend
npm run dev
```

## 2. Docker Compose Deployment

No secrets, `.env` files, or large model weights are baked into the container images. Provide a real `.env` file alongside `docker-compose.yml` and mount `./models` read-only:

```bash
docker compose build
docker compose up -d
docker compose ps
```

- **Frontend (Nginx):** `http://localhost:3000` (proxies `/api/*` to `api:8000`, enforces `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- **Backend (FastAPI):** `http://localhost:8000/api/health` (single worker recommended for CPU inference memory safety; scale API workers only with `RATE_LIMIT_BACKEND=mongodb` and sufficient RAM).
- **Persistent evidence storage:** Docker volume `ocean_outputs` mounted at `/app/ai_service/outputs`.
- **Database:** External MongoDB Atlas (`MONGODB_URI`, `MONGODB_DB_NAME`) with strict TLS (`CERT_REQUIRED` + hostname check). No SQLite identity fallback is used.

## 3. Strict TLS & Optional Custom CA Bundle

If an enterprise proxy or antivirus shield inspects HTTPS/TLS traffic, build a custom trust bundle outside the repository (`ai_service/scripts/build_ca_bundle.py`) and point `OCEAN_CA_BUNDLE` to that PEM file. Never set `verify=False` or `tlsAllowInvalidCertificates=true`.

## 4. Environment Variable Reference (`.env.example`)

| Group | Variables | Notes |
| --- | --- | --- |
| **Database** | `MONGODB_URI`, `MONGODB_DB_NAME` | External MongoDB Atlas; required for accounts, portals, audit logs, and geospatial search |
| **Auth & SMTP** | `AUTH_SESSION_SECRET`, `AUTH_PUBLIC_BASE_URL`, `AUTH_SMTP_HOST`, `AUTH_SMTP_PORT`, `AUTH_SMTP_USER`, `AUTH_SMTP_PASSWORD`, `AUTH_EMAIL_FROM`, `PLATFORM_ADMIN_EMAILS` | Required for registration emails, verification, password resets, and officer invitations |
| **AI / Gemini** | `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_TIMEOUT_SECONDS`, `GEMINI_MAX_RETRIES` | Used by structured reporting and MarineGuide AI chatbot |
| **Model Runtime** | `LAZY_LOAD_MODELS`, `OCEAN_TORCH_NUM_THREADS`, `MAX_UPLOAD_MB` | Default lazy mode prevents loading all 6 weights at startup on 8 GB RAM |
| **Ingestion Scheduler** | `INGESTION_SCHEDULER_ENABLED`, `INGESTION_SCHEDULER_INTERVAL_SECONDS` | Default `false` / `300s`; duplicate concurrent runs per source are blocked |
| **External Data** | `CDSE_CLIENT_ID`, `CDSE_CLIENT_SECRET`, `CDSE_ACCESS_TOKEN`, `COPERNICUSMARINE_SERVICE_USERNAME`, `COPERNICUSMARINE_SERVICE_PASSWORD`, `IMD_JWT_TOKEN`, `IMD_API_KEY`, `GFW_API_TOKEN` | Missing credentials transparently report `credentials_required` (no fabricated data) |
| **Location** | `REVERSE_GEOCODE_PROVIDER`, `REVERSE_GEOCODE_API_KEY`, `REVERSE_GEOCODE_BASE_URL`, `REVERSE_GEOCODE_TIMEOUT_SECONDS`, `REVERSE_GEOCODE_USER_AGENT` | `none \| nominatim \| opencage \| mapbox`; official coastline/EEZ/CRZ polygons are NOT bundled |
| **Security & CORS** | `CORS_ORIGINS`, `OCEAN_CA_BUNDLE`, `RATE_LIMIT_BACKEND` | Use `RATE_LIMIT_BACKEND=mongodb` for multi-worker deployments |
| **Frontend** | `VITE_API_BASE_URL`, `VITE_API_TIMEOUT_MS`, `VITE_APP_ENV` | `VITE_API_BASE_URL` should match your backend origin (e.g., `http://127.0.0.1:8000`) |

## 5. Boundary Dataset Import (No Fabricated Official Polygons)

Official Indian coastline, state maritime boundary, EEZ, and CRZ polygons are **not bundled**. Administrators with `platform_admin` role can import verified EPSG:4326 GeoJSON `FeatureCollection` datasets (`Polygon` / `MultiPolygon`, max 500 features per import) via:

```http
POST /api/v1/location/datasets/import
Authorization: Bearer <platform_admin_token>
Content-Type: application/json
```

All imported datasets store provenance (`source_name`, `source_url`, `dataset_date`, `coverage`, `license`, `limitations`) and appear in `GET /api/v1/location/datasets` and `GET /api/v1/location/datasets/{dataset_id}/geojson`.

## 6. Operational Health & Backups

- **Health endpoint:** `GET /api/health` (add `?check_db=true` to re-ping Atlas live). Status distinguishes `ready_lazy`, `healthy`, `partial`, and `degraded`.
- **Model audit:** `GET /api/v1/models/inventory` (`?verify_sha256=true` hashes local checkpoints; Module 9 coral disease remains honestly marked NOT implemented).
- **Backups:** Enable automated MongoDB Atlas snapshots and periodically back up the `ocean_outputs` volume containing uploaded evidence files and generated PDFs.
- **Pre-production hygiene:** Terminate HTTPS via a reverse proxy/load balancer in front of Nginx, rotate secrets, and delete any temporary `frontend/public/*.zip` transfer archives after downloading.
