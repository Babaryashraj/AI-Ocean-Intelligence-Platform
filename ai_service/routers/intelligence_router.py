"""Environmental evidence, incident reports, and government workflow foundation."""
from __future__ import annotations

import io
import json
import hmac
import logging
import math
import os
import re
import uuid
import zipfile
from datetime import datetime, timezone
from typing import Any, Protocol
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response

from config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    ILLEGAL_FISHING_MODULE_DIR,
    INTELLIGENCE_API_TOKEN,
    OUTPUTS_DIR,
    VESSEL_MODULE_DIR,
    has_env,
)
from gemini_service import ProviderError, generate_narrative, get_provider_state
from incident_service import (
    AUTHORITY_CATEGORIES,
    compose_assessment,
    normalize_evidence,
    report_from_assessment,
    validate_evidence_linkage,
)
from intelligence_schemas import (
    ApproveRequest,
    CaseStatusUpdateRequest,
    EvidenceInput,
    GovernmentCaseCreateRequest,
    IncidentCreate,
    ManualSubmissionRequest,
    ReportEdit,
)
from storage import DocumentStore, StorageUnavailable

logger = logging.getLogger("ai_ocean_intelligence.intelligence")
router = APIRouter(prefix="/api/v1", tags=["Environmental Intelligence & Reporting"])
store = DocumentStore()

AUTHORITY_DIRECTORY = [
    {
        "id": "india-cpgrams",
        "name": "CPGRAMS — Centralised Public Grievance Redress and Monitoring System",
        "country": "India",
        "category": "Central and State public grievance channel",
        "jurisdiction": (
            "Government organisation must be selected by the complainant on the official portal; "
            "no department is automatically assigned by this platform."
        ),
        "url": "https://pgportal.gov.in/",
        "submission_mode": "assisted_manual",
        "source_url": "https://pgportal.gov.in/",
        "source_checked_at": "2026-12-30",
        "responsibility_note": (
            "Official portal describes grievance lodging for public authorities and issues a "
            "trackable registration ID upon submission. No public submission API is configured."
        ),
    },
    {
        "id": "india-cpcb-pwm",
        "name": "CPCB Plastic Waste Management Grievance Form",
        "country": "India",
        "category": "Central pollution-control authority",
        "jurisdiction": (
            "Plastic waste / PWM grievance form; State/UT, District, and SPCB/PCC choices are "
            "selected by the complainant on the official form."
        ),
        "url": "https://pwm.cpcb.gov.in/grievance-form",
        "submission_mode": "assisted_manual",
        "source_url": "https://pwm.cpcb.gov.in/grievance-form",
        "source_checked_at": "2026-12-30",
        "responsibility_note": (
            "Official form collects State/UT, District, SPCB/PCC, location, and issue fields. "
            "This platform does not submit to it, bypass login/CAPTCHA, or infer jurisdiction."
        ),
    },
    {
        "id": "india-spcb-pcc-directory",
        "name": "State Pollution Control Board / Pollution Control Committee (select State/UT)",
        "country": "India",
        "category": "State/UT pollution-control authority",
        "jurisdiction": (
            "The competent State Board or Union Territory Committee depends on the incident location, "
            "subject, and applicable law. Select and confirm the current local authority before routing."
        ),
        "url": "https://cpcb.nic.in/openpdffile.php?id=UHVibGljYXRpb25GaWxlLzQ1NDNfMTcwOTAzODQ4OF9tZWRpYXBob3RvMTA1NjAucGRm",
        "submission_mode": "assisted_manual",
        "source_url": "https://cpcb.nic.in/openpdffile.php?id=UHVibGljYXRpb25GaWxlLzQ1NDNfMTcwOTAzODQ4OF9tZWRpYXBob3RvMTA1NjAucGRm",
        "source_checked_at": "2026-12-30",
        "responsibility_note": (
            "CPCB publishes a State/UT SPCB/PCC contact list. This directory entry is a jurisdiction "
            "selector, not a claim that a particular Board is responsible or a submission endpoint."
        ),
    },
    {
        "id": "india-coastal-zone-authority",
        "name": "Coastal Zone Management Authority (jurisdiction to verify)",
        "country": "India",
        "category": "Coastal and marine regulation",
        "jurisdiction": (
            "Coastal Zone Management Authorities operate under India's CRZ framework. Confirm the "
            "relevant State/UT and district authority and whether the issue falls within its remit."
        ),
        "url": "https://moef.gov.in/",
        "submission_mode": "assisted_manual",
        "source_url": "https://moef.gov.in/uploads/2024/01/INDIA_BUR-3.pdf",
        "source_checked_at": "2026-12-30",
        "responsibility_note": (
            "MoEFCC describes NCZMA and State/UT Coastal Zone Management Authorities under the CRZ "
            "framework. This service does not determine CRZ applicability or assign jurisdiction."
        ),
    },
    {
        "id": "india-coast-guard-marine-pollution",
        "name": "Indian Coast Guard (maritime safety / pollution response information)",
        "country": "India",
        "category": "Maritime enforcement and marine pollution response",
        "jurisdiction": (
            "For maritime safety and emergent pollution-response contexts, use current official Coast "
            "Guard contact guidance. This is not a general pollution-board grievance route."
        ),
        "url": "https://indiancoastguard.gov.in/",
        "submission_mode": "assisted_manual",
        "source_url": "https://indiancoastguard.gov.in/maritime-surveillance",
        "source_checked_at": "2026-12-30",
        "responsibility_note": (
            "The official maritime-surveillance page describes first response to emergent at-sea "
            "situations including oil spills. Confirm the current reporting channel and jurisdiction."
        ),
    },
    {
        "id": "india-department-fisheries",
        "name": "Department of Fisheries, Government of India (fisheries policy information)",
        "country": "India",
        "category": "Fisheries authority / policy coordination",
        "jurisdiction": (
            "The Department handles national fisheries policy and advises State/UT governments. "
            "State/UT fisheries departments implement many territorial-water programmes; confirm the local office."
        ),
        "url": "https://www.dof.gov.in/",
        "submission_mode": "assisted_manual",
        "source_url": "https://www.dof.gov.in/static/uploads/2025/08/7a98a2be0206e748ca17b9819ddfc38d.pdf",
        "source_checked_at": "2026-12-30",
        "responsibility_note": (
            "Official Department materials describe national policy and State/UT fisheries roles. "
            "This is not an environmental-violation determination or direct grievance API."
        ),
    },
]

EDITABLE_REPORT_FIELDS = {
    "executive_summary",
    "incident_classification",
    "environmental_significance",
    "confidence_and_uncertainty",
    "recommended_inspection",
    "recommended_corrective_actions",
}

