"""Government submission provider adapters (assisted manual only where no public API exists).

This module deliberately refuses to claim automated official portal submission
when no documented, authorized government API adapter is available.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

SUBMISSION_ADAPTERS: list[dict[str, Any]] = [
    {
        "id": "cpgrams_manual",
        "name": "CPGRAMS (India Public Grievance Portal)",
        "jurisdiction": "India (Central / State referral)",
        "mode": "assisted_manual",
        "api_supported": False,
        "portal_url": "https://pgportal.gov.in/",
        "source_note": "Public browser form; no authorized open submission API documented. Human login, CAPTCHA, and confirmation required.",
        "required_checklist": [
            "Approved or human-reviewed environmental incident report",
            "Verified coordinates or explicit missing-location disclosure",
            "Original evidence attachments & SHA-256 manifest",
            "Jurisdiction verification by human submitter",
            "Actual acknowledgement registration number after external submission",
        ],
    },
    {
        "id": "cpcb_pwm_manual",
        "name": "CPCB Plastic Waste Management Grievance Portal",
        "jurisdiction": "India (Marine / Coastal Plastic Waste)",
        "mode": "assisted_manual",
        "api_supported": False,
        "portal_url": "https://cpcb.nic.in/",
        "source_note": "Assisted manual reference channel only; no programmatic submission API is integrated.",
        "required_checklist": [
            "Marine debris evidence images with date/location context",
            "Human-reviewed report PDF or structured summary",
            "Manual portal submission confirmation & reference ID",
        ],
    },
    {
        "id": "state_pcb_manual",
        "name": "State Pollution Control Board / Coastal Zone Authority (Manual)",
        "jurisdiction": "State / District (manual authority lookup required)",
        "mode": "assisted_manual",
        "api_supported": False,
        "portal_url": None,
        "source_note": "Verify the official State PCB / SCZMA portal URL manually for the incident district before external filing.",
        "required_checklist": [
            "Confirm responsible State PCB / SCZMA office",
            "Attach before/after or field inspection evidence where available",
            "Record acknowledgement number and follow-up date after external submission",
        ],
    },
]


def list_submission_adapters() -> list[dict[str, Any]]:
    return [dict(item) for item in SUBMISSION_ADAPTERS]


def get_submission_adapter(adapter_id: str) -> dict[str, Any] | None:
    for item in SUBMISSION_ADAPTERS:
        if item["id"] == adapter_id:
            return dict(item)
    return None


def build_assisted_submission_package(
    adapter_id: str,
    incident: dict[str, Any],
    attachments: list[dict[str, Any]],
    reports: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
) -> dict[str, Any]:
    adapter = get_submission_adapter(adapter_id)
    if not adapter:
        raise ValueError(f"Unknown submission adapter '{adapter_id}'.")
    return {
        "package_generated_at": datetime.now(timezone.utc).isoformat(),
        "adapter_id": adapter["id"],
        "mode": adapter["mode"],
        "adapter": adapter,
        "official_submission_performed": False,
        "submission_notice": (
            "PREPARED PACKAGE ONLY. No external government portal was contacted. "
            "Submit manually via the official portal and record only the real acknowledgement reference received."
        ),
        "incident": {
            "id": incident.get("id"),
            "title": incident.get("title"),
            "category": incident.get("category"),
            "state": incident.get("state"),
            "priority": incident.get("priority"),
            "description": incident.get("description"),
            "location": incident.get("location"),
            "assigned_organization_name": incident.get("assigned_organization_name"),
            "routing_status": incident.get("routing_status"),
            "resolution_note": incident.get("resolution_note"),
        },
        "evidence_manifest": [
            {
                "attachment_id": a.get("id"),
                "filename": a.get("original_filename_sanitized"),
                "evidence_role": a.get("evidence_role", "reporter_evidence"),
                "verification_status": a.get("verification_status", "unverified"),
                "sha256": a.get("sha256"),
                "size_bytes": a.get("size_bytes"),
            }
            for a in attachments
        ],
        "ai_findings_disclosure": {
            "record_count": len(evidence),
            "note": "AI model outputs are unverified predictions requiring independent human/field verification.",
        },
        "reports": [
            {
                "report_id": r.get("id"),
                "version": r.get("version"),
                "state": r.get("state"),
                "human_review_status": (r.get("report") or {}).get("human_review_status"),
            }
            for r in reports
        ],
    }
