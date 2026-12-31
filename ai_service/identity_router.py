"""Registration, authentication, RBAC, and organization identity APIs.

All data access is server-side and fail-closed on MongoDB only (never SQLite).
No secrets, passwords, or raw tokens are stored or logged.
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import timedelta
from typing import Annotated, Any
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from config import get_identity_settings, get_platform_admin_emails
from identity_service import (
    INVITE_TTL_HOURS,
    RESET_TTL_MINUTES,
    VERIFY_TTL_HOURS,
    dummy_verify_password,
    email_delivery_configured,
    hash_password,
    invalidate_unused_tokens,
    is_duplicate_key_error,
    issue_session,
    normalize_email,
    parse_utc_iso,
    require_identity_config,
    require_session_secret,
    revoke_user_sessions,
    send_email,
    send_email_safe,
    session_digest,
    store,
    token_pair,
    utcnow,
    user_for_token,
    verify_password,
)
from intelligence_schemas import IncidentCreate
from rate_limits import identity_limiter
from storage import StorageUnavailable

router = APIRouter(prefix="/api/v1/identity", tags=["identity"])

ROLES = {
    "public_user",
    "researcher",
    "government_admin",
    "government_officer",
    "field_officer",
    "resolution_verifier",
    "platform_admin",
}
GOVERNMENT_ROLES = {
    "government_admin",
    "government_officer",
    "field_officer",
    "resolution_verifier",
}
OFFICER_ROLES = {"government_officer", "field_officer", "resolution_verifier"}
PROFILE_FIELDS = {"country", "state", "district", "preferred_language", "monitoring_areas"}
EmailAddress = Annotated[str, Field(min_length=5, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]


# ------------------------------------------------------------------
# AUTHENTICATION DEPENDENCIES (must be defined before routes that use them)
# ------------------------------------------------------------------

def current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    scheme, _, raw = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not raw:
        raise HTTPException(401, "Account session required.")
    try:
        user = user_for_token(raw)
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    if not user:
        raise HTTPException(401, "Invalid, expired, or revoked account session.")
    return user


def require_roles(*roles: str):
    def dependency(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
        if user.get("role") not in roles:
            raise HTTPException(403, "This account role cannot perform this action.")
        return user

    return dependency


def enforce_identity_rate_limit(
    request: Request,
    action: str,
    limit: int,
    window_seconds: int,
    email: str | None = None,
) -> None:
    """Limit by direct peer address and (when present) a one-way email digest.

    Forwarded-IP headers are intentionally ignored unless a trusted proxy is
    configured at the ASGI deployment layer.
    """
    peer = request.client.host if request.client else "unknown"
    keys = [f"{action}:ip:{peer}"]
    if email:
        digest = hashlib.sha256(normalize_email(email).encode("utf-8")).hexdigest()
        keys.append(f"{action}:email:{digest}")
    retries = [identity_limiter.consume(key, limit, window_seconds) for key in keys]
    retry_after = max((value for value in retries if value is not None), default=None)
    if retry_after is not None:
        raise HTTPException(
            429,
            "Too many requests. Please wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )


def _send_verification(user: dict[str, Any], subject: str = "Verify your AI Ocean Intelligence account") -> None:
    invalidate_unused_tokens(user["id"], "email_verification", active_store=store)
    raw, digest = token_pair()
    expires = utcnow() + timedelta(hours=VERIFY_TTL_HOURS)
    store.save(
        "identity_tokens",
        {
            "id": digest,
            "token_hash": digest,
            "user_id": user["id"],
            "purpose": "email_verification",
            "expires_at": expires.isoformat(),
            "used_at": None,
        },
    )
    base = str(get_identity_settings()["public_base_url"]).rstrip("/")
    try:
        send_email(
            user["email"],
            subject,
            (
                f"Complete account verification: {base}/verify-email?token={raw}\n"
                f"This link expires in {VERIFY_TTL_HOURS} hours and can be used once.\n"
                "If you did not create this account, you can ignore this email."
            ),
        )
    except Exception:
        store.delete("identity_tokens", digest)
        raise


def _deliver_invitation(user: dict[str, Any], organization: dict[str, Any], subject: str) -> str:
    if not email_delivery_configured():
        return "not_configured"
    invalidate_unused_tokens(user["id"], "officer_invitation", active_store=store)
    raw, digest = token_pair()
    expires = utcnow() + timedelta(hours=INVITE_TTL_HOURS)
    store.save(
        "identity_tokens",
        {
            "id": digest,
            "token_hash": digest,
            "user_id": user["id"],
            "purpose": "officer_invitation",
            "expires_at": expires.isoformat(),
            "used_at": None,
        },
    )
    try:
        base = str(get_identity_settings()["public_base_url"]).rstrip("/")
        send_email(
            user["email"],
            subject,
            (
                f"Activate the government portal invitation: {base}/government/activate?token={raw}\n"
                f"Organization: {organization['department_name']} "
                "(pilot account — no official government partnership is implied).\n"
                f"This single-use link expires in {INVITE_TTL_HOURS} hours."
            ),
        )
        return "sent"
    except Exception:
        store.delete("identity_tokens", digest)
        return "failed"


def _registration_accepted(role: str, delivery: str) -> dict[str, str]:
    message = (
        "If registration is available for this address, verification instructions will be sent."
        if delivery == "sent"
        else {
            "not_configured": "Registration request received. Configure SMTP, then request a verification email to activate new accounts.",
            "failed": "Registration request received, but email delivery failed. Check SMTP settings and request a verification email.",
        }.get(delivery, "If registration is available for this address, verification instructions will be sent.")
    )
    return {
        "status": "verification_pending",
        "delivery_status": delivery,
        "message": message,
        "role": role,
    }


class PublicRegistration(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailAddress
    password: str = Field(min_length=12, max_length=256)
    phone: str | None = Field(default=None, max_length=40)
    country: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    district: str = Field(min_length=1, max_length=100)
    preferred_language: str = Field(default="en", max_length=20)
    consent: bool

    @field_validator("password")
    @classmethod
    def _reject_blank_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password cannot be blank or whitespace only.")
        return value


class ResearcherRegistration(PublicRegistration):
    institution: str = Field(min_length=2, max_length=200)
    research_affiliation: str = Field(min_length=2, max_length=300)
    research_domain: str = Field(min_length=2, max_length=200)
    monitoring_interests: list[str] = Field(default_factory=list, max_length=30)


class OrganizationApplication(BaseModel):
    department_name: str = Field(min_length=2, max_length=200)
    organization_type: str = Field(min_length=2, max_length=100)
    official_email: EmailAddress
    state: str = Field(min_length=2, max_length=100)
    district: str = Field(min_length=2, max_length=100)
    official_website: str = Field(min_length=8, max_length=300)
    authorization_document_reference: str = Field(min_length=2, max_length=500)
    contact_name: str = Field(min_length=2, max_length=120)

    @field_validator("official_website")
    @classmethod
    def _validate_website_url(cls, value: str) -> str:
        cleaned = value.strip()
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or "." not in parsed.netloc:
            raise ValueError("Official website must be a valid http:// or https:// URL.")
        return cleaned


class Credentials(BaseModel):
    email: EmailAddress
    password: str = Field(min_length=1, max_length=256)


class TokenBody(BaseModel):
    token: str = Field(min_length=20, max_length=256)


class InvitationActivation(TokenBody):
    password: str = Field(min_length=12, max_length=256)

    @field_validator("password")
    @classmethod
    def _reject_blank_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password cannot be blank or whitespace only.")
        return value


class ResetRequest(BaseModel):
    email: EmailAddress


class ResetComplete(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    password: str = Field(min_length=12, max_length=256)

    @field_validator("password")
    @classmethod
    def _reject_blank_password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password cannot be blank or whitespace only.")
        return value


class OfficerInvite(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailAddress
    role: str = "government_officer"
    state: str = Field(min_length=1, max_length=100)
    district: str = Field(min_length=1, max_length=100)


class OrganizationDecision(BaseModel):
    reason: str = Field(min_length=4, max_length=1000)


class OrganizationApproval(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class ProfileUpdate(BaseModel):
    country: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=1, max_length=100)
    district: str | None = Field(default=None, min_length=1, max_length=100)
    preferred_language: str | None = Field(default=None, min_length=2, max_length=20)
    monitoring_areas: list[str] | None = Field(default=None, max_length=30)


class IncidentAssignment(BaseModel):
    officer_user_id: str = Field(min_length=4, max_length=128)
    note: str | None = Field(default=None, max_length=500)


def _db_error(_exc: Exception | None = None) -> HTTPException:
    return HTTPException(503, "Identity storage is unavailable; no alternate database was used.")


def _audit(action: str, *, actor_user_id: str | None = None, target_id: str | None = None, **meta: Any) -> None:
    """Persist a non-sensitive audit entry (never pass passwords, tokens, or raw emails)."""
    entry: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "action": action,
        "created_at": utcnow().isoformat(),
    }
    if actor_user_id:
        entry["actor_user_id"] = actor_user_id
    if target_id:
        entry["target_id"] = target_id
    for key, value in meta.items():
        if value is not None:
            entry[key] = value
    store.save("audit_logs", entry)


def _user_public(user: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "id",
        "full_name",
        "email",
        "role",
        "status",
        "email_verified",
        "organization_id",
        "country",
        "state",
        "district",
        "preferred_language",
        "monitoring_areas",
        "created_at",
    )
    return {k: user.get(k) for k in fields}


def _is_valid_coord(pt: Any) -> bool:
    if not isinstance(pt, (list, tuple)) or len(pt) < 2:
        return False
    lon, lat = pt[0], pt[1]
    if isinstance(lon, bool) or isinstance(lat, bool):
        return False
    if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
        return False
    return -180.0 <= float(lon) <= 180.0 and -90.0 <= float(lat) <= 90.0


def _validate_linear_ring(ring: Any) -> list[list[float]]:
    if not isinstance(ring, list) or len(ring) < 4:
        raise HTTPException(400, "Each GeoJSON linear ring must contain at least 4 [lon, lat] positions.")
    normalized: list[list[float]] = []
    for pt in ring:
        if not _is_valid_coord(pt):
            raise HTTPException(400, "GeoJSON positions must be valid WGS84 [longitude, latitude] numbers.")
        normalized.append([float(pt[0]), float(pt[1])])
    if normalized[0] != normalized[-1]:
        raise HTTPException(400, "Each GeoJSON linear ring must be closed (first position equals last position).")
    return normalized


def _validate_geojson_jurisdiction(geom_type: str, coordinates: Any) -> dict[str, Any]:
    """Validate a GeoJSON Polygon or MultiPolygon and return normalized geometry."""
    kind = (geom_type or "").strip().lower()
    if kind == "polygon":
        if not isinstance(coordinates, list) or len(coordinates) < 1:
            raise HTTPException(400, "Polygon coordinates must contain at least an exterior linear ring.")
        rings = [_validate_linear_ring(ring) for ring in coordinates]
        return {"type": "Polygon", "coordinates": rings}
    if kind == "multipolygon":
        if not isinstance(coordinates, list) or len(coordinates) < 1:
            raise HTTPException(400, "MultiPolygon coordinates must contain at least one polygon.")
        polygons = []
        for poly in coordinates:
            if not isinstance(poly, list) or len(poly) < 1:
                raise HTTPException(400, "Each MultiPolygon element must contain at least an exterior ring.")
            polygons.append([_validate_linear_ring(ring) for ring in poly])
        return {"type": "MultiPolygon", "coordinates": polygons}
    raise HTTPException(400, "Jurisdiction type must be 'Polygon' or 'MultiPolygon'.")


def _point_in_ring(lat: float, lon: float, ring: list[list[float]]) -> bool:
    """Ray-casting point-in-ring test. ring = [[lon, lat], ...] closed ring."""
    if not ring or len(ring) < 4:
        return False
    x, y = float(lon), float(lat)
    inside = False
    n = len(ring)
    for i in range(n):
        x1, y1 = float(ring[i][0]), float(ring[i][1])
        x2, y2 = float(ring[(i + 1) % n][0]), float(ring[(i + 1) % n][1])
        if ((y1 > y) != (y2 > y)):
            intersect_x = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < intersect_x:
                inside = not inside
    return inside


def _point_in_polygon(lat: float, lon: float, polygon: list[list[float]] | list[list[list[float]]]) -> bool:
    """Check if point is inside polygon exterior ring and outside all interior holes.

    Accepts either a single linear ring [[lon, lat], ...] (legacy helper callers)
    or a full GeoJSON Polygon coordinate list [exterior_ring, hole1, ...].
    """
    if not polygon:
        return False
    # Single linear ring: first element is [lon, lat] numeric pair
    if isinstance(polygon[0][0], (int, float)):
        return _point_in_ring(lat, lon, polygon)  # type: ignore[arg-type]
    # GeoJSON polygon: [exterior_ring, interior_ring1, ...]
    exterior = polygon[0]
    if not _point_in_ring(lat, lon, exterior):  # type: ignore[arg-type]
        return False
    for hole in polygon[1:]:
        if _point_in_ring(lat, lon, hole):  # type: ignore[arg-type]
            return False
    return True


def _point_in_multipolygon(lat: float, lon: float, multipolygon: list[list[list[list[float]]]]) -> bool:
    """Check if point is inside any polygon (respecting holes) of a MultiPolygon."""
    for polygon in multipolygon:
        if _point_in_polygon(lat, lon, polygon):
            return True
    return False


def _jurisdiction_contains_point(org: dict[str, Any], lat: float | None, lon: float | None) -> bool:
    """Check if lat/lon falls within organization's verified GeoJSON jurisdiction (Polygon/MultiPolygon)."""
    if lat is None or lon is None:
        return False
    jurisdiction = org.get("jurisdiction")
    if not isinstance(jurisdiction, dict):
        return False
    geom_type = str(jurisdiction.get("type", "")).lower()
    coords = jurisdiction.get("coordinates")
    if not coords:
        return False
    if geom_type == "polygon":
        return _point_in_polygon(lat, lon, coords)
    if geom_type == "multipolygon":
        return _point_in_multipolygon(lat, lon, coords)
    return False