ACTIVE_CASE_EXCLUDED_STATUSES = {"closed", "rejected"}
RESOLVED_CASE_STATUSES = {"resolved_awaiting_verification", "closed"}
SUBMITTED_OR_LATER_STATUSES = {
    "submitted",
    "acknowledgement_received",
    "received",
    "under_investigation",
    "under_review",
    "department_response_received",
    "action_in_progress",
    "action_pending",
    "resolved_awaiting_verification",
    "closed",
}

DEFAULT_CHECKLIST_KEYS = (
    "report_approved",
    "evidence_reviewed",
    "jurisdiction_verified",
    "portal_opened_manually",
    "acknowledgement_received",
)


class SubmissionAdapter(Protocol):
    """Provider-neutral submission contract. No government API adapter is configured."""

    def submit(self, report: dict[str, Any], authority: dict[str, Any], idempotency_key: str) -> dict[str, Any]: ...


class HumanAssistedSubmissionAdapter:
    def portal_url(self, authority: dict[str, Any]) -> str:
        if authority.get("submission_mode") != "assisted_manual":
            raise ValueError("Authority does not have a manual submission route")
        return str(authority["url"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _storage_call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except StorageUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _validate_incident_linkage(payload: IncidentCreate) -> None:
    linked, issues = validate_evidence_linkage(payload.evidence)
    if not linked:
        raise HTTPException(
            status_code=422,
            detail={
                "message": (
                    "Evidence sources cannot be grouped as one incident without a verified "
                    "geographic and temporal relationship."
                ),
                "issues": issues,
            },
        )
    if len(payload.evidence) > 1 and not payload.linkage_attestation:
        raise HTTPException(
            status_code=422,
            detail="Multiple evidence records require a user-supplied explanation of their shared incident context.",
        )


def _require_authorized_action(authorization: str | None = Header(default=None)) -> str:
    expected = os.environ.get("INTELLIGENCE_API_TOKEN", INTELLIGENCE_API_TOKEN).strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Protected report actions are disabled: set INTELLIGENCE_API_TOKEN on the backend.",
        )
    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=401,
            detail="A valid bearer action token is required for this protected report action.",
        )
    return "authorized"


def _find_authority(authority_id: str) -> dict[str, Any] | None:
    for item in AUTHORITY_DIRECTORY:
        if item["id"] == authority_id:
            return item
    try:
        return store.get("authority_directory", authority_id)
    except StorageUnavailable:
        return None


def _append_case_history(
    case_id: str,
    new_status: str,
    previous_status: str | None,
    source: str,
    note: str = "",
    department_response: str | None = None,
    resolution_evidence: str | None = None,
    verified_by_human: bool = False,
) -> dict[str, Any]:
    entry = {
        "id": f"{case_id}:{uuid.uuid4().hex}",
        "case_id": case_id,
        "previous_status": previous_status,
        "status": new_status,
        "source": source,
        "note": note,
        "department_response": department_response,
        "resolution_evidence": resolution_evidence,
        "verified_by_human": verified_by_human,
        "at": _now(),
        "created_at": _now(),
    }
    _storage_call(store.save, "case_status_history", entry)
    return entry


def _complete_manual_record(document: dict[str, Any], authority: dict[str, Any], attempt: dict[str, Any]) -> dict[str, Any]:
    report_id = document["id"]
    existing_case = _storage_call(store.get, "government_cases", report_id)
    previous_status = existing_case.get("status") if existing_case else None
    now = _now()
    case = {
        **(existing_case or {}),
        "id": report_id,
        "report_id": report_id,
        "incident_id": document.get("incident_id"),
        "incident_title": document.get("report", {}).get("incident_title"),
        "authority_id": authority["id"],
        "authority_name": authority["name"],
        "official_portal_url": authority.get("url"),
        "submission_mode": "assisted_manual",
        "acknowledgement_reference": attempt["acknowledgement_reference"],
        "submitted_at": attempt["submitted_at"],
        "follow_up_date": attempt.get("follow_up_date") or (existing_case or {}).get("follow_up_date"),
        "status": "acknowledgement_received",
        "status_source": "user_recorded_official_acknowledgement",
        "external_request_made_by_platform": False,
        "checklist": {
            "report_approved": True,
            "evidence_reviewed": True,
            "jurisdiction_verified": True,
            "portal_opened_manually": True,
            "acknowledgement_received": True,
        },
        "created_at": (existing_case or {}).get("created_at") or attempt["submitted_at"],
        "updated_at": now,
    }
    _storage_call(store.save, "government_cases", case)
    _append_case_history(
        case_id=report_id,
        new_status="acknowledgement_received",
        previous_status=previous_status,
        source="user_recorded_official_acknowledgement",
        note=attempt.get("submission_note") or f"User recorded official acknowledgement {attempt['acknowledgement_reference']}.",
    )
    document["state"] = "submitted"
    document["report"]["state"] = "submitted"
    document["updated_at"] = now
    _storage_call(store.save, "environmental_reports", document)
    return {
        "case": case,
        "submission_attempt": attempt,
        "notice": "The platform recorded a user-supplied acknowledgement; it did not contact the government authority.",
    }


def _incident_evidence(incident: dict[str, Any]) -> list[EvidenceInput]:
    values = []
    for evidence_id in incident.get("evidence_ids", []):
        saved = _storage_call(store.get, "model_evidence", evidence_id)
        if saved:
            values.append(EvidenceInput.model_validate(saved))
    return values


def _validate_report_for_pdf(report: dict[str, Any]) -> None:
    sections = (
        "identification",
        "executive_summary",
        "incident_classification",
        "geographic_information",
        "observation_details",
        "ai_model_findings",
        "supporting_evidence",
        "environmental_significance",
        "confidence_and_uncertainty",
        "recommended_inspection",
        "recommended_corrective_actions",
        "suggested_responsible_authority",
        "limitations_and_verification",
        "evidence_appendix",
    )
    missing = [key for key in sections if key not in report]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Report is missing required sections: {', '.join(missing)}",
        )


def _safe_text(value: Any) -> str:
    return xml_escape(str(value if value is not None else "Not provided"))


