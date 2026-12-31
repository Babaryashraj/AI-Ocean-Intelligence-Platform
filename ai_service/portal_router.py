"""Public & Researcher Portal APIs (Batch 2).

Extends the Batch 1 identity system with:
- User-scoped dashboard metrics
- 10 incident categories & strict lifecycle state machine
- Location-first GeoJSON validation & real authority directory lookup
- Secure magic-byte-validated evidence file uploads (UUID filenames, SHA-256)
- Integration with the 6 existing implemented AI models (honest errors/limitations)
- Owner-authenticated Gemini structured report drafting, editing, versioning & PDF
- In-app notifications + Gmail SMTP email notifications

All portal persistence uses MongoIdentityStore (fail-closed MongoDB only; never SQLite).
"""
from __future__ import annotations

import hashlib
import io
import logging
import math
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from PIL import ExifTags, Image
from pydantic import BaseModel, Field, field_validator
from rasterio.io import MemoryFile

from config import MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, OUTPUTS_DIR
from gemini_service import ProviderError, generate_narrative
from identity_router import (
    GOVERNMENT_ROLES,
    _incident_in_org_scope,
    _jurisdiction_matches,
    current_user,
    enforce_identity_rate_limit,
    find_matching_organizations,
    require_roles,
)
from identity_service import (
    send_email,
    send_email_safe,
    store as identity_store,
    utcnow,
)
from incident_service import (
    AUTHORITY_CATEGORIES,
    MODULE_LIMITATIONS,
    compose_assessment,
    normalize_evidence,
    report_from_assessment,
)
from intelligence_schemas import EvidenceInput
from routers.intelligence_router import (
    AUTHORITY_DIRECTORY,
    EDITABLE_REPORT_FIELDS,
    _format_pdf_value,
    _safe_text,
    _validate_report_for_pdf,
)
from storage import StorageUnavailable

logger = logging.getLogger("ai_ocean_intelligence.portal")
router = APIRouter(prefix="/api/v1/portal", tags=["Public & Researcher Portal"])

# Module-level alias so tests can substitute an isolated store cleanly.
store = identity_store

PORTAL_UPLOADS_DIR = (OUTPUTS_DIR / "portal_uploads").resolve()
PORTAL_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
PORTAL_MAX_UPLOAD_BYTES = min(MAX_UPLOAD_BYTES, 50 * 1024 * 1024)
PORTAL_MAX_UPLOAD_MB = max(1, PORTAL_MAX_UPLOAD_BYTES // (1024 * 1024))

INCIDENT_STATUSES = (
    "draft",
    "submitted",
    "under_review",
    "acknowledged",
    "assigned",
    "investigation",
    "action_taken",
    "resolved",
    "rejected",
)

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"submitted"},
    "submitted": {"under_review", "acknowledged", "rejected"},
    "under_review": {"acknowledged", "assigned", "rejected"},
    "acknowledged": {"assigned", "investigation", "rejected"},
    "assigned": {"investigation", "action_taken", "rejected"},
    "investigation": {"action_taken", "resolved", "rejected"},
    "action_taken": {"resolved", "rejected"},
    "resolved": set(),
    "rejected": set(),
}

INCIDENT_CATEGORIES: dict[str, dict[str, Any]] = {
    "marine_debris": {
        "label": "Marine debris and plastic pollution",
        "evidence_module": "marine_debris",
        "model_supported": True,
        "model_label": "YOLOv8x FathomNet Trash Detector",
        "accepted_inputs": "RGB image (JPEG, PNG, WEBP)",
        "limitations": MODULE_LIMITATIONS["marine_debris"],
        "authority_categories": AUTHORITY_CATEGORIES["marine_debris"],
    },
    "oil_spill": {
        "label": "Oil spills",
        "evidence_module": "oil_spill",
        "model_supported": True,
        "model_label": "U-Net++ (timm-efficientnet-b0, 3 classes)",
        "accepted_inputs": "2-band Sentinel-1 GeoTIFF (.tif/.tiff)",
        "limitations": MODULE_LIMITATIONS["oil_spill"],
        "authority_categories": AUTHORITY_CATEGORIES["oil_spill"],
    },
    "hab": {
        "label": "Harmful algal blooms",
        "evidence_module": "hab",
        "model_supported": True,
        "model_label": "AMFITRITE ResNet18 (10-band Sentinel-2)",
        "accepted_inputs": "10-band 256×256 Sentinel-2 GeoTIFF (.tif/.tiff)",
        "limitations": MODULE_LIMITATIONS["hab"],
        "authority_categories": AUTHORITY_CATEGORIES["hab"],
    },
    "coral_reef_damage": {
        "label": "Coral reef damage",
        "evidence_module": "coral_reef",
        "model_supported": True,
        "model_label": "SegFormer MiT-B5 CoralscapesV2 (96 IDs)",
        "accepted_inputs": "RGB underwater image (JPEG, PNG, WEBP)",
        "limitations": MODULE_LIMITATIONS["coral_reef"],
        "authority_categories": AUTHORITY_CATEGORIES["coral_reef"],
    },
    "coral_bleaching": {
        "label": "Coral bleaching",
        "evidence_module": "coral_bleaching",
        "model_supported": True,
        "model_label": "BioCLIP 2.5 ViT-H/14 + ReefNet LoRA",
        "accepted_inputs": "RGB hard-coral image (JPEG, PNG, WEBP)",
        "limitations": MODULE_LIMITATIONS["coral_bleaching"],
        "authority_categories": AUTHORITY_CATEGORIES["coral_bleaching"],
    },
    "marine_animal_observation": {
        "label": "Marine animal observations",
        "evidence_module": "marine_animals",
        "model_supported": True,
        "model_label": "YOLO11x FathomNet MBARI Benthic (29 deep-sea classes)",
        "accepted_inputs": "RGB underwater benthic image (JPEG, PNG, WEBP)",
        "limitations": MODULE_LIMITATIONS["marine_animals"],
        "authority_categories": AUTHORITY_CATEGORIES["marine_animals"],
    },
    "illegal_fishing_suspicion": {
        "label": "Illegal fishing suspicion",
        "evidence_module": None,
        "model_supported": False,
        "model_label": None,
        "accepted_inputs": "Evidence attachment (no image classifier bundled; use /api/v1/illegal-fishing screening separately)",
        "limitations": "Risk screening is not proof of illegal activity. No image detector exists for this category.",
        "authority_categories": AUTHORITY_CATEGORIES["illegal_fishing"],
    },
    "cyclone_weather_hazard": {
        "label": "Cyclone and marine weather hazards",
        "evidence_module": None,
        "model_supported": False,
        "model_label": None,
        "accepted_inputs": "Evidence attachment (verify against official IMD bulletins)",
        "limitations": MODULE_LIMITATIONS["weather"],
        "authority_categories": AUTHORITY_CATEGORIES["weather"],
    },
    "water_quality_concern": {
        "label": "Water quality concerns",
        "evidence_module": None,
        "model_supported": False,
        "model_label": None,
        "accepted_inputs": "Supporting image or GeoTIFF (no dedicated water-quality model bundled)",
        "limitations": "No automated water-quality classifier is bundled; evidence requires laboratory or field validation.",
        "authority_categories": ["State pollution-control board or PCC", "District authority"],
    },
    "other_marine_incident": {
        "label": "Other marine environmental incidents",
        "evidence_module": None,
        "model_supported": False,
        "model_label": None,
        "accepted_inputs": "Supporting image or GeoTIFF (manual review only)",
        "limitations": "No automated AI model is mapped to this category; human review is required.",
        "authority_categories": ["General public grievance channel (jurisdiction to be verified)"],
    },
}

