"""Lifecycle, RBAC, isolation, and GeoJSON jurisdiction tests for Batch 3 Government Portal."""
from __future__ import annotations

import io
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import government_router as gov_api
import identity_router as id_api
import identity_service as service
import portal_router as portal_api
from rate_limits import identity_limiter


class MemoryStore:
    backend = "test"

    def __init__(self):
        self.data: dict[str, dict[str, dict]] = {}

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
        rows = [
            dict(row)
            for row in self.data.get(collection, {}).values()
            if all(self._matches(row, k, v) for k, v in filters.items())
        ]
        if kwargs.get("sort_field"):
            rows.sort(key=lambda r: str(r.get(kwargs["sort_field"], "")), reverse=bool(kwargs.get("descending")))
        return rows[:limit]

    def delete(self, collection, key):
        return self.data.get(collection, {}).pop(str(key), None) is not None


@pytest.fixture(autouse=True)
def reset_limiter():
    identity_limiter.clear()
    yield
    identity_limiter.clear()


def make_client(monkeypatch):
    monkeypatch.setenv("AUTH_SESSION_SECRET", "g" * 40)
    monkeypatch.setenv("AUTH_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("AUTH_EMAIL_FROM", "no-reply@example.test")
    monkeypatch.setenv("AUTH_PUBLIC_BASE_URL", "http://localhost:5173")
    monkeypatch.setattr(id_api, "send_email", lambda *args, **kwargs: None)
    store = MemoryStore()
    monkeypatch.setattr(id_api, "store", store)
    monkeypatch.setattr(service, "store", store)
    monkeypatch.setattr(portal_api, "store", store)
    monkeypatch.setattr(gov_api, "store", store)
    app = FastAPI()
    app.include_router(id_api.router)
    app.include_router(portal_api.router)
    app.include_router(gov_api.router)
    return TestClient(app), store


def make_session(store, user: dict) -> dict[str, str]:
    store.save("users", user)
    raw = f"tok-{uuid.uuid4().hex}-{uuid.uuid4().hex}"
    digest = service.session_digest(raw)
    expires = datetime.now(timezone.utc) + timedelta(hours=2)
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
    return {"Authorization": f"Bearer {raw}"}


def seed_org(store, org_id: str, name: str, state: str, district: str, jurisdiction=None, verified_boundary=False):
    org = {
        "id": org_id,
        "department_name": name,
        "organization_type": "state_environment_board",
        "state": state,
        "district": district,
        "official_email": f"{org_id}@example.gov.test",
        "official_website": "https://example.gov.test",
        "authorization_document_reference": f"REF-{org_id}",
        "verification_status": "verified",
        "pilot_label": True,
        "jurisdiction": jurisdiction,
        "jurisdiction_verified": verified_boundary,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    store.save("organizations", org)
    return org


def seed_officer(store, user_id: str, org_id: str, role: str, state: str, district: str, email: str):
    user = {
        "id": user_id,
        "full_name": f"Officer {user_id}",
        "email": email,
        "role": role,
        "organization_id": org_id,
        "state": state,
        "district": district,
        "status": "active",
        "email_verified": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    store.save(
        "government_officers",
        {
            "id": user_id,
            "user_id": user_id,
            "organization_id": org_id,
            "role": role,
            "jurisdiction_state": state,
            "jurisdiction_district": district,
            "account_status": "active",
            "status": "active",
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return user, make_session(store, user)


def _tiny_png_bytes() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(0, 120, 180)).save(buf, format="PNG")
    return buf.getvalue()


def test_geojson_validation_and_hole_exclusion(monkeypatch):
    cli, store = make_client(monkeypatch)
    _, admin_hdr = make_user_and_hdr(store, "pa-1", "platform_admin", "pa@example.test")
    seed_org(store, "org-goa", "Goa Coastal Board", "Goa", "North Goa")
    _, off_hdr = seed_officer(store, "off-goa", "org-goa", "field_officer", "Goa", "North Goa", "field@example.test")

    polygon_with_hole = {
        "type": "Polygon",
        "coordinates": [
            [[73.0, 15.0], [75.0, 15.0], [75.0, 17.0], [73.0, 17.0], [73.0, 15.0]],
            [[73.8, 15.8], [74.2, 15.8], [74.2, 16.2], [73.8, 16.2], [73.8, 15.8]],
        ],
    }

    # Field officer must NOT set organization jurisdiction (privilege escalation fix).
    res_denied = cli.put("/api/v1/identity/organizations/org-goa/jurisdiction", headers=off_hdr, json=polygon_with_hole)
    assert res_denied.status_code == 403

    # Unclosed ring must be rejected with 400.
    bad_ring = {"type": "Polygon", "coordinates": [[[73.0, 15.0], [74.0, 15.0], [74.0, 16.0], [73.5, 16.0]]]}
    res_bad = cli.put("/api/v1/identity/organizations/org-goa/jurisdiction", headers=admin_hdr, json=bad_ring)
    assert res_bad.status_code == 400

    # Platform admin sets verified boundary.
    res_ok = cli.put(
        "/api/v1/identity/organizations/org-goa/jurisdiction",
        headers=admin_hdr,
        json={**polygon_with_hole, "source_note": "Unit test boundary"},
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["jurisdiction_verified"] is True

    # Point inside outer ring but outside hole matches; point inside hole does NOT match.
    org_doc = {"jurisdiction": res_ok.json()["jurisdiction"]}
    assert id_api._jurisdiction_contains_point(org_doc, 15.5, 73.5) is True
    assert id_api._jurisdiction_contains_point(org_doc, 16.0, 74.0) is False


def make_user_and_hdr(store, user_id: str, role: str, email: str):
    user = {
        "id": user_id,
        "full_name": f"User {user_id}",
        "email": email,
        "role": role,
        "status": "active",
        "email_verified": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return user, make_session(store, user)


def test_full_government_lifecycle_and_public_sync(monkeypatch):
    cli, store = make_client(monkeypatch)
    _, admin_hdr = make_user_and_hdr(store, "pa-1", "platform_admin", "pa@example.test")
    pub_user, pub_hdr = make_user_and_hdr(store, "pub-1", "public_user", "pub@example.test")

    goa_poly = {
        "type": "Polygon",
        "coordinates": [[[73.5, 15.0], [74.5, 15.0], [74.5, 16.0], [73.5, 16.0], [73.5, 15.0]]],
    }
    seed_org(store, "org-goa", "Goa Pilot Authority", "Goa", "North Goa", jurisdiction=goa_poly, verified_boundary=True)
    seed_org(store, "org-other", "Other State Authority", "Kerala", "Kochi")

    _, gov_admin_hdr = seed_officer(store, "ga-goa", "org-goa", "government_admin", "Goa", "North Goa", "ga@example.test")
    _, field_hdr = seed_officer(store, "fo-goa", "org-goa", "field_officer", "Goa", "North Goa", "fo@example.test")
    _, verifier_hdr = seed_officer(store, "rv-goa", "org-goa", "resolution_verifier", "Goa", "North Goa", "rv@example.test")
    _, other_admin_hdr = seed_officer(store, "ga-other", "org-other", "government_admin", "Kerala", "Kochi", "other@example.test")

    # 1. Public user submits incident inside Goa GeoJSON boundary.
    created = cli.post(
        "/api/v1/portal/incidents",
        headers=pub_hdr,
        json={
            "title": "Shoreline plastic waste",
            "category": "marine_debris",
            "description": "Large accumulation of plastic bottles and fishing nets observed at shoreline.",
            "submit_immediately": True,
            "location": {
                "latitude": 15.49,
                "longitude": 73.82,
                "state": "Goa",
                "district": "North Goa",
                "location_source": "map_click",
                "visibility": "restricted",
            },
        },
    )
    assert created.status_code == 201
    inc = created.json()
    inc_id = inc["id"]
    assert inc["assigned_organization_id"] == "org-goa"
    assert inc["routing_method"] == "geojson_polygon"
    assert inc["jurisdiction_verified"] is True

    # Cross-org isolation: other state admin cannot see or manage this case.
    assert cli.get(f"/api/v1/government/incidents/{inc_id}", headers=other_admin_hdr).status_code == 404
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/acknowledge", headers=other_admin_hdr, json={"note": "Intrusion"}).status_code == 404

    # Dashboard reflects incoming incident for Goa admin, 0 for other org.
    assert cli.get("/api/v1/government/dashboard", headers=gov_admin_hdr).json()["counts"]["pending_acknowledgement"] == 1
    assert cli.get("/api/v1/government/dashboard", headers=other_admin_hdr).json()["counts"]["total_incoming"] == 0

    # 2. Reporter uploads initial evidence.
    up = cli.post(
        f"/api/v1/portal/incidents/{inc_id}/uploads",
        headers=pub_hdr,
        files={"file": ("shore.png", _tiny_png_bytes(), "image/png")},
    )
    assert up.status_code == 201
    att_id = up.json()["id"]

    # 3. Acknowledge & assign to field officer.
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/acknowledge", headers=gov_admin_hdr, json={"note": "Received by Goa desk"}).status_code == 200
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/assign", headers=gov_admin_hdr, json={"officer_user_id": "fo-goa", "note": "Inspect site"}).status_code == 200

    # Field officer sees assigned case; verifier does NOT see it before assignment.
    assert cli.get(f"/api/v1/government/incidents/{inc_id}", headers=field_hdr).status_code == 200
    assert cli.get(f"/api/v1/government/incidents/{inc_id}", headers=verifier_hdr).status_code == 404

    # 4. Priority, evidence verification, request additional evidence, field before/after upload.
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/priority", headers=gov_admin_hdr, json={"priority": "high", "reason": "High tidal drift risk"}).status_code == 200
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/evidence/{att_id}/verify", headers=field_hdr, json={"status": "verified", "note": "Confirmed on site"}).status_code == 200
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/request-evidence", headers=field_hdr, json={"message": "Please share wider shoreline angle."}).status_code == 200
    up_after = cli.post(
        f"/api/v1/portal/incidents/{inc_id}/uploads",
        headers=field_hdr,
        data={"evidence_role": "after_evidence", "caption": "Post-cleanup shoreline"},
        files={"file": ("after.png", _tiny_png_bytes(), "image/png")},
    )
    assert up_after.status_code == 201
    assert up_after.json()["evidence_role"] == "after_evidence"

    # 5. Official remarks: public visible vs internal hidden from reporter.
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/remarks", headers=field_hdr, json={"remark": "Public update visible to reporter.", "public_visible": True}).status_code == 200
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/remarks", headers=field_hdr, json={"remark": "Internal escalation memo secret.", "public_visible": False}).status_code == 200

    pub_detail = cli.get(f"/api/v1/portal/incidents/{inc_id}", headers=pub_hdr).json()
    assert any("Public update visible" in r["remark"] for r in pub_detail["official_remarks"])
    assert not any("Internal escalation memo secret" in r["remark"] for r in pub_detail["official_remarks"])
    assert not any("Internal escalation memo secret" in h["comment"] for h in pub_detail["history"])

    # 6. Move to investigation, record action taken, test mandatory resolution reason & role check.
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/status", headers=field_hdr, json={"status": "investigation", "comment": "Field survey started."}).status_code == 200
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/actions", headers=field_hdr, json={"action_type": "cleanup", "summary": "Cleanup team removed shoreline plastic waste.", "advance_status": True}).status_code == 200

    # Field officer cannot resolve case (403).
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/status", headers=field_hdr, json={"status": "resolved", "comment": "Attempting unauthorized resolve"}).status_code == 403

    # Empty resolution reason rejected (422).
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/status", headers=gov_admin_hdr, json={"status": "resolved", "comment": ""}).status_code == 422

    # Authorized resolution succeeds and syncs to public portal.
    res_done = cli.post(f"/api/v1/government/incidents/{inc_id}/status", headers=gov_admin_hdr, json={"status": "resolved", "comment": "Verified cleanup completed and logged."})
    assert res_done.status_code == 200

    final_pub = cli.get(f"/api/v1/portal/incidents/{inc_id}", headers=pub_hdr).json()
    assert final_pub["state"] == "resolved"
    assert final_pub["resolution_note"] == "Verified cleanup completed and logged."
    assert len(final_pub["actions_taken"]) == 1
    assert cli.get("/api/v1/portal/notifications", headers=pub_hdr).json()["unread_count"] >= 4

    # Audit logs scoped to org.
    goa_logs = cli.get("/api/v1/government/audit-logs", headers=gov_admin_hdr).json()["audit_logs"]
    other_logs = cli.get("/api/v1/government/audit-logs", headers=other_admin_hdr).json()["audit_logs"]
    assert len(goa_logs) > 0
    assert len(other_logs) == 0


def test_manual_routing_rejection_reason_and_officer_lifecycle(monkeypatch):
    cli, store = make_client(monkeypatch)
    _, admin_hdr = make_user_and_hdr(store, "pa-1", "platform_admin", "pa@example.test")
    _, pub_hdr = make_user_and_hdr(store, "pub-2", "public_user", "pub2@example.test")
    seed_org(store, "org-tn", "TN Pilot Unit", "Tamil Nadu", "Chennai")
    _, ga_hdr = seed_officer(store, "ga-tn", "org-tn", "government_admin", "Tamil Nadu", "Chennai", "gatn@example.test")
    _, fo_hdr = seed_officer(store, "fo-tn", "org-tn", "field_officer", "Tamil Nadu", "Chennai", "fotn@example.test")

    # Incident without matching GeoJSON boundary requires manual routing.
    created = cli.post(
        "/api/v1/portal/incidents",
        headers=pub_hdr,
        json={
            "title": "Offshore slick observation",
            "category": "oil_spill",
            "description": "Dark sheen observed near anchorage requiring manual review.",
            "submit_immediately": True,
            "location": {"latitude": 13.08, "longitude": 80.27, "location_source": "manual", "visibility": "restricted"},
        },
    )
    assert created.status_code == 201
    inc_id = created.json()["id"]
    assert created.json()["routing_status"] == "manual_routing_required"

    # Platform admin manually routes it.
    routed = cli.post(
        f"/api/v1/government/incidents/{inc_id}/route",
        headers=admin_hdr,
        json={"organization_id": "org-tn", "reason": "No verified coastal polygon; routed to pilot unit."},
    )
    assert routed.status_code == 200
    assert routed.json()["incident"]["assigned_organization_id"] == "org-tn"

    # Reject requires mandatory reason (>= 4 chars).
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/status", headers=ga_hdr, json={"status": "rejected", "comment": "x"}).status_code == 422
    assert cli.post(f"/api/v1/government/incidents/{inc_id}/status", headers=ga_hdr, json={"status": "rejected", "comment": "Duplicate report already tracked."}).status_code == 200

    # Officer role update, suspend (revokes session), and reactivate.
    upd = cli.patch(
        "/api/v1/identity/organizations/org-tn/officers/fo-tn",
        headers=ga_hdr,
        json={"role": "resolution_verifier", "state": "Tamil Nadu", "district": "Chennai"},
    )
    assert upd.status_code == 200
    assert upd.json()["role"] == "resolution_verifier"

    susp = cli.post("/api/v1/identity/organizations/org-tn/officers/fo-tn/suspend", headers=ga_hdr, json={"reason": "Temporary hold"})
    assert susp.status_code == 200
    assert cli.get("/api/v1/government/dashboard", headers=fo_hdr).status_code == 401

    react = cli.post("/api/v1/identity/organizations/org-tn/officers/fo-tn/activate", headers=ga_hdr)
    assert react.status_code == 200
    assert react.json()["account_status"] == "active"