def _format_pdf_value(value: Any, Paragraph, Spacer, Table, TableStyle, colors, body_style, small_style, mm):
    """Render report section values cleanly in ReportLab without raw unescaped XML."""
    elements = []
    if value is None:
        elements.append(Paragraph("<i>Not provided / missing — human verification required.</i>", body_style))
        return elements
    if isinstance(value, str):
        html = _safe_text(value).replace("\n", "<br/>")
        elements.append(Paragraph(html or "<i>Empty</i>", body_style))
        return elements
    if isinstance(value, (int, float, bool)):
        elements.append(Paragraph(_safe_text(value), body_style))
        return elements
    if isinstance(value, list):
        if not value:
            elements.append(Paragraph("<i>No entries supplied.</i>", body_style))
            return elements
        if all(isinstance(item, (str, int, float, bool)) or item is None for item in value):
            for item in value:
                elements.append(Paragraph(f"&bull; {_safe_text(item)}", body_style))
            return elements
        for idx, item in enumerate(value, 1):
            pretty = json.dumps(item, ensure_ascii=False, indent=2)
            html = _safe_text(pretty).replace("\n", "<br/>").replace("  ", "&nbsp;&nbsp;")
            elements.append(Paragraph(f"<b>Record {idx}</b>", body_style))
            elements.append(Paragraph(html, small_style))
            elements.append(Spacer(1, 2 * mm))
        return elements
    if isinstance(value, dict):
        if not value:
            elements.append(Paragraph("<i>No fields supplied.</i>", body_style))
            return elements
        rows = []
        for k, v in value.items():
            key_str = _safe_text(str(k).replace("_", " ").title())
            if isinstance(v, (dict, list)):
                val_str = json.dumps(v, ensure_ascii=False, indent=2)
                val_html = _safe_text(val_str).replace("\n", "<br/>").replace("  ", "&nbsp;&nbsp;")
            elif v is None:
                val_html = "<i>null (not supplied)</i>"
            else:
                val_html = _safe_text(v).replace("\n", "<br/>")
            rows.append([Paragraph(f"<b>{key_str}</b>", small_style), Paragraph(val_html, small_style)])
        table = Table(rows, colWidths=[48 * mm, 126 * mm], repeatRows=0)
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        elements.append(table)
        return elements
    elements.append(Paragraph(_safe_text(json.dumps(value, ensure_ascii=False)), small_style))
    return elements


def _json_array_length(path, key: str | None = None) -> int | None:
    try:
        if not path.is_file():
            return None
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if key:
            items = data.get(key)
            return len(items) if isinstance(items, list) else None
        return len(data) if isinstance(data, list) else None
    except Exception:
        return None


@router.get("/intelligence/health")
def intelligence_health():
    configured = bool(os.environ.get("GEMINI_API_KEY", GEMINI_API_KEY).strip())
    token_configured = bool(os.environ.get("INTELLIGENCE_API_TOKEN", INTELLIGENCE_API_TOKEN).strip())
    mongo_configured = bool(os.environ.get("MONGODB_URI", "").strip())
    provider_state = get_provider_state()

    if not configured:
        overall_status = "gemini_key_missing"
    elif provider_state["status"] == "auth_failed":
        overall_status = "provider_auth_failed"
    elif provider_state["status"] == "temporarily_unavailable":
        overall_status = "provider_temporarily_unavailable"
    elif provider_state["status"] == "reachable":
        overall_status = "provider_reachable"
    else:
        overall_status = "configured"

    return {
        "status": overall_status,
        "provider": "google-gemini",
        "model": os.environ.get("GEMINI_MODEL", GEMINI_MODEL),
        "api_key_configured": configured,
        "action_token_configured": token_configured,
        "mongodb_configured": mongo_configured,
        "provider_status": provider_state["status"],
        "provider_reachable": provider_state["reachable"],
        "last_provider_check_at": provider_state["last_checked_at"],
        "last_provider_success_at": provider_state["last_success_at"],
        "last_provider_error": provider_state["last_error"],
        "storage_backend": store.backend,
        "automatic_submission": "unavailable_no_authorized_api",
    }


@router.get("/intelligence/modules")
def intelligence_modules():
    from main import MODEL_DETAILS, STATUS

    vessel_snapshot_exists = (VESSEL_MODULE_DIR / "gfw_activity_snapshot.json").is_file()
    gfw_configured = has_env("GFW_API_TOKEN")
    imd_configured = has_env("IMD_JWT_TOKEN") and has_env("IMD_API_KEY")

    descriptors = [
        (
            "marine_debris",
            "Marine Debris",
            "YOLOv8x FathomNet Trash Detector",
            STATUS.get("marine_debris", "not_loaded"),
            "Zero detections are not proof of absence.",
        ),
        (
            "oil_spill",
            "Oil Spill",
            "U-Net++ EfficientNet-B0",
            STATUS.get("oil_spill", "not_loaded"),
            "Not a confirmed spill.",
        ),
        (
            "hab",
            "Harmful Algal Bloom",
            "AMFITRITE Sentinel-2 ResNet18",
            STATUS.get("hab", "not_loaded"),
            "Patch classification; not bloom segmentation.",
        ),
        (
            "coral_reef",
            "Coral Reef Segmentation",
            "SegFormer MiT-B5 CoralscapesV2",
            STATUS.get("coral_reef", "not_loaded"),
            "Requires validation.",
        ),
        (
            "coral_bleaching",
            "Coral Bleaching",
            "BioCLIP 2.5 ViT-H/14 + ReefNet LoRA",
            STATUS.get("coral_bleaching", "not_loaded"),
            "Binary bleaching classification only.",
        ),
        (
            "marine_animals",
            "Marine Animal Detection",
            "FathomNet MBARI YOLO11x (29 benthic classes)",
            STATUS.get("marine_animals", "not_loaded"),
            "29 deep-sea benthic classes; no sea turtles or marine mammals.",
        ),
        (
            "vessel_monitoring",
            "Vessel Monitoring",
            "Global Fishing Watch history / saved snapshots",
            "configured" if gfw_configured else ("snapshot_available" if vessel_snapshot_exists else "credentials_required"),
            "May be historical; not live AIS.",
        ),
        (
            "illegal_fishing",
            "Illegal Fishing Risk",
            "Preliminary rule-based screening",
            "available",
            "Not proof of illegal activity.",
        ),
        (
            "weather",
            "Cyclone and Weather",
            "IMD integration and warning-color screening",
            "configured" if imd_configured else "credentials_required",
            "Verify with current official IMD bulletins.",
        ),
    ]
    return {
        "modules": [
            {
                "module": key,
                "name": name,
                "model": model,
                "status": mod_status,
                "checkpoint": MODEL_DETAILS.get(key, {}).get("checkpoint"),
                "device": MODEL_DETAILS.get(key, {}).get("device"),
                "limitations": limitation,
            }
            for key, name, model, mod_status, limitation in descriptors
        ]
    }