MODEL_CHECKPOINT_LABELS = {
    "marine_debris": ("YOLOv8x FathomNet Trash Detector", "fathomnet_trash_yolov8x.pt", "1.0"),
    "oil_spill": ("U-Net++ (timm-efficientnet-b0)", "oil_unet_best.pt", "1.0"),
    "hab": ("AMFITRITE ResNet18 (10-band Sentinel-2)", "amfitrite_universal_model.pth", "1.0"),
    "coral_reef": ("SegFormer MiT-B5 CoralscapesV2", "coral_reef/model.safetensors", "2.0"),
    "coral_bleaching": ("BioCLIP 2.5 ViT-H/14 + ReefNet LoRA", "bleaching_bioclip_lora_best.pt", "2.5-lora"),
    "marine_animals": ("YOLO11x FathomNet MBARI Benthic (29 classes)", "mbari_benthic_supercategory_yolo11x.pt", "2025"),
}

ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_TIFF_MIMES = {"image/tiff", "image/x-tiff", "application/octet-stream"}
EXT_TO_KIND = {
    ".jpg": ("image/jpeg", "image"),
    ".jpeg": ("image/jpeg", "image"),
    ".png": ("image/png", "image"),
    ".webp": ("image/webp", "image"),
    ".tif": ("image/tiff", "geotiff"),
    ".tiff": ("image/tiff", "geotiff"),
}


class PortalLocationInput(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    crs: str = "EPSG:4326"
    location_source: Literal[
        "user_selected",
        "map_click",
        "manual",
        "device_gps",
        "exif",
        "satellite",
        "geotiff",
        "external",
    ] = "user_selected"
    accuracy_meters: float | None = Field(default=None, ge=0, le=1_000_000)
    state: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    visibility: Literal["restricted", "public"] = "restricted"

    @field_validator("crs")
    @classmethod
    def _validate_crs(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if cleaned not in {"EPSG:4326", "OGC:CRS84"}:
            raise ValueError("Location CRS must be EPSG:4326.")
        return "EPSG:4326"


class PortalIncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(min_length=10, max_length=8000)
    category: str
    observed_at: datetime | None = None
    location: PortalLocationInput | None = None
    submit_immediately: bool = False

    @field_validator("category")
    @classmethod
    def _validate_category(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned not in INCIDENT_CATEGORIES:
            raise ValueError(f"Unsupported incident category: {cleaned}")
        return cleaned


class PortalIncidentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    description: str | None = Field(default=None, min_length=10, max_length=8000)
    category: str | None = None
    observed_at: datetime | None = None
    location: PortalLocationInput | None = None

    @field_validator("category")
    @classmethod
    def _validate_category(cls, value: str | None) -> str | None:
        if value is not None and value.strip() not in INCIDENT_CATEGORIES:
            raise ValueError(f"Unsupported incident category: {value}")
        return value.strip() if value else None


class StatusTransitionRequest(BaseModel):
    status: str
    comment: str = Field(default="", max_length=2000)
    evidence_refs: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in ALLOWED_TRANSITIONS:
            raise ValueError(f"Unsupported status: {cleaned}")
        return cleaned


class EvidenceRequestBody(BaseModel):
    message: str = Field(min_length=8, max_length=2000)


class PortalReportEdit(BaseModel):
    updates: dict[str, Any]
    change_note: str = Field(default="Owner draft edit", min_length=3, max_length=500)


class HumanReviewConfirm(BaseModel):
    note: str = Field(min_length=4, max_length=1000)


def _now_iso() -> str:
    return utcnow().isoformat()


def _db_error(_exc: Exception | None = None) -> HTTPException:
    return HTTPException(503, "Portal storage is unavailable; no alternate database was used.")


def _audit(action: str, *, actor_user_id: str | None = None, target_id: str | None = None, **meta: Any) -> None:
    entry: dict[str, Any] = {"id": str(uuid.uuid4()), "action": action, "created_at": _now_iso()}
    if actor_user_id:
        entry["actor_user_id"] = actor_user_id
    if target_id:
        entry["target_id"] = target_id
    for k, v in meta.items():
        if v is not None:
            entry[k] = v
    store.save("audit_logs", entry)


def _notify_user(
    user_id: str,
    *,
    event_type: str,
    title: str,
    message: str,
    incident_id: str | None = None,
    report_id: str | None = None,
    send_mail: bool = True,
) -> dict[str, Any]:
    """Persist an in-app notification and optionally send a safe Gmail SMTP email."""
    now_iso = _now_iso()
    email_status = "skipped"
    if send_mail:
        recipient = store.get("users", user_id)
        if recipient and recipient.get("email"):
            email_status = send_email_safe(
                send_email,
                recipient["email"],
                f"[AI Ocean Intelligence] {title}",
                f"{title}\n\n{message}\n\nThis notification is generated automatically; do not reply with sensitive credentials.",
            )
    doc = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "event_type": event_type,
        "title": title,
        "message": message,
        "incident_id": incident_id,
        "report_id": report_id,
        "email_delivery_status": email_status,
        "read_at": None,
        "created_at": now_iso,
    }
    store.save("notifications", doc)
    return doc


def _append_history(
    incident_id: str,
    *,
    new_status: str,
    previous_status: str | None,
    actor: dict[str, Any],
    comment: str = "",
    evidence_refs: list[str] | None = None,
) -> dict[str, Any]:
    entry = {
        "id": str(uuid.uuid4()),
        "incident_id": incident_id,
        "previous_status": previous_status,
        "status": new_status,
        "actor_user_id": actor["id"],
        "actor_role": actor.get("role"),
        "organization_id": actor.get("organization_id"),
        "comment": comment.strip(),
        "evidence_refs": evidence_refs or [],
        "created_at": _now_iso(),
    }
    store.save("incident_status_history", entry)
    return entry


def _auto_route_incident(incident: dict[str, Any]) -> dict[str, Any]:
    """Route an incident to a verified organization only when configured jurisdiction matches.

    Prefers verified GeoJSON polygon boundaries. Never invents official boundaries or contacts.
    """
    loc = incident.get("location") or {}
    matches = find_matching_organizations(
        loc.get("latitude"),
        loc.get("longitude"),
        loc.get("state"),
        loc.get("district"),
        active_store=store,
    )
    if len(matches) == 1:
        matched_org = matches[0]["organization"]
        method = matches[0]["routing_method"]
        incident["assigned_organization_id"] = matched_org["id"]
        incident["assigned_organization_name"] = matched_org.get("department_name")
        incident["routing_method"] = method
        incident["routing_status"] = "routed"
        incident["jurisdiction_verified"] = method == "geojson_polygon"
        incident["routed_at"] = _now_iso()
        incident["routing_candidates"] = [
            {
                "organization_id": matched_org["id"],
                "department_name": matched_org.get("department_name"),
                "routing_method": method,
            }
        ]
    elif len(matches) > 1:
        incident["routing_status"] = "manual_routing_required"
        incident["routing_method"] = "ambiguous_multiple_matches"
        incident["jurisdiction_verified"] = False
        incident["routing_candidates"] = [
            {
                "organization_id": m["organization"]["id"],
                "department_name": m["organization"].get("department_name"),
                "routing_method": m["routing_method"],
            }
            for m in matches
        ]
    else:
        incident["routing_status"] = "manual_routing_required"
        incident["routing_method"] = "no_verified_boundary_match"
        incident["jurisdiction_verified"] = False
        incident["routing_candidates"] = []
    return incident


def _can_view_incident(incident: dict[str, Any], user: dict[str, Any]) -> bool:
    if incident.get("owner_user_id") == user["id"]:
        return True
    role = user.get("role")
    if role == "platform_admin":
        return True
    if role in GOVERNMENT_ROLES and user.get("organization_id"):
        org = store.get("organizations", user["organization_id"])
        if org and org.get("verification_status") == "verified":
            if role == "government_admin" and _incident_in_org_scope(org, incident):
                return True
            if (
                incident.get("assigned_organization_id") == user["organization_id"]
                and incident.get("assigned_user_id") == user["id"]
            ):
                return True
    return False


def _match_authorities_for_category(category: str | None) -> list[dict[str, Any]]:
    """Suggest broad maintained authority channels without inventing jurisdictions or contacts."""
    cat_info = INCIDENT_CATEGORIES.get(category or "", {})
    wanted = [item.lower() for item in cat_info.get("authority_categories", [])]
    matched = []
    for entry in AUTHORITY_DIRECTORY:
        entry_cat = entry.get("category", "").lower()
        if not wanted or any(term.split()[0] in entry_cat for term in wanted) or entry["id"] == "india-cpgrams":
            matched.append(
                {
                    "id": entry["id"],
                    "name": entry["name"],
                    "category": entry["category"],
                    "url": entry["url"],
                    "submission_mode": entry["submission_mode"],
                    "source_checked_at": entry.get("source_checked_at"),
                    "jurisdiction_note": entry["jurisdiction"],
                }
            )
    return matched


def _detect_magic_mime(data: bytes) -> str | None:
    if len(data) < 12:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"II*\x00") or data.startswith(b"MM\x00*"):
        return "image/tiff"
    return None


def _sanitize_original_filename(name: str | None) -> str:
    base = Path(name or "evidence").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base)[:80]
    return cleaned or "evidence"


