import hashlib
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import identity_router as api
import identity_service as service
from rate_limits import identity_limiter


class MemoryStore:
    backend = "test"

    def __init__(self):
        self.data = {}

    def save(self, collection, doc):
        self.data.setdefault(collection, {})[str(doc.get("id") or doc.get("_id"))] = dict(doc)

    def get(self, collection, key):
        row = self.data.get(collection, {}).get(str(key))
        return dict(row) if row is not None else None

    def count(self, collection, filters=None):
        return len(self.list_where(collection, filters or {}))

    def list(self, collection, limit=100):
        rows = [dict(row) for row in self.data.get(collection, {}).values()]
        rows.sort(key=lambda doc: str(doc.get("created_at", "")), reverse=True)
        return rows[:limit]

    def _matches(self, row, key, value):
        if "." in key:
            cur = row
            for part in key.split("."):
                if not isinstance(cur, dict):
                    return False
                cur = cur.get(part)
            return cur == value
        return row.get(key) == value

    def list_where(self, collection, filters, limit=200, **kwargs):
        return [
            dict(row)
            for row in self.data.get(collection, {}).values()
            if all(self._matches(row, k, v) for k, v in filters.items())
        ][:limit]

    def delete(self, collection, key):
        return self.data.get(collection, {}).pop(str(key), None) is not None


@pytest.fixture(autouse=True)
def reset_limiter():
    identity_limiter.clear()
    yield
    identity_limiter.clear()


