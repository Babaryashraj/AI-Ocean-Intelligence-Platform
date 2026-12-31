"""Government Portal & Case Management APIs (Batch 3).

Provides jurisdiction-scoped dashboard metrics, case management, evidence verification,
official remarks, field actions taken, manual authority routing, and strict
organization/officer-level RBAC over the existing MongoDB-only identity store.

Public/researcher timeline synchronization: every authorized government status
transition, acknowledgement, assignment, evidence request, public remark, action
taken, and resolution/rejection writes to `incident_status_history` and emits an
in-app notification for the incident owner. Internal-only remarks remain hidden
from public/researcher callers.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from identity_router import (
    GOVERNMENT_ROLES,
    _incident_in_org_scope,
    current_user,
    require_roles,
)
from identity_service import store as identity_store, utcnow
from portal_router import (
    ALLOWED_TRANSITIONS,
    _append_history,
    _audit,
    _can_view_incident,
    _notify_user,
)
from storage import StorageUnavailable

router = APIRouter(prefix="/api/v1/government", tags=["Government Portal"])

# Module-level alias so tests can inject an isolated store cleanly.
store = identity_store


def _now_iso() -> str:
    return utcnow().isoformat()


def _db_error(_exc: Exception | None = None) -> HTTPException:
    return HTTPException(503, "Government portal storage is unavailable; no alternate database was used.")


def _require_verified_org(user: dict[str, Any]) -> dict[str, Any] | None:
    """Return the caller's verified organization dict, or None for platform_admin."""
    role = user.get("role")
    if role == "platform_admin":
        return None
    org_id = user.get("organization_id")
    if not org_id:
        raise HTTPException(403, "Verified organization membership is required.")
    org = store.get("organizations", org_id)
    if not org or org.get("verification_status") != "verified":
        raise HTTPException(403, "Verified organization membership is required.")
    return org


def _scoped_incidents_for_user(user: dict[str, Any], org: dict[str, Any] | None) -> list[dict[str, Any]]:
    role = user.get("role")
    all_incidents = store.list("incidents", limit=500)
    if role == "platform_admin":
        return all_incidents
    if not org:
        return []
    org_id = org["id"]
    if role == "government_admin":
        return [
            inc
            for inc in all_incidents
            if (inc.get("state") or "draft").lower() != "draft" and _incident_in_org_scope(org, inc)
        ]
    # government_officer, field_officer, resolution_verifier: strictly assigned cases in own org.
    return [
        inc
        for inc in all_incidents
        if inc.get("assigned_organization_id") == org_id
        and inc.get("assigned_user_id") == user["id"]
    ]


def _can_manage_incident(incident: dict[str, Any], user: dict[str, Any], org: dict[str, Any] | None) -> bool:
    role = user.get("role")
    if role == "platform_admin":
        return True
    if not org or org.get("verification_status") != "verified":
        return False
    if role == "government_admin":
        return _incident_in_org_scope(org, incident)
    return (
        role in GOVERNMENT_ROLES
        and incident.get("assigned_organization_id") == org["id"]
        and incident.get("assigned_user_id") == user["id"]
    )


def _format_location_key(incident: dict[str, Any]) -> str:
    loc = incident.get("location") or {}
    state = (loc.get("state") or "").strip()
    district = (loc.get("district") or "").strip()
    if district and state:
        return f"{district}, {state}"
    if state:
        return state
    if loc.get("latitude") is not None and loc.get("longitude") is not None:
        return f"{float(loc['latitude']):.2f}, {float(loc['longitude']):.2f}"
    return "Location unspecified"


class ManualRouteRequest(BaseModel):
    organization_id: str = Field(min_length=4, max_length=128)
    reason: str = Field(min_length=4, max_length=1000)


class AcknowledgeRequest(BaseModel):
    note: str = Field(default="Incident acknowledged for review.", max_length=1000)


class GovAssignRequest(BaseModel):
    officer_user_id: str = Field(min_length=4, max_length=128)
    note: str | None = Field(default=None, max_length=500)


class GovStatusUpdate(BaseModel):
    status: str
    comment: str = Field(default="", max_length=2000)
    evidence_refs: list[str] = Field(default_factory=list, max_length=30)