def _transition_bucket(state: str | None) -> str:
    s = (state or "draft").lower()
    if s in {"draft"}:
        return "draft"
    if s in {"submitted", "under_review"}:
        return "under_review"
    if s in {"acknowledged"}:
        return "acknowledged"
    if s in {"assigned", "investigation", "action_taken"}:
        return "investigations_in_progress"
    if s == "resolved":
        return "resolved"
    if s == "rejected":
        return "rejected"
    return "under_review"


def _serialize_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


# ------------------------------------------------------------------
# CATEGORIES & LOCATION-FIRST HELPERS
# ------------------------------------------------------------------


@router.get("/categories")
def list_categories():
    return {
        "categories": [
            {"id": key, **value}
            for key, value in INCIDENT_CATEGORIES.items()
        ]
    }


@router.get("/location/lookup")
def lookup_location(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    category: str | None = Query(default=None),
    state: str | None = Query(default=None, max_length=120),
    district: str | None = Query(default=None, max_length=120),
    _user: dict[str, Any] = Depends(current_user),
):
    """Validate EPSG:4326 point and return verified org matches (when configured) + maintained authority suggestions."""
    matched_orgs = []
    verified_by_polygon = False
    try:
        matches = find_matching_organizations(latitude, longitude, state, district, active_store=store)
        for m in matches:
            org = m["organization"]
            if m["routing_method"] == "geojson_polygon":
                verified_by_polygon = True
            matched_orgs.append(
                {
                    "organization_id": org["id"],
                    "department_name": org.get("department_name"),
                    "organization_type": org.get("organization_type"),
                    "state": org.get("state"),
                    "district": org.get("district"),
                    "routing_method": m["routing_method"],
                    "pilot_label": bool(org.get("pilot_label", True)),
                }
            )
    except StorageUnavailable:
        matched_orgs = []
    return {
        "geojson": {"type": "Point", "coordinates": [longitude, latitude]},
        "crs": "EPSG:4326",
        "reverse_geocoding": {
            "status": "unavailable_no_configured_service",
            "note": "No external reverse-geocoding API is configured. User-supplied state/district are kept unverified.",
            "supplied_state": state,
            "supplied_district": district,
        },
        "jurisdiction": {
            "verified": verified_by_polygon,
            "status": "geojson_polygon_matched" if verified_by_polygon else ("metadata_match_only" if matched_orgs else "manual_verification_required"),
            "matched_organizations": matched_orgs,
            "note": (
                "Matched administrator-configured GeoJSON boundary."
                if verified_by_polygon
                else "No verified GeoJSON boundary matched this coordinate. Confirm competent authority manually."
            ),
        },
        "authority_suggestions": _match_authorities_for_category(category),
    }


# ------------------------------------------------------------------
# PUBLIC / RESEARCHER DASHBOARD
# ------------------------------------------------------------------


@router.get("/dashboard")
def portal_dashboard(user: dict[str, Any] = Depends(current_user)):
    try:
        incidents = store.list_where("incidents", {"owner_user_id": user["id"]}, limit=500)
        summary = {
            "total_incidents": len(incidents),
            "total_submitted_incidents": 0,
            "draft_incidents": 0,
            "under_review": 0,
            "acknowledged": 0,
            "investigations_in_progress": 0,
            "resolved": 0,
            "rejected": 0,
        }
        by_category: dict[str, int] = {}
        incident_ids = []
        for item in incidents:
            incident_ids.append(item["id"])
            state = (item.get("state") or "draft").lower()
            bucket = _transition_bucket(state)
            if bucket == "draft":
                summary["draft_incidents"] += 1
            else:
                summary["total_submitted_incidents"] += 1
                summary[bucket] = summary.get(bucket, 0) + 1
            cat = item.get("category") or "other_marine_incident"
            by_category[cat] = by_category.get(cat, 0) + 1

        recent_activity: list[dict[str, Any]] = []
        for inc_id in incident_ids[:20]:
            entries = store.list_where("incident_status_history", {"incident_id": inc_id}, limit=5)
            public_entries = [e for e in entries if e.get("public_visible", True) is not False]
            recent_activity.extend(public_entries)
        recent_activity.sort(key=lambda e: str(e.get("created_at", "")), reverse=True)

        notifs = store.list_where("notifications", {"user_id": user["id"]}, limit=50)
        unread = sum(1 for n in notifs if not n.get("read_at"))

        profile = {
            k: user.get(k)
            for k in (
                "id",
                "full_name",
                "email",
                "role",
                "status",
                "email_verified",
                "country",
                "state",
                "district",
                "preferred_language",
                "organization_id",
            )
        }
        if user.get("role") == "researcher":
            rp = store.get("researcher_profiles", user["id"])
            if rp:
                profile["researcher_profile"] = {
                    k: rp.get(k)
                    for k in ("institution", "research_affiliation", "research_domain", "verification_status")
                }

        return {
            "summary": summary,
            "counts_by_category": by_category,
            "recent_activity": recent_activity[:15],
            "notifications_unread": unread,
            "recent_notifications": notifs[:10],
            "profile": profile,
        }
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# INCIDENTS: CREATE, LIST, DETAIL, UPDATE, SUBMIT, STATUS, EVIDENCE REQUEST
# ------------------------------------------------------------------