def _jurisdiction_matches(org: dict[str, Any], state: str | None, district: str | None) -> bool:
    """Legacy string-based match (state+district). Kept for backward compatibility."""
    org_state = (org.get("state") or "").strip().lower()
    org_district = (org.get("district") or "").strip().lower()
    if not org_state or not org_district:
        return False
    return (
        (state or "").strip().lower() == org_state
        and (district or "").strip().lower() == org_district
    )


def _incident_in_org_scope(org: dict[str, Any], incident: dict[str, Any]) -> bool:
    """Check if an incident is routed to or falls inside an approved organization's scope."""
    if not org or org.get("verification_status") != "verified":
        return False
    if incident.get("assigned_organization_id") == org.get("id"):
        return True
    loc = incident.get("location") or {}
    lat = loc.get("latitude")
    lon = loc.get("longitude")
    has_polygon = bool(org.get("jurisdiction") and org.get("jurisdiction_verified", False))
    if has_polygon:
        if lat is not None and lon is not None and _jurisdiction_contains_point(org, float(lat), float(lon)):
            return True
        # When an org has a verified polygon boundary, do not auto-include out-of-polygon points.
        return False
    return _jurisdiction_matches(org, loc.get("state"), loc.get("district"))


def find_matching_organizations(
    latitude: float | None,
    longitude: float | None,
    state: str | None,
    district: str | None,
    *,
    active_store=None,
) -> list[dict[str, Any]]:
    """Find verified organizations whose configured jurisdiction matches a point or state/district.

    Prefers verified GeoJSON point-in-polygon matching. Never invents official boundaries or contacts.
    """
    target_store = active_store or store
    verified_orgs = target_store.list_where("organizations", {"verification_status": "verified"}, limit=200)
    polygon_matches: list[dict[str, Any]] = []
    if latitude is not None and longitude is not None:
        for org in verified_orgs:
            if org.get("jurisdiction") and org.get("jurisdiction_verified", False):
                if _jurisdiction_contains_point(org, float(latitude), float(longitude)):
                    polygon_matches.append({"organization": org, "routing_method": "geojson_polygon"})
    if polygon_matches:
        return polygon_matches
    fallback_matches: list[dict[str, Any]] = []
    for org in verified_orgs:
        if org.get("jurisdiction") and org.get("jurisdiction_verified", False):
            continue
        if _jurisdiction_matches(org, state, district):
            fallback_matches.append({"organization": org, "routing_method": "state_district_metadata"})
    return fallback_matches