@router.get("/dashboard/summary")
def dashboard_summary():
    """Return honest operational metrics from real backend state and MongoDB."""
    from main import DEVICE, STATUS

    core_keys = ("marine_debris", "oil_spill", "hab", "coral_reef")
    ext_keys = ("coral_bleaching", "marine_animals")
    vessel_snapshot_count = _json_array_length(VESSEL_MODULE_DIR / "gfw_activity_snapshot.json", key="records")
    illegal_fishing_count = _json_array_length(ILLEGAL_FISHING_MODULE_DIR / "final_fishing_assessment.json")
    imd_configured = has_env("IMD_JWT_TOKEN") and has_env("IMD_API_KEY")
    gfw_configured = has_env("GFW_API_TOKEN")
    gemini_configured = bool(os.environ.get("GEMINI_API_KEY", GEMINI_API_KEY).strip())
    provider_state = get_provider_state()

    storage_info: dict[str, Any] = {
        "backend": store.backend,
        "configured": bool(os.environ.get("MONGODB_URI", "").strip()),
        "connected": False,
        "error": None,
    }
    counts: dict[str, Any] = {
        "total_incidents": None,
        "open_incidents": None,
        "incidents_by_category": None,
        "generated_reports": None,
        "pending_approvals": None,
        "government_submissions": None,
        "active_cases": None,
        "resolved_cases": None,
        "illegal_fishing_saved_assessments": None,
    }
    try:
        incidents = store.list("incidents", limit=500)
        reports = store.list("environmental_reports", limit=500)
        cases = store.list("government_cases", limit=500)
        storage_info["connected"] = True
        if store.backend == "mongodb":
            from storage import get_mongo_database

            database = get_mongo_database()
            incident_collection = database["incidents"]
            report_collection = database["environmental_reports"]
            case_collection = database["government_cases"]
            counts["total_incidents"] = int(incident_collection.count_documents({}))
            counts["generated_reports"] = int(report_collection.count_documents({}))
            counts["pending_approvals"] = int(report_collection.count_documents(
                {"state": {"$in": ["draft", "review", "awaiting_human_review"]}}
            ))
            # An internal case status cannot prove a portal submission.
            counts["government_submissions"] = int(case_collection.count_documents(
                {"acknowledgement_reference": {"$exists": True, "$nin": [None, ""]}}
            ))
            counts["active_cases"] = int(case_collection.count_documents(
                {"status": {"$nin": list(ACTIVE_CASE_EXCLUDED_STATUSES)}}
            ))
            counts["resolved_cases"] = int(case_collection.count_documents(
                {"status": {"$in": list(RESOLVED_CASE_STATUSES)}}
            ))
            counts["incidents_by_category"] = {
                str(item["_id"]): int(item["count"])
                for item in incident_collection.aggregate([
                    {"$unwind": {"path": "$evidence_categories", "preserveNullAndEmptyArrays": True}},
                    {"$group": {"_id": {"$ifNull": ["$evidence_categories", "uncategorized_legacy"]},
                                "count": {"$sum": 1}}},
                ])
            }
            counts["illegal_fishing_saved_assessments"] = int(
                database["illegal_fishing_assessments"].count_documents({})
            )
        else:
            counts["total_incidents"] = len(incidents)
            counts["generated_reports"] = len(reports)
            counts["pending_approvals"] = sum(
                1 for doc in reports if doc.get("state") in ("draft", "review", "awaiting_human_review")
            )
            counts["government_submissions"] = sum(1 for c in cases if c.get("acknowledgement_reference"))
            counts["active_cases"] = sum(1 for c in cases if c.get("status") not in ACTIVE_CASE_EXCLUDED_STATUSES)
            counts["resolved_cases"] = sum(1 for c in cases if c.get("status") in RESOLVED_CASE_STATUSES)
            category_counts: dict[str, int] = {}
            for incident in incidents:
                categories = incident.get("evidence_categories") or ["uncategorized_legacy"]
                for category in set(categories):
                    category_counts[str(category)] = category_counts.get(str(category), 0) + 1
            counts["incidents_by_category"] = category_counts
        counts["open_incidents"] = counts["total_incidents"]
    except Exception as exc:
        storage_info["error"] = f"{type(exc).__name__}: {str(exc)[:180]}"

    return {
        "checked_at": _now(),
        "device": DEVICE,
        "models": {
            "status_map": STATUS,
            "core_loaded": sum(1 for k in core_keys if STATUS.get(k) == "loaded"),
            "core_expected": len(core_keys),
            "extended_loaded": sum(1 for k in ext_keys if STATUS.get(k) == "loaded"),
            "extended_expected": len(ext_keys),
            "all_loaded": sum(1 for k in (*core_keys, *ext_keys) if STATUS.get(k) == "loaded"),
            "all_expected": len(core_keys) + len(ext_keys),
        },
        "storage": storage_info,
        "gemini": {
            "api_key_configured": gemini_configured,
            "model": os.environ.get("GEMINI_MODEL", GEMINI_MODEL),
            "provider_status": provider_state["status"],
            "provider_reachable": provider_state["reachable"],
        },
        "counts": counts,
        "snapshots": {
            "vessels_snapshot_records": vessel_snapshot_count,
            "gfw_live_configured": gfw_configured,
            "illegal_fishing_snapshot_records": illegal_fishing_count,
        },
        "weather": {
            "credentials_configured": imd_configured,
            "status": "configured" if imd_configured else "credentials_required",
            "note": (
                "IMD credentials configured."
                if imd_configured
                else "IMD_JWT_TOKEN / IMD_API_KEY not configured on backend; live weather unavailable."
            ),
        },
        "module_feeds": {
            "marine_debris": {
                "model_status": STATUS.get("marine_debris", "not_loaded"),
                "persistent_records": None,
                "mode": "on_demand_inference",
            },
            "oil_spill": {
                "model_status": STATUS.get("oil_spill", "not_loaded"),
                "persistent_records": None,
                "mode": "on_demand_inference",
            },
            "hab": {
                "model_status": STATUS.get("hab", "not_loaded"),
                "persistent_records": None,
                "mode": "on_demand_inference",
            },
            "coral_reef": {
                "model_status": STATUS.get("coral_reef", "not_loaded"),
                "persistent_records": None,
                "mode": "on_demand_inference",
            },
            "coral_bleaching": {
                "model_status": STATUS.get("coral_bleaching", "not_loaded"),
                "persistent_records": None,
                "mode": "on_demand_inference",
            },
            "marine_animals": {
                "model_status": STATUS.get("marine_animals", "not_loaded"),
                "persistent_records": None,
                "mode": "on_demand_inference",
            },
        },
    }


