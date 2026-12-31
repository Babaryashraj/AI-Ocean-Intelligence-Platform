"""Deterministic evidence normalization and incident fact assembly."""
from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import Any

from intelligence_schemas import EvidenceInput, IncidentAssessment, IncidentCreate, NarrativeOutput

MODULE_NAMES = {
    "marine_debris": "Marine Debris", "oil_spill": "Oil Spill", "hab": "Harmful Algal Bloom",
    "coral_reef": "Coral Reef Segmentation", "coral_bleaching": "Coral Bleaching",
    "marine_animals": "Marine Animal Detection", "vessel_monitoring": "Vessel Monitoring",
    "illegal_fishing": "Illegal Fishing Risk Screening", "weather": "Cyclone and Weather",
}
MODULE_LIMITATIONS = {
    "marine_debris": "Detection is model-dependent; zero detections do not prove debris absence.",
    "oil_spill": "Segmentation is a screening result, not a confirmed spill.",
    "hab": "Patch classification is not bloom-boundary segmentation and needs field validation.",
    "coral_reef": "Benthic segmentation requires image and field validation.",
    "coral_bleaching": "Binary hard-coral bleaching classification is not a disease diagnosis.",
    "marine_animals": "The detector covers 29 deep-sea benthic supercategories, not all marine wildlife.",
    "vessel_monitoring": "Available workspace data may be historical snapshots, not live AIS.",
    "illegal_fishing": "Risk-screening indicators are not proof of illegal activity.",
    "weather": "Forecast and warning interpretation requires verification against current official bulletins.",
}
AUTHORITY_CATEGORIES = {
    "marine_debris": ["Central pollution-control authority", "State pollution-control board or PCC", "Local authority"],
    "oil_spill": ["State pollution-control board or PCC", "Coastal or maritime authority", "District authority"],
    "hab": ["State fisheries authority", "Coastal or marine authority", "District authority"],
    "coral_reef": ["Coastal or marine authority", "State fisheries authority", "District authority"],
    "coral_bleaching": ["Coastal or marine authority", "State fisheries authority"],
    "marine_animals": ["Coastal or marine authority", "State fisheries authority"],
    "vessel_monitoring": ["Maritime enforcement authority", "Fisheries authority"],
    "illegal_fishing": ["Maritime enforcement authority", "Fisheries authority"],
    "weather": ["District authority", "Coastal or maritime authority"],
}


def normalize_evidence(item: EvidenceInput) -> dict[str, Any]:
    # Preserve explicit unknowns such as location/timestamps as JSON null. Omitting
    # them made downstream reports ambiguous about whether a field was unavailable.
    data = item.model_dump(mode="json", exclude_none=False)
    data["evidence_id"] = item.evidence_id or str(uuid.uuid4())
    data["module_name"] = item.module_name or MODULE_NAMES[item.module]
    data["known_limitations"] = list(dict.fromkeys([*item.known_limitations, MODULE_LIMITATIONS[item.module]]))
    data["prediction_status"] = "prediction" if item.validation_status != "field_verified" else "field_verified"
    data["facts_vs_assumptions"] = {
        "confirmed_input_facts": item.confirmed_input_facts,
        "model_predictions": item.prediction,
        "unverified_assumptions": item.assumptions,
        "missing_information": item.missing_information,
    }
    return data


def _distance_km(a: EvidenceInput, b: EvidenceInput) -> float:
    lat1, lon1 = math.radians(a.location.latitude), math.radians(a.location.longitude)
    lat2, lon2 = math.radians(b.location.latitude), math.radians(b.location.longitude)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(h)))


def validate_evidence_linkage(evidence: list[EvidenceInput]) -> tuple[bool, list[str]]:
    """Require explicit spatial and temporal proximity before grouping multiple sources."""
    if len(evidence) < 2:
        return True, []
    missing = []
    for i, item in enumerate(evidence):
        if item.location is None:
            missing.append(f"evidence[{i}].location")
        if item.observed_at is None:
            missing.append(f"evidence[{i}].observed_at")
    if missing:
        return False, ["Cannot establish a shared incident because " + ", ".join(missing) + " is missing."]
    issues = []
    first = evidence[0]
    for i, item in enumerate(evidence[1:], 1):
        distance = _distance_km(first, item)
        delta_hours = abs((first.observed_at - item.observed_at).total_seconds()) / 3600
        if distance > 25:
            issues.append(f"evidence[0] and evidence[{i}] are {distance:.1f} km apart (maximum linkage is 25 km).")
        if delta_hours > 72:
            issues.append(f"evidence[0] and evidence[{i}] are {delta_hours:.1f} hours apart (maximum linkage is 72 hours).")
    return not issues, issues


def deterministic_authority_categories(evidence: list[EvidenceInput]) -> list[str]:
    categories = []
    for item in evidence:
        for category in AUTHORITY_CATEGORIES[item.module]:
            if category not in categories:
                categories.append(category)
    return categories or ["General public grievance channel (jurisdiction to be verified)"]


def compose_assessment(incident: IncidentCreate | None, narrative: NarrativeOutput,
                       evidence: list[EvidenceInput], incident_id: str | None = None) -> IncidentAssessment:
    locations = [e.location for e in evidence if e.location is not None]
    dates = [e.observed_at for e in evidence if e.observed_at is not None]
    linked, _ = validate_evidence_linkage(evidence)
    return IncidentAssessment(
        **narrative.model_dump(), incident_id=incident_id,
        location=locations[0] if locations and (len(evidence) <= 1 or linked) else None,
        observation_date=min(dates) if dates else None,
        evidence=[normalize_evidence(e) for e in evidence],
        authority_categories=deterministic_authority_categories(evidence),
        location_missing=not bool(locations),
        validation_status="needs_field_verification" if any(e.validation_status != "field_verified" for e in evidence) else "field_verified",
        generated_at=datetime.now(timezone.utc),
    )


def report_from_assessment(report_id: str, assessment: IncidentAssessment, version: int = 1) -> dict[str, Any]:
    return {
        "report_id": report_id, "version": version, "state": "draft",
        "identification": {"report_id": report_id, "version": version, "created_at": datetime.now(timezone.utc).isoformat()},
        "executive_summary": assessment.incident_summary,
        "incident_classification": assessment.incident_type,
        "geographic_information": assessment.location.model_dump(mode="json") if assessment.location else None,
        "observation_details": {"observation_date": assessment.observation_date.isoformat() if assessment.observation_date else None,
                                 "location_missing": assessment.location_missing},
        "ai_model_findings": assessment.evidence,
        "supporting_evidence": [e["evidence_id"] for e in assessment.evidence],
        "environmental_significance": assessment.environmental_concerns,
        "confidence_and_uncertainty": assessment.uncertainty_and_limitations,
        "recommended_inspection": assessment.suggested_follow_up_inspection,
        "recommended_corrective_actions": assessment.recommended_actions,
        "suggested_responsible_authority": {"categories": assessment.authority_categories,
            "jurisdiction_verified": False, "notice": "Suggested broad routing categories only; authority and jurisdiction must be checked manually."},
        "limitations_and_verification": ["AI outputs are not confirmed environmental violations.",
            "Geographic location is missing and requires human entry." if assessment.location_missing else "Coordinates are user-supplied evidence and require human verification.",
            *assessment.uncertainty_and_limitations],
        "evidence_appendix": assessment.evidence,
        "content_origin": {"narrative": "AI-generated draft; human review required", "evidence": "user-supplied model outputs and metadata"},
        "approval": None,
    }
