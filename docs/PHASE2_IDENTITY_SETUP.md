# Phase 2 identity configuration

FastAPI loads `ai_service/.env` through `ai_service/config.py`. Keep this file local and private. The frontend must not contain any of the settings below.

| Variable | Required for | Notes |
| --- | --- | --- |
| `AUTH_SESSION_SECRET` | Login/session validation | At least 32 characters. Used as the HMAC key for stored session-token digests. |
| `AUTH_SMTP_HOST` | Verification, reset, and invitation email | SMTP server host. |
| `AUTH_SMTP_PORT` | SMTP | Defaults to `587`; STARTTLS is always required. |
| `AUTH_SMTP_USER` | Authenticated SMTP | Optional only when the SMTP server permits unauthenticated relay. |
| `AUTH_SMTP_PASSWORD` | Authenticated SMTP | Never log or put in React configuration. |
| `AUTH_EMAIL_FROM` | Outbound mail | Sender address accepted by the configured SMTP server. |
| `AUTH_PUBLIC_BASE_URL` | Links in email | Development default is `http://localhost:5173`. |
| `PLATFORM_ADMIN_EMAILS` | Admin bootstrap and application notices | Comma-separated exact email allowlist. A user cannot request this role in public registration. |

`ai_service/.env.example` contains blank placeholders. Do not copy secrets into it. To create `AUTH_SESSION_SECRET` only when missing, run this from the workspace root; the generated value is written into the ignored local `.env` and is not printed:

```powershell
@'
from pathlib import Path
import os, secrets
from dotenv import load_dotenv
p = Path('ai_service/.env')
load_dotenv(p, override=False)
if not os.getenv('AUTH_SESSION_SECRET', '').strip():
    value = secrets.token_urlsafe(48)
    with p.open('a', encoding='utf-8', newline='') as f:
        if p.stat().st_size and not p.read_bytes().endswith(b'\n'):
            f.write('\n')
        f.write(f'AUTH_SESSION_SECRET={value}\n')
'@ | & 'ai_service/.venv/Scripts/python.exe' -
```

Set the SMTP values locally, then restart the API. When SMTP is absent, public/researcher accounts and invitations remain in a pending state; no raw token is returned to the browser. `POST /api/v1/identity/verification/resend` can send a new verification link after SMTP is configured. For a pending government invitation, an organization administrator can call the resend-invitation route after SMTP is configured.

Registration and organization applications persist through MongoDB only for identity workflows. If MongoDB is not configured or unreachable, requests fail with HTTP `503` rather than writing identity records to SQLite.

## Frontend configuration and session handling

The React frontend reads the backend base URL from `VITE_API_BASE_URL` in `frontend/.env` (via `frontend/src/config/env.js`). Never place `AUTH_*`, `MONGODB_URI`, `PLATFORM_ADMIN_EMAILS`, or `GEMINI_API_KEY` in `frontend/.env`.

Opaque session tokens are stored in `sessionStorage` so sessions survive page refresh and clear when the browser tab closes. On app load, `IdentityContext` re-validates the stored token against `GET /api/v1/identity/me` and clears it automatically if expired or revoked.

## Running verification

```powershell
# Mocked identity test suite (14 tests)
ai_service\.venv\Scripts\python.exe -m pytest ai_service\tests\test_identity.py -v

# Intelligence/reporting regression suite (avoiding heavy model loads)
$env:LAZY_LOAD_MODELS='true'
ai_service\.venv\Scripts\python.exe -m pytest ai_service\tests\test_intelligence.py -q

# Frontend production build
npm --prefix frontend run build
```

## Latest live status (2026-12-30 Batch 1 final run)

- Gmail SMTP STARTTLS/authentication (`3,371.0 ms`) and safe test-email delivery to the configured sender address (`6,203.3 ms`) **PASSED**.
- MongoDB Atlas (`152.59.63.103`) **PASSED** on attempt 1 (`ping: {'ok': 1}`, 18 collections, `6,383.4 ms`), verified all named indexes across 10 collections, and passed live public, researcher, password-reset, and government persistence flows (with email bodies captured in memory during the CRUD script). All `TEST ONLY` records were deleted and collection counts matched before/after exactly. See `TEST_REPORT.md` for full evidence and unverified items (live browser click-through, IMAP inbox check).