@router.post("/intelligence/assess")
async def assess_intelligence(
    payload: IncidentCreate,
    request: Request,
    _: str = Depends(_require_authorized_action),
):
    _validate_incident_linkage(payload)
    request_id = getattr(request.state, "request_id", "-")
    try:
        narrative, provider_meta = await run_in_threadpool(
            generate_narrative, payload.description, payload.evidence, request_id=request_id
        )
    except ProviderError as exc:
        logger.warning("request_id=%s provider=google-gemini assessment_error=%s", request_id, str(exc))
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    result = compose_assessment(None, narrative, payload.evidence)
    return {
        **result.model_dump(mode="json"),
        "provider_details": provider_meta,
        "storage_backend": store.backend,
        "review_notice": "Gemini output is a draft interpretation; verify every claim against source evidence.",
    }


@router.post("/incidents", status_code=201)
def create_incident(payload: IncidentCreate):
    _validate_incident_linkage(payload)
    if payload.location and payload.location.crs != "EPSG:4326":
        raise HTTPException(status_code=422, detail="Incident GeoJSON location requires a known EPSG:4326 coordinate reference system.")
    incident_id = str(uuid.uuid4())
    evidence_ids = []
    for item in payload.evidence:
        normalized = normalize_evidence(item)
        evidence_id = normalized["evidence_id"]
        normalized.update({"incident_id": incident_id, "created_at": _now()})
        _storage_call(store.save, "model_evidence", {"id": evidence_id, **normalized})
        evidence_ids.append(evidence_id)
    now = _now()
    document = {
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
            if payload.location else None
        ),
        "location_geojson": (
            {"type": "Point", "coordinates": [payload.location.longitude, payload.location.latitude]}
            if payload.location else None
        ),
        "location_source": payload.location.location_source if payload.location else None,
        "location_visibility": payload.location.visibility if payload.location else "restricted",
        "location_missing": payload.location is None,
        "linkage_attestation": payload.linkage_attestation,
        "linkage_attestation_status": (
            "user_supplied_unverified"
            if payload.linkage_attestation
            else "not_needed_single_or_no_evidence"
        ),
        "created_at": now,
        "updated_at": now,
        "validation_status": "needs_review",
    }
    _storage_call(store.save, "incidents", document)
    _storage_call(
        store.save,
        "audit_logs",
        {
            "id": str(uuid.uuid4()),
            "event": "incident_created",
            "incident_id": incident_id,
            "at": now,
            "evidence_count": len(evidence_ids),
        },
    )
    return document


