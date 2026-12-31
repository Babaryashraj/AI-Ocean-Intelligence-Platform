from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pypdf import PdfReader
from fastapi.testclient import TestClient

AI_SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))

from gemini_service import GeminiProvider, ProviderError, generate_narrative
from intelligence_schemas import NarrativeOutput
from storage import DocumentStore, StorageUnavailable
import gemini_service
import routers.intelligence_router as intelligence_router
import storage
import main


class FakeProvider:
    def __init__(self, value=None, error=None):
        self.value = value or NarrativeOutput(
            incident_type="Potential environmental observation",
            incident_summary="A model output requires field review.",
            environmental_concerns=["The supplied prediction may warrant inspection."],
            suggested_follow_up_inspection=["Inspect the reported area and document observations."],
            recommended_actions=["Verify the imagery and measurements with a qualified reviewer."],
            uncertainty_and_limitations=["The model output has not been independently validated."],
        )
        self.error = error

    def generate(self, prompt, response_model):
        if self.error:
            raise self.error
        assert "Never infer or generate coordinates" in prompt
        return self.value


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(intelligence_router, "store", DocumentStore(tmp_path / "test.sqlite3"))
    monkeypatch.setattr(intelligence_router, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setenv("INTELLIGENCE_API_TOKEN", "test-token")
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OCEAN_CA_BUNDLE", raising=False)
    monkeypatch.setattr(main, "LAZY_LOAD_MODELS", True)
    monkeypatch.setattr(gemini_service, "GEMINI_API_KEY", "")
    monkeypatch.setattr(intelligence_router, "GEMINI_API_KEY", "")
    with TestClient(main.app) as test_client:
        yield test_client


def test_missing_key_and_service_health(client, monkeypatch):
    monkeypatch.setattr(gemini_service, "GEMINI_API_KEY", "")
    response = client.get("/api/v1/intelligence/health")
    assert response.status_code == 200
    assert response.json()["status"] == "gemini_key_missing"
    assert response.json()["automatic_submission"] == "unavailable_no_authorized_api"
    with pytest.raises(ProviderError, match="GEMINI_API_KEY"):
        generate_narrative("", [], provider=FakeProvider())


def test_structured_output_and_prompt_privacy(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-for-mock")
    from intelligence_schemas import EvidenceInput
    evidence = EvidenceInput(module="marine_debris", prediction={"detection_count": 0},
                             input_source="resident@sample.test 999-888-7777")

    class Capture(FakeProvider):
        def generate(self, prompt, response_model):
            assert "resident@sample.test" not in prompt
            assert "999-888-7777" not in prompt
            assert "detection_count" in prompt
            return self.value

    result, metadata = generate_narrative("", [evidence], provider=Capture(), request_id="unit-test")
    assert isinstance(result, NarrativeOutput)
    assert metadata["provider"] == "google-gemini"
    assert metadata["model"]


def test_invalid_credentials_and_invalid_structured_output(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-for-mock")

    class Rejected(Exception):
        status_code = 403

    with pytest.raises(ProviderError, match="rejected") as caught:
        generate_narrative("", [], provider=FakeProvider(error=Rejected()))
    assert caught.value.status_code == 502

    class Invalid(FakeProvider):
        def generate(self, prompt, response_model):
            return {"incident_type": 123}

    with pytest.raises(ProviderError):
        generate_narrative("", [], provider=Invalid())


def test_bounded_retry_only_for_temporary_provider_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-for-mock")
    monkeypatch.setattr(gemini_service, "GEMINI_MAX_RETRIES", 2)
    sleeps = []
    monkeypatch.setattr(gemini_service, "_sleep", lambda s: sleeps.append(s))

    class Temporary(Exception):
        status_code = 503

    class Flaky(FakeProvider):
        calls = 0
        def generate(self, prompt, response_model):
            self.calls += 1
            if self.calls == 1:
                raise Temporary()
            return self.value

    flaky = Flaky()
    _, metadata = generate_narrative("", [], provider=flaky)
    assert flaky.calls == 2
    assert metadata["retries"] == 1
    assert len(sleeps) == 1 and sleeps[0] >= 1.0

    # Exhausted 503 must report clear capacity error (not invalid credentials)
    class Always503(FakeProvider):
        calls = 0
        def generate(self, prompt, response_model):
            self.calls += 1
            raise Temporary()

    always = Always503()
    with pytest.raises(ProviderError, match="not a credential error") as exc_info:
        generate_narrative("", [], provider=always)
    assert exc_info.value.status_code == 503
    assert always.calls == 3

    # 429 must respect Retry-After header
    class FakeResp:
        headers = {"Retry-After": "2"}
    class RateLimited(Exception):
        status_code = 429
        response = FakeResp()

    rl_sleeps = []
    monkeypatch.setattr(gemini_service, "_sleep", lambda s: rl_sleeps.append(s))
    class Flaky429(FakeProvider):
        calls = 0
        def generate(self, prompt, response_model):
            self.calls += 1
            if self.calls == 1:
                raise RateLimited()
            return self.value

    rl = Flaky429()
    generate_narrative("", [], provider=rl)
    assert rl.calls == 2
    assert rl_sleeps == [2.0]

    # Malformed request (400) must NOT be retried
    class BadReq(Exception):
        status_code = 400
    class Always400(FakeProvider):
        calls = 0
        def generate(self, prompt, response_model):
            self.calls += 1
            raise BadReq()
    bad = Always400()
    with pytest.raises(ProviderError, match="HTTP 400"):
        generate_narrative("", [], provider=bad)
    assert bad.calls == 1

    # SDK APITimeoutError must map to HTTP 504 timeout error
    class APITimeoutError(Exception):
        pass
    to_sleeps = []
    monkeypatch.setattr(gemini_service, "_sleep", lambda s: to_sleeps.append(s))
    with pytest.raises(ProviderError, match="timed out") as to_exc:
        generate_narrative("", [], provider=FakeProvider(error=APITimeoutError("Request timed out")))
    assert to_exc.value.status_code == 504
    assert len(to_sleeps) == 2


def test_ocean_ca_bundle_missing_file_and_strict_ssl(monkeypatch, tmp_path):
    import ssl
    import config

    missing = tmp_path / "does_not_exist.pem"
    monkeypatch.setenv("OCEAN_CA_BUNDLE", str(missing))
    with pytest.raises(FileNotFoundError, match="OCEAN_CA_BUNDLE"):
        config.get_ca_bundle_path()

    monkeypatch.delenv("OCEAN_CA_BUNDLE", raising=False)
    ctx = config.create_strict_ssl_context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True


def test_multiple_evidence_linkage_and_missing_location():
    from intelligence_schemas import EvidenceInput
    from incident_service import validate_evidence_linkage, compose_assessment

    first = EvidenceInput(module="hab", observed_at=datetime.now(timezone.utc),
                          location={"latitude": 10, "longitude": 75}, prediction="NON-HAB")
    second = EvidenceInput(module="marine_debris", observed_at=datetime.now(timezone.utc),
                           location={"latitude": 10.01, "longitude": 75.01}, detection_count=0)
    assert validate_evidence_linkage([first, second])[0]
    unrelated = EvidenceInput(module="weather", observed_at=datetime.now(timezone.utc),
                              location={"latitude": -10, "longitude": 20})
    assert not validate_evidence_linkage([first, unrelated])[0]
    assert not validate_evidence_linkage([first, EvidenceInput(module="marine_debris")])[0]
    narrative = FakeProvider().value
    assessment = compose_assessment(None, narrative, [EvidenceInput(module="hab")])
    assert assessment.location is None
    assert assessment.location_missing is True


def test_incident_report_edit_pdf_approval_and_actual_submission(client, monkeypatch):
    narrative = FakeProvider().value
    monkeypatch.setattr(intelligence_router, "generate_narrative",
                        lambda description, evidence, request_id="-":
                        (narrative, {"provider": "google-gemini", "model": "mock-flash", "duration_ms": 1, "retries": 0}))
    incident = client.post("/api/v1/incidents", json={
        "title": "TEST ONLY — Coral Observation",
        "description": "Historical model output; no observation date or location supplied.",
        "input_source": "historical_model_output",
        "evidence": [{
            "module": "coral_bleaching",
            "model_name": "BioCLIP 2.5 ViT-H/14 + ReefNet LoRA",
            "prediction": "healthy hard coral",
            "confidence": {"healthy_hard_coral_percent": 85.59, "bleached_hard_coral_percent": 14.41},
            "inference_time_seconds": 41.069,
            "image_reference": "coral-bleach.jpg",
            "location": None,
            "observed_at": None,
            "inference_at": None,
            "validation_status": "unverified",
            "known_limitations": ["Requires field verification."],
            "missing_information": ["Location missing.", "Geographic coordinates missing.", "Observation date missing."],
        }],
    })
    assert incident.status_code == 201, incident.text
    incident_id = incident.json()["id"]
    assert incident.json()["location_missing"] is True
    assert client.get(f"/api/v1/incidents/{incident_id}").status_code == 401
    assert client.get(f"/api/v1/incidents/{incident_id}", headers={"Authorization": "Bearer test-token"}).status_code == 200

    headers = {"Authorization": "Bearer test-token"}
    generated = client.post(f"/api/v1/incidents/{incident_id}/generate-report", headers=headers)
    assert generated.status_code == 201, generated.text
    report_id = generated.json()["id"]
    report = generated.json()["report"]
    required = {"identification", "executive_summary", "incident_classification", "geographic_information",
                "observation_details", "ai_model_findings", "supporting_evidence", "environmental_significance",
                "confidence_and_uncertainty", "recommended_inspection", "recommended_corrective_actions",
                "suggested_responsible_authority", "limitations_and_verification", "evidence_appendix"}
    assert required.issubset(report)

    assert client.get(f"/api/v1/reports/{report_id}").status_code == 401
    edited = client.put(f"/api/v1/reports/{report_id}", headers=headers,
                        json={"updates": {"executive_summary": "Human edited after source review."}})
    assert edited.status_code == 200, edited.text
    assert edited.json()["version"] == 2

    pdf = client.get(f"/api/v1/reports/{report_id}/pdf", headers=headers)
    assert pdf.status_code == 200, pdf.text[:200]
    assert pdf.headers["content-type"].startswith("application/pdf")
    assert pdf.content.startswith(b"%PDF")
    extracted = "\n".join(page.extract_text() or "" for page in PdfReader(__import__("io").BytesIO(pdf.content)).pages)
    assert "Environmental Incident Report" in extracted
    assert "TEST ONLY" in extracted and "Coral Observation" in extracted
    assert "Not provided" in extracted
    assert "Coordinates" in extracted
    assert "field verification required" in extracted.lower()
    assert "healthy hard coral" in extracted
    assert "85.59" in extracted and "14.41" in extracted
    assert "41.069" in extracted
    for section in (
        "1. Report identification", "2. Executive summary", "3. Incident classification",
        "4. Geographic information", "5. Observation details", "6. AI model findings",
        "7. Supporting evidence", "8. Environmental significance",
        "9. Confidence and uncertainty", "10. Recommended inspection",
        "11. Recommended corrective actions", "12. Suggested responsible authority",
        "13. Limitations and verification requirements", "14. Evidence appendix",
    ):
        assert section in extracted

    package = client.get(f"/api/v1/reports/{report_id}/evidence-package", headers=headers)
    assert package.status_code == 200
    import io
    import json
    import zipfile
    with zipfile.ZipFile(io.BytesIO(package.content)) as archive:
        assert {"environmental-report.json", "evidence-manifest.json", "README.txt"}.issubset(archive.namelist())
        manifest = json.loads(archive.read("evidence-manifest.json"))
        assert manifest["evidence"][0]["location"] is None
        assert manifest["evidence"][0]["image_reference"] == "coral-bleach.jpg"
    assert client.get(f"/api/v1/reports/{report_id}/evidence-package").status_code == 401

    before_approve = client.post(f"/api/v1/reports/{report_id}/submit-manual", headers=headers, json={
        "authority_id": "india-cpgrams", "acknowledgement_reference": "ACTUAL-REF-1",
        "submitted_at": datetime.now(timezone.utc).isoformat(), "idempotency_key": "idem-key-0000001",
        "human_confirmed_submission": True,
    })
    assert before_approve.status_code == 409
    no_human_confirmation = client.post(f"/api/v1/reports/{report_id}/submit-manual", headers=headers, json={
        "authority_id": "india-cpgrams", "acknowledgement_reference": "ACTUAL-REF-1",
        "submitted_at": datetime.now(timezone.utc).isoformat(), "idempotency_key": "idem-key-no-confirm",
    })
    assert no_human_confirmation.status_code == 422
    approved = client.post(f"/api/v1/reports/{report_id}/approve", headers=headers,
                           json={"approval_note": "Evidence reviewed; draft approved."})
    assert approved.status_code == 200, approved.text
    submitted = client.post(f"/api/v1/reports/{report_id}/submit-manual", headers=headers, json={
        "authority_id": "india-cpgrams", "acknowledgement_reference": "ACTUAL-REF-1",
        "submitted_at": datetime.now(timezone.utc).isoformat(), "idempotency_key": "idem-key-0000001",
        "human_confirmed_submission": True,
    })
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["submission_attempt"]["external_request_made_by_platform"] is False
    assert client.get("/api/v1/government-cases").status_code == 401
    cases = client.get("/api/v1/government-cases", headers=headers)
    assert cases.json()["cases"][0]["acknowledgement_reference"] == "ACTUAL-REF-1"
    replay = client.post(f"/api/v1/reports/{report_id}/submit-manual", headers=headers, json={
        "authority_id": "india-cpgrams", "acknowledgement_reference": "ACTUAL-REF-1",
        "submitted_at": datetime.now(timezone.utc).isoformat(), "idempotency_key": "idem-key-0000001",
        "human_confirmed_submission": True,
    })
    assert replay.status_code == 200
    assert replay.json()["notice"].startswith("The existing user-supplied")
    assert client.post(f"/api/v1/reports/{report_id}/submit-manual", headers=headers, json={
        "authority_id": "india-cpgrams", "acknowledgement_reference": "ACTUAL-REF-1",
        "submitted_at": datetime.now(timezone.utc).isoformat(), "idempotency_key": "idem-key-0000002",
        "human_confirmed_submission": True,
    }).status_code == 409


def test_incident_rejects_unrelated_evidence_and_allows_missing_evidence(client):
    now = datetime.now(timezone.utc).isoformat()
    bad = client.post("/api/v1/incidents", json={"title": "Unrelated detections", "evidence": [
        {"module": "hab", "observed_at": now, "location": {"latitude": 5, "longitude": 70}},
        {"module": "weather", "observed_at": now, "location": {"latitude": -20, "longitude": -30}},
    ]})
    assert bad.status_code == 422
    same_place = client.post("/api/v1/incidents", json={"title": "Linked observations", "evidence": [
        {"module": "hab", "observed_at": now, "location": {"latitude": 5, "longitude": 70}},
        {"module": "marine_debris", "observed_at": now, "location": {"latitude": 5.01, "longitude": 70.01}},
    ]})
    assert same_place.status_code == 422
    same_place_with_context = client.post("/api/v1/incidents", json={"title": "Linked observations",
        "linkage_attestation": "Both records refer to the same survey transect and observation window.", "evidence": [
            {"module": "hab", "observed_at": now, "location": {"latitude": 5, "longitude": 70}},
            {"module": "marine_debris", "observed_at": now, "location": {"latitude": 5.01, "longitude": 70.01}},
        ]})
    assert same_place_with_context.status_code == 201, same_place_with_context.text
    missing = client.post("/api/v1/incidents", json={"title": "Missing evidence case", "evidence": []})
    assert missing.status_code == 201
    assert missing.json()["location_missing"] is True


def test_dashboard_counts_incidents_categories_approvals_and_acknowledged_cases(client):
    intelligence_router.store.save("incidents", {
        "id": "dashboard-test-incident", "evidence_categories": ["coral_bleaching"]
    })
    intelligence_router.store.save("environmental_reports", {
        "id": "dashboard-test-report", "state": "review"
    })
    intelligence_router.store.save("government_cases", {
        "id": "dashboard-test-active", "status": "under_investigation"
    })
    intelligence_router.store.save("government_cases", {
        "id": "dashboard-test-resolved", "status": "closed",
        "acknowledgement_reference": "ACTUAL-TEST-REF"
    })
    summary = client.get("/api/v1/dashboard/summary")
    assert summary.status_code == 200
    counts = summary.json()["counts"]
    assert counts["total_incidents"] == 1
    assert counts["incidents_by_category"] == {"coral_bleaching": 1}
    assert counts["generated_reports"] == 1 and counts["pending_approvals"] == 1
    assert counts["government_submissions"] == 1
    assert counts["active_cases"] == 1 and counts["resolved_cases"] == 1


def test_geojson_incident_location_and_nearby_search_exclude_restricted_points(client):
    public = client.post("/api/v1/incidents", json={
        "title": "Public coastal observation", "evidence": [],
        "location": {"latitude": 17.0, "longitude": 73.3, "location_source": "user_selected",
                     "visibility": "public"},
    })
    restricted = client.post("/api/v1/incidents", json={
        "title": "Restricted wildlife observation", "evidence": [],
        "location": {"latitude": 17.01, "longitude": 73.3, "location_source": "exif",
                     "visibility": "restricted"},
    })
    assert public.status_code == 201 and restricted.status_code == 201
    assert public.json()["location_geojson"] == {
        "type": "Point", "coordinates": [73.3, 17.0]
    }
    assert public.json()["location"]["verification_status"] == "unverified"
    public_list = client.get("/api/v1/incidents").json()["incidents"]
    restricted_listed = next(item for item in public_list if item["id"] == restricted.json()["id"])
    assert restricted_listed["location"] is None
    assert restricted_listed["location_geojson"] is None
    assert restricted_listed["location_redacted"] is True
    nearby = client.get("/api/v1/incidents/nearby", params={
        "latitude": 17.0, "longitude": 73.3, "radius_km": 5,
    })
    assert nearby.status_code == 200
    features = nearby.json()["features"]
    assert [item["properties"]["incident_id"] for item in features] == [public.json()["id"]]
    assert client.get("/api/v1/incidents/nearby", params={
        "latitude": 91, "longitude": 73,
    }).status_code == 422
    bad_crs = client.post("/api/v1/incidents", json={
        "title": "Unknown projection",
        "location": {"latitude": 17, "longitude": 73, "crs": "EPSG:3857"},
    })
    assert bad_crs.status_code == 422


def test_ensure_location_index_uses_geojson_2dsphere(monkeypatch):
    calls = []

    class Incidents:
        def create_index(self, keys, name):
            calls.append((keys, name))

    class Database:
        def __getitem__(self, collection):
            assert collection == "incidents"
            return Incidents()

    monkeypatch.setattr(storage, "get_mongo_database", lambda: Database())
    storage.ensure_location_indexes()
    assert calls == [([("location_geojson", "2dsphere")], "incidents_location_2dsphere")]


def test_submission_requires_configured_token_and_reports_mongo_unavailable(tmp_path, monkeypatch):
    monkeypatch.delenv("INTELLIGENCE_API_TOKEN", raising=False)
    monkeypatch.setattr(intelligence_router, "INTELLIGENCE_API_TOKEN", "")
    response = __import__("fastapi.testclient", fromlist=["TestClient"]).TestClient(main.app).post(
        "/api/v1/reports/00000000-0000-0000-0000-000000000000/approve",
        json={"approval_note": "reviewed"}, headers={"Authorization": "Bearer any"})
    assert response.status_code == 503

    monkeypatch.setenv("MONGODB_URI", "mongodb://unavailable.invalid:27017")
    monkeypatch.setattr(storage, "get_mongo_database", lambda: (_ for _ in ()).throw(StorageUnavailable("MongoDB is unavailable (mock)")))
    with pytest.raises(StorageUnavailable, match="unavailable"):
        DocumentStore(tmp_path / "ignored.sqlite").save("incidents", {"id": "x"})


def test_gemini_sdk_client_uses_json_schema_and_configurable_timeout(monkeypatch):
    monkeypatch.delenv("OCEAN_CA_BUNDLE", raising=False)

    class Interaction:
        output_text = FakeProvider().value.model_dump_json()
    class Interactions:
        def create(self, **kwargs):
            assert kwargs["model"] == "test-flash"
            assert kwargs["response_format"]["mime_type"] == "application/json"
            assert kwargs["response_format"]["schema"]["type"] == "object"
            return Interaction()
    class Client:
        interactions = Interactions()
    provider = object.__new__(GeminiProvider)
    provider.model = "test-flash"
    provider.client = Client()
    result = provider.generate("test", NarrativeOutput)
    assert isinstance(result, NarrativeOutput)

    # Also verify v3 steps fallback extraction
    class StepsOnly:
        output_text = None
        steps = [{"type": "user", "content": "ignored"},
                 {"type": "model", "content": [{"text": FakeProvider().value.model_dump_json()}]}]
    assert gemini_service._extract_interaction_text(StepsOnly()) == FakeProvider().value.model_dump_json()

    initialized = GeminiProvider("fake-key", "test-flash", 45)
    assert initialized.model == "test-flash"
    pool = initialized.client._api_client._httpx_client._transport._pool
    assert pool._ssl_context.verify_mode == __import__("ssl").CERT_REQUIRED
    assert pool._ssl_context.check_hostname is True


def test_gemini_missing_key_endpoint_and_api_health(client):
    response = client.post("/api/v1/intelligence/assess", headers={"Authorization": "Bearer test-token"},
                           json={"title": "No credential test", "evidence": []})
    assert response.status_code == 503
    health = client.get("/api/health")
    assert health.status_code == 200
    assert "/api/v1/intelligence & reporting" in health.json()["routers"]
    preflight = client.options("/api/v1/incidents", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_reports_list_versions_dashboard_and_case_lifecycle(client, monkeypatch):
    narrative = FakeProvider().value
    monkeypatch.setattr(
        intelligence_router,
        "generate_narrative",
        lambda description, evidence, request_id="-": (
            narrative,
            {"provider": "google-gemini", "model": "mock-flash", "duration_ms": 1, "retries": 0},
        ),
    )
    headers = {"Authorization": "Bearer test-token"}

    # Dashboard summary returns honest structure (no fake zeros on unavailable sources)
    dash = client.get("/api/v1/dashboard/summary")
    assert dash.status_code == 200, dash.text
    dash_data = dash.json()
    assert "models" in dash_data and "counts" in dash_data and "storage" in dash_data

    # Incident with XML-special chars (& < >) to verify crash-proof PDF escaping
    inc = client.post(
        "/api/v1/incidents",
        json={
            "title": "Coral & Reef Observation <Test>",
            "description": "Observation note with & symbol",
            "evidence": [{"module": "coral_bleaching", "prediction": {"label": "healthy & bleached"}, "validation_status": "unverified"}],
        },
    )
    assert inc.status_code == 201, inc.text
    incident_id = inc.json()["id"]

    gen = client.post(f"/api/v1/incidents/{incident_id}/generate-report", headers=headers)
    assert gen.status_code == 201, gen.text
    report_id = gen.json()["id"]

    # List reports (auth required)
    assert client.get("/api/v1/reports").status_code == 401
    listed = client.get("/api/v1/reports", headers=headers)
    assert listed.status_code == 200
    assert any(r["id"] == report_id for r in listed.json()["reports"])

    # Edit report -> version 2, check versions endpoint
    edited = client.put(
        f"/api/v1/reports/{report_id}",
        headers=headers,
        json={"updates": {"executive_summary": "Updated summary & notes."}, "change_note": "Reviewer v2 edit"},
    )
    assert edited.status_code == 200
    assert edited.json()["version"] == 2

    versions = client.get(f"/api/v1/reports/{report_id}/versions", headers=headers)
    assert versions.status_code == 200
    assert len(versions.json()["versions"]) == 2
    assert versions.json()["versions"][0]["version"] == 2

    # PDF generation must succeed even with XML special chars
    pdf = client.get(f"/api/v1/reports/{report_id}/pdf", headers=headers)
    assert pdf.status_code == 200, pdf.text[:200]
    assert pdf.content.startswith(b"%PDF")

    # Pre-submission draft case (no acknowledgement fabricated)
    draft_case = client.post(
        "/api/v1/government-cases",
        headers=headers,
        json={
            "report_id": report_id,
            "authority_id": "india-cpgrams",
            "status": "draft",
            "note": "Preparing manual submission package",
            "checklist": {"evidence_reviewed": True},
        },
    )
    assert draft_case.status_code == 201, draft_case.text
    assert draft_case.json()["acknowledgement_reference"] is None

    # Cannot mark submitted without actual acknowledgement
    no_ack = client.post(
        f"/api/v1/government-cases/{report_id}/status",
        headers=headers,
        json={"status": "submitted", "note": "Attempting premature status"},
    )
    assert no_ack.status_code == 422

    # Approve -> record manual acknowledgement -> lifecycle transitions
    assert client.post(
        f"/api/v1/reports/{report_id}/approve",
        headers=headers,
        json={"approval_note": "Human approved test draft."},
    ).status_code == 200

    sub = client.post(
        f"/api/v1/reports/{report_id}/submit-manual",
        headers=headers,
        json={
            "authority_id": "india-cpgrams",
            "acknowledgement_reference": "TEST-ACK-2026-01",
            "submitted_at": datetime.now(timezone.utc).isoformat(),
            "idempotency_key": "idem-key-lifecycle-1",
            "human_confirmed_submission": True,
        },
    )
    assert sub.status_code == 200, sub.text
    assert sub.json()["case"]["status"] == "acknowledgement_received"

    # Cannot close without human verification & evidence/note
    unverified_close = client.post(
        f"/api/v1/government-cases/{report_id}/status",
        headers=headers,
        json={"status": "closed", "note": "Trying to close without verification"},
    )
    assert unverified_close.status_code == 422

    # Department response + investigation
    dept = client.post(
        f"/api/v1/government-cases/{report_id}/status",
        headers=headers,
        json={
            "status": "department_response_received",
            "note": "Logged official reply",
            "department_response": "Inspection scheduled by authority.",
        },
    )
    assert dept.status_code == 200, dept.text
    assert dept.json()["department_response"] == "Inspection scheduled by authority."

    # Verified close succeeds
    closed = client.post(
        f"/api/v1/government-cases/{report_id}/status",
        headers=headers,
        json={
            "status": "closed",
            "note": "Verified closure",
            "resolution_evidence": "TEST-CLOSURE-ORDER-01",
            "verified_by_human": True,
            "verification_note": "Confirmed closure record",
        },
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"

    hist = client.get(f"/api/v1/government-cases/{report_id}/history", headers=headers)
    assert hist.status_code == 200
    statuses = [h["status"] for h in hist.json()["history"]]
    assert "closed" in statuses and "department_response_received" in statuses and "acknowledgement_received" in statuses