def _jurisdiction_matches_any(
    org: dict[str, Any],
    state: str | None,
    district: str | None,
    latitude: float | None,
    longitude: float | None,
) -> bool:
    """Match jurisdiction by verified GeoJSON polygon first, falling back to state+district if no polygon."""
    if org.get("jurisdiction") and org.get("jurisdiction_verified", False):
        if latitude is not None and longitude is not None:
            return _jurisdiction_contains_point(org, latitude, longitude)
        return False
    return _jurisdiction_matches(org, state, district)


class JurisdictionGeojson(BaseModel):
    type: str
    coordinates: list
    source_note: str | None = Field(default=None, max_length=500)


@router.put("/organizations/{organization_id}/jurisdiction")
def set_organization_jurisdiction(
    organization_id: str,
    payload: JurisdictionGeojson,
    user: dict[str, Any] = Depends(current_user),
):
    """Configure an organization's jurisdiction as a validated GeoJSON Polygon or MultiPolygon.

    Restricted to platform_admin (verified immediately) or the organization's government_admin
    (recorded as unverified pending platform review unless already set by platform_admin).
    Boundaries are always administrator-supplied and never invented by the platform.
    """
    is_platform_admin = user.get("role") == "platform_admin"
    is_org_admin = user.get("role") == "government_admin" and user.get("organization_id") == organization_id
    if not is_platform_admin and not is_org_admin:
        raise HTTPException(403, "Only a platform administrator or this organization's administrator can configure jurisdiction.")
    try:
        org = store.get("organizations", organization_id)
        if not org or org.get("verification_status") != "verified":
            raise HTTPException(403, "A verified organization is required.")
        normalized_geom = _validate_geojson_jurisdiction(payload.type, payload.coordinates)
        now_iso = utcnow().isoformat()
        org["jurisdiction"] = normalized_geom
        org["jurisdiction_verified"] = bool(is_platform_admin)
        org["jurisdiction_source_note"] = payload.source_note.strip() if payload.source_note else None
        org["jurisdiction_updated_by"] = user["id"]
        org["jurisdiction_updated_at"] = now_iso
        store.save("organizations", org)
        _audit(
            "organization_jurisdiction_set",
            actor_user_id=user["id"],
            target_id=organization_id,
            geom_type=normalized_geom["type"],
            jurisdiction_verified=bool(is_platform_admin),
        )
        return {
            "organization_id": organization_id,
            "jurisdiction": normalized_geom,
            "jurisdiction_type": normalized_geom["type"],
            "jurisdiction_verified": bool(is_platform_admin),
            "source_note": org["jurisdiction_source_note"],
            "status": "configured",
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


def _claim_single_use_token(raw_token: str, purpose: str) -> dict[str, Any]:
    """Validate and atomically consume a single-use token, raising 400 with a clear message."""
    digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now_iso = utcnow().isoformat()
    claim_fn = getattr(store, "claim_token", None)
    if callable(claim_fn):
        claimed = claim_fn(digest, purpose, now_iso)
        if claimed:
            return claimed
        existing = store.get("identity_tokens", digest)
        if not existing or existing.get("purpose") != purpose or existing.get("used_at"):
            raise HTTPException(400, "Token is invalid or already used.")
        expires_at = parse_utc_iso(existing.get("expires_at"))
        if expires_at is None or expires_at <= utcnow():
            raise HTTPException(400, "Token has expired.")
        raise HTTPException(400, "Token is invalid or already used.")

    rec = store.get("identity_tokens", digest)
    if not rec or rec.get("purpose") != purpose or rec.get("used_at"):
        raise HTTPException(400, "Token is invalid or already used.")
    expires_at = parse_utc_iso(rec.get("expires_at"))
    if expires_at is None or expires_at <= utcnow():
        raise HTTPException(400, "Token has expired.")
    rec["used_at"] = now_iso
    store.save("identity_tokens", rec)
    return rec


def _register(payload: PublicRegistration, role: str, researcher: bool = False) -> dict[str, str]:
    if not payload.consent:
        raise HTTPException(422, "Consent is required.")
    try:
        require_session_secret()
        email = normalize_email(payload.email)
        if role == "platform_admin" and email not in get_platform_admin_emails():
            raise HTTPException(403, "Platform administrator registration is restricted.")

        # Non-enumerating duplicate handling: never overwrite or duplicate an existing account.
        if store.count("users", {"email": email}):
            delivery = "not_configured"
            if email_delivery_configured():
                delivery = send_email_safe(
                    send_email,
                    email,
                    "AI Ocean Intelligence registration attempt",
                    (
                        "Someone submitted a registration request using this email address. "
                        "An account already exists. If this was you, sign in or use password reset."
                    ),
                )
            _audit("duplicate_registration_attempt", role=role, email_delivery_status=delivery)
            return _registration_accepted(role, delivery)

        user_id = str(uuid.uuid4())
        now_iso = utcnow().isoformat()
        user = {
            "id": user_id,
            "full_name": payload.full_name.strip(),
            "email": email,
            "password_hash": hash_password(payload.password),
            "role": role,
            "status": "pending_email_verification",
            "email_verified": False,
            "created_at": now_iso,
            "country": payload.country.strip(),
            "state": payload.state.strip(),
            "district": payload.district.strip(),
            "preferred_language": payload.preferred_language.strip(),
            "phone": payload.phone.strip() if payload.phone else None,
            "consent_at": now_iso,
            "organization_id": None,
        }
        try:
            store.save("users", user)
        except Exception as exc:
            if is_duplicate_key_error(exc):
                _audit("duplicate_registration_race", role=role)
                return _registration_accepted(role, "sent" if email_delivery_configured() else "not_configured")
            raise

        if researcher and isinstance(payload, ResearcherRegistration):
            store.save(
                "researcher_profiles",
                {
                    "id": user_id,
                    "user_id": user_id,
                    "institution": payload.institution.strip(),
                    "research_affiliation": payload.research_affiliation.strip(),
                    "research_domain": payload.research_domain.strip(),
                    "monitoring_interests": [item.strip() for item in payload.monitoring_interests if item.strip()],
                    "verification_status": "unverified",
                    "created_at": now_iso,
                },
            )

        delivery = "not_configured"
        if email_delivery_configured():
            try:
                _send_verification(user)
                delivery = "sent"
            except Exception:
                delivery = "failed"
        user["verification_delivery_status"] = delivery
        store.save("users", user)
        _audit("account_registered", target_id=user_id, role=role, email_delivery_status=delivery)
        return _registration_accepted(role, delivery)
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


# ------------------------------------------------------------------
# PUBLIC & RESEARCHER REGISTRATION / EMAIL VERIFICATION
# ------------------------------------------------------------------


@router.post("/register/public", status_code=202)
def register_public(payload: PublicRegistration, request: Request):
    enforce_identity_rate_limit(request, "register_public", limit=10, window_seconds=900, email=payload.email)
    return _register(payload, "public_user")


@router.post("/register/researcher", status_code=202)
def register_researcher(payload: ResearcherRegistration, request: Request):
    enforce_identity_rate_limit(request, "register_researcher", limit=10, window_seconds=900, email=payload.email)
    return _register(payload, "researcher", researcher=True)


@router.post("/platform-admin/bootstrap", status_code=202)
def bootstrap_platform_admin(payload: PublicRegistration, request: Request):
    enforce_identity_rate_limit(request, "admin_bootstrap", limit=5, window_seconds=1800, email=payload.email)
    allowed = get_platform_admin_emails()
    if normalize_email(payload.email) not in allowed:
        raise HTTPException(403, "Platform administrator bootstrap is restricted to configured email addresses.")
    return _register(payload, "platform_admin")


@router.post("/verify-email")
def verify_email(payload: TokenBody, request: Request):
    enforce_identity_rate_limit(request, "verify_email", limit=15, window_seconds=900)
    try:
        rec = _claim_single_use_token(payload.token, "email_verification")
        user = store.get("users", rec["user_id"])
        if not user:
            raise HTTPException(400, "Account does not exist.")
        if user.get("status") == "suspended":
            raise HTTPException(403, "Account is suspended and cannot be activated.")
        user["email_verified"] = True
        user["status"] = "active"
        user["verification_delivery_status"] = "verified"
        user["email_verified_at"] = utcnow().isoformat()
        store.save("users", user)
        invalidate_unused_tokens(user["id"], "email_verification", active_store=store)
        _audit("email_verified", target_id=user["id"], role=user.get("role"))
        return {"status": "verified", "role": user["role"]}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/verification/resend", status_code=202)
def resend_verification(payload: ResetRequest, request: Request):
    enforce_identity_rate_limit(request, "resend_verification", limit=5, window_seconds=900, email=payload.email)
    # SMTP readiness is checked before lookup so response behavior does not reveal account existence.
    if not email_delivery_configured():
        raise HTTPException(503, "Verification email delivery is not configured; set AUTH_SMTP_HOST and AUTH_EMAIL_FROM.")
    try:
        require_session_secret()
        found = store.list_where("users", {"email": normalize_email(payload.email)}, limit=1)
        if found and not found[0].get("email_verified") and found[0].get("status") == "pending_email_verification":
            try:
                _send_verification(found[0])
                found[0]["verification_delivery_status"] = "sent"
                store.save("users", found[0])
                _audit("verification_email_resent", target_id=found[0]["id"])
            except Exception:
                _audit("verification_email_delivery_failed", target_id=found[0]["id"])
        return {
            "status": "accepted",
            "message": "If the account is awaiting verification, another verification email will be sent.",
        }
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


# ------------------------------------------------------------------
# LOGIN, LOGOUT, SESSION PROFILE
# ------------------------------------------------------------------


@router.post("/login")
def login(payload: Credentials, request: Request):
    enforce_identity_rate_limit(request, "login", limit=10, window_seconds=300, email=payload.email)
    try:
        require_session_secret()
        found = store.list_where("users", {"email": normalize_email(payload.email)}, limit=1)
        user = found[0] if found else None
        if not user:
            dummy_verify_password(payload.password)
            _audit("login_failed", reason="unknown_account")
            raise HTTPException(401, "Email or password is incorrect.")
        if not verify_password(payload.password, user.get("password_hash", "")):
            _audit("login_failed", target_id=user["id"], reason="invalid_password")
            raise HTTPException(401, "Email or password is incorrect.")
        if user.get("status") != "active" or not user.get("email_verified"):
            _audit("login_denied_inactive", target_id=user["id"], status=user.get("status"))
            raise HTTPException(403, "Account is not active. Verify your email or contact an administrator.")
        token, expires = issue_session(user)
        _audit("login_succeeded", actor_user_id=user["id"], role=user.get("role"))
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_at": expires.isoformat(),
            "user": _user_public(user),
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/logout")
def logout(authorization: str | None = Header(default=None), user: dict[str, Any] = Depends(current_user)):
    _, _, raw = (authorization or "").partition(" ")
    digest = session_digest(raw)
    try:
        session = store.get("user_sessions", digest)
        if session:
            session["revoked_at"] = utcnow().isoformat()
            store.save("user_sessions", session)
        _audit("logout", actor_user_id=user["id"])
        return {"status": "logged_out"}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/me")
def me(user: dict[str, Any] = Depends(current_user)):
    try:
        profile = _user_public(user)
        if user.get("role") == "researcher":
            rp = store.get("researcher_profiles", user["id"])
            if rp:
                profile["researcher_profile"] = {
                    k: rp.get(k)
                    for k in ("institution", "research_affiliation", "research_domain", "monitoring_interests", "verification_status")
                }
        if user.get("organization_id"):
            org = store.get("organizations", user["organization_id"])
            if org:
                profile["organization"] = {
                    k: org.get(k)
                    for k in ("id", "department_name", "organization_type", "state", "district", "verification_status", "pilot_label")
                }
        return profile
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.patch("/me")
def update_profile(payload: ProfileUpdate, user: dict[str, Any] = Depends(current_user)):
    updates = {k: v for k, v in payload.model_dump(exclude_none=True).items() if k in PROFILE_FIELDS}
    if not updates:
        return _user_public(user)
    try:
        fresh = store.get("users", user["id"])
        if not fresh:
            raise HTTPException(404, "Account not found.")
        fresh.update(updates)
        fresh["updated_at"] = utcnow().isoformat()
        store.save("users", fresh)
        _audit("profile_updated", actor_user_id=user["id"], fields=sorted(updates.keys()))
        return _user_public(fresh)
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# PASSWORD RESET
# ------------------------------------------------------------------


@router.post("/password-reset/request", status_code=202)
def request_password_reset(payload: ResetRequest, request: Request):
    enforce_identity_rate_limit(request, "password_reset_request", limit=5, window_seconds=900, email=payload.email)
    # Identical response avoids disclosing whether an email is registered.
    try:
        require_identity_config()
        found = store.list_where("users", {"email": normalize_email(payload.email)}, limit=1)
        if found and found[0].get("status") != "suspended":
            user = found[0]
            invalidate_unused_tokens(user["id"], "password_reset", active_store=store)
            raw, digest = token_pair()
            store.save(
                "identity_tokens",
                {
                    "id": digest,
                    "token_hash": digest,
                    "user_id": user["id"],
                    "purpose": "password_reset",
                    "expires_at": (utcnow() + timedelta(minutes=RESET_TTL_MINUTES)).isoformat(),
                    "used_at": None,
                },
            )
            base = str(get_identity_settings()["public_base_url"]).rstrip("/")
            try:
                send_email(
                    user["email"],
                    "Reset your AI Ocean Intelligence password",
                    (
                        f"Complete the password reset: {base}/password-reset/complete?token={raw}\n"
                        f"This single-use link expires in {RESET_TTL_MINUTES} minutes.\n"
                        "If you did not request a reset, ignore this message."
                    ),
                )
                _audit("password_reset_requested", target_id=user["id"], email_delivery_status="sent")
            except Exception:
                store.delete("identity_tokens", digest)
                _audit("password_reset_email_failed", target_id=user["id"])
        return {"status": "accepted", "message": "If the account exists, reset instructions will be sent."}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/password-reset/complete")
def complete_password_reset(payload: ResetComplete, request: Request):
    enforce_identity_rate_limit(request, "password_reset_complete", limit=10, window_seconds=900)
    try:
        rec = _claim_single_use_token(payload.token, "password_reset")
        user = store.get("users", rec["user_id"])
        if not user:
            raise HTTPException(400, "Reset account no longer exists.")
        if user.get("status") == "suspended":
            raise HTTPException(403, "Suspended accounts cannot reset passwords.")
        user["password_hash"] = hash_password(payload.password)
        user["password_changed_at"] = utcnow().isoformat()
        store.save("users", user)
        invalidate_unused_tokens(user["id"], "password_reset", active_store=store)
        revoked_count = revoke_user_sessions(user["id"], active_store=store)
        _audit("password_reset_completed", target_id=user["id"], sessions_revoked=revoked_count)
        return {"status": "password_updated", "sessions_revoked": revoked_count}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# OWNED INCIDENTS & REPORTS (PUBLIC / RESEARCHER)
# ------------------------------------------------------------------


@router.post("/incidents", status_code=201)
def create_owned_incident(
    payload: IncidentCreate,
    user: dict[str, Any] = Depends(require_roles("public_user", "researcher")),
):
    """Create a private incident persisted directly through the MongoDB identity store."""
    try:
        _ = store.backend
        from incident_service import normalize_evidence
        from routers.intelligence_router import _validate_incident_linkage

        _validate_incident_linkage(payload)
        if payload.location and payload.location.crs != "EPSG:4326":
            raise HTTPException(
                status_code=422,
                detail="Incident GeoJSON location requires a known EPSG:4326 coordinate reference system.",
            )
        incident_id = str(uuid.uuid4())
        now_iso = utcnow().isoformat()
        evidence_ids = []
        for item in payload.evidence:
            normalized = normalize_evidence(item)
            evidence_id = normalized["evidence_id"]
            normalized.update({"incident_id": incident_id, "created_at": now_iso, "owner_user_id": user["id"]})
            store.save("model_evidence", {"id": evidence_id, **normalized})
            evidence_ids.append(evidence_id)

        incident = {
            "id": incident_id,
            "title": payload.title,
            "description": payload.description,
            "state": "draft",
            "evidence_ids": evidence_ids,
            "evidence_categories": sorted({item.module for item in payload.evidence}) or ["uncategorized"],
            "evidence_count": len(evidence_ids),
            "input_source": payload.input_source,
            "location": (
                {**payload.location.model_dump(mode="json"), "verification_status": "unverified"}
                if payload.location
                else None
            ),
            "location_geojson": (
                {"type": "Point", "coordinates": [payload.location.longitude, payload.location.latitude]}
                if payload.location
                else None
            ),
            "location_source": payload.location.location_source if payload.location else None,
            "location_visibility": "restricted",
            "location_missing": payload.location is None,
            "linkage_attestation": payload.linkage_attestation,
            "linkage_attestation_status": (
                "user_supplied_unverified" if payload.linkage_attestation else "not_required"
            ),
            "owner_user_id": user["id"],
            "owner_role": user["role"],
            "ownership_visibility": "private",
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        store.save("incidents", incident)
        _audit("owned_incident_created", actor_user_id=user["id"], target_id=incident_id)
        return incident
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/incidents")
def list_owned_incidents(user: dict[str, Any] = Depends(current_user)):
    try:
        incidents = store.list_where("incidents", {"owner_user_id": user["id"]}, limit=200)
        return {"incidents": incidents, "count": len(incidents)}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/incidents/{incident_id}")
def get_owned_or_scoped_incident(incident_id: str, user: dict[str, Any] = Depends(current_user)):
    """Return an incident only to its owner or an authorized government user in scope."""
    try:
        incident = store.get("incidents", incident_id)
        if not incident:
            raise HTTPException(404, "Incident not found.")
        if incident.get("owner_user_id") == user["id"]:
            return incident
        role = user.get("role")
        if role in GOVERNMENT_ROLES and user.get("organization_id"):
            org = store.get("organizations", user["organization_id"])
            if org and org.get("verification_status") == "verified":
                loc = incident.get("location") or {}
                if role == "government_admin" and _jurisdiction_matches(org, loc.get("state"), loc.get("district")):
                    return incident
                if (
                    incident.get("assigned_organization_id") == user["organization_id"]
                    and incident.get("assigned_user_id") == user["id"]
                ):
                    return incident
        raise HTTPException(404, "Incident not found.")
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/reports")
def list_owned_reports(user: dict[str, Any] = Depends(current_user)):
    try:
        owned_ids = [item["id"] for item in store.list_where("incidents", {"owner_user_id": user["id"]}, limit=500)]
        if not owned_ids:
            return {"reports": [], "count": 0}
        owned_set = set(owned_ids)
        reports = [item for item in store.list("environmental_reports", limit=500) if item.get("incident_id") in owned_set]
        return {"reports": reports, "count": len(reports)}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/reports/{report_id}")
def get_owned_report(report_id: str, user: dict[str, Any] = Depends(current_user)):
    try:
        report = store.get("environmental_reports", report_id)
        if not report:
            raise HTTPException(404, "Report not found.")
        incident = store.get("incidents", report.get("incident_id", ""))
        if not incident or incident.get("owner_user_id") != user["id"]:
            raise HTTPException(404, "Report not found.")
        return report
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# GOVERNMENT ORGANIZATIONS, REVIEW & JURISDICTION WORKFLOWS
# ------------------------------------------------------------------


@router.post("/organizations/apply", status_code=202)
def apply_organization(payload: OrganizationApplication, request: Request):
    enforce_identity_rate_limit(request, "org_apply", limit=5, window_seconds=1800, email=payload.official_email)
    try:
        official_email = normalize_email(payload.official_email)
        existing_pending = store.list_where(
            "organizations",
            {"official_email": official_email, "verification_status": "pending_review"},
            limit=1,
        )
        if existing_pending:
            raise HTTPException(409, "A pending organization application already exists for this official email.")

        org_id = str(uuid.uuid4())
        now_iso = utcnow().isoformat()
        doc = {
            "id": org_id,
            **payload.model_dump(),
            "department_name": payload.department_name.strip(),
            "organization_type": payload.organization_type.strip(),
            "official_email": official_email,
            "state": payload.state.strip(),
            "district": payload.district.strip(),
            "contact_name": payload.contact_name.strip(),
            "verification_status": "pending_review",
            "pilot_label": True,
            "created_at": now_iso,
            "notification_status": "not_configured",
            "applicant_acknowledgement_status": "not_configured",
        }
        store.save("organizations", doc)
        store.save(
            "organization_verification_requests",
            {
                "id": str(uuid.uuid4()),
                "organization_id": org_id,
                "status": "pending_review",
                "submitted_at": now_iso,
                "document_reference": payload.authorization_document_reference,
            },
        )

        # Send acknowledgement email to applicant
        ack_status = send_email_safe(
            send_email,
            official_email,
            "Government organization application received (pilot review)",
            (
                f"We received the application for {doc['department_name']} "
                f"(jurisdiction: {doc['state']}, {doc['district']}).\n"
                f"Application reference: {org_id}\n"
                "Status: Pending manual platform administrator review.\n"
                "Note: Submitting an application does not imply an official government partnership or verification."
            ),
        )
        doc["applicant_acknowledgement_status"] = ack_status

        # Notify configured platform administrators
        admin_emails = sorted(get_platform_admin_emails())
        if email_delivery_configured() and admin_emails:
            statuses = [
                send_email_safe(
                    send_email,
                    address,
                    "Government organization application pending review",
                    (
                        f"Organization application {org_id} requires manual platform review.\n"
                        f"Department: {doc['department_name']}; jurisdiction: {doc['state']}, {doc['district']}."
                    ),
                )
                for address in admin_emails
            ]
            doc["notification_status"] = "sent" if all(s == "sent" for s in statuses) else "failed"
        store.save("organizations", doc)
        _audit(
            "organization_application_submitted",
            target_id=org_id,
            notification_status=doc["notification_status"],
            applicant_acknowledgement_status=ack_status,
        )
        return {
            "organization_id": org_id,
            "status": "pending_review",
            "notification_status": doc["notification_status"],
            "applicant_acknowledgement_status": ack_status,
            "pilot_label": True,
            "message": "Application submitted for manual platform review. No official government partnership is implied.",
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/organizations")
def list_organizations(
    status: str | None = Query(default=None, pattern=r"^(pending_review|verified|rejected)$"),
    user: dict[str, Any] = Depends(require_roles("platform_admin")),
):
    try:
        items = (
            store.list_where("organizations", {"verification_status": status}, limit=200)
            if status
            else store.list("organizations", limit=200)
        )
        return {"organizations": items, "count": len(items)}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/organizations/pending")
def list_pending_organizations(user: dict[str, Any] = Depends(require_roles("platform_admin"))):
    try:
        items = store.list_where("organizations", {"verification_status": "pending_review"}, limit=200)
        return {"organizations": items, "count": len(items)}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/organizations/my")
def get_my_organization(user: dict[str, Any] = Depends(require_roles(*GOVERNMENT_ROLES))):
    try:
        if not user.get("organization_id"):
            raise HTTPException(404, "No organization is linked to this account.")
        org = store.get("organizations", user["organization_id"])
        if not org:
            raise HTTPException(404, "Organization not found.")
        return org
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/organizations/{organization_id}")
def get_organization(organization_id: str, user: dict[str, Any] = Depends(current_user)):
    role = user.get("role")
    if role != "platform_admin" and not (role in GOVERNMENT_ROLES and user.get("organization_id") == organization_id):
        raise HTTPException(403, "Not authorized to view this organization.")
    try:
        org = store.get("organizations", organization_id)
        if not org:
            raise HTTPException(404, "Organization not found.")
        return org
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/organizations/{organization_id}/approve")
def approve_organization(
    organization_id: str,
    payload: OrganizationApproval | None = None,
    user: dict[str, Any] = Depends(require_roles("platform_admin")),
):
    try:
        organization = store.get("organizations", organization_id)
        if not organization:
            raise HTTPException(404, "Organization application not found.")
        if organization.get("verification_status") != "pending_review":
            raise HTTPException(
                409,
                f"Only pending applications can be approved (current status: {organization.get('verification_status')}).",
            )
        now_iso = utcnow().isoformat()
        note = (payload.reason.strip() if payload and payload.reason else None)
        organization.update(
            {
                "verification_status": "verified",
                "pilot_label": True,
                "approved_by": user["id"],
                "approved_at": now_iso,
                "review_note": note,
            }
        )
        store.save("organizations", organization)
        for request_doc in store.list_where("organization_verification_requests", {"organization_id": organization_id}, limit=20):
            request_doc.update({"status": "approved", "reviewed_by": user["id"], "reviewed_at": now_iso, "review_note": note})
            store.save("organization_verification_requests", request_doc)

        notification_status = "not_configured"
        if organization.get("official_email"):
            notification_status = send_email_safe(
                send_email,
                organization["official_email"],
                "Government organization application approved (pilot account)",
                (
                    f"The application for {organization.get('department_name', 'your organization')} "
                    f"(reference: {organization_id}) has been approved for pilot portal access.\n"
                    "A platform administrator can now invite your organization administrator.\n"
                    "Note: This approval represents a manual platform review for pilot use, not an official government partnership."
                ),
            )
        _audit(
            "organization_approved",
            actor_user_id=user["id"],
            target_id=organization_id,
            notification_status=notification_status,
        )
        return {
            "id": organization_id,
            "verification_status": "verified",
            "pilot_label": True,
            "notification_status": notification_status,
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/organizations/{organization_id}/reject")
def reject_organization(
    organization_id: str,
    payload: OrganizationDecision,
    user: dict[str, Any] = Depends(require_roles("platform_admin")),
):
    try:
        organization = store.get("organizations", organization_id)
        if not organization:
            raise HTTPException(404, "Organization application not found.")
        if organization.get("verification_status") != "pending_review":
            raise HTTPException(
                409,
                f"Only pending applications can be rejected (current status: {organization.get('verification_status')}).",
            )
        now_iso = utcnow().isoformat()
        organization.update(
            {
                "verification_status": "rejected",
                "rejection_reason": payload.reason.strip(),
                "reviewed_by": user["id"],
                "reviewed_at": now_iso,
            }
        )
        store.save("organizations", organization)
        for request_doc in store.list_where("organization_verification_requests", {"organization_id": organization_id}, limit=20):
            request_doc.update(
                {
                    "status": "rejected",
                    "rejection_reason": payload.reason.strip(),
                    "reviewed_by": user["id"],
                    "reviewed_at": now_iso,
                }
            )
            store.save("organization_verification_requests", request_doc)

        notification_status = "not_configured"
        if organization.get("official_email"):
            notification_status = send_email_safe(
                send_email,
                organization["official_email"],
                "Government organization application decision",
                (
                    f"The application for {organization.get('department_name', 'your organization')} "
                    f"(reference: {organization_id}) was not approved.\n"
                    f"Reason: {payload.reason.strip()}\n"
                    "You may submit a revised application after addressing the review notes."
                ),
            )
        _audit(
            "organization_rejected",
            actor_user_id=user["id"],
            target_id=organization_id,
            reason=payload.reason.strip(),
            notification_status=notification_status,
        )
        return {
            "id": organization_id,
            "verification_status": "rejected",
            "reason": payload.reason.strip(),
            "notification_status": notification_status,
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/organizations/{organization_id}/officers")
def list_organization_officers(organization_id: str, user: dict[str, Any] = Depends(current_user)):
    if user.get("role") not in {"platform_admin", "government_admin"}:
        raise HTTPException(403, "Administrator role required.")
    if user.get("role") == "government_admin" and user.get("organization_id") != organization_id:
        raise HTTPException(403, "Organization membership required.")
    try:
        officers = store.list_where("government_officers", {"organization_id": organization_id}, limit=200)
        enriched = []
        for officer in officers:
            acct = store.get("users", officer.get("user_id", ""))
            enriched.append(
                {
                    **officer,
                    "full_name": acct.get("full_name") if acct else None,
                    "email": acct.get("email") if acct else None,
                    "account_status": acct.get("status") if acct else None,
                }
            )
        return {"officers": enriched, "count": len(enriched)}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/organizations/{organization_id}/admins/invite", status_code=202)
def invite_organization_admin(
    organization_id: str,
    payload: OfficerInvite,
    user: dict[str, Any] = Depends(require_roles("platform_admin")),
):
    try:
        org = store.get("organizations", organization_id)
        if not org or org.get("verification_status") != "verified":
            raise HTTPException(403, "Approve the organization before inviting its administrator.")
        email = normalize_email(payload.email)
        if store.count("users", {"email": email}):
            raise HTTPException(409, "Email already has an account.")
        user_id = str(uuid.uuid4())
        now_iso = utcnow().isoformat()
        admin = {
            "id": user_id,
            "full_name": payload.full_name.strip(),
            "email": email,
            "role": "government_admin",
            "status": "pending_invitation",
            "email_verified": False,
            "organization_id": organization_id,
            "country": "India",
            "state": org["state"],
            "district": org["district"],
            "created_at": now_iso,
        }
        store.save("users", admin)
        delivery = _deliver_invitation(admin, org, "Government portal administrator invitation")
        admin["invitation_delivery_status"] = delivery
        officer = {
            "id": user_id,
            "user_id": user_id,
            "organization_id": organization_id,
            "role": "government_admin",
            "state": org["state"],
            "district": org["district"],
            "status": "invited" if delivery == "sent" else "pending_email_delivery",
            "invitation_delivery_status": delivery,
            "created_at": now_iso,
        }
        store.save("users", admin)
        store.save("government_officers", officer)
        _audit(
            "organization_admin_invited",
            actor_user_id=user["id"],
            target_id=user_id,
            organization_id=organization_id,
            delivery_status=delivery,
        )
        return {
            "user_id": user_id,
            "status": "pending_invitation",
            "delivery_status": delivery,
            "role": "government_admin",
            "pilot_label": True,
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/organizations/{organization_id}/officers/invite", status_code=202)
def invite_officer(
    organization_id: str,
    payload: OfficerInvite,
    user: dict[str, Any] = Depends(require_roles("government_admin")),
):
    if user.get("organization_id") != organization_id:
        raise HTTPException(403, "Organization membership required.")
    if payload.role not in OFFICER_ROLES:
        raise HTTPException(422, "Unsupported officer role.")
    try:
        org = store.get("organizations", organization_id)
        if not org or org.get("verification_status") != "verified":
            raise HTTPException(403, "A verified organization is required.")
        if not _jurisdiction_matches(org, payload.state, payload.district):
            raise HTTPException(
                403,
                "Invited officer jurisdiction must match the approved organization jurisdiction.",
            )
        email = normalize_email(payload.email)
        if store.count("users", {"email": email}):
            raise HTTPException(409, "Email already has an account.")
        user_id = str(uuid.uuid4())
        now_iso = utcnow().isoformat()
        officer_user = {
            "id": user_id,
            "full_name": payload.full_name.strip(),
            "email": email,
            "role": payload.role,
            "status": "pending_invitation",
            "email_verified": False,
            "organization_id": organization_id,
            "country": "India",
            "state": org["state"],
            "district": org["district"],
            "created_at": now_iso,
        }
        store.save("users", officer_user)
        delivery = _deliver_invitation(officer_user, org, "Government portal invitation")
        officer_user["invitation_delivery_status"] = delivery
        store.save("users", officer_user)
        government_officer = {
            "id": user_id,
            "user_id": user_id,
            "organization_id": organization_id,
            "role": payload.role,
            "state": org["state"],
            "district": org["district"],
            "status": "invited" if delivery == "sent" else "pending_email_delivery",
            "invitation_delivery_status": delivery,
            "created_at": now_iso,
        }
        store.save("government_officers", government_officer)
        _audit(
            "officer_invited",
            actor_user_id=user["id"],
            target_id=user_id,
            organization_id=organization_id,
            role=payload.role,
            delivery_status=delivery,
        )
        return {
            "user_id": user_id,
            "status": "pending_invitation",
            "delivery_status": delivery,
            "role": payload.role,
            "pilot_label": True,
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/organizations/{organization_id}/officers/{officer_user_id}/resend-invitation", status_code=202)
def resend_officer_invitation(organization_id: str, officer_user_id: str, user: dict[str, Any] = Depends(current_user)):
    if user.get("role") not in {"platform_admin", "government_admin"}:
        raise HTTPException(403, "Administrator role required.")
    if user.get("role") == "government_admin" and user.get("organization_id") != organization_id:
        raise HTTPException(403, "Organization membership required.")
    try:
        org = store.get("organizations", organization_id)
        target = store.get("users", officer_user_id)
        officer = store.get("government_officers", officer_user_id)
        if not org or org.get("verification_status") != "verified":
            raise HTTPException(403, "A verified organization is required.")
        if not target or not officer or target.get("organization_id") != organization_id:
            raise HTTPException(404, "Organization invitation not found.")
        if target.get("status") != "pending_invitation":
            raise HTTPException(409, "Only pending invitations can be resent.")
        delivery = _deliver_invitation(target, org, "Government portal invitation")
        target["invitation_delivery_status"] = delivery
        officer["invitation_delivery_status"] = delivery
        officer["status"] = "invited" if delivery == "sent" else "pending_email_delivery"
        store.save("users", target)
        store.save("government_officers", officer)
        _audit(
            "officer_invitation_resent",
            actor_user_id=user["id"],
            target_id=officer_user_id,
            organization_id=organization_id,
            delivery_status=delivery,
        )
        return {"status": "pending_invitation", "delivery_status": delivery}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/officers/activate")
def activate_officer(payload: InvitationActivation, request: Request):
    enforce_identity_rate_limit(request, "officer_activate", limit=15, window_seconds=900)
    try:
        rec = _claim_single_use_token(payload.token, "officer_invitation")
        user = store.get("users", rec["user_id"])
        if not user:
            raise HTTPException(400, "Invited account no longer exists.")
        if user.get("status") == "suspended":
            raise HTTPException(403, "This invitation has been suspended.")
        org = store.get("organizations", user.get("organization_id", ""))
        if not org or org.get("verification_status") != "verified":
            raise HTTPException(403, "The inviting organization is not verified.")
        now_iso = utcnow().isoformat()
        user["email_verified"] = True
        user["status"] = "active"
        user["password_hash"] = hash_password(payload.password)
        user["invitation_activated_at"] = now_iso
        store.save("users", user)
        invalidate_unused_tokens(user["id"], "officer_invitation", active_store=store)
        officer = store.get("government_officers", user["id"])
        if officer:
            officer.update({"status": "active", "activated_at": now_iso})
            store.save("government_officers", officer)
        store.save(
            "role_assignments",
            {
                "id": f"{user['id']}:{user['role']}",
                "user_id": user["id"],
                "role": user["role"],
                "organization_id": user.get("organization_id"),
                "assigned_at": now_iso,
                "assigned_by": "organization_invitation",
            },
        )
        _audit(
            "officer_activated",
            target_id=user["id"],
            organization_id=user.get("organization_id"),
            role=user.get("role"),
        )
        return {
            "status": "activated",
            "role": user["role"],
            "pilot_label": user.get("role") in GOVERNMENT_ROLES,
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/government/incidents")
def list_jurisdiction_incidents(
    user: dict[str, Any] = Depends(require_roles(*GOVERNMENT_ROLES)),
):
    try:
        if not user.get("organization_id"):
            raise HTTPException(403, "Verified organization membership is required.")
        org = store.get("organizations", user["organization_id"])
        if not org or org.get("verification_status") != "verified":
            raise HTTPException(403, "Verified organization membership is required.")
        if user["role"] == "government_admin":
            all_items = store.list("incidents", limit=500)
            items = [inc for inc in all_items if _incident_in_org_scope(org, inc)]
        else:
            items = store.list_where(
                "incidents",
                {
                    "assigned_organization_id": user["organization_id"],
                    "assigned_user_id": user["id"],
                },
                limit=200,
            )
        return {"incidents": items, "count": len(items)}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/government/incidents/{incident_id}/assign")
def assign_jurisdiction_incident(
    incident_id: str,
    payload: IncidentAssignment,
    user: dict[str, Any] = Depends(require_roles("government_admin")),
):
    try:
        org_id = user.get("organization_id")
        if not org_id:
            raise HTTPException(403, "Verified organization membership is required.")
        org = store.get("organizations", org_id)
        if not org or org.get("verification_status") != "verified":
            raise HTTPException(403, "Verified organization membership is required.")
        incident = store.get("incidents", incident_id)
        if not incident:
            raise HTTPException(404, "Incident not found.")
        if not _incident_in_org_scope(org, incident):
            raise HTTPException(403, "Incident is outside your organization's approved jurisdiction.")
        officer = store.get("government_officers", payload.officer_user_id)
        target_user = store.get("users", payload.officer_user_id)
        if (
            not officer
            or not target_user
            or officer.get("organization_id") != org_id
            or target_user.get("status") != "active"
        ):
            raise HTTPException(404, "Active officer in your organization not found.")
        now_iso = utcnow().isoformat()
        previous_state = (incident.get("state") or "submitted").lower()
        new_state = "assigned" if previous_state in {"submitted", "under_review", "acknowledged"} else previous_state
        note = payload.note.strip() if payload.note else None
        incident.update(
            {
                "assigned_organization_id": org_id,
                "assigned_organization_name": org.get("department_name"),
                "assigned_user_id": payload.officer_user_id,
                "assigned_officer_name": target_user.get("full_name"),
                "assigned_by": user["id"],
                "assigned_at": now_iso,
                "assignment_note": note,
                "state": new_state,
                "updated_at": now_iso,
            }
        )
        store.save("incidents", incident)
        store.save(
            "incident_status_history",
            {
                "id": str(uuid.uuid4()),
                "incident_id": incident_id,
                "previous_status": previous_state,
                "status": new_state,
                "actor_user_id": user["id"],
                "actor_role": user.get("role"),
                "organization_id": org_id,
                "organization_name": org.get("department_name"),
                "assigned_user_id": payload.officer_user_id,
                "comment": note or f"Assigned to {target_user.get('full_name') or 'officer'} ({target_user.get('role')}).",
                "public_visible": True,
                "evidence_refs": [],
                "created_at": now_iso,
            },
        )
        if incident.get("owner_user_id"):
            store.save(
                "notifications",
                {
                    "id": str(uuid.uuid4()),
                    "user_id": incident["owner_user_id"],
                    "event_type": "incident_assigned",
                    "title": "Incident assigned to an officer",
                    "message": (
                        f"Your incident '{incident.get('title')}' has been assigned to an officer "
                        f"at {org.get('department_name', 'the reviewing organization')}."
                    ),
                    "incident_id": incident_id,
                    "report_id": None,
                    "email_delivery_status": "skipped",
                    "read_at": None,
                    "created_at": now_iso,
                },
            )
        _audit(
            "incident_assigned",
            actor_user_id=user["id"],
            target_id=incident_id,
            organization_id=org_id,
            assigned_user_id=payload.officer_user_id,
            previous_status=previous_state,
            status=new_state,
        )
        return {
            "incident_id": incident_id,
            "assigned_organization_id": org_id,
            "assigned_user_id": payload.officer_user_id,
            "assigned_at": now_iso,
            "state": new_state,
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# SUSPENSION & AUDIT TRAIL
# ------------------------------------------------------------------


@router.post("/users/{target_user_id}/suspend")
def suspend_user(
    target_user_id: str,
    payload: OrganizationDecision,
    user: dict[str, Any] = Depends(require_roles("platform_admin")),
):
    if target_user_id == user["id"]:
        raise HTTPException(409, "You cannot suspend your own administrator account.")
    try:
        target = store.get("users", target_user_id)
        if not target:
            raise HTTPException(404, "User not found.")
        now_iso = utcnow().isoformat()
        target.update(
            {
                "status": "suspended",
                "suspension_reason": payload.reason.strip(),
                "suspended_by": user["id"],
                "suspended_at": now_iso,
            }
        )
        store.save("users", target)
        revoked_count = revoke_user_sessions(target_user_id, active_store=store)
        _audit(
            "user_suspended",
            actor_user_id=user["id"],
            target_id=target_user_id,
            reason=payload.reason.strip(),
            sessions_revoked=revoked_count,
        )
        return {"id": target_user_id, "status": "suspended", "sessions_revoked": revoked_count}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


class OfficerUpdate(BaseModel):
    role: str | None = None
    state: str | None = Field(default=None, min_length=1, max_length=100)
    district: str | None = Field(default=None, min_length=1, max_length=100)
    assigned_jurisdiction_note: str | None = Field(default=None, max_length=300)


@router.patch("/organizations/{organization_id}/officers/{officer_user_id}")
def update_officer(
    organization_id: str,
    officer_user_id: str,
    payload: OfficerUpdate,
    user: dict[str, Any] = Depends(require_roles("government_admin", "platform_admin")),
):
    if user.get("role") == "government_admin" and user.get("organization_id") != organization_id:
        raise HTTPException(403, "Organization membership required.")
    try:
        org = store.get("organizations", organization_id)
        if not org or org.get("verification_status") != "verified":
            raise HTTPException(403, "A verified organization is required.")
        officer = store.get("government_officers", officer_user_id)
        target = store.get("users", officer_user_id)
        if not officer or officer.get("organization_id") != organization_id or not target:
            raise HTTPException(404, "Organization officer not found.")
        if payload.role is not None:
            if payload.role not in OFFICER_ROLES:
                raise HTTPException(422, "Unsupported officer role.")
            if target.get("role") == "government_admin" and user.get("role") != "platform_admin":
                raise HTTPException(403, "Only a platform administrator can change an organization administrator role.")
            officer["role"] = payload.role
            target["role"] = payload.role
        if payload.state is not None or payload.district is not None:
            next_state = (payload.state if payload.state is not None else officer.get("state") or "").strip()
            next_district = (payload.district if payload.district is not None else officer.get("district") or "").strip()
            if not _jurisdiction_matches(org, next_state, next_district):
                raise HTTPException(403, "Officer jurisdiction must stay within the organization's approved jurisdiction.")
            officer["state"] = next_state
            officer["district"] = next_district
            target["state"] = next_state
            target["district"] = next_district
        if payload.assigned_jurisdiction_note is not None:
            officer["assigned_jurisdiction_note"] = payload.assigned_jurisdiction_note.strip()
        now_iso = utcnow().isoformat()
        officer["updated_at"] = now_iso
        officer["updated_by"] = user["id"]
        store.save("government_officers", officer)
        store.save("users", target)
        _audit(
            "officer_updated",
            actor_user_id=user["id"],
            target_id=officer_user_id,
            organization_id=organization_id,
            role=officer.get("role"),
        )
        return {"id": officer_user_id, "role": officer.get("role"), "state": officer.get("state"), "district": officer.get("district"), "status": officer.get("status")}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/organizations/{organization_id}/officers/{officer_user_id}/activate")
def reactivate_officer(
    organization_id: str,
    officer_user_id: str,
    user: dict[str, Any] = Depends(require_roles("government_admin", "platform_admin")),
):
    if user.get("role") == "government_admin" and user.get("organization_id") != organization_id:
        raise HTTPException(403, "Organization membership required.")
    try:
        org = store.get("organizations", organization_id)
        if not org or org.get("verification_status") != "verified":
            raise HTTPException(403, "A verified organization is required.")
        officer = store.get("government_officers", officer_user_id)
        target = store.get("users", officer_user_id)
        if not officer or officer.get("organization_id") != organization_id or not target:
            raise HTTPException(404, "Organization officer not found.")
        if target.get("status") != "suspended":
            raise HTTPException(409, f"Only suspended accounts can be reactivated (current status: {target.get('status')}).")
        if not target.get("email_verified") or target.get("previous_status") == "pending_invitation":
            raise HTTPException(409, "Account must complete invitation activation before it can be reactivated.")
        if not target.get("password_hash") and officer.get("status") != "suspended":
            raise HTTPException(409, "Account must complete invitation activation before it can be reactivated.")
        now_iso = utcnow().isoformat()
        officer.update(
            {
                "status": "active",
                "account_status": "active",
                "reactivated_by": user["id"],
                "reactivated_at": now_iso,
            }
        )
        target.update(
            {
                "status": "active",
                "account_status": "active",
                "previous_status": "suspended",
                "reactivated_by": user["id"],
                "reactivated_at": now_iso,
            }
        )
        store.save("government_officers", officer)
        store.save("users", target)
        _audit(
            "officer_reactivated",
            actor_user_id=user["id"],
            target_id=officer_user_id,
            organization_id=organization_id,
        )
        return {"id": officer_user_id, "status": "active", "account_status": "active"}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/organizations/{organization_id}/officers/{officer_user_id}/suspend")
def suspend_officer(
    organization_id: str,
    officer_user_id: str,
    payload: OrganizationDecision,
    user: dict[str, Any] = Depends(require_roles("government_admin")),
):
    if user.get("organization_id") != organization_id:
        raise HTTPException(403, "Organization membership required.")
    if officer_user_id == user["id"]:
        raise HTTPException(409, "You cannot suspend your own account.")
    try:
        org = store.get("organizations", organization_id)
        if not org or org.get("verification_status") != "verified":
            raise HTTPException(403, "A verified organization is required.")
        officer = store.get("government_officers", officer_user_id)
        target = store.get("users", officer_user_id)
        if not officer or officer.get("organization_id") != organization_id or not target:
            raise HTTPException(404, "Organization officer not found.")
        if target.get("role") == "government_admin":
            raise HTTPException(403, "Only a platform administrator can suspend an organization administrator.")
        now_iso = utcnow().isoformat()
        prior_status = (
            target.get("previous_status")
            if target.get("status") == "suspended"
            else target.get("status")
        )
        officer.update(
            {
                "status": "suspended",
                "account_status": "suspended",
                "previous_status": prior_status,
                "suspension_reason": payload.reason.strip(),
                "suspended_by": user["id"],
                "suspended_at": now_iso,
            }
        )
        target.update(
            {
                "status": "suspended",
                "account_status": "suspended",
                "previous_status": prior_status,
                "suspension_reason": payload.reason.strip(),
                "suspended_by": user["id"],
                "suspended_at": now_iso,
            }
        )
        store.save("government_officers", officer)
        store.save("users", target)
        revoked_count = revoke_user_sessions(officer_user_id, active_store=store)
        _audit(
            "officer_suspended",
            actor_user_id=user["id"],
            target_id=officer_user_id,
            organization_id=organization_id,
            reason=payload.reason.strip(),
            sessions_revoked=revoked_count,
        )
        return {
            "id": officer_user_id,
            "status": "suspended",
            "account_status": "suspended",
            "sessions_revoked": revoked_count,
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/audit-logs")
def list_audit_logs(
    action: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=500),
    user: dict[str, Any] = Depends(require_roles("platform_admin")),
):
    try:
        items = (
            store.list_where("audit_logs", {"action": action}, limit=limit)
            if action
            else store.list("audit_logs", limit=limit)
        )
        return {"audit_logs": items, "count": len(items)}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# MONGODB INDEX INITIALIZATION
# ------------------------------------------------------------------


def ensure_identity_indexes() -> None:
    from storage import get_mongo_database

    db = get_mongo_database()
    db.users.create_index("email", unique=True, name="users_email_unique")
    db.researcher_profiles.create_index("user_id", unique=True, name="researcher_profiles_user_id_unique")
    db.user_sessions.create_index("token_hash", unique=True, name="sessions_token_hash_unique")
    db.user_sessions.create_index("user_id", name="sessions_user_id")
    db.identity_tokens.create_index("token_hash", unique=True, name="identity_tokens_hash_unique")
    db.identity_tokens.create_index([("user_id", 1), ("purpose", 1)], name="identity_tokens_user_purpose")
    db.organizations.create_index("official_email", name="organizations_official_email")
    db.organizations.create_index("verification_status", name="organizations_verification_status")
    db.organization_verification_requests.create_index(
        "organization_id", name="org_verification_requests_org_id"
    )
    db.government_officers.create_index(
        [("organization_id", 1), ("user_id", 1)], unique=True, name="officers_org_user_unique"
    )
    db.role_assignments.create_index(
        [("user_id", 1), ("role", 1)], unique=True, name="role_user_role_unique"
    )
    db.audit_logs.create_index("created_at", name="audit_created_at")
    db.incidents.create_index("owner_user_id", name="incidents_owner_user_id")
    db.incidents.create_index(
        [("location.state", 1), ("location.district", 1)], name="incidents_jurisdiction"
    )
    db.incidents.create_index(
        [("assigned_organization_id", 1), ("assigned_user_id", 1)], name="incidents_assignment"
    )