@router.get("/incidents/nearby")
def find_nearby_incidents(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    radius_km: float = Query(default=25, gt=0, le=500),
    limit: int = Query(default=100, ge=1, le=200),
):
    """Return incident candidates with explicit GeoJSON locations within a radius."""
    geometry = {"type": "Point", "coordinates": [longitude, latitude]}
    try:
        if store.backend == "mongodb":
            from storage import get_mongo_database

            documents = list(
                get_mongo_database()["incidents"].find(
                    {"location_visibility": "public",
                     "$or": [{"owner_user_id": {"$exists": False}}, {"ownership_visibility": "public"}],
                     "location_geojson": {"$near": {"$geometry": geometry,
                                                        "$maxDistance": radius_km * 1000}}},
                    {"_id": 0},
                ).limit(limit)
            )
        else:
            def distance_km(point: dict[str, Any]) -> float | None:
                geo = point.get("location_geojson")
                coords = geo.get("coordinates") if isinstance(geo, dict) else None
                if not isinstance(coords, list) or len(coords) != 2:
                    return None
                lon2, lat2 = float(coords[0]), float(coords[1])
                lat1_rad, lat2_rad = math.radians(latitude), math.radians(lat2)
                dlat, dlon = lat2_rad - lat1_rad, math.radians(lon2 - longitude)
                a = math.sin(dlat / 2) ** 2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2
                return 6371.0088 * 2 * math.asin(min(1, math.sqrt(a)))

            found = []
            for document in store.list("incidents", limit=500):
                if document.get("location_visibility") != "public" or (document.get("owner_user_id") and document.get("ownership_visibility") != "public"):
                    continue
                distance = distance_km(document)
                if distance is not None and distance <= radius_km:
                    found.append((distance, document))
            found.sort(key=lambda pair: pair[0])
            documents = [document for _, document in found[:limit]]
    except Exception as exc:
        logger.warning("Nearby incident query failed (%s).", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Location search is unavailable.") from exc

    features = []
    for document in documents:
        geo = document.get("location_geojson")
        if not isinstance(geo, dict) or geo.get("type") != "Point":
            continue
        features.append({
            "type": "Feature",
            "geometry": geo,
            "properties": {
                "incident_id": document.get("id"),
                "title": document.get("title"),
                "state": document.get("state"),
                "categories": document.get("evidence_categories", []),
                "location_source": document.get("location_source"),
                "location_verification_status": (document.get("location") or {}).get("verification_status"),
                "created_at": document.get("created_at"),
            },
        })
    return {"type": "FeatureCollection", "features": features,
            "search": {"latitude": latitude, "longitude": longitude,
                       "radius_km": radius_km, "count": len(features)}}


@router.get("/incidents")
def list_incidents(limit: int = 100):
    documents = _storage_call(store.list, "incidents", limit)
    public_documents = []
    for document in documents:
        if document.get("owner_user_id") and document.get("ownership_visibility") != "public":
            continue
        if document.get("location_visibility") != "public":
            document = {
                **document,
                "location": None,
                "location_geojson": None,
                "location_source": None,
                "location_redacted": True,
            }
        public_documents.append(document)
    return {
        "incidents": public_documents,
        "storage_backend": store.backend,
    }


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: str, _: str = Depends(_require_authorized_action)):
    incident = _storage_call(store.get, "incidents", incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return {**incident, "evidence": _incident_evidence(incident)}


@router.post("/incidents/{incident_id}/generate-report", status_code=201)
async def generate_report(
    incident_id: str,
    request: Request,
    _: str = Depends(_require_authorized_action),
):
    incident = _storage_call(store.get, "incidents", incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    evidence = _incident_evidence(incident)
    request_id = getattr(request.state, "request_id", "-")
    try:
        narrative, provider_meta = await run_in_threadpool(
            generate_narrative, incident.get("description", ""), evidence, request_id=request_id
        )
    except ProviderError as exc:
        logger.warning(
            "request_id=%s incident_id=%s provider=google-gemini report_error=%s",
            request_id,
            incident_id,
            str(exc),
        )
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    report_id = str(uuid.uuid4())
    assessment = compose_assessment(None, narrative, evidence, incident_id=incident_id)
    now = _now()
    report = {
        **report_from_assessment(report_id, assessment),
        "provider": provider_meta,
        "incident_title": incident.get("title"),
        "evidence_linkage": {
            "user_attestation": incident.get("linkage_attestation"),
            "status": incident.get("linkage_attestation_status"),
        },
        "description_source": "user supplied; treated as unverified context",
    }
    report["state"] = "review"
    document = {
        "id": report_id,
        "incident_id": incident_id,
        "version": 1,
        "state": "review",
        "report": report,
        "created_at": now,
        "updated_at": now,
    }
    _storage_call(store.save, "environmental_reports", document)
    _storage_call(
        store.save,
        "report_versions",
        {
            "id": f"{report_id}:1",
            "report_id": report_id,
            "version": 1,
            "report": report,
            "change_note": "Initial Gemini-assisted draft generated for human review",
            "created_at": now,
        },
    )
    _storage_call(
        store.save,
        "audit_logs",
        {
            "id": str(uuid.uuid4()),
            "event": "report_generated",
            "report_id": report_id,
            "incident_id": incident_id,
            "at": now,
            "provider": provider_meta["provider"],
            "model": provider_meta["model"],
        },
    )
    return document


@router.get("/reports")
def list_reports(limit: int = 100, _: str = Depends(_require_authorized_action)):
    docs = _storage_call(store.list, "environmental_reports", limit)
    summaries = [
        {
            "id": doc.get("id"),
            "incident_id": doc.get("incident_id"),
            "incident_title": (doc.get("report") or {}).get("incident_title") or "Untitled environmental report",
            "version": doc.get("version", 1),
            "state": doc.get("state", "review"),
            "model": ((doc.get("report") or {}).get("provider") or {}).get("model"),
            "location_missing": ((doc.get("report") or {}).get("observation_details") or {}).get("location_missing"),
            "evidence_count": len((doc.get("report") or {}).get("evidence_appendix") or []),
            "created_at": doc.get("created_at"),
            "updated_at": doc.get("updated_at"),
        }
        for doc in docs
    ]
    return {"reports": summaries, "storage_backend": store.backend}


@router.get("/reports/{report_id}")
def get_report(report_id: str, _: str = Depends(_require_authorized_action)):
    document = _storage_call(store.get, "environmental_reports", report_id)
    if not document:
        raise HTTPException(status_code=404, detail="Report not found")
    return document


@router.get("/reports/{report_id}/versions")
def get_report_versions(report_id: str, _: str = Depends(_require_authorized_action)):
    document = _storage_call(store.get, "environmental_reports", report_id)
    if not document:
        raise HTTPException(status_code=404, detail="Report not found")
    versions = _storage_call(
        store.list_where,
        "report_versions",
        {"report_id": report_id},
        limit=100,
        sort_field="version",
        descending=True,
    )
    return {"report_id": report_id, "versions": versions}


@router.put("/reports/{report_id}")
def edit_report(report_id: str, payload: ReportEdit, _: str = Depends(_require_authorized_action)):
    document = _storage_call(store.get, "environmental_reports", report_id)
    if not document:
        raise HTTPException(status_code=404, detail="Report not found")
    report = document["report"]
    for key, value in payload.updates.items():
        if isinstance(value, str) and len(value) > 10000:
            raise HTTPException(status_code=422, detail=f"{key} is too long")
        if isinstance(value, list) and (
            len(value) > 30 or any(not isinstance(item, str) or len(item) > 2000 for item in value)
        ):
            raise HTTPException(status_code=422, detail=f"{key} must be a short list of text")
        report[key] = value
    document["version"] += 1
    report["version"] = document["version"]
    if isinstance(report.get("identification"), dict):
        report["identification"]["version"] = document["version"]
    report["state"] = "review"
    report["approval"] = None
    document["state"] = "review"
    now = _now()
    document["updated_at"] = now
    _storage_call(store.save, "environmental_reports", document)
    _storage_call(
        store.save,
        "report_versions",
        {
            "id": f"{report_id}:{document['version']}",
            "report_id": report_id,
            "version": document["version"],
            "report": report,
            "change_note": payload.change_note,
            "created_at": now,
        },
    )
    _storage_call(
        store.save,
        "audit_logs",
        {
            "id": str(uuid.uuid4()),
            "event": "report_edited",
            "report_id": report_id,
            "version": document["version"],
            "at": now,
        },
    )
    return document


@router.get("/reports/{report_id}/pdf")
def download_report_pdf(report_id: str, _: str = Depends(_require_authorized_action)):
    if not re.fullmatch(r"[0-9a-f-]{36}", report_id):
        raise HTTPException(status_code=400, detail="Invalid report identifier")
    document = _storage_call(store.get, "environmental_reports", report_id)
    if not document:
        raise HTTPException(status_code=404, detail="Report not found")
    report = document["report"]
    _validate_report_for_pdf(report)
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="PDF dependency is unavailable; install reportlab from requirements.txt",
        ) from exc

    path = (OUTPUTS_DIR / f"environmental_report_{report_id}.pdf").resolve()
    if path.parent != OUTPUTS_DIR.resolve():
        raise HTTPException(status_code=400, detail="Invalid report path")

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "GovTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=21,
        textColor=colors.HexColor("#12324a"),
        alignment=TA_LEFT,
    )
    incident_subtitle_style = ParagraphStyle(
        "IncidentSubtitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#334155"),
        alignment=TA_LEFT,
        spaceAfter=6,
    )
    heading_style = ParagraphStyle(
        "GovHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#0f4c5c"),
        spaceBefore=6,
        spaceAfter=3,
    )
    body_style = ParagraphStyle(
        "GovBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        spaceAfter=4,
    )
    small_style = ParagraphStyle(
        "GovSmall",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#1e293b"),
    )

    incident_title = report.get("incident_title") or "Untitled environmental observation"
    geographic_information = report.get("geographic_information")
    if not geographic_information:
        geographic_information = {
            "Location": "Not provided",
            "Coordinates": "Not provided",
            "Coordinate reference system": "Not provided",
            "Verification": "Field verification required",
        }
    story = [
        Paragraph("Environmental Incident Report", title_style),
        Paragraph(_safe_text(incident_title), incident_subtitle_style),
        Paragraph(
            "<b>Draft for human review</b> — AI-generated narrative and unverified model evidence are clearly identified below. "
            "Field verification is required. Do not treat unverified AI predictions as confirmed environmental violations.",
            body_style,
        ),
        Paragraph(
            f"Report ID: {_safe_text(report_id)} | Version: {_safe_text(document['version'])} | "
            f"State: {_safe_text(document['state'])} | Generated: {_safe_text(document.get('updated_at') or document.get('created_at'))}",
            small_style,
        ),
        Spacer(1, 5 * mm),
    ]

    fields = [
        ("1. Report identification", report.get("identification")),
        ("2. Executive summary", report.get("executive_summary")),
        ("3. Incident classification", report.get("incident_classification")),
        ("4. Geographic information", geographic_information),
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
        story.extend(
            _format_pdf_value(
                value, Paragraph, Spacer, Table, TableStyle, colors, body_style, small_style, mm
            )
        )
        story.append(Spacer(1, 2.5 * mm))

    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Environmental Incident Report {report_id}",
        author="AI Ocean Intelligence Platform",
    )
    doc.build(story)
    return FileResponse(path, media_type="application/pdf", filename=f"environmental-report-{report_id}.pdf")