@router.post("/incidents", status_code=201)
def create_portal_incident(
    payload: PortalIncidentCreate,
    user: dict[str, Any] = Depends(require_roles("public_user", "researcher")),
):
    try:
        incident_id = str(uuid.uuid4())
        now_iso = _now_iso()
        initial_status = "submitted" if payload.submit_immediately else "draft"
        loc_dict = (
            {**payload.location.model_dump(mode="json"), "verification_status": "unverified"}
            if payload.location
            else None
        )
        geojson = (
            {"type": "Point", "coordinates": [payload.location.longitude, payload.location.latitude]}
            if payload.location
            else None
        )
        authorities = _match_authorities_for_category(payload.category)
        doc = {
            "id": incident_id,
            "title": payload.title.strip(),
            "description": payload.description.strip(),
            "category": payload.category,
            "category_label": INCIDENT_CATEGORIES[payload.category]["label"],
            "state": initial_status,
            "observed_at": _serialize_datetime(payload.observed_at),
            "location": loc_dict,
            "location_geojson": geojson,
            "location_source": payload.location.location_source if payload.location else None,
            "location_visibility": payload.location.visibility if payload.location else "restricted",
            "location_missing": payload.location is None,
            "evidence_ids": [],
            "attachment_ids": [],
            "evidence_categories": [payload.category],
            "evidence_count": 0,
            "authority_suggestions": authorities,
            "jurisdiction_verified": False,
            "owner_user_id": user["id"],
            "owner_role": user["role"],
            "ownership_visibility": "private",
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        if initial_status == "submitted":
            doc["submitted_at"] = now_iso
            _auto_route_incident(doc)
        store.save("incidents", doc)
        _append_history(
            incident_id,
            new_status=initial_status,
            previous_status=None,
            actor=user,
            comment=(
                "Incident created via portal."
                if initial_status == "draft"
                else (
                    f"Incident created and routed to {doc.get('assigned_organization_name')} ({doc.get('routing_method')})."
                    if doc.get("assigned_organization_id")
                    else "Incident created and submitted (manual authority routing required)."
                )
            ),
        )
        _audit(
            "portal_incident_created",
            actor_user_id=user["id"],
            target_id=incident_id,
            status=initial_status,
            category=payload.category,
            routing_status=doc.get("routing_status"),
        )
        if initial_status == "submitted":
            _notify_user(
                user["id"],
                event_type="incident_submitted",
                title="Incident submitted",
                message=f"Your incident '{doc['title']}' (ID: {incident_id}) has been submitted for review.",
                incident_id=incident_id,
            )
        return doc
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/incidents")
def list_portal_incidents(
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    user: dict[str, Any] = Depends(current_user),
):
    try:
        filters: dict[str, Any] = {"owner_user_id": user["id"]}
        if status:
            filters["state"] = status.strip().lower()
        if category:
            filters["category"] = category.strip()
        items = store.list_where("incidents", filters, limit=limit)
        return {"incidents": items, "count": len(items)}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/incidents/nearby")
def portal_nearby_incidents(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    radius_km: float = Query(default=50, gt=0, le=500),
    user: dict[str, Any] = Depends(current_user),
):
    """Return user's own mapped incidents + explicitly public incidents within radius."""
    def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        r = 6371.0088
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
        a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return 2 * r * math.asin(min(1.0, math.sqrt(a)))

    try:
        own = store.list_where("incidents", {"owner_user_id": user["id"]}, limit=300)
        features = []
        for doc in own:
            geo = doc.get("location_geojson")
            coords = geo.get("coordinates") if isinstance(geo, dict) else None
            if not isinstance(coords, list) or len(coords) != 2:
                continue
            dist = _haversine_km(latitude, longitude, float(coords[1]), float(coords[0]))
            if dist <= radius_km:
                features.append(
                    {
                        "type": "Feature",
                        "geometry": geo,
                        "properties": {
                            "incident_id": doc["id"],
                            "title": doc.get("title"),
                            "category": doc.get("category"),
                            "state": doc.get("state"),
                            "distance_km": round(dist, 2),
                            "is_owner": True,
                        },
                    }
                )
        return {
            "type": "FeatureCollection",
            "features": features,
            "search": {"latitude": latitude, "longitude": longitude, "radius_km": radius_km, "count": len(features)},
        }
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/incidents/{incident_id}")
def get_portal_incident(incident_id: str, user: dict[str, Any] = Depends(current_user)):
    try:
        incident = store.get("incidents", incident_id)
        if not incident or not _can_view_incident(incident, user):
            raise HTTPException(404, "Incident not found.")
        attachments = store.list_where("evidence_attachments", {"incident_id": incident_id}, limit=100)
        evidence = store.list_where("model_evidence", {"incident_id": incident_id}, limit=100)
        history = store.list_where("incident_status_history", {"incident_id": incident_id}, limit=200)
        is_reviewer = user.get("role") in (GOVERNMENT_ROLES | {"platform_admin"})
        if not is_reviewer:
            history = [entry for entry in history if entry.get("public_visible", True) is not False]
        history.sort(key=lambda e: str(e.get("created_at", "")), reverse=True)
        remarks = incident.get("official_remarks") or []
        if not is_reviewer:
            remarks = [r for r in remarks if r.get("public_visible", True) is not False]
        reports = store.list_where("environmental_reports", {"incident_id": incident_id}, limit=50)
        return {
            **incident,
            "official_remarks": remarks,
            "attachments": attachments,
            "evidence": evidence,
            "history": history,
            "reports": [
                {
                    "id": r.get("id"),
                    "version": r.get("version"),
                    "state": r.get("state"),
                    "created_at": r.get("created_at"),
                    "updated_at": r.get("updated_at"),
                }
                for r in reports
            ],
            "allowed_next_statuses": sorted(ALLOWED_TRANSITIONS.get((incident.get("state") or "draft").lower(), set())),
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.patch("/incidents/{incident_id}")
def update_portal_incident(
    incident_id: str,
    payload: PortalIncidentUpdate,
    user: dict[str, Any] = Depends(require_roles("public_user", "researcher")),
):
    try:
        incident = store.get("incidents", incident_id)
        if not incident or incident.get("owner_user_id") != user["id"]:
            raise HTTPException(404, "Incident not found.")
        if incident.get("state") != "draft":
            raise HTTPException(409, "Only draft incidents can be edited directly.")
        updates = payload.model_dump(exclude_unset=True)
        if "title" in updates and updates["title"] is not None:
            incident["title"] = updates["title"].strip()
        if "description" in updates and updates["description"] is not None:
            incident["description"] = updates["description"].strip()
        if "category" in updates and updates["category"] is not None:
            incident["category"] = updates["category"]
            incident["category_label"] = INCIDENT_CATEGORIES[updates["category"]]["label"]
            incident["authority_suggestions"] = _match_authorities_for_category(updates["category"])
        if "observed_at" in updates:
            incident["observed_at"] = _serialize_datetime(payload.observed_at)
        if "location" in updates:
            if payload.location is None:
                incident["location"] = None
                incident["location_geojson"] = None
                incident["location_missing"] = True
            else:
                incident["location"] = {**payload.location.model_dump(mode="json"), "verification_status": "unverified"}
                incident["location_geojson"] = {"type": "Point", "coordinates": [payload.location.longitude, payload.location.latitude]}
                incident["location_source"] = payload.location.location_source
                incident["location_visibility"] = payload.location.visibility
                incident["location_missing"] = False
        incident["updated_at"] = _now_iso()
        store.save("incidents", incident)
        _audit("portal_incident_updated", actor_user_id=user["id"], target_id=incident_id)
        return incident
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/incidents/{incident_id}/submit")
def submit_portal_incident(
    incident_id: str,
    user: dict[str, Any] = Depends(require_roles("public_user", "researcher")),
):
    try:
        incident = store.get("incidents", incident_id)
        if not incident or incident.get("owner_user_id") != user["id"]:
            raise HTTPException(404, "Incident not found.")
        current = (incident.get("state") or "draft").lower()
        if current != "draft":
            raise HTTPException(409, f"Cannot submit incident in status '{current}'.")
        incident["state"] = "submitted"
        incident["submitted_at"] = _now_iso()
        incident["updated_at"] = incident["submitted_at"]
        _auto_route_incident(incident)
        store.save("incidents", incident)
        _append_history(
            incident_id,
            new_status="submitted",
            previous_status=current,
            actor=user,
            comment=(
                f"Submitted by owner and routed to {incident.get('assigned_organization_name')} ({incident.get('routing_method')})."
                if incident.get("assigned_organization_id")
                else "Submitted by owner for review (manual authority routing required)."
            ),
        )
        _audit(
            "portal_incident_submitted",
            actor_user_id=user["id"],
            target_id=incident_id,
            routing_status=incident.get("routing_status"),
        )
        _notify_user(
            user["id"],
            event_type="incident_submitted",
            title="Incident submitted for review",
            message=f"Your incident '{incident.get('title')}' ({incident_id}) has been submitted.",
            incident_id=incident_id,
        )
        return incident
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/incidents/{incident_id}/status")
def transition_incident_status(
    incident_id: str,
    payload: StatusTransitionRequest,
    user: dict[str, Any] = Depends(current_user),
):
    try:
        incident = store.get("incidents", incident_id)
        if not incident or not _can_view_incident(incident, user):
            raise HTTPException(404, "Incident not found.")
        role = user.get("role")
        is_owner = incident.get("owner_user_id") == user["id"]
        current = (incident.get("state") or "draft").lower()
        target = payload.status

        if target not in ALLOWED_TRANSITIONS.get(current, set()):
            raise HTTPException(409, f"Invalid status transition from '{current}' to '{target}'.")

        if current == "draft" and target == "submitted":
            if not is_owner:
                raise HTTPException(403, "Only the incident owner can submit a draft.")
        elif role not in (GOVERNMENT_ROLES | {"platform_admin"}):
            raise HTTPException(403, "Only authorized reviewers can update post-submission incident status.")

        if target in {"resolved", "rejected"} and len(payload.comment.strip()) < 4:
            raise HTTPException(422, f"A clear reason (at least 4 characters) is required when marking an incident '{target}'.")
        if target == "resolved" and role not in {"resolution_verifier", "government_admin", "platform_admin"}:
            raise HTTPException(403, "Only a resolution verifier, organization admin, or platform admin can resolve an incident.")

        incident["state"] = target
        incident["updated_at"] = _now_iso()
        if target == "resolved":
            incident["resolved_at"] = incident["updated_at"]
            incident["resolution_note"] = payload.comment.strip()
        elif target == "rejected":
            incident["rejected_at"] = incident["updated_at"]
            incident["rejection_reason"] = payload.comment.strip()
        elif target == "acknowledged":
            incident["acknowledged_at"] = incident["updated_at"]
            incident["acknowledged_by"] = user["id"]
        store.save("incidents", incident)
        entry = _append_history(
            incident_id,
            new_status=target,
            previous_status=current,
            actor=user,
            comment=payload.comment,
            evidence_refs=payload.evidence_refs,
        )
        _audit("incident_status_transitioned", actor_user_id=user["id"], target_id=incident_id, previous_status=current, status=target)
        if incident.get("owner_user_id"):
            event_type = "government_acknowledged" if target == "acknowledged" else ("incident_resolved" if target == "resolved" else "status_changed")
            _notify_user(
                incident["owner_user_id"],
                event_type=event_type,
                title=f"Incident status updated: {target.replace('_', ' ').title()}",
                message=f"Incident '{incident.get('title')}' moved from {current} to {target}." + (f"\nNote: {payload.comment.strip()}" if payload.comment.strip() else ""),
                incident_id=incident_id,
            )
        return {"incident": incident, "history_entry": entry}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/incidents/{incident_id}/request-evidence")
def request_additional_evidence(
    incident_id: str,
    payload: EvidenceRequestBody,
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    try:
        incident = store.get("incidents", incident_id)
        if not incident or not _can_view_incident(incident, user):
            raise HTTPException(404, "Incident not found.")
        _append_history(incident_id, new_status=incident.get("state", "under_review"), previous_status=incident.get("state"), actor=user, comment=f"Evidence requested: {payload.message.strip()}")
        _audit("additional_evidence_requested", actor_user_id=user["id"], target_id=incident_id)
        if incident.get("owner_user_id"):
            _notify_user(
                incident["owner_user_id"],
                event_type="evidence_requested",
                title="Additional evidence requested",
                message=f"A reviewer requested additional evidence for '{incident.get('title')}': {payload.message.strip()}",
                incident_id=incident_id,
            )
        return {"status": "evidence_requested", "incident_id": incident_id}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# SECURE FILE UPLOADS & AI INFERENCE PIPELINE
# ------------------------------------------------------------------


@router.post("/incidents/{incident_id}/uploads", status_code=201)
async def upload_evidence_file(
    incident_id: str,
    request: Request,
    file: UploadFile = File(...),
    evidence_module: str | None = Form(default=None),
    evidence_role: str | None = Form(default=None),
    caption: str | None = Form(default=None),
    user: dict[str, Any] = Depends(current_user),
):
    enforce_identity_rate_limit(request, "portal_upload", limit=20, window_seconds=900)
    allowed_roles = {"reporter_evidence", "field_inspection", "before_evidence", "after_evidence"}
    normalized_role = (evidence_role or "reporter_evidence").strip().lower()
    if normalized_role not in allowed_roles:
        raise HTTPException(422, f"Unsupported evidence_role '{normalized_role}'.")
    if normalized_role != "reporter_evidence" and user.get("role") not in (GOVERNMENT_ROLES | {"platform_admin"}):
        raise HTTPException(403, "Only government officers or platform administrators can upload field/before-after inspection evidence.")
    try:
        incident = store.get("incidents", incident_id)
        if not incident or not _can_view_incident(incident, user):
            raise HTTPException(404, "Incident not found.")
        if incident.get("owner_user_id") != user["id"] and user.get("role") not in (GOVERNMENT_ROLES | {"platform_admin"}):
            raise HTTPException(403, "Not authorized to upload evidence to this incident.")
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc

    ext = Path(file.filename or "").suffix.lower()
    if ext not in EXT_TO_KIND:
        raise HTTPException(400, f"Unsupported file extension '{ext}'. Allowed: .jpg, .jpeg, .png, .webp, .tif, .tiff.")
    expected_mime, file_kind = EXT_TO_KIND[ext]

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > PORTAL_MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"File exceeds maximum allowed size of {PORTAL_MAX_UPLOAD_MB} MB.")
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)
    if not raw_bytes:
        raise HTTPException(400, "Uploaded file is empty.")

    detected_mime = _detect_magic_mime(raw_bytes)
    if detected_mime != expected_mime:
        raise HTTPException(400, f"File contents do not match expected format ({expected_mime}).")

    # Verify structural readability without trusting client headers and extract safe metadata.
    extracted_meta: dict[str, Any] = {}
    if file_kind == "image":
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                img.verify()
            with Image.open(io.BytesIO(raw_bytes)) as img:
                extracted_meta["width"] = int(img.width)
                extracted_meta["height"] = int(img.height)
                extracted_meta["format"] = str(img.format or "").upper() or None
                exif = img.getexif()
                if exif:
                    tag_map = {ExifTags.TAGS.get(k, str(k)): v for k, v in exif.items()}
                    if tag_map.get("DateTimeOriginal") or tag_map.get("DateTime"):
                        extracted_meta["exif_datetime"] = str(tag_map.get("DateTimeOriginal") or tag_map.get("DateTime"))[:64]
                    if tag_map.get("Make"):
                        extracted_meta["camera_make"] = str(tag_map.get("Make")).strip()[:80]
                    if tag_map.get("Model"):
                        extracted_meta["camera_model"] = str(tag_map.get("Model")).strip()[:80]
                    try:
                        gps_ifd = exif.get_ifd(34853)  # GPSInfo IFD
                        if gps_ifd:
                            gps_tags = {ExifTags.GPSTAGS.get(k, str(k)): v for k, v in gps_ifd.items()}
                            def _dms_to_deg(vals: Any) -> float | None:
                                if not vals or len(vals) != 3:
                                    return None
                                d, m, s = (float(x) for x in vals)
                                return d + (m / 60.0) + (s / 3600.0)
                            lat = _dms_to_deg(gps_tags.get("GPSLatitude"))
                            lon = _dms_to_deg(gps_tags.get("GPSLongitude"))
                            if lat is not None and lon is not None:
                                if str(gps_tags.get("GPSLatitudeRef", "N")).upper().startswith("S"):
                                    lat = -lat
                                if str(gps_tags.get("GPSLongitudeRef", "E")).upper().startswith("W"):
                                    lon = -lon
                                if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
                                    extracted_meta["exif_gps"] = {
                                        "latitude": round(lat, 6),
                                        "longitude": round(lon, 6),
                                        "crs": "EPSG:4326",
                                        "verified": False,
                                    }
                    except Exception:
                        pass
        except Exception as exc:
            raise HTTPException(400, f"Corrupted or invalid image file: {type(exc).__name__}") from exc
    else:
        try:
            with MemoryFile(raw_bytes) as mf:
                with mf.open() as src:
                    extracted_meta["band_count"] = int(src.count)
                    extracted_meta["width"] = int(src.width)
                    extracted_meta["height"] = int(src.height)
                    extracted_meta["crs"] = str(src.crs) if src.crs else None
                    if src.bounds is not None:
                        extracted_meta["bounds"] = {
                            "left": round(float(src.bounds.left), 6),
                            "bottom": round(float(src.bounds.bottom), 6),
                            "right": round(float(src.bounds.right), 6),
                            "top": round(float(src.bounds.top), 6),
                        }
        except Exception as exc:
            raise HTTPException(400, f"Invalid GeoTIFF/TIFF file: {type(exc).__name__}") from exc

    attachment_id = str(uuid.uuid4())
    safe_name = f"{uuid.uuid4().hex}{ext}"
    inc_dir = (PORTAL_UPLOADS_DIR / incident_id).resolve()
    if inc_dir.parent != PORTAL_UPLOADS_DIR:
        raise HTTPException(400, "Invalid incident directory.")
    inc_dir.mkdir(parents=True, exist_ok=True)
    target_path = (inc_dir / safe_name).resolve()
    if target_path.parent != inc_dir:
        raise HTTPException(400, "Invalid storage path.")
    tmp_path = (inc_dir / f".{safe_name}.tmp").resolve()
    if tmp_path.parent != inc_dir:
        raise HTTPException(400, "Invalid temporary storage path.")
    try:
        tmp_path.write_bytes(raw_bytes)
        tmp_path.replace(target_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    digest = hashlib.sha256(raw_bytes).hexdigest()
    now_iso = _now_iso()
    record = {
        "id": attachment_id,
        "incident_id": incident_id,
        "owner_user_id": incident.get("owner_user_id"),
        "uploaded_by": user["id"],
        "original_filename_sanitized": _sanitize_original_filename(file.filename),
        "safe_filename": safe_name,
        "mime_type": detected_mime,
        "file_kind": file_kind,
        "size_bytes": len(raw_bytes),
        "sha256": digest,
        "metadata": extracted_meta or None,
        "requested_module": evidence_module or INCIDENT_CATEGORIES.get(incident.get("category", ""), {}).get("evidence_module"),
        "evidence_role": normalized_role,
        "caption": caption.strip()[:300] if caption else None,
        "verified": False,
        "created_at": now_iso,
    }
    try:
        store.save("evidence_attachments", record)
        att_ids = list(incident.get("attachment_ids") or [])
        att_ids.append(attachment_id)
        incident["attachment_ids"] = att_ids
        incident["updated_at"] = now_iso
        store.save("incidents", incident)
        _audit(
            "evidence_file_uploaded",
            actor_user_id=user["id"],
            target_id=incident_id,
            attachment_id=attachment_id,
            evidence_role=normalized_role,
            organization_id=user.get("organization_id"),
            mime_type=detected_mime,
            size_bytes=len(raw_bytes),
        )
        if normalized_role != "reporter_evidence":
            role_label = normalized_role.replace("_", " ")
            caption_suffix = f" — {record['caption']}" if record.get("caption") else ""
            _append_history(
                incident_id,
                new_status=incident.get("state", "investigation"),
                previous_status=incident.get("state"),
                actor=user,
                comment=f"Official {role_label} evidence uploaded ({record['original_filename_sanitized']}){caption_suffix}.",
                evidence_refs=[attachment_id],
            )
            if incident.get("owner_user_id"):
                _notify_user(
                    incident["owner_user_id"],
                    event_type="field_evidence_uploaded",
                    title="Field inspection evidence added",
                    message=f"Official {role_label} evidence was uploaded to '{incident.get('title')}'.",
                    incident_id=incident_id,
                )
    except StorageUnavailable as exc:
        target_path.unlink(missing_ok=True)
        raise _db_error(exc) from exc
    return record


@router.get("/attachments/{attachment_id}/download")
def download_attachment(attachment_id: str, user: dict[str, Any] = Depends(current_user)):
    try:
        att = store.get("evidence_attachments", attachment_id)
        if not att:
            raise HTTPException(404, "Attachment not found.")
        incident = store.get("incidents", att.get("incident_id", ""))
        if not incident or not _can_view_incident(incident, user):
            raise HTTPException(404, "Attachment not found.")
        target = (PORTAL_UPLOADS_DIR / att["incident_id"] / att["safe_filename"]).resolve()
        if target.parent != (PORTAL_UPLOADS_DIR / att["incident_id"]).resolve() or not target.is_file():
            raise HTTPException(404, "Stored file is unavailable.")
        return FileResponse(
            str(target),
            media_type=att["mime_type"],
            filename=att.get("original_filename_sanitized") or att["safe_filename"],
            headers={"X-Content-Type-Options": "nosniff"},
        )
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


def _run_model_on_bytes(module: str, raw_bytes: bytes, file_kind: str) -> tuple[dict[str, Any], dict[str, float] | None, int | None, float]:
    """Validate input for the selected existing model and execute serialized inference."""
    import time
    import main as api_main
    import torch

    started = time.perf_counter()

    if module == "marine_debris":
        if file_kind != "image":
            raise HTTPException(422, "Marine debris YOLOv8x requires an RGB image (JPEG, PNG, or WEBP).")
        image = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        model = api_main.ensure_model_loaded("marine_debris")
        results = model.predict(image, conf=0.25, verbose=False)
        detections = []
        for res in results:
            for box in res.boxes:
                cid = int(box.cls.item())
                detections.append({"class_id": cid, "class_name": res.names[cid], "confidence": round(float(box.conf.item()), 4), "bbox": [round(float(x), 2) for x in box.xyxy[0].tolist()]})
        top_conf = max((d["confidence"] for d in detections), default=0.0)
        return {"detections": detections, "detection_count": len(detections)}, {"top_confidence": top_conf}, len(detections), round((time.perf_counter() - started) * 1000, 1)

    if module == "marine_animals":
        if file_kind != "image":
            raise HTTPException(422, "Marine animal YOLO11x requires an RGB underwater image.")
        image = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        model = api_main.ensure_model_loaded("marine_animals")
        results = model.predict(image, conf=0.25, verbose=False)
        detections = []
        for res in results:
            for box in res.boxes:
                cid = int(box.cls.item())
                conf = float(box.conf.item())
                detections.append({"class_id": cid, "class_name": str(res.names[cid]).strip(), "confidence": round(conf, 4), "bbox": [round(float(x), 2) for x in box.xyxy[0].tolist()], "accepted": conf >= 0.65})
        accepted = [d for d in detections if d["accepted"]]
        top_conf = max((d["confidence"] for d in accepted), default=0.0)
        return {"detections": detections, "detection_count": len(accepted), "raw_detection_count": len(detections), "abstain_below": 0.65}, {"top_confidence": top_conf}, len(accepted), round((time.perf_counter() - started) * 1000, 1)

    if module == "coral_bleaching":
        if file_kind != "image":
            raise HTTPException(422, "Coral bleaching BioCLIP requires an RGB coral image.")
        image = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        model = api_main.ensure_model_loaded("coral_bleaching")
        from models_impl.coral_bleaching_model import predict_bleaching

        result = predict_bleaching(model, api_main.BLEACHING_PREPROCESS, image, device=api_main.DEVICE)
        probs = result.get("probabilities") or {}
        return result, probs, None, round((time.perf_counter() - started) * 1000, 1)

    if module == "coral_reef":
        if file_kind != "image":
            raise HTTPException(422, "Coral reef SegFormer requires an RGB underwater image.")
        image = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        model = api_main.ensure_model_loaded("coral_reef")
        if api_main.CORAL_PROCESSOR is None:
            raise HTTPException(503, "Coral reef image processor not loaded.")
        inputs = {k: v.to(api_main.DEVICE) for k, v in api_main.CORAL_PROCESSOR(images=image, return_tensors="pt").items()}
        with torch.no_grad():
            outputs = model(**inputs)
        mask = api_main.CORAL_PROCESSOR.post_process_semantic_segmentation(outputs, target_sizes=[(image.height, image.width)])[0].cpu().numpy()
        class_ids, counts = np.unique(mask, return_counts=True)
        labels = model.config.id2label
        seg = sorted(
            [{"class_id": int(cid), "class_name": labels.get(int(cid), labels.get(str(int(cid)), f"Class {int(cid)}")), "pixel_count": int(cnt), "percentage": round(float(cnt / mask.size * 100), 4)} for cid, cnt in zip(class_ids, counts)],
            key=lambda x: x["percentage"],
            reverse=True,
        )
        return {"unique_predicted_classes": len(class_ids), "segmentation": seg[:25]}, None, None, round((time.perf_counter() - started) * 1000, 1)

    if module == "oil_spill":
        if file_kind != "geotiff":
            raise HTTPException(422, "Oil spill U-Net++ requires a 2-band Sentinel-1 GeoTIFF.")
        with MemoryFile(raw_bytes) as mf:
            with mf.open() as src:
                if src.count != 2:
                    raise HTTPException(422, f"Expected a 2-band Sentinel-1 GeoTIFF; got {src.count} band(s).")
                raw = src.read().astype(np.float32)
                nodata = src.nodata
        medians = []
        for band in raw:
            valid_b = np.isfinite(band) & (band != 0)
            if nodata is not None:
                valid_b &= band != nodata
            medians.append(float(np.median(band[valid_b])) if valid_b.any() else 0.0)
        raw = raw[np.argsort(medians)]
        model = api_main.ensure_model_loaded("oil_spill")
        pred, probs = api_main.oil_inference(raw, model)
        valid = np.all(np.isfinite(raw), axis=0) & np.any(raw != 0, axis=0)
        if nodata is not None:
            valid &= np.all(raw != nodata, axis=0)
        valid_n = int(valid.sum())
        oil_n = int(((pred == 2) & valid).sum())
        mean_prob = float(probs[2][valid].mean()) if valid_n else 0.0
        return {"predicted_oil_pixels": oil_n, "valid_pixels": valid_n, "predicted_oil_percent": round(oil_n / max(valid_n, 1) * 100, 4), "mean_oil_probability": round(mean_prob, 5)}, {"mean_oil_probability": round(mean_prob, 5)}, None, round((time.perf_counter() - started) * 1000, 1)

    if module == "hab":
        if file_kind != "geotiff":
            raise HTTPException(422, "HAB ResNet18 requires a 10-band 256×256 Sentinel-2 GeoTIFF.")
        with MemoryFile(raw_bytes) as mf:
            with mf.open() as src:
                if src.count != 10 or src.width != 256 or src.height != 256:
                    raise HTTPException(422, f"Expected a 10-band 256×256 GeoTIFF; got {src.count} band(s), {src.width}×{src.height}.")
                image_arr = src.read().astype(np.float32)
        model = api_main.ensure_model_loaded("hab")
        tensor = torch.from_numpy(np.nan_to_num(image_arr, nan=0.0) / 10000.0).unsqueeze(0).float().to(api_main.DEVICE)
        with torch.no_grad():
            probs = torch.softmax(model(tensor), dim=1)[0].cpu().numpy()
        hab_p, non_p = float(probs[1]), float(probs[0])
        return {"prediction": "HAB" if hab_p >= 0.5 else "NON-HAB", "hab_probability": round(hab_p, 5), "non_hab_probability": round(non_p, 5)}, {"hab_probability": round(hab_p, 5), "non_hab_probability": round(non_p, 5)}, None, round((time.perf_counter() - started) * 1000, 1)

    raise HTTPException(422, f"No automated AI inference model is implemented for module '{module}'.")


@router.post("/incidents/{incident_id}/attachments/{attachment_id}/analyze", status_code=201)
async def analyze_attachment(
    incident_id: str,
    attachment_id: str,
    module: str | None = Query(default=None),
    user: dict[str, Any] = Depends(current_user),
):
    try:
        incident = store.get("incidents", incident_id)
        if not incident or not _can_view_incident(incident, user):
            raise HTTPException(404, "Incident not found.")
        att = store.get("evidence_attachments", attachment_id)
        if not att or att.get("incident_id") != incident_id:
            raise HTTPException(404, "Attachment not found.")
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc

    selected_module = module or att.get("requested_module") or INCIDENT_CATEGORIES.get(incident.get("category", ""), {}).get("evidence_module")
    if not selected_module or selected_module not in MODEL_CHECKPOINT_LABELS:
        raise HTTPException(422, "This incident category has no bundled automated AI classifier. Evidence is stored for manual review.")

    file_path = (PORTAL_UPLOADS_DIR / incident_id / att["safe_filename"]).resolve()
    if not file_path.is_file():
        raise HTTPException(404, "Stored attachment file is missing on disk.")
    raw_bytes = file_path.read_bytes()

    try:
        prediction, confidence, detection_count, duration_ms = await run_in_threadpool(
            _run_model_on_bytes, selected_module, raw_bytes, att["file_kind"]
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Portal inference failed module=%s error=%s", selected_module, type(exc).__name__)
        raise HTTPException(503, f"Model '{selected_module}' inference unavailable: {type(exc).__name__}") from exc

    model_name, checkpoint_name, model_version = MODEL_CHECKPOINT_LABELS[selected_module]
    evidence_id = str(uuid.uuid4())
    now_iso = _now_iso()
    ev_input = EvidenceInput(
        evidence_id=evidence_id,
        module=selected_module,  # type: ignore[arg-type]
        model_name=model_name,
        model_version=model_version,
        checkpoint=checkpoint_name,
        prediction=prediction,
        confidence=confidence,
        detection_count=detection_count,
        image_reference=f"attachment:{attachment_id}",
        input_source=f"portal_upload:{att['sha256'][:16]}",
        validation_status="unverified",
        known_limitations=[MODULE_LIMITATIONS[selected_module]],
    )
    normalized = normalize_evidence(ev_input)
    normalized.update(
        {
            "id": evidence_id,
            "incident_id": incident_id,
            "attachment_id": attachment_id,
            "owner_user_id": incident.get("owner_user_id"),
            "inference_time_ms": duration_ms,
            "created_at": now_iso,
        }
    )
    try:
        store.save("model_evidence", normalized)
        ev_ids = list(incident.get("evidence_ids") or [])
        ev_ids.append(evidence_id)
        cats = sorted({*(incident.get("evidence_categories") or []), selected_module})
        incident["evidence_ids"] = ev_ids
        incident["evidence_categories"] = cats
        incident["evidence_count"] = len(ev_ids)
        incident["updated_at"] = now_iso
        store.save("incidents", incident)
        _audit("portal_ai_inference_completed", actor_user_id=user["id"], target_id=incident_id, module=selected_module, evidence_id=evidence_id, inference_time_ms=duration_ms)
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc
    return normalized


# ------------------------------------------------------------------
# GEMINI REPORT GENERATION, EDITING, VERSIONING & PDF
# ------------------------------------------------------------------


@router.post("/incidents/{incident_id}/generate-report", status_code=201)
async def generate_portal_report(
    incident_id: str,
    request: Request,
    user: dict[str, Any] = Depends(current_user),
):
    try:
        incident = store.get("incidents", incident_id)
        if not incident or not _can_view_incident(incident, user):
            raise HTTPException(404, "Incident not found.")
        raw_evidence = store.list_where("model_evidence", {"incident_id": incident_id}, limit=100)
        evidence = [EvidenceInput.model_validate({k: v for k, v in item.items() if k != "id"}) for item in raw_evidence]
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc

    request_id = getattr(request.state, "request_id", "-")
    try:
        narrative, provider_meta = await run_in_threadpool(
            generate_narrative, incident.get("description", ""), evidence, request_id=request_id
        )
    except ProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    report_id = str(uuid.uuid4())
    assessment = compose_assessment(None, narrative, evidence, incident_id=incident_id)
    now_iso = _now_iso()
    report = {
        **report_from_assessment(report_id, assessment),
        "provider": provider_meta,
        "incident_title": incident.get("title"),
        "incident_category": incident.get("category_label") or incident.get("category"),
        "human_review_status": "awaiting_human_review",
        "human_review_required": True,
        "ai_vs_field_note": "AI-generated narrative and model findings are strictly distinct from verified field observations.",
    }
    report["state"] = "review"
    document = {
        "id": report_id,
        "incident_id": incident_id,
        "owner_user_id": incident.get("owner_user_id"),
        "version": 1,
        "state": "review",
        "report": report,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    try:
        store.save("environmental_reports", document)
        store.save(
            "report_versions",
            {
                "id": f"{report_id}:1",
                "report_id": report_id,
                "version": 1,
                "report": report,
                "change_note": "Initial Gemini-assisted draft generated for human review",
                "created_at": now_iso,
                "created_by": user["id"],
            },
        )
        _audit("portal_report_generated", actor_user_id=user["id"], target_id=report_id, incident_id=incident_id, model=provider_meta.get("model"))
        if incident.get("owner_user_id"):
            _notify_user(
                incident["owner_user_id"],
                event_type="report_generated",
                title="AI draft report generated",
                message=f"A Gemini-assisted draft report ({report_id}) was generated for '{incident.get('title')}'. Human review is required before official submission.",
                incident_id=incident_id,
                report_id=report_id,
            )
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc
    return document


@router.get("/reports")
def list_portal_reports(user: dict[str, Any] = Depends(current_user)):
    try:
        owned_ids = {item["id"] for item in store.list_where("incidents", {"owner_user_id": user["id"]}, limit=500)}
        if not owned_ids:
            return {"reports": [], "count": 0}
        reports = [item for item in store.list("environmental_reports", limit=500) if item.get("incident_id") in owned_ids]
        return {"reports": reports, "count": len(reports)}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/reports/{report_id}")
def get_portal_report(report_id: str, user: dict[str, Any] = Depends(current_user)):
    try:
        doc = store.get("environmental_reports", report_id)
        if not doc:
            raise HTTPException(404, "Report not found.")
        incident = store.get("incidents", doc.get("incident_id", ""))
        if not incident or not _can_view_incident(incident, user):
            raise HTTPException(404, "Report not found.")
        return doc
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/reports/{report_id}/versions")
def get_portal_report_versions(report_id: str, user: dict[str, Any] = Depends(current_user)):
    try:
        doc = store.get("environmental_reports", report_id)
        if not doc:
            raise HTTPException(404, "Report not found.")
        incident = store.get("incidents", doc.get("incident_id", ""))
        if not incident or not _can_view_incident(incident, user):
            raise HTTPException(404, "Report not found.")
        versions = store.list_where("report_versions", {"report_id": report_id}, limit=100, sort_field="version", descending=True)
        return {"report_id": report_id, "versions": versions}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.put("/reports/{report_id}")
def edit_portal_report(report_id: str, payload: PortalReportEdit, user: dict[str, Any] = Depends(current_user)):
    try:
        doc = store.get("environmental_reports", report_id)
        if not doc:
            raise HTTPException(404, "Report not found.")
        incident = store.get("incidents", doc.get("incident_id", ""))
        if not incident or incident.get("owner_user_id") != user["id"]:
            raise HTTPException(404, "Report not found.")
        if doc.get("state") == "submitted":
            raise HTTPException(409, "Submitted reports cannot be edited.")
        invalid_keys = [k for k in payload.updates if k not in EDITABLE_REPORT_FIELDS]
        if invalid_keys:
            raise HTTPException(422, f"Unsupported editable fields: {', '.join(invalid_keys)}")
        report = doc["report"]
        for key, value in payload.updates.items():
            report[key] = value
        doc["version"] = int(doc.get("version", 1)) + 1
        report["version"] = doc["version"]
        if isinstance(report.get("identification"), dict):
            report["identification"]["version"] = doc["version"]
        report["state"] = "review"
        report["human_review_status"] = "awaiting_human_review"
        report["approval"] = None
        doc["state"] = "review"
        now_iso = _now_iso()
        doc["updated_at"] = now_iso
        store.save("environmental_reports", doc)
        store.save(
            "report_versions",
            {
                "id": f"{report_id}:{doc['version']}",
                "report_id": report_id,
                "version": doc["version"],
                "report": report,
                "change_note": payload.change_note.strip(),
                "created_at": now_iso,
                "created_by": user["id"],
            },
        )
        _audit("portal_report_edited", actor_user_id=user["id"], target_id=report_id, version=doc["version"])
        return doc
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/reports/{report_id}/review-confirm")
def confirm_portal_report_review(report_id: str, payload: HumanReviewConfirm, user: dict[str, Any] = Depends(current_user)):
    try:
        doc = store.get("environmental_reports", report_id)
        if not doc:
            raise HTTPException(404, "Report not found.")
        incident = store.get("incidents", doc.get("incident_id", ""))
        if not incident or incident.get("owner_user_id") != user["id"]:
            raise HTTPException(404, "Report not found.")
        now_iso = _now_iso()
        doc["state"] = "reviewed"
        doc["report"]["state"] = "reviewed"
        doc["report"]["human_review_status"] = "reviewed_by_owner"
        doc["report"]["approval"] = {"reviewed_at": now_iso, "reviewed_by": user["id"], "note": payload.note.strip()}
        doc["updated_at"] = now_iso
        store.save("environmental_reports", doc)
        _audit("portal_report_human_reviewed", actor_user_id=user["id"], target_id=report_id)
        return doc
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/reports/{report_id}/pdf")
def download_portal_report_pdf(report_id: str, user: dict[str, Any] = Depends(current_user)):
    if not re.fullmatch(r"[0-9a-f-]{36}", report_id):
        raise HTTPException(400, "Invalid report identifier.")
    try:
        doc = store.get("environmental_reports", report_id)
        if not doc:
            raise HTTPException(404, "Report not found.")
        incident = store.get("incidents", doc.get("incident_id", ""))
        if not incident or not _can_view_incident(incident, user):
            raise HTTPException(404, "Report not found.")
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc

    report = doc["report"]
    _validate_report_for_pdf(report)
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    pdf_path = (OUTPUTS_DIR / f"portal_report_{report_id}.pdf").resolve()
    if pdf_path.parent != OUTPUTS_DIR.resolve():
        raise HTTPException(400, "Invalid report path.")

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("PTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=16, leading=20, textColor=colors.HexColor("#12324a"), alignment=TA_LEFT)
    heading_style = ParagraphStyle("PHeading", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=colors.HexColor("#0f4c5c"), spaceBefore=6, spaceAfter=3)
    body_style = ParagraphStyle("PBody", parent=styles["BodyText"], fontName="Helvetica", fontSize=9, leading=13, spaceAfter=4)
    small_style = ParagraphStyle("PSmall", parent=styles["BodyText"], fontName="Helvetica", fontSize=7.5, leading=10, textColor=colors.HexColor("#1e293b"))

    story = [
        Paragraph("Environmental Incident Report", title_style),
        Paragraph(_safe_text(report.get("incident_title") or "Untitled environmental incident"), heading_style),
        Paragraph(
            f"Report ID: {_safe_text(report_id)} | Version: {_safe_text(doc.get('version', 1))} | State: {_safe_text(doc.get('state'))} | Review: {_safe_text(report.get('human_review_status', 'awaiting_human_review'))}",
            small_style,
        ),
        Spacer(1, 4 * mm),
    ]
    fields = [
        ("1. Report identification", report.get("identification")),
        ("2. Executive summary", report.get("executive_summary")),
        ("3. Incident classification", report.get("incident_classification")),
        ("4. Geographic information", report.get("geographic_information")),
        ("5. Observation details", report.get("observation_details")),
        ("6. AI model findings", report.get("ai_model_findings")),
        ("7. Supporting evidence", report.get("supporting_evidence")),
        ("8. Environmental significance", report.get("environmental_significance")),
        ("9. Confidence and uncertainty", report.get("confidence_and_uncertainty")),
        ("10. Recommended inspection", report.get("recommended_inspection")),
        ("11. Recommended corrective actions", report.get("recommended_corrective_actions")),
        ("12. Suggested responsible authority", report.get("suggested_responsible_authority")),
        ("13. Limitations and verification requirements", report.get("limitations_and_verification")),
        ("14. Evidence appendix", report.get("evidence_appendix")),
    ]
    for heading, value in fields:
        story.append(Paragraph(_safe_text(heading), heading_style))
        story.extend(_format_pdf_value(value, Paragraph, Spacer, Table, TableStyle, colors, body_style, small_style, mm))
        story.append(Spacer(1, 2 * mm))

    SimpleDocTemplate(str(pdf_path), pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm).build(story)
    return FileResponse(str(pdf_path), media_type="application/pdf", filename=f"environmental-report-{report_id}.pdf")


# ------------------------------------------------------------------
# IN-APP NOTIFICATIONS
# ------------------------------------------------------------------


@router.get("/notifications")
def list_notifications(limit: int = Query(default=50, ge=1, le=200), user: dict[str, Any] = Depends(current_user)):
    try:
        items = store.list_where("notifications", {"user_id": user["id"]}, limit=limit)
        unread = sum(1 for n in items if not n.get("read_at"))
        return {"notifications": items, "unread_count": unread, "count": len(items)}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: str, user: dict[str, Any] = Depends(current_user)):
    try:
        doc = store.get("notifications", notification_id)
        if not doc or doc.get("user_id") != user["id"]:
            raise HTTPException(404, "Notification not found.")
        if not doc.get("read_at"):
            doc["read_at"] = _now_iso()
            store.save("notifications", doc)
        return doc
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/notifications/read-all")
def mark_all_notifications_read(user: dict[str, Any] = Depends(current_user)):
    try:
        now_iso = _now_iso()
        updated = 0
        for doc in store.list_where("notifications", {"user_id": user["id"]}, limit=200):
            if not doc.get("read_at"):
                doc["read_at"] = now_iso
                store.save("notifications", doc)
                updated += 1
        return {"status": "ok", "updated": updated}
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


def ensure_portal_indexes() -> None:
    from storage import get_mongo_database

    db = get_mongo_database()
    db.incident_status_history.create_index([("incident_id", 1), ("created_at", -1)], name="inc_history_inc_created")
    db.evidence_attachments.create_index([("incident_id", 1), ("created_at", -1)], name="ev_attach_inc_created")
    db.evidence_attachments.create_index("owner_user_id", name="ev_attach_owner")
    db.notifications.create_index([("user_id", 1), ("created_at", -1)], name="notifications_user_created")
    db.environmental_reports.create_index("owner_user_id", name="reports_owner_user_id")
    db.environmental_reports.create_index("incident_id", name="reports_incident_id")
    db.report_versions.create_index([("report_id", 1), ("version", 1)], unique=True, name="report_versions_unique")