def make_client(monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(api, "store", store)
    monkeypatch.setattr(service, "store", store)
    app = FastAPI()
    app.include_router(api.router)
    return TestClient(app), store


def extract_token(email_body: str, path_marker: str) -> str:
    url = next(part for part in email_body.split() if path_marker in part)
    return parse_qs(urlparse(url).query)["token"][0]


def make_active_session(store, user: dict, raw_token: str | None = None, expires_delta: timedelta | None = None) -> str:
    store.save("users", user)
    raw = raw_token or f"tok-{uuid.uuid4().hex}-{uuid.uuid4().hex}"
    digest = service.session_digest(raw)
    expires = datetime.now(timezone.utc) + (expires_delta or timedelta(hours=1))
    store.save(
        "user_sessions",
        {
            "id": digest,
            "token_hash": digest,
            "user_id": user["id"],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": expires.isoformat(),
            "revoked_at": None,
        },
    )
    return raw


def test_public_registration_verification_login_incident_report_logout(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "t" * 40)
    monkeypatch.setenv("AUTH_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "no-reply@example.test")
    monkeypatch.setenv("AUTH_PUBLIC_BASE_URL", "http://localhost:5173")
    sent = []
    monkeypatch.setattr(api, "send_email", lambda *args: sent.append(args))
    cli, store = make_client(monkeypatch)

    reg = cli.post(
        "/api/v1/identity/register/public",
        json={
            "full_name": "Test User",
            "email": "test@example.test",
            "password": "strong-password-123",
            "country": "India",
            "state": "Goa",
            "district": "North Goa",
            "preferred_language": "en",
            "consent": True,
        },
    )
    assert reg.status_code == 202
    assert reg.json()["delivery_status"] == "sent"
    user_doc = store.list_where("users", {"email": "test@example.test"})[0]
    assert user_doc["password_hash"] != "strong-password-123"
    assert user_doc["password_hash"].startswith("scrypt$")

    # Cannot login before email verification
    assert (
        cli.post("/api/v1/identity/login", json={"email": "test@example.test", "password": "strong-password-123"}).status_code
        == 403
    )

    raw_verify = extract_token(sent[-1][2], "verify-email?token=")
    assert cli.post("/api/v1/identity/verify-email", json={"token": raw_verify}).status_code == 200
    # Single-use replay rejected
    assert cli.post("/api/v1/identity/verify-email", json={"token": raw_verify}).status_code == 400

    logged = cli.post("/api/v1/identity/login", json={"email": "test@example.test", "password": "strong-password-123"})
    assert logged.status_code == 200
    token = logged.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = cli.get("/api/v1/identity/me", headers=headers)
    assert me.status_code == 200 and me.json()["role"] == "public_user"

    # Create private owned incident
    inc = cli.post(
        "/api/v1/identity/incidents",
        headers=headers,
        json={
            "title": "Beach plastic observation",
            "description": "Observed plastic debris along shoreline during morning walk.",
            "input_source": "test_portal",
            "evidence": [],
            "location": {
                "latitude": 15.5,
                "longitude": 73.8,
                "crs": "EPSG:4326",
                "location_source": "user_selected",
                "visibility": "public",
                "state": "Goa",
                "district": "North Goa",
            },
        },
    )
    assert inc.status_code == 201
    inc_id = inc.json()["id"]
    assert inc.json()["owner_user_id"] == user_doc["id"]
    assert inc.json()["location_visibility"] == "restricted"

    # Report ownership check
    store.save("environmental_reports", {"id": "rep-owned", "incident_id": inc_id, "created_at": datetime.now(timezone.utc).isoformat()})
    store.save("environmental_reports", {"id": "rep-other", "incident_id": "someone-else-inc", "created_at": datetime.now(timezone.utc).isoformat()})
    assert [r["id"] for r in cli.get("/api/v1/identity/reports", headers=headers).json()["reports"]] == ["rep-owned"]
    assert cli.get("/api/v1/identity/reports/rep-owned", headers=headers).status_code == 200
    assert cli.get("/api/v1/identity/reports/rep-other", headers=headers).status_code == 404

    assert cli.post("/api/v1/identity/logout", headers=headers).status_code == 200
    assert cli.get("/api/v1/identity/me", headers=headers).status_code == 401
    assert cli.get("/api/v1/identity/incidents", headers=headers).status_code == 401


def test_public_and_researcher_verification_links_hash_tokens_and_expiry(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "v" * 40)
    monkeypatch.setenv("AUTH_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "no-reply@example.test")
    monkeypatch.setenv("AUTH_PUBLIC_BASE_URL", "http://localhost:5173")
    sent = []
    monkeypatch.setattr(api, "send_email", lambda *args: sent.append(args))
    cli, store = make_client(monkeypatch)
    body = {
        "full_name": "Test User",
        "password": "strong-password-123",
        "country": "India",
        "state": "Goa",
        "district": "North Goa",
        "preferred_language": "en",
        "consent": True,
    }
    assert cli.post("/api/v1/identity/register/public", json={**body, "email": "verify-public@example.test"}).status_code == 202
    assert (
        cli.post(
            "/api/v1/identity/register/researcher",
            json={
                **body,
                "email": "verify-researcher@example.test",
                "institution": "Test Institute",
                "research_affiliation": "Test Lab",
                "research_domain": "Marine ecology",
            },
        ).status_code
        == 202
    )
    records = store.list_where("identity_tokens", {"purpose": "email_verification"})
    assert len(records) == 2 and len(sent) == 2
    now = datetime.now(timezone.utc)
    for record, email_message in zip(records, sent):
        raw = extract_token(email_message[2], "verify-email?token=")
        digest = hashlib.sha256(raw.encode()).hexdigest()
        assert record["token_hash"] == digest
        assert raw not in str(record)
        expiry = datetime.fromisoformat(record["expires_at"])
        assert now < expiry <= now + timedelta(hours=24, minutes=1)
        assert f"http://localhost:5173/verify-email?token={raw}" in email_message[2]


def test_duplicate_registration_is_non_enumerating_and_preserves_account(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "d" * 40)
    monkeypatch.setenv("AUTH_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "no-reply@example.test")
    sent = []
    monkeypatch.setattr(api, "send_email", lambda *args: sent.append(args))
    cli, store = make_client(monkeypatch)
    body = {
        "full_name": "Original User",
        "email": "dup@example.test",
        "password": "original-password-123",
        "country": "India",
        "state": "Goa",
        "district": "North Goa",
        "preferred_language": "en",
        "consent": True,
    }
    first = cli.post("/api/v1/identity/register/public", json=body)
    second = cli.post("/api/v1/identity/register/public", json={**body, "password": "attacker-password-999"})
    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()
    assert store.count("users", {"email": "dup@example.test"}) == 1
    assert service.verify_password("original-password-123", store.list_where("users", {"email": "dup@example.test"})[0]["password_hash"])
    assert "already exists" in sent[-1][2].lower()


def test_expired_and_invalid_tokens_are_rejected(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "e" * 40)
    cli, store = make_client(monkeypatch)
    expired_at = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    for purpose, route, raw in (
        ("email_verification", "/api/v1/identity/verify-email", "expired-verify-token-1234567890"),
        ("password_reset", "/api/v1/identity/password-reset/complete", "expired-reset-token-1234567890"),
        ("officer_invitation", "/api/v1/identity/officers/activate", "expired-invite-token-1234567890"),
    ):
        digest = hashlib.sha256(raw.encode()).hexdigest()
        store.save(
            "identity_tokens",
            {"id": digest, "token_hash": digest, "purpose": purpose, "user_id": "missing-test-user", "expires_at": expired_at, "used_at": None},
        )
        payload = {"token": raw, "password": "replacement-password-456"} if purpose != "email_verification" else {"token": raw}
        response = cli.post(route, json=payload)
        assert response.status_code == 400
        assert "expired" in response.json()["detail"].lower()
        # Unknown token also rejected
        bad = cli.post(route, json={**payload, "token": "totally-invalid-token-value-123456"})
        assert bad.status_code == 400


def test_session_expiry_and_revocation(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "x" * 40)
    cli, store = make_client(monkeypatch)
    user = {"id": "exp-user", "email": "exp@example.test", "role": "public_user", "status": "active", "email_verified": True}
    expired_tok = make_active_session(store, user, expires_delta=timedelta(seconds=-10))
    assert cli.get("/api/v1/identity/me", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401

    active_tok = make_active_session(store, user, expires_delta=timedelta(hours=1))
    assert cli.get("/api/v1/identity/me", headers={"Authorization": f"Bearer {active_tok}"}).status_code == 200

    # Admin suspends user -> revokes all sessions
    admin = {"id": "adm-1", "email": "adm@example.test", "role": "platform_admin", "status": "active", "email_verified": True}
    admin_tok = make_active_session(store, admin)
    assert cli.post(f"/api/v1/identity/users/{admin['id']}/suspend", headers={"Authorization": f"Bearer {admin_tok}"}, json={"reason": "Self test"}).status_code == 409
    suspended = cli.post(f"/api/v1/identity/users/{user['id']}/suspend", headers={"Authorization": f"Bearer {admin_tok}"}, json={"reason": "Policy test"})
    assert suspended.status_code == 200 and suspended.json()["sessions_revoked"] >= 1
    assert cli.get("/api/v1/identity/me", headers={"Authorization": f"Bearer {active_tok}"}).status_code == 401


def test_role_ownership_and_profile_update_boundaries(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "s" * 40)
    cli, store = make_client(monkeypatch)
    assert cli.get("/api/v1/identity/me").status_code == 401
    user = {"id": str(uuid.uuid4()), "email": "user@example.test", "role": "public_user", "status": "active", "email_verified": True, "country": "India", "state": "Goa", "district": "North Goa"}
    raw = make_active_session(store, user)
    headers = {"Authorization": f"Bearer {raw}"}
    store.save("incidents", {"id": "owned-incident", "owner_user_id": user["id"], "location": {"latitude": 1.0, "longitude": 2.0}})
    store.save("incidents", {"id": "other-incident", "owner_user_id": "another-user", "location": {"latitude": 3.0, "longitude": 4.0}})

    assert [row["id"] for row in cli.get("/api/v1/identity/incidents", headers=headers).json()["incidents"]] == ["owned-incident"]
    assert cli.get("/api/v1/identity/incidents/owned-incident", headers=headers).status_code == 200
    assert cli.get("/api/v1/identity/incidents/other-incident", headers=headers).status_code == 404
    assert cli.post(f"/api/v1/identity/organizations/{uuid.uuid4()}/approve", headers=headers).status_code == 403
    assert cli.get("/api/v1/identity/audit-logs", headers=headers).status_code == 403

    # Attempting role escalation via PATCH /me must be ignored
    patched = cli.patch("/api/v1/identity/me", headers=headers, json={"district": "South Goa", "role": "platform_admin", "email_verified": False})
    assert patched.status_code == 200
    assert patched.json()["district"] == "South Goa"
    assert patched.json()["role"] == "public_user"


def test_password_hash_is_salted_and_verifiable():
    encoded = service.hash_password("long-unique-test-password")
    assert encoded != service.hash_password("long-unique-test-password")
    assert service.verify_password("long-unique-test-password", encoded)
    assert not service.verify_password("incorrect-password-value", encoded)
    with pytest.raises(ValueError):
        service.hash_password(" " * 14)


def test_researcher_registration_is_unverified_until_affiliation_review(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "r" * 40)
    monkeypatch.setenv("AUTH_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "no-reply@example.test")
    monkeypatch.setattr(api, "send_email", lambda *args: None)
    cli, store = make_client(monkeypatch)
    response = cli.post(
        "/api/v1/identity/register/researcher",
        json={
            "full_name": "Research User",
            "email": "research@example.test",
            "password": "research-password-123",
            "country": "India",
            "state": "Kerala",
            "district": "Kochi",
            "preferred_language": "en",
            "consent": True,
            "institution": "Ocean Institute",
            "research_affiliation": "Marine Ecology Group",
            "research_domain": "Coral monitoring",
            "monitoring_interests": ["bleaching"],
        },
    )
    assert response.status_code == 202
    user = store.list_where("users", {"email": "research@example.test"})[0]
    researcher = store.get("researcher_profiles", user["id"])
    assert researcher["verification_status"] == "unverified"


def test_registration_fails_closed_when_email_delivery_is_unconfigured(monkeypatch):
    monkeypatch.delenv("AUTH_SMTP_HOST", raising=False)
    monkeypatch.delenv("AUTH_EMAIL_FROM", raising=False)
    monkeypatch.setenv("AUTH_SESSION_SECRET", "n" * 40)
    cli, store = make_client(monkeypatch)
    response = cli.post(
        "/api/v1/identity/register/public",
        json={
            "full_name": "No Mail",
            "email": "nomail@example.test",
            "password": "no-mail-password-123",
            "country": "India",
            "state": "Goa",
            "district": "North Goa",
            "preferred_language": "en",
            "consent": True,
        },
    )
    assert response.status_code == 202
    assert response.json()["delivery_status"] == "not_configured"
    assert store.count("users", {"email": "nomail@example.test"}) == 1
    assert store.list_where("users", {"email": "nomail@example.test"})[0]["status"] == "pending_email_verification"


def test_identity_never_falls_back_to_sqlite(monkeypatch):
    from storage import StorageUnavailable

    monkeypatch.delenv("MONGODB_URI", raising=False)
    identity_store = service.MongoIdentityStore()
    with pytest.raises(StorageUnavailable, match="SQLite"):
        identity_store.count("users")


def test_password_reset_flow_revokes_sessions_and_rejects_old_password(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "p" * 40)
    monkeypatch.setenv("AUTH_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "no-reply@example.test")
    monkeypatch.setenv("AUTH_PUBLIC_BASE_URL", "http://localhost:5173")
    sent = []
    monkeypatch.setattr(api, "send_email", lambda *args: sent.append(args))
    cli, store = make_client(monkeypatch)
    user = {
        "id": "reset-user",
        "email": "reset@example.test",
        "full_name": "Reset User",
        "role": "public_user",
        "status": "active",
        "email_verified": True,
        "password_hash": service.hash_password("original-password-123"),
    }
    raw_session = make_active_session(store, user)

    assert cli.post("/api/v1/identity/password-reset/request", json={"email": user["email"]}).status_code == 202
    first_token = extract_token(sent[-1][2], "/password-reset/")
    # Requesting a second reset invalidates the first token
    assert cli.post("/api/v1/identity/password-reset/request", json={"email": user["email"]}).status_code == 202
    second_token = extract_token(sent[-1][2], "/password-reset/")
    digest = hashlib.sha256(second_token.encode()).hexdigest()
    assert second_token not in str(store.get("identity_tokens", digest))

    assert cli.post("/api/v1/identity/password-reset/complete", json={"token": first_token, "password": "replacement-password-456"}).status_code == 400
    response = cli.post("/api/v1/identity/password-reset/complete", json={"token": second_token, "password": "replacement-password-456"})
    assert response.status_code == 200 and response.json()["sessions_revoked"] == 1
    assert cli.get("/api/v1/identity/me", headers={"Authorization": f"Bearer {raw_session}"}).status_code == 401
    assert cli.post("/api/v1/identity/password-reset/complete", json={"token": second_token, "password": "another-password-789"}).status_code == 400

    # Old password rejected, new password accepted
    assert cli.post("/api/v1/identity/login", json={"email": user["email"], "password": "original-password-123"}).status_code == 401
    assert cli.post("/api/v1/identity/login", json={"email": user["email"], "password": "replacement-password-456"}).status_code == 200


def test_full_government_lifecycle_jurisdiction_assignment_and_emails(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "g" * 40)
    monkeypatch.setenv("AUTH_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "no-reply@example.test")
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "root-admin@example.test")
    sent = []
    monkeypatch.setattr(api, "send_email", lambda *args: sent.append(args))
    cli, store = make_client(monkeypatch)

    # Invalid website scheme rejected
    bad_org = cli.post(
        "/api/v1/identity/organizations/apply",
        json={
            "department_name": "Bad Site Dept",
            "organization_type": "State authority",
            "official_email": "bad@example.test",
            "state": "Goa",
            "district": "North Goa",
            "official_website": "javascript:alert(1)",
            "authorization_document_reference": "REF-BAD",
            "contact_name": "Bad Contact",
        },
    )
    assert bad_org.status_code == 422

    # Valid org application sends acknowledgement + admin notification
    org_payload = {
        "department_name": "Coastal Review Department",
        "organization_type": "State authority",
        "official_email": "office@example.test",
        "state": "Goa",
        "district": "North Goa",
        "official_website": "https://example.test",
        "authorization_document_reference": "REF-TEST-001",
        "contact_name": "Test Contact",
    }
    app_response = cli.post("/api/v1/identity/organizations/apply", json=org_payload)
    assert app_response.status_code == 202
    assert app_response.json()["applicant_acknowledgement_status"] == "sent"
    assert app_response.json()["notification_status"] == "sent"
    org_id = app_response.json()["organization_id"]
    # Duplicate pending application blocked
    assert cli.post("/api/v1/identity/organizations/apply", json=org_payload).status_code == 409

    # Rejection flow with separate org
    rej_app = cli.post("/api/v1/identity/organizations/apply", json={**org_payload, "official_email": "rej@example.test"})
    rej_id = rej_app.json()["organization_id"]

    root = {"id": "root-admin", "email": "root-admin@example.test", "role": "platform_admin", "status": "active", "email_verified": True}
    root_headers = {"Authorization": f"Bearer {make_active_session(store, root)}"}

    assert cli.post(f"/api/v1/identity/organizations/{rej_id}/reject", headers=root_headers, json={"reason": "Missing authorization letter"}).status_code == 200
    assert "Missing authorization letter" in sent[-1][2]
    assert cli.post(f"/api/v1/identity/organizations/{rej_id}/approve", headers=root_headers).status_code == 409

    # Approve primary org
    approved = cli.post(f"/api/v1/identity/organizations/{org_id}/approve", headers=root_headers)
    assert approved.status_code == 200 and approved.json()["notification_status"] == "sent"
    assert approved.json()["pilot_label"] is True
    assert cli.post(f"/api/v1/identity/organizations/{org_id}/approve", headers=root_headers).status_code == 409

    # Invite org admin and activate
    inv_admin = cli.post(
        f"/api/v1/identity/organizations/{org_id}/admins/invite",
        headers=root_headers,
        json={"full_name": "Gov Admin", "email": "gov-admin@example.test", "state": "Goa", "district": "North Goa"},
    )
    assert inv_admin.status_code == 202 and inv_admin.json()["delivery_status"] == "sent"
    admin_tok = extract_token(sent[-1][2], "/government/activate")
    assert cli.post("/api/v1/identity/officers/activate", json={"token": admin_tok, "password": "gov-admin-password-123"}).status_code == 200
    gov_admin_user = store.list_where("users", {"email": "gov-admin@example.test"})[0]
    gov_admin_headers = {"Authorization": f"Bearer {make_active_session(store, gov_admin_user)}"}

    # Inviting officer outside jurisdiction rejected
    outside = cli.post(
        f"/api/v1/identity/organizations/{org_id}/officers/invite",
        headers=gov_admin_headers,
        json={"full_name": "Wrong Dist", "email": "wrong@example.test", "role": "field_officer", "state": "Kerala", "district": "Kochi"},
    )
    assert outside.status_code == 403

    # Invite and activate field officer in jurisdiction
    inv_off = cli.post(
        f"/api/v1/identity/organizations/{org_id}/officers/invite",
        headers=gov_admin_headers,
        json={"full_name": "Field Officer", "email": "field@example.test", "role": "field_officer", "state": "Goa", "district": "North Goa"},
    )
    assert inv_off.status_code == 202
    off_tok = extract_token(sent[-1][2], "/government/activate")
    assert cli.post("/api/v1/identity/officers/activate", json={"token": off_tok, "password": "field-officer-password-123"}).status_code == 200
    officer_user = store.list_where("users", {"email": "field@example.test"})[0]
    officer_headers = {"Authorization": f"Bearer {make_active_session(store, officer_user)}"}

    # Seed incidents: one in Goa/North Goa, one in Kerala/Kochi
    store.save("incidents", {"id": "inc-goa", "title": "Goa Spill", "location": {"state": "Goa", "district": "North Goa"}})
    store.save("incidents", {"id": "inc-kerala", "title": "Kerala Spill", "location": {"state": "Kerala", "district": "Kochi"}})

    # Admin sees only Goa incident
    assert [i["id"] for i in cli.get("/api/v1/identity/government/incidents", headers=gov_admin_headers).json()["incidents"]] == ["inc-goa"]
    # Officer sees nothing until assigned
    assert cli.get("/api/v1/identity/government/incidents", headers=officer_headers).json()["incidents"] == []
    # Admin cannot assign out-of-jurisdiction incident
    assert cli.post("/api/v1/identity/government/incidents/inc-kerala/assign", headers=gov_admin_headers, json={"officer_user_id": officer_user["id"]}).status_code == 403
    # Assign Goa incident
    assert cli.post("/api/v1/identity/government/incidents/inc-goa/assign", headers=gov_admin_headers, json={"officer_user_id": officer_user["id"]}).status_code == 200
    assert [i["id"] for i in cli.get("/api/v1/identity/government/incidents", headers=officer_headers).json()["incidents"]] == ["inc-goa"]

    # Audit log accessible only to platform admin
    assert len(cli.get("/api/v1/identity/audit-logs", headers=root_headers).json()["audit_logs"]) >= 5
    assert cli.get("/api/v1/identity/audit-logs", headers=gov_admin_headers).status_code == 403


def test_login_rate_limit_and_header_injection_guard(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "l" * 40)
    cli, _ = make_client(monkeypatch)
    for _ in range(10):
        resp = cli.post("/api/v1/identity/login", json={"email": "nobody@example.test", "password": "wrong-password-123"})
        assert resp.status_code == 401
    limited = cli.post("/api/v1/identity/login", json={"email": "nobody@example.test", "password": "wrong-password-123"})
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1

    # CRLF header injection rejected before SMTP connection
    monkeypatch.setenv("AUTH_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "no-reply@example.test")
    with pytest.raises(ValueError, match="header"):
        service.send_email("ok@example.test\r\nBcc: evil@example.test", "Hello", "Body")


def test_platform_admin_requires_bootstrap_route_and_allowlisted_email(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "a" * 40)
    monkeypatch.setenv("AUTH_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "no-reply@example.test")
    monkeypatch.setenv("PLATFORM_ADMIN_EMAILS", "allowed@example.test,new-admin@example.test")
    sent = []
    monkeypatch.setattr(api, "send_email", lambda *args: sent.append(args))
    cli, store = make_client(monkeypatch)
    body = {
        "full_name": "Allowed User",
        "email": "allowed@example.test",
        "password": "allowed-password-123",
        "country": "India",
        "state": "Goa",
        "district": "North Goa",
        "preferred_language": "en",
        "consent": True,
    }
    assert cli.post("/api/v1/identity/register/public", json=body).status_code == 202
    public_token = extract_token(sent[-1][2], "token=")
    assert cli.post("/api/v1/identity/verify-email", json={"token": public_token}).json()["role"] == "public_user"
    assert cli.post("/api/v1/identity/platform-admin/bootstrap", json={**body, "email": "not-allowed@example.test"}).status_code == 403
    assert cli.post("/api/v1/identity/platform-admin/bootstrap", json={**body, "email": "new-admin@example.test"}).status_code == 202
    admin_token = extract_token(sent[-1][2], "token=")
    assert cli.post("/api/v1/identity/verify-email", json={"token": admin_token}).json()["role"] == "platform_admin"
    logged_in = cli.post("/api/v1/identity/login", json={"email": "new-admin@example.test", "password": "allowed-password-123"})
    assert logged_in.status_code == 200