@router.get("/reports/{report_id}/evidence-package")
def download_report_evidence_package(
    report_id: str,
    _: str = Depends(_require_authorized_action),
):
    """Download a protected, deterministic ZIP of the report and its evidence manifest."""
    if not re.fullmatch(r"[0-9a-f-]{36}", report_id):
        raise HTTPException(status_code=400, detail="Invalid report identifier")
    document = _storage_call(store.get, "environmental_reports", report_id)
    if not document:
        raise HTTPException(status_code=404, detail="Report not found")
    report = document.get("report") or {}
    evidence = report.get("evidence_appendix") or []
    manifest = {
        "report_id": report_id,
        "incident_id": document.get("incident_id"),
        "report_version": document.get("version"),
        "report_state": document.get("state"),
        "evidence_count": len(evidence) if isinstance(evidence, list) else None,
        "evidence": evidence,
        "source_media_notice": (
            "Evidence references and model output metadata are included. Binary source images or "
            "other files are included only when they were explicitly uploaded and stored by the platform; "
            "this package does not resolve arbitrary filesystem paths from evidence references."
        ),
        "generated_at": _now(),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "environmental-report.json",
            json.dumps(document, ensure_ascii=False, indent=2),
        )
        archive.writestr(
            "evidence-manifest.json",
            json.dumps(manifest, ensure_ascii=False, indent=2),
        )
        archive.writestr(
            "README.txt",
            "TESTING / SUPPORTING EVIDENCE PACKAGE\n"
            "Contains the saved structured environmental report and its evidence appendix.\n"
            "Model outputs remain predictions unless independently field verified.\n"
            "Location and coordinates are not supplied when absent in the source evidence.\n"
            "No government submission was performed by generating this package.\n",
        )
    filename = f"environmental-evidence-{report_id}.zip"
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/reports/{report_id}/approve")
def approve_report(
    report_id: str,
    payload: ApproveRequest,
    _: str = Depends(_require_authorized_action),
):
    document = _storage_call(store.get, "environmental_reports", report_id)
    if not document:
        raise HTTPException(status_code=404, detail="Report not found")
    if document["state"] == "submitted":
        raise HTTPException(status_code=409, detail="Submitted reports cannot be re-approved")
    now = _now()
    approval = {
        "approved_at": now,
        "note": payload.approval_note,
        "mechanism": "authorized human action",
    }
    document["state"] = "approved"
    document["report"]["state"] = "approved"
    document["report"]["approval"] = approval
    document["updated_at"] = now
    _storage_call(store.save, "environmental_reports", document)
    _storage_call(
        store.save,
        "audit_logs",
        {
            "id": str(uuid.uuid4()),
            "event": "report_approved",
            "report_id": report_id,
            "at": now,
            "note": payload.approval_note,
        },
    )
    return document


@router.get("/authorities")
def list_authorities(category: str | None = None):
    authorities = list(AUTHORITY_DIRECTORY)
    if category:
        authorities = [
            item for item in authorities if category.casefold() in item["category"].casefold()
        ]
    return {
        "authorities": authorities,
        "country_scope": "India",
        "routing_categories": sorted({v for values in AUTHORITY_CATEGORIES.values() for v in values}),
        "notice": (
            "Authority categories are suggestions only. Confirm the competent authority and "
            "jurisdiction manually before submission. No undocumented government API is used."
        ),
        "automatic_api_available": False,
    }


@router.post("/government-cases", status_code=201)
def create_government_case(
    payload: GovernmentCaseCreateRequest,
    _: str = Depends(_require_authorized_action),
):
    """Prepare or track a pre-submission government case linked to an incident and report."""
    document = _storage_call(store.get, "environmental_reports", payload.report_id)
    if not document:
        raise HTTPException(status_code=404, detail="Report not found")
    authority = _find_authority(payload.authority_id)
    if not authority:
        raise HTTPException(status_code=404, detail="Authority not found in the maintained directory")
    existing = _storage_call(store.get, "government_cases", payload.report_id)
    if existing and existing.get("acknowledgement_reference"):
        raise HTTPException(status_code=409, detail="An acknowledgement-backed case already exists for this report")
    if payload.status in ("approved", "ready_for_submission") and document.get("state") not in ("approved", "submitted"):
        raise HTTPException(
            status_code=409,
            detail="Report must be human-approved before marking the case approved or ready_for_submission.",
        )

    now = _now()
    previous_status = existing.get("status") if existing else None
    checklist = {key: bool(payload.checklist.get(key, False)) for key in DEFAULT_CHECKLIST_KEYS}
    checklist["report_approved"] = document.get("state") in ("approved", "submitted")
    checklist["acknowledgement_received"] = False

    case = {
        **(existing or {}),
        "id": payload.report_id,
        "report_id": payload.report_id,
        "incident_id": document.get("incident_id"),
        "incident_title": (document.get("report") or {}).get("incident_title"),
        "authority_id": authority["id"],
        "authority_name": authority["name"],
        "official_portal_url": authority.get("url"),
        "submission_mode": "assisted_manual",
        "acknowledgement_reference": None,
        "status": payload.status,
        "status_source": "human_workflow_record",
        "follow_up_date": payload.follow_up_date.isoformat() if payload.follow_up_date else None,
        "checklist": checklist,
        "external_request_made_by_platform": False,
        "created_at": (existing or {}).get("created_at") or now,
        "updated_at": now,
    }
    _storage_call(store.save, "government_cases", case)
    _append_case_history(
        case_id=payload.report_id,
        new_status=payload.status,
        previous_status=previous_status,
        source="human_workflow_record",
        note=payload.note or "Pre-submission case record saved (no submission made).",
    )
    _storage_call(
        store.save,
        "audit_logs",
        {
            "id": str(uuid.uuid4()),
            "event": "government_case_prepared",
            "case_id": payload.report_id,
            "status": payload.status,
            "at": now,
        },
    )
    return case


