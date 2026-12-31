"""Validated API contracts for environmental evidence and reports."""
from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MODULES = Literal[
    "marine_debris", "oil_spill", "hab", "coral_reef", "coral_bleaching",
    "marine_animals", "vessel_monitoring", "illegal_fishing", "weather",
]

CASE_STATUSES = Literal[
    "draft",
    "awaiting_human_review",
    "approved",
    "ready_for_submission",
    "submitted",
    "acknowledgement_received",
    "under_investigation",
    "department_response_received",
    "action_in_progress",
    "resolved_awaiting_verification",
    "closed",
    "rejected",
    # Backward-compatible legacy statuses
    "received",
    "under_review",
    "action_pending",
]


class GeoLocation(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    crs: str | None = "EPSG:4326"
    location_source: Literal[
        "device_gps", "exif", "satellite", "geotiff", "user_selected", "external"
    ] | None = None
    accuracy_meters: float | None = Field(default=None, ge=0, le=1_000_000)
    verification_status: Literal["unverified", "verified"] = "unverified"
    visibility: Literal["public", "restricted"] = "restricted"
    country: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    coastal_region: str | None = Field(default=None, max_length=160)
    marine_zone: str | None = Field(default=None, max_length=160)
    protected_area_reference: str | None = Field(default=None, max_length=160)
    jurisdiction_id: str | None = Field(default=None, max_length=160)
    location_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("crs")
    @classmethod
    def geojson_crs_supported(cls, value):
        if value is None:
            return value
        if value.strip().upper() not in {"EPSG:4326", "OGC:CRS84"}:
            raise ValueError("GeoJSON incident locations must use EPSG:4326 / longitude-latitude coordinates")
        return "EPSG:4326"


class EvidenceInput(BaseModel):
    model_config = ConfigDict(extra="allow")
    evidence_id: str | None = None
    module: MODULES
    module_name: str | None = None
    model_name: str | None = None
    model_version: str | None = None
    checkpoint: str | None = None
    prediction: Any = None
    confidence: dict[str, float] | None = None
    detection_count: int | None = Field(default=None, ge=0)
    segmentation_statistics: list[dict[str, Any]] | None = None
    image_reference: str | None = None
    output_reference: str | None = None
    location: GeoLocation | None = None
    observed_at: datetime | None = None
    acquired_at: datetime | None = None
    inference_at: datetime | None = None
    input_source: str | None = None
    validation_status: Literal["unverified", "field_verified", "reviewed", "invalid"] = "unverified"
    known_limitations: list[str] = Field(default_factory=list)
    confirmed_input_facts: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def ensure_timestamp_aware(self):
        for key in ("observed_at", "acquired_at", "inference_at"):
            value = getattr(self, key)
            if value is not None and value.tzinfo is None:
                setattr(self, key, value.replace(tzinfo=timezone.utc))
        return self


class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=8000)
    evidence: list[EvidenceInput] = Field(default_factory=list, max_length=100)
    location: GeoLocation | None = None
    input_source: str = "user_supplied"
    linkage_attestation: str | None = Field(default=None, min_length=8, max_length=2000)


class NarrativeOutput(BaseModel):
    incident_type: str = Field(min_length=2, max_length=160)
    incident_summary: str = Field(min_length=2, max_length=3000)
    environmental_concerns: list[str] = Field(max_length=12)
    suggested_follow_up_inspection: list[str] = Field(max_length=12)
    recommended_actions: list[str] = Field(max_length=12)
    uncertainty_and_limitations: list[str] = Field(max_length=20)

    @field_validator("incident_type", "incident_summary", "environmental_concerns",
                     "suggested_follow_up_inspection", "recommended_actions", "uncertainty_and_limitations")
    @classmethod
    def reject_numeric_claims(cls, value):
        values = [value] if isinstance(value, str) else value
        if any(re.search(r"\d", item) for item in values):
            raise ValueError("Narrative fields may not introduce numeric measurements, coordinates, or case references")
        return value


class IncidentAssessment(NarrativeOutput):
    incident_id: str | None = None
    location: GeoLocation | None = None
    observation_date: datetime | None = None
    evidence: list[dict[str, Any]]
    authority_categories: list[str]
    location_missing: bool
    validation_status: str
    provider: str = "google-gemini"
    generated_at: datetime


class ReportEdit(BaseModel):
    updates: dict[str, Any]
    change_note: str = Field(default="Human edit", max_length=500)

    @model_validator(mode="after")
    def allowed_fields(self):
        allowed = {"executive_summary", "incident_classification", "environmental_significance",
                   "confidence_and_uncertainty", "recommended_inspection", "recommended_corrective_actions"}
        if not self.updates or not set(self.updates).issubset(allowed):
            raise ValueError(f"updates must contain one or more editable report fields: {sorted(allowed)}")
        if any(not isinstance(value, (str, list)) for value in self.updates.values()):
            raise ValueError("Report edits must be text or lists of text")
        return self


class ApproveRequest(BaseModel):
    approval_note: str = Field(min_length=3, max_length=1000)


class ManualSubmissionRequest(BaseModel):
    authority_id: str = Field(min_length=3, max_length=100)
    acknowledgement_reference: str = Field(min_length=2, max_length=200)
    submitted_at: datetime
    idempotency_key: str = Field(min_length=8, max_length=128)
    human_confirmed_submission: bool = False
    follow_up_date: datetime | None = None
    submission_note: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def aware_submission_time(self):
        if self.submitted_at.tzinfo is None:
            self.submitted_at = self.submitted_at.replace(tzinfo=timezone.utc)
        if self.follow_up_date is not None and self.follow_up_date.tzinfo is None:
            self.follow_up_date = self.follow_up_date.replace(tzinfo=timezone.utc)
        return self


class GovernmentCaseCreateRequest(BaseModel):
    report_id: str = Field(min_length=8, max_length=100)
    authority_id: str = Field(min_length=3, max_length=100)
    status: Literal["draft", "awaiting_human_review", "approved", "ready_for_submission"] = "draft"
    note: str = Field(default="", max_length=2000)
    follow_up_date: datetime | None = None
    checklist: dict[str, bool] = Field(default_factory=dict)

    @model_validator(mode="after")
    def aware_follow_up(self):
        if self.follow_up_date is not None and self.follow_up_date.tzinfo is None:
            self.follow_up_date = self.follow_up_date.replace(tzinfo=timezone.utc)
        return self


class CaseStatusUpdateRequest(BaseModel):
    status: CASE_STATUSES
    note: str = Field(default="", max_length=2000)
    department_response: str | None = Field(default=None, max_length=4000)
    follow_up_date: datetime | None = None
    resolution_evidence: str | None = Field(default=None, max_length=2000)
    verified_by_human: bool = False
    verification_note: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def aware_follow_up(self):
        if self.follow_up_date is not None and self.follow_up_date.tzinfo is None:
            self.follow_up_date = self.follow_up_date.replace(tzinfo=timezone.utc)
        return self