class PriorityUpdate(BaseModel):
    priority: Literal["low", "medium", "high", "critical"]
    reason: str = Field(min_length=4, max_length=500)


class EvidenceVerificationRequest(BaseModel):
    status: Literal["verified", "needs_review", "rejected"]
    note: str = Field(min_length=4, max_length=1000)


class OfficialRemarkRequest(BaseModel):
    remark: str = Field(min_length=4, max_length=2000)
    public_visible: bool = True


class ActionTakenRequest(BaseModel):
    summary: str = Field(min_length=8, max_length=2000)
    action_type: Literal[
        "field_inspection",
        "containment",
        "cleanup",
        "enforcement_notice",
        "monitoring",
        "agency_coordination",
        "other",
    ] = "field_inspection"
    performed_at: datetime | None = None
    evidence_refs: list[str] = Field(default_factory=list, max_length=30)
    advance_status: bool = True


class GovEvidenceRequest(BaseModel):
    message: str = Field(min_length=8, max_length=2000)


# ------------------------------------------------------------------
# DASHBOARD
# ------------------------------------------------------------------


@router.get("/dashboard")
def government_dashboard(
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    try:
        org = _require_verified_org(user)
        incidents = _scoped_incidents_for_user(user, org)
        counts = {
            "total_incoming": len(incidents),
            "pending_acknowledgement": 0,
            "assigned": 0,
            "active_investigations": 0,
            "action_taken": 0,
            "resolved": 0,
            "rejected": 0,
            "manual_routing_required": 0,
        }
        by_category: dict[str, int] = {}
        by_location: dict[str, int] = {}
        by_priority: dict[str, int] = {"low": 0, "medium": 0, "high": 0, "critical": 0, "unset": 0}
        inc_ids: list[str] = []

        for inc in incidents:
            inc_ids.append(inc["id"])
            state = (inc.get("state") or "submitted").lower()
            if state in {"submitted", "under_review"}:
                counts["pending_acknowledgement"] += 1
            elif state == "assigned":
                counts["assigned"] += 1
            elif state == "investigation":
                counts["active_investigations"] += 1
            elif state == "action_taken":
                counts["action_taken"] += 1
            elif state == "resolved":
                counts["resolved"] += 1
            elif state == "rejected":
                counts["rejected"] += 1
            if inc.get("routing_status") == "manual_routing_required" and not inc.get("assigned_organization_id"):
                counts["manual_routing_required"] += 1

            cat = inc.get("category") or "other_marine_incident"
            by_category[cat] = by_category.get(cat, 0) + 1
            loc_key = _format_location_key(inc)
            by_location[loc_key] = by_location.get(loc_key, 0) + 1
            prio = (inc.get("priority") or "unset").lower()
            by_priority[prio] = by_priority.get(prio, 0) + 1

        recent_activity: list[dict[str, Any]] = []
        for inc_id in inc_ids[:25]:
            recent_activity.extend(store.list_where("incident_status_history", {"incident_id": inc_id}, limit=5))
        recent_activity.sort(key=lambda e: str(e.get("created_at", "")), reverse=True)

        return {
            "counts": counts,
            "by_category": by_category,
            "by_location": by_location,
            "by_priority": by_priority,
            "recent_activity": recent_activity[:20],
            "organization": (
                {
                    "id": org["id"],
                    "department_name": org.get("department_name"),
                    "organization_type": org.get("organization_type"),
                    "state": org.get("state"),
                    "district": org.get("district"),
                    "pilot_label": bool(org.get("pilot_label", True)),
                    "has_geojson_jurisdiction": bool(org.get("jurisdiction")),
                    "jurisdiction_verified": bool(org.get("jurisdiction_verified", False)),
                    "jurisdiction": org.get("jurisdiction"),
                    "jurisdiction_source_note": org.get("jurisdiction_source_note"),
                }
                if org
                else None
            ),
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# INCIDENT QUEUE & CASE DETAIL
# ------------------------------------------------------------------


@router.get("/incidents")
def list_government_cases(
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    assigned: str | None = Query(default=None, pattern=r"^(me|assigned|unassigned|all)$"),
    routing_status: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    try:
        org = _require_verified_org(user)
        items = _scoped_incidents_for_user(user, org)

        if status:
            want_status = status.strip().lower()
            items = [inc for inc in items if (inc.get("state") or "").lower() == want_status]
        if category:
            want_cat = category.strip()
            items = [inc for inc in items if inc.get("category") == want_cat]
        if priority:
            want_prio = priority.strip().lower()
            items = [inc for inc in items if (inc.get("priority") or "").lower() == want_prio]
        if assigned == "me":
            items = [inc for inc in items if inc.get("assigned_user_id") == user["id"]]
        elif assigned == "assigned":
            items = [inc for inc in items if bool(inc.get("assigned_user_id"))]
        elif assigned == "unassigned":
            items = [inc for inc in items if not inc.get("assigned_user_id")]
        if routing_status:
            want_route = routing_status.strip().lower()
            items = [inc for inc in items if (inc.get("routing_status") or "").lower() == want_route]
        if q and q.strip():
            needle = q.strip().lower()
            items = [
                inc
                for inc in items
                if needle in str(inc.get("title", "")).lower()
                or needle in str(inc.get("description", "")).lower()
                or needle in str(inc.get("id", "")).lower()
                or needle in _format_location_key(inc).lower()
            ]

        return {"incidents": items, "count": len(items)}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/incidents/{incident_id}")
def get_government_case_detail(
    incident_id: str,
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    try:
        org = _require_verified_org(user)
        incident = store.get("incidents", incident_id)
        if not incident or not _can_manage_incident(incident, user, org):
            raise HTTPException(404, "Case not found in your authorized scope.")
        attachments = store.list_where("evidence_attachments", {"incident_id": incident_id}, limit=100)
        evidence = store.list_where("model_evidence", {"incident_id": incident_id}, limit=100)
        history = store.list_where("incident_status_history", {"incident_id": incident_id}, limit=200)
        history.sort(key=lambda e: str(e.get("created_at", "")), reverse=True)
        reports = store.list_where("environmental_reports", {"incident_id": incident_id}, limit=50)
        return {
            **incident,
            "attachments": attachments,
            "evidence": evidence,
            "history": history,
            "reports": reports,
            "allowed_next_statuses": sorted(ALLOWED_TRANSITIONS.get((incident.get("state") or "submitted").lower(), set())),
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# MANUAL ROUTING, ACKNOWLEDGEMENT, ASSIGNMENT & STATUS LIFECYCLE
# ------------------------------------------------------------------


@router.post("/incidents/{incident_id}/route")
def manually_route_incident(
    incident_id: str,
    payload: ManualRouteRequest,
    user: dict[str, Any] = Depends(require_roles("platform_admin")),
):
    """Manually route an incident to a verified organization when boundaries are unavailable."""
    try:
        incident = store.get("incidents", incident_id)
        if not incident:
            raise HTTPException(404, "Incident not found.")
        org = store.get("organizations", payload.organization_id)
        if not org or org.get("verification_status") != "verified":
            raise HTTPException(404, "Verified target organization not found.")
        now_iso = _now_iso()
        incident.update(
            {
                "assigned_organization_id": org["id"],
                "assigned_organization_name": org.get("department_name"),
                "routing_method": "manual_admin_routing",
                "routing_status": "routed",
                "routing_note": payload.reason.strip(),
                "routed_by": user["id"],
                "routed_at": now_iso,
                "updated_at": now_iso,
            }
        )
        store.save("incidents", incident)
        entry = _append_history(
            incident_id,
            new_status=incident.get("state", "submitted"),
            previous_status=incident.get("state"),
            actor=user,
            comment=f"Manually routed to {org.get('department_name')}: {payload.reason.strip()}",
        )
        _audit(
            "incident_manually_routed",
            actor_user_id=user["id"],
            target_id=incident_id,
            organization_id=org["id"],
            reason=payload.reason.strip(),
        )
        if incident.get("owner_user_id"):
            _notify_user(
                incident["owner_user_id"],
                event_type="incident_routed",
                title="Incident routed for review",
                message=f"Your incident '{incident.get('title')}' has been routed to {org.get('department_name')} (pilot account).",
                incident_id=incident_id,
            )
        return {"incident": incident, "history_entry": entry}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/incidents/{incident_id}/acknowledge")
def acknowledge_incident(
    incident_id: str,
    payload: AcknowledgeRequest,
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    try:
        org = _require_verified_org(user)
        incident = store.get("incidents", incident_id)
        if not incident or not _can_manage_incident(incident, user, org):
            raise HTTPException(404, "Case not found in your authorized scope.")
        current = (incident.get("state") or "submitted").lower()
        if current not in {"submitted", "under_review"}:
            raise HTTPException(409, f"Incident in status '{current}' cannot be acknowledged.")
        now_iso = _now_iso()
        incident.update(
            {
                "state": "acknowledged",
                "acknowledged_at": now_iso,
                "acknowledged_by": user["id"],
                "acknowledged_by_name": user.get("full_name"),
                "updated_at": now_iso,
            }
        )
        if org and not incident.get("assigned_organization_id"):
            incident["assigned_organization_id"] = org["id"]
            incident["assigned_organization_name"] = org.get("department_name")
        store.save("incidents", incident)
        note = payload.note.strip() or "Incident acknowledged for review."
        entry = _append_history(
            incident_id,
            new_status="acknowledged",
            previous_status=current,
            actor=user,
            comment=note,
        )
        _audit(
            "incident_acknowledged",
            actor_user_id=user["id"],
            target_id=incident_id,
            organization_id=org["id"] if org else incident.get("assigned_organization_id"),
            previous_status=current,
        )
        if incident.get("owner_user_id"):
            _notify_user(
                incident["owner_user_id"],
                event_type="government_acknowledged",
                title="Incident acknowledged",
                message=f"Your incident '{incident.get('title')}' has been acknowledged.\nNote: {note}",
                incident_id=incident_id,
            )
        return {"incident": incident, "history_entry": entry}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/incidents/{incident_id}/assign")
def assign_government_case(
    incident_id: str,
    payload: GovAssignRequest,
    user: dict[str, Any] = Depends(require_roles("government_admin", "platform_admin")),
):
    try:
        org = _require_verified_org(user)
        incident = store.get("incidents", incident_id)
        if not incident:
            raise HTTPException(404, "Incident not found.")
        officer = store.get("government_officers", payload.officer_user_id)
        target_user = store.get("users", payload.officer_user_id)
        if not officer or not target_user or target_user.get("status") != "active":
            raise HTTPException(404, "Active officer not found.")
        target_org_id = org["id"] if org else officer.get("organization_id")
        if officer.get("organization_id") != target_org_id:
            raise HTTPException(403, "Cannot assign to an officer outside your organization.")
        target_org = org or store.get("organizations", target_org_id)
        if not target_org or target_org.get("verification_status") != "verified":
            raise HTTPException(403, "Verified organization required.")
        if user.get("role") == "government_admin" and not _incident_in_org_scope(target_org, incident):
            raise HTTPException(403, "Incident is outside your organization's authorized scope.")
        now_iso = _now_iso()
        previous = (incident.get("state") or "submitted").lower()
        new_state = "assigned" if previous in {"submitted", "under_review", "acknowledged"} else previous
        note = payload.note.strip() if payload.note else None
        incident.update(
            {
                "assigned_organization_id": target_org["id"],
                "assigned_organization_name": target_org.get("department_name"),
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
        entry = _append_history(
            incident_id,
            new_status=new_state,
            previous_status=previous,
            actor=user,
            comment=note or f"Assigned to {target_user.get('full_name') or 'officer'} ({target_user.get('role')}).",
        )
        _audit(
            "incident_assigned",
            actor_user_id=user["id"],
            target_id=incident_id,
            organization_id=target_org["id"],
            assigned_user_id=payload.officer_user_id,
            status=new_state,
        )
        _notify_user(
            payload.officer_user_id,
            event_type="case_assigned_to_you",
            title="New case assigned",
            message=f"You have been assigned incident '{incident.get('title')}' ({incident_id}).",
            incident_id=incident_id,
        )
        if incident.get("owner_user_id"):
            _notify_user(
                incident["owner_user_id"],
                event_type="incident_assigned",
                title="Incident assigned to officer",
                message=f"Your incident '{incident.get('title')}' has been assigned to an officer for investigation.",
                incident_id=incident_id,
            )
        return {"incident": incident, "history_entry": entry}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/incidents/{incident_id}/status")
def update_government_case_status(
    incident_id: str,
    payload: GovStatusUpdate,
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    try:
        org = _require_verified_org(user)
        incident = store.get("incidents", incident_id)
        if not incident or not _can_manage_incident(incident, user, org):
            raise HTTPException(404, "Case not found in your authorized scope.")
        current = (incident.get("state") or "submitted").lower()
        target = payload.status.strip().lower()
        if target not in ALLOWED_TRANSITIONS.get(current, set()):
            raise HTTPException(409, f"Invalid status transition from '{current}' to '{target}'.")
        clean_comment = payload.comment.strip()
        if target in {"resolved", "rejected"} and len(clean_comment) < 4:
            raise HTTPException(422, f"A mandatory reason (minimum 4 characters) is required to mark a case '{target}'.")
        if target == "resolved" and user.get("role") not in {"resolution_verifier", "government_admin", "platform_admin"}:
            raise HTTPException(403, "Only a resolution verifier, organization admin, or platform admin can resolve a case.")
        now_iso = _now_iso()
        incident["state"] = target
        incident["updated_at"] = now_iso
        if target == "acknowledged":
            incident["acknowledged_at"] = now_iso
            incident["acknowledged_by"] = user["id"]
        elif target == "resolved":
            incident["resolved_at"] = now_iso
            incident["resolved_by"] = user["id"]
            incident["resolution_note"] = clean_comment
        elif target == "rejected":
            incident["rejected_at"] = now_iso
            incident["rejected_by"] = user["id"]
            incident["rejection_reason"] = clean_comment
        store.save("incidents", incident)
        entry = _append_history(
            incident_id,
            new_status=target,
            previous_status=current,
            actor=user,
            comment=clean_comment,
            evidence_refs=payload.evidence_refs,
        )
        _audit(
            "incident_status_transitioned",
            actor_user_id=user["id"],
            target_id=incident_id,
            organization_id=org["id"] if org else incident.get("assigned_organization_id"),
            previous_status=current,
            status=target,
        )
        if incident.get("owner_user_id"):
            ev_map = {
                "acknowledged": "government_acknowledged",
                "resolved": "incident_resolved",
                "rejected": "incident_rejected",
            }
            _notify_user(
                incident["owner_user_id"],
                event_type=ev_map.get(target, "status_changed"),
                title=f"Case status updated: {target.replace('_', ' ').title()}",
                message=f"Incident '{incident.get('title')}' moved from {current} to {target}."
                + (f"\nNote: {clean_comment}" if clean_comment else ""),
                incident_id=incident_id,
            )
        return {"incident": incident, "history_entry": entry}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/incidents/{incident_id}/priority")
def set_case_priority(
    incident_id: str,
    payload: PriorityUpdate,
    user: dict[str, Any] = Depends(require_roles("government_admin", "government_officer", "platform_admin")),
):
    try:
        org = _require_verified_org(user)
        incident = store.get("incidents", incident_id)
        if not incident or not _can_manage_incident(incident, user, org):
            raise HTTPException(404, "Case not found in your authorized scope.")
        previous = incident.get("priority")
        now_iso = _now_iso()
        incident.update(
            {
                "priority": payload.priority,
                "priority_reason": payload.reason.strip(),
                "priority_updated_by": user["id"],
                "priority_updated_at": now_iso,
                "updated_at": now_iso,
            }
        )
        store.save("incidents", incident)
        _audit(
            "incident_priority_updated",
            actor_user_id=user["id"],
            target_id=incident_id,
            organization_id=org["id"] if org else incident.get("assigned_organization_id"),
            previous_priority=previous,
            priority=payload.priority,
        )
        return {"incident_id": incident_id, "priority": payload.priority, "reason": payload.reason.strip()}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# EVIDENCE VERIFICATION, OFFICIAL REMARKS, FIELD ACTIONS & REQUESTS
# ------------------------------------------------------------------


@router.post("/incidents/{incident_id}/evidence/{attachment_id}/verify")
def verify_case_evidence(
    incident_id: str,
    attachment_id: str,
    payload: EvidenceVerificationRequest,
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    try:
        org = _require_verified_org(user)
        incident = store.get("incidents", incident_id)
        if not incident or not _can_manage_incident(incident, user, org):
            raise HTTPException(404, "Case not found in your authorized scope.")
        att = store.get("evidence_attachments", attachment_id)
        if not att or att.get("incident_id") != incident_id:
            raise HTTPException(404, "Evidence attachment not found on this case.")
        now_iso = _now_iso()
        att.update(
            {
                "verified": payload.status == "verified",
                "verification_status": payload.status,
                "verification_note": payload.note.strip(),
                "verified_by": user["id"],
                "verified_by_role": user.get("role"),
                "verified_at": now_iso,
            }
        )
        store.save("evidence_attachments", att)
        entry = _append_history(
            incident_id,
            new_status=incident.get("state", "under_review"),
            previous_status=incident.get("state"),
            actor=user,
            comment=f"Evidence '{att.get('original_filename_sanitized')}' marked {payload.status}: {payload.note.strip()}",
            evidence_refs=[attachment_id],
        )
        _audit(
            "evidence_verified",
            actor_user_id=user["id"],
            target_id=incident_id,
            attachment_id=attachment_id,
            verification_status=payload.status,
            organization_id=org["id"] if org else incident.get("assigned_organization_id"),
        )
        if incident.get("owner_user_id"):
            _notify_user(
                incident["owner_user_id"],
                event_type="evidence_verification_updated",
                title=f"Evidence {payload.status.replace('_', ' ')}",
                message=f"Evidence on '{incident.get('title')}' was marked '{payload.status}'.\nNote: {payload.note.strip()}",
                incident_id=incident_id,
            )
        return {"attachment": att, "history_entry": entry}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/incidents/{incident_id}/remarks")
def add_official_remark(
    incident_id: str,
    payload: OfficialRemarkRequest,
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    try:
        org = _require_verified_org(user)
        incident = store.get("incidents", incident_id)
        if not incident or not _can_manage_incident(incident, user, org):
            raise HTTPException(404, "Case not found in your authorized scope.")
        now_iso = _now_iso()
        remark_doc = {
            "id": str(uuid.uuid4()),
            "remark": payload.remark.strip(),
            "public_visible": bool(payload.public_visible),
            "actor_user_id": user["id"],
            "actor_name": user.get("full_name"),
            "actor_role": user.get("role"),
            "organization_id": org["id"] if org else None,
            "created_at": now_iso,
        }
        remarks = list(incident.get("official_remarks") or [])
        remarks.append(remark_doc)
        incident["official_remarks"] = remarks
        incident["updated_at"] = now_iso
        store.save("incidents", incident)
        history_entry = {
            "id": str(uuid.uuid4()),
            "incident_id": incident_id,
            "previous_status": incident.get("state"),
            "status": incident.get("state"),
            "actor_user_id": user["id"],
            "actor_role": user.get("role"),
            "organization_id": org["id"] if org else None,
            "comment": f"Official remark: {payload.remark.strip()}",
            "public_visible": bool(payload.public_visible),
            "evidence_refs": [],
            "created_at": now_iso,
        }
        store.save("incident_status_history", history_entry)
        _audit(
            "official_remark_added",
            actor_user_id=user["id"],
            target_id=incident_id,
            public_visible=bool(payload.public_visible),
            organization_id=org["id"] if org else incident.get("assigned_organization_id"),
        )
        if payload.public_visible and incident.get("owner_user_id"):
            _notify_user(
                incident["owner_user_id"],
                event_type="official_remark",
                title="Official update on your incident",
                message=f"An official remark was added to '{incident.get('title')}': {payload.remark.strip()}",
                incident_id=incident_id,
            )
        return {"remark": remark_doc, "history_entry": history_entry}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/incidents/{incident_id}/actions")
def record_action_taken(
    incident_id: str,
    payload: ActionTakenRequest,
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    try:
        org = _require_verified_org(user)
        incident = store.get("incidents", incident_id)
        if not incident or not _can_manage_incident(incident, user, org):
            raise HTTPException(404, "Case not found in your authorized scope.")
        now_iso = _now_iso()
        performed_at = payload.performed_at
        if performed_at is None:
            performed_iso = now_iso
        elif performed_at.tzinfo is None:
            performed_iso = performed_at.replace(tzinfo=timezone.utc).isoformat()
        else:
            performed_iso = performed_at.astimezone(timezone.utc).isoformat()
        action_doc = {
            "id": str(uuid.uuid4()),
            "action_type": payload.action_type,
            "summary": payload.summary.strip(),
            "performed_at": performed_iso,
            "evidence_refs": payload.evidence_refs,
            "actor_user_id": user["id"],
            "actor_name": user.get("full_name"),
            "actor_role": user.get("role"),
            "organization_id": org["id"] if org else None,
            "created_at": now_iso,
        }
        actions = list(incident.get("actions_taken") or [])
        actions.append(action_doc)
        incident["actions_taken"] = actions
        previous_state = (incident.get("state") or "assigned").lower()
        new_state = previous_state
        if payload.advance_status and previous_state in {"assigned", "investigation"}:
            new_state = "action_taken"
            incident["state"] = new_state
        incident["updated_at"] = now_iso
        store.save("incidents", incident)
        entry = _append_history(
            incident_id,
            new_status=new_state,
            previous_status=previous_state,
            actor=user,
            comment=f"Action taken ({payload.action_type.replace('_', ' ')}): {payload.summary.strip()}",
            evidence_refs=payload.evidence_refs,
        )
        _audit(
            "government_action_recorded",
            actor_user_id=user["id"],
            target_id=incident_id,
            action_type=payload.action_type,
            status=new_state,
            organization_id=org["id"] if org else incident.get("assigned_organization_id"),
        )
        if incident.get("owner_user_id"):
            _notify_user(
                incident["owner_user_id"],
                event_type="action_taken",
                title="Action taken on your incident",
                message=f"An action ({payload.action_type.replace('_', ' ')}) was recorded for '{incident.get('title')}': {payload.summary.strip()}",
                incident_id=incident_id,
            )
        return {"action": action_doc, "incident": incident, "history_entry": entry}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/incidents/{incident_id}/request-evidence")
def gov_request_additional_evidence(
    incident_id: str,
    payload: GovEvidenceRequest,
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    try:
        org = _require_verified_org(user)
        incident = store.get("incidents", incident_id)
        if not incident or not _can_manage_incident(incident, user, org):
            raise HTTPException(404, "Case not found in your authorized scope.")
        entry = _append_history(
            incident_id,
            new_status=incident.get("state", "under_review"),
            previous_status=incident.get("state"),
            actor=user,
            comment=f"Additional evidence requested: {payload.message.strip()}",
        )
        _audit(
            "additional_evidence_requested",
            actor_user_id=user["id"],
            target_id=incident_id,
            organization_id=org["id"] if org else incident.get("assigned_organization_id"),
        )
        if incident.get("owner_user_id"):
            _notify_user(
                incident["owner_user_id"],
                event_type="evidence_requested",
                title="Additional evidence requested",
                message=f"A reviewer requested additional evidence for '{incident.get('title')}': {payload.message.strip()}",
                incident_id=incident_id,
            )
        return {"status": "evidence_requested", "incident_id": incident_id, "history_entry": entry}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# ORGANIZATION-SCOPED AUDIT LOGS
# ------------------------------------------------------------------


@router.get("/audit-logs")
def government_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    user: dict[str, Any] = Depends(require_roles("government_admin", "platform_admin")),
):
    try:
        if user.get("role") == "platform_admin":
            items = store.list("audit_logs", limit=limit)
        else:
            org = _require_verified_org(user)
            items = store.list_where("audit_logs", {"organization_id": org["id"]}, limit=limit)
        return {"audit_logs": items, "count": len(items)}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


# ------------------------------------------------------------------
# SUBMISSION ADAPTERS, RESOLUTION REPORTS & NOTIFICATION RETRIES
# ------------------------------------------------------------------


@router.get("/submission-adapters")
def get_submission_adapters(
    _user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    from submission_adapters import list_submission_adapters

    return {"adapters": list_submission_adapters()}


@router.post("/incidents/{incident_id}/submission-package")
def prepare_submission_package(
    incident_id: str,
    adapter_id: str = Query(default="cpgrams_manual"),
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    from submission_adapters import build_assisted_submission_package

    try:
        org = _require_verified_org(user)
        incident = store.get("incidents", incident_id)
        if not incident or not _can_manage_incident(incident, user, org):
            raise HTTPException(404, "Case not found in your authorized scope.")
        attachments = store.list_where("evidence_attachments", {"incident_id": incident_id}, limit=100)
        evidence = store.list_where("model_evidence", {"incident_id": incident_id}, limit=100)
        reports = store.list_where("environmental_reports", {"incident_id": incident_id}, limit=50)
        pkg = build_assisted_submission_package(adapter_id, incident, attachments, reports, evidence)
        _audit(
            "assisted_submission_package_prepared",
            actor_user_id=user["id"],
            target_id=incident_id,
            adapter_id=adapter_id,
            organization_id=org["id"] if org else incident.get("assigned_organization_id"),
        )
        return pkg
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.get("/incidents/{incident_id}/resolution-report")
def get_resolution_report(
    incident_id: str,
    user: dict[str, Any] = Depends(require_roles(*(GOVERNMENT_ROLES | {"platform_admin"}))),
):
    try:
        org = _require_verified_org(user)
        incident = store.get("incidents", incident_id)
        if not incident or not _can_manage_incident(incident, user, org):
            raise HTTPException(404, "Case not found in your authorized scope.")
        attachments = store.list_where("evidence_attachments", {"incident_id": incident_id}, limit=100)
        evidence = store.list_where("model_evidence", {"incident_id": incident_id}, limit=100)
        history = store.list_where("incident_status_history", {"incident_id": incident_id}, limit=200)
        history.sort(key=lambda e: str(e.get("created_at", "")))
        return {
            "report_type": "official_resolution_summary",
            "generated_at": _now_iso(),
            "incident_id": incident_id,
            "title": incident.get("title"),
            "status": incident.get("state"),
            "priority": incident.get("priority"),
            "location": incident.get("location"),
            "assigned_organization_name": incident.get("assigned_organization_name"),
            "assigned_officer_name": incident.get("assigned_officer_name"),
            "resolution": {
                "resolved_at": incident.get("resolved_at"),
                "resolved_by": incident.get("resolved_by"),
                "resolution_note": incident.get("resolution_note"),
                "rejected_at": incident.get("rejected_at"),
                "rejection_reason": incident.get("rejection_reason"),
            },
            "ai_findings_disclosure": {
                "count": len(evidence),
                "note": "Unverified AI predictions remain distinct from official field findings.",
                "records": evidence,
            },
            "evidence_summary": {
                "total": len(attachments),
                "verified": sum(1 for a in attachments if a.get("verification_status") == "verified"),
                "field_inspection": sum(1 for a in attachments if a.get("evidence_role") in {"field_inspection", "before_evidence", "after_evidence"}),
                "items": attachments,
            },
            "actions_taken": incident.get("actions_taken") or [],
            "public_remarks": [r for r in (incident.get("official_remarks") or []) if r.get("public_visible", True) is not False],
            "timeline": history,
        }
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc


@router.post("/notifications/{notification_id}/retry")
def retry_notification_delivery(
    notification_id: str,
    user: dict[str, Any] = Depends(require_roles("government_admin", "platform_admin")),
):
    from identity_service import email_delivery_configured, send_email, send_email_safe

    try:
        notif = store.get("notifications", notification_id)
        if not notif:
            raise HTTPException(404, "Notification not found.")
        if user.get("role") == "government_admin" and notif.get("incident_id"):
            org = _require_verified_org(user)
            inc = store.get("incidents", notif["incident_id"])
            if not inc or not _can_manage_incident(inc, user, org):
                raise HTTPException(404, "Notification not found in your scope.")
        target_user = store.get("users", notif.get("user_id", ""))
        now_iso = _now_iso()
        attempts = int(notif.get("attempt_count", 1)) + 1
        notif["attempt_count"] = attempts
        notif["last_attempt_at"] = now_iso
        if not target_user or not target_user.get("email") or not email_delivery_configured():
            notif["email_delivery_status"] = "failed_not_configured"
            notif["last_error"] = "SMTP not configured or recipient unavailable."
        else:
            delivery_status = send_email_safe(
                send_email,
                target_user["email"],
                notif.get("title") or "AI Ocean Intelligence update",
                notif.get("message") or "",
            )
            notif["email_delivery_status"] = delivery_status
            notif["last_error"] = None if delivery_status == "sent" else delivery_status
        store.save("notifications", notif)
        _audit("notification_retry_attempted", actor_user_id=user["id"], target_id=notification_id, status=notif["email_delivery_status"])
        return {"notification": notif}
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise _db_error(exc) from exc