@router.post("/reports/{report_id}/submit-manual")
def record_manual_submission(
    report_id: str,
    payload: ManualSubmissionRequest,
    _: str = Depends(_require_authorized_action),
):
    if not payload.human_confirmed_submission:
        raise HTTPException(
            status_code=422,
            detail=(
                "Confirm that the report was submitted manually and that this acknowledgement "
                "reference was actually issued by the selected official channel."
            ),
        )
    document = _storage_call(store.get, "environmental_reports", report_id)
    if not document:
        raise HTTPException(status_code=404, detail="Report not found")
    prior = _storage_call(store.get, "submission_attempts", payload.idempotency_key)
    if prior:
        if prior.get("report_id") != report_id:
            raise HTTPException(
                status_code=409,
                detail="Idempotency key is already associated with another report",
            )
        if (
            prior.get("authority_id") != payload.authority_id
            or prior.get("acknowledgement_reference") != payload.acknowledgement_reference
        ):
            raise HTTPException(
                status_code=409,
                detail="Idempotency key was already used with different submission details",
            )
        authority = _find_authority(prior["authority_id"])
        if not authority:
            raise HTTPException(
                status_code=503,
                detail="Authority record for the stored attempt is unavailable",
            )
        existing_case = _storage_call(store.get, "government_cases", report_id)
        if document["state"] != "submitted" or not existing_case or not existing_case.get("acknowledgement_reference"):
            return _complete_manual_record(document, authority, prior)
        return {
            "case": existing_case,
            "submission_attempt": prior,
            "notice": "The existing user-supplied acknowledgement record was returned; no new submission was made.",
        }
    if document["state"] != "approved":
        raise HTTPException(
            status_code=409,
            detail="Only a human-approved report can be recorded as submitted",
        )
    authority = _find_authority(payload.authority_id)
    if not authority:
        raise HTTPException(status_code=404, detail="Authority not found in the maintained directory")
    existing_case = _storage_call(store.get, "government_cases", report_id)
    if existing_case and existing_case.get("acknowledgement_reference"):
        raise HTTPException(status_code=409, detail="A submission acknowledgement is already recorded for this report")
    # This endpoint records an acknowledgement the user actually received. It never submits to a portal.
    attempt = {
        "id": payload.idempotency_key,
        "report_id": report_id,
        "authority_id": authority["id"],
        "submission_mode": "human_assisted",
        "status": "acknowledgement_recorded",
        "submitted_at": payload.submitted_at.isoformat(),
        "acknowledgement_reference": payload.acknowledgement_reference,
        "follow_up_date": payload.follow_up_date.isoformat() if payload.follow_up_date else None,
        "submission_note": payload.submission_note,
        "recorded_at": _now(),
        "external_request_made_by_platform": False,
    }
    _storage_call(store.save, "submission_attempts", attempt)
    result = _complete_manual_record(document, authority, attempt)
    _storage_call(
        store.save,
        "audit_logs",
        {
            "id": str(uuid.uuid4()),
            "event": "manual_submission_recorded",
            "report_id": report_id,
            "authority_id": authority["id"],
            "at": _now(),
        },
    )
    return result


@router.get("/government-cases")
def list_government_cases(limit: int = 100, _: str = Depends(_require_authorized_action)):
    return {"cases": _storage_call(store.list, "government_cases", limit)}


@router.get("/government-cases/{case_id}")
def get_government_case(case_id: str, _: str = Depends(_require_authorized_action)):
    case = _storage_call(store.get, "government_cases", case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Government case not found")
    history = _storage_call(
        store.list_where,
        "case_status_history",
        {"case_id": case_id},
        limit=200,
        sort_field="at",
        descending=True,
    )
    return {**case, "history": history}


@router.get("/government-cases/{case_id}/history")
def get_government_case_history(case_id: str, _: str = Depends(_require_authorized_action)):
    case = _storage_call(store.get, "government_cases", case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Government case not found")
    history = _storage_call(
        store.list_where,
        "case_status_history",
        {"case_id": case_id},
        limit=200,
        sort_field="at",
        descending=True,
    )
    return {"case_id": case_id, "history": history}


@router.post("/government-cases/{case_id}/status")
def update_case_status(
    case_id: str,
    payload: CaseStatusUpdateRequest,
    _: str = Depends(_require_authorized_action),
):
    case = _storage_call(store.get, "government_cases", case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Government case not found")

    if payload.status in ("submitted", "acknowledgement_received", "received") and not case.get("acknowledgement_reference"):
        raise HTTPException(
            status_code=422,
            detail="Cannot set submitted or acknowledgement_received status without an actual acknowledgement reference recorded via submit-manual.",
        )

    if payload.status == "closed":
        has_evidence = bool((payload.resolution_evidence or case.get("resolution_evidence") or "").strip())
        has_verification = bool((payload.verification_note or "").strip())
        if not payload.verified_by_human or (not has_evidence and not has_verification):
            raise HTTPException(
                status_code=422,
                detail="Closing a case requires verified_by_human=true and either resolution_evidence or a verification_note.",
            )

    previous_status = case.get("status")
    now = _now()
    case["status"] = payload.status
    case["status_source"] = "human_entered_verified" if payload.verified_by_human else "human_entered_unverified"
    if payload.department_response is not None and payload.department_response.strip():
        case["department_response"] = payload.department_response.strip()
        comms = list(case.get("department_communications") or [])
        comms.append({"at": now, "message": payload.department_response.strip()})
        case["department_communications"] = comms
    if payload.follow_up_date is not None:
        case["follow_up_date"] = payload.follow_up_date.isoformat()
    if payload.resolution_evidence is not None and payload.resolution_evidence.strip():
        case["resolution_evidence"] = payload.resolution_evidence.strip()
    if payload.verification_note is not None and payload.verification_note.strip():
        case["verification_note"] = payload.verification_note.strip()
    case["updated_at"] = now

    _storage_call(store.save, "government_cases", case)
    history_entry = _append_case_history(
        case_id=case_id,
        new_status=payload.status,
        previous_status=previous_status,
        source=case["status_source"],
        note=payload.note,
        department_response=payload.department_response.strip() if payload.department_response else None,
        resolution_evidence=payload.resolution_evidence.strip() if payload.resolution_evidence else None,
        verified_by_human=payload.verified_by_human,
    )
    _storage_call(
        store.save,
        "audit_logs",
        {
            "id": str(uuid.uuid4()),
            "event": "case_status_updated",
            "case_id": case_id,
            "previous_status": previous_status,
            "status": payload.status,
            "at": now,
        },
    )
    return {**case, "latest_history_entry": history_entry}
