r"""End-to-end integration tests for AI Ocean Intelligence FastAPI service.

Uses a module-scoped TestClient so all 6 local AI models load once inside
FastAPI lifespan and are reused across every test.

Run with:
    ai_service\.venv\Scripts\python.exe -m pytest ai_service\tests\test_api_and_models.py -v -s
"""

from __future__ import annotations

import io
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

AI_SERVICE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = AI_SERVICE_DIR.parent
if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))

import main as app_module  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app_module.app) as c:
        yield c


def test_health_and_root_endpoints(client):
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["service"] == "AI Ocean Intelligence API"

    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    health = health_resp.json()
    print(
        "\n[HEALTH]",
        health["status"],
        "| device:",
        health["device"],
        "| core:",
        f"{health['summary']['core_models_loaded']}/{health['summary']['core_models_expected']}",
        "| extended:",
        f"{health['summary']['extended_models_loaded']}/{health['summary']['extended_models_expected']}",
        "| models:",
        health["models"],
    )
    assert health["status"] == "healthy"
    assert health["summary"]["core_models_loaded"] == 4
    assert health["summary"]["extended_models_loaded"] == 2
    for key in (
        "marine_debris",
        "oil_spill",
        "hab",
        "coral_reef",
        "coral_bleaching",
        "marine_animals",
    ):
        assert health["models"][key] == "loaded", f"{key} not loaded: {health['models'].get(key)}"


def test_module1_marine_debris(client):
    sample_img = AI_SERVICE_DIR / "debris.jpg"
    assert sample_img.is_file()
    started = time.perf_counter()
    with open(sample_img, "rb") as fh:
        resp = client.post(
            "/api/marine-debris/detect?include_annotated=true",
            files={"file": ("debris.jpg", fh, "image/jpeg")},
        )
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert resp.status_code == 200, resp.text
    data = resp.json()
    print(
        f"\n[MODULE 1 DEBRIS] count={data['detection_count']} size={data['image_size']} "
        f"server_ms={data.get('inference_time_ms')} wall_ms={elapsed_ms:.1f}"
    )
    assert data["detection_count"] == len(data["detections"])
    assert str(data.get("annotated_image", "")).startswith("data:image/png;base64,")
    assert client.post(
        "/api/marine-debris/detect",
        files={"file": ("bad.txt", io.BytesIO(b"not-an-image"), "text/plain")},
    ).status_code == 400


def test_module2_oil_spill(client):
    sample_tif = PROJECT_ROOT / "models" / "oil_spill" / "sentinel1_oil_test.tif"
    assert sample_tif.is_file()
    started = time.perf_counter()
    with open(sample_tif, "rb") as fh:
        resp = client.post(
            "/api/oil-spill/detect?include_mask=true&save_geotiff=true",
            files={"file": ("sentinel1_oil_test.tif", fh, "image/tiff")},
        )
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert resp.status_code == 200, resp.text
    data = resp.json()
    print(
        f"\n[MODULE 2 OIL] tiles={data['tile_count']} valid={data['valid_pixels']} "
        f"oil_px={data['predicted_oil_pixels']} ({data['predicted_oil_percent']}%) "
        f"crs={data['geospatial']['crs']} server_ms={data.get('inference_time_ms')} wall_ms={elapsed_ms:.1f}"
    )
    assert "not confirmed oil spills" in data["warning"].lower()
    assert str(data.get("mask_image", "")).startswith("data:image/png;base64,")
    assert (app_module.OUTPUTS_DIR / data["saved_mask_geotiff"]).is_file()
    assert client.post(
        "/api/oil-spill/detect",
        files={"file": ("bad.jpg", io.BytesIO(b"not-a-tiff"), "image/jpeg")},
    ).status_code == 400


def test_module3_hab(client):
    sample_tif = PROJECT_ROOT / "models" / "HAB" / "sentinel2_hab_test.tif"
    assert sample_tif.is_file()
    started = time.perf_counter()
    with open(sample_tif, "rb") as fh:
        resp = client.post(
            "/api/hab/detect",
            files={"file": ("sentinel2_hab_test.tif", fh, "image/tiff")},
        )
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert resp.status_code == 200, resp.text
    data = resp.json()
    print(
        f"\n[MODULE 3 HAB] prediction={data['prediction']} hab_prob={data['hab_probability']} "
        f"non_hab_prob={data['non_hab_probability']} crs={data['geospatial']['crs']} "
        f"server_ms={data.get('inference_time_ms')} wall_ms={elapsed_ms:.1f}"
    )
    assert data["prediction"] in ("HAB", "NON-HAB")
    assert client.post(
        "/api/hab/detect",
        files={"file": ("bad.png", io.BytesIO(b"bad"), "image/png")},
    ).status_code == 400


def test_module4_coral_reef(client):
    sample_img = Path(r"C:\Users\YASHRAJ\Downloads\bleach.jpg")
    if not sample_img.is_file():
        sample_img = AI_SERVICE_DIR / "debris.jpg"
    started = time.perf_counter()
    with open(sample_img, "rb") as fh:
        resp = client.post(
            "/api/coral-reef/segment?include_mask=true",
            files={"file": (sample_img.name, fh, "image/jpeg")},
        )
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert resp.status_code == 200, resp.text
    data = resp.json()
    print(
        f"\n[MODULE 4 CORAL REEF on {sample_img.name}] classes={data['unique_predicted_classes']} "
        f"top3={[(s['class_name'], s['percentage']) for s in data['segmentation'][:3]]} "
        f"server_ms={data.get('inference_time_ms')} wall_ms={elapsed_ms:.1f}"
    )
    assert str(data.get("mask_image", "")).startswith("data:image/png;base64,")
    assert client.post(
        "/api/coral-reef/segment",
        files={"file": ("bad.txt", io.BytesIO(b"not-an-image"), "text/plain")},
    ).status_code == 400


def test_module5_coral_bleaching(client):
    rh = client.get("/api/v1/coral-bleaching/health")
    assert rh.status_code == 200
    h = rh.json()
    assert h["status"] == "loaded"
    assert h["strict_verification"]["checkpoint_tensors_total"] == 386
    assert h["strict_verification"]["missing_trained_keys"] == 0
    assert h["strict_verification"]["unexpected_keys"] == 0
    assert h["strict_verification"]["replaced_mha_layers"] == 32

    test_files = [
        p
        for p in (
            Path(r"C:\Users\YASHRAJ\Downloads\coral.jpg"),
            Path(r"C:\Users\YASHRAJ\Downloads\bleach.jpg"),
        )
        if p.is_file()
    ]
    if not test_files:
        test_files = [AI_SERVICE_DIR / "debris.jpg"]

    for sample_img in test_files:
        started = time.perf_counter()
        with open(sample_img, "rb") as fh:
            resp = client.post(
                "/api/v1/coral-bleaching/detect",
                files={"file": (sample_img.name, fh, "image/jpeg")},
            )
        elapsed_ms = (time.perf_counter() - started) * 1000
        assert resp.status_code == 200, resp.text
        data = resp.json()
        print(
            f"\n[MODULE 5 BLEACHING on {sample_img.name}] pred={data['prediction']} "
            f"conf={data['confidence']} probs={data['probabilities']} "
            f"tensors={data['strict_tensors_loaded']} server_ms={data['inference_time_ms']} wall_ms={elapsed_ms:.1f}"
        )
        assert data["strict_tensors_loaded"] == 386
        assert data["prediction"] in ("healthy hard coral", "bleached hard coral")

    assert client.post(
        "/api/v1/coral-bleaching/detect",
        files={"file": ("bad.txt", io.BytesIO(b"bad"), "text/plain")},
    ).status_code == 400


def test_module10_marine_animals(client):
    rh = client.get("/api/v1/marine-animals/health")
    assert rh.status_code == 200
    assert rh.json()["status"] == "loaded"
    assert rh.json()["num_classes"] == 29

    sample_img = AI_SERVICE_DIR / "tests" / "samples" / "fathomnet_benthic_sample.jpg"
    assert sample_img.is_file()
    started = time.perf_counter()
    with open(sample_img, "rb") as fh:
        resp = client.post(
            "/api/v1/marine-animals/detect?include_annotated=true",
            files={"file": ("fathomnet_benthic_sample.jpg", fh, "image/jpeg")},
        )
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert resp.status_code == 200, resp.text
    data = resp.json()
    print(
        f"\n[MODULE 10 MARINE ANIMALS] count={data['detection_count']} "
        f"detections={[(d['class_name'], d['confidence']) for d in data['detections']]} "
        f"server_ms={data.get('inference_time_ms')} wall_ms={elapsed_ms:.1f}"
    )
    assert data["supported_class_count"] == 29
    assert data["detection_count"] >= 1
    assert str(data.get("annotated_image", "")).startswith("data:image/png;base64,")
    assert client.post(
        "/api/v1/marine-animals/detect",
        files={"file": ("bad.txt", io.BytesIO(b"bad"), "text/plain")},
    ).status_code == 400


def test_modules_6_to_9_routes(client):
    # Module 6: Weather
    assert client.get("/api/v1/weather/health").status_code == 200
    assert client.get("/api/v1/weather/forecast").status_code == 503
    r6risk = client.post(
        "/api/v1/weather/assess-risk",
        json={
            "payload": {
                "Station_Name": "TEST_STATION",
                "Station_Code": "00000",
                "Date": "2026-12-29",
                "Todays_Forecast": "Light rain",
                "Day_1_Warning": "Test warning",
                "Day_1_Warning_Color": "Yellow",
            }
        },
    )
    assert r6risk.status_code == 200
    assert r6risk.json()["stations"][0]["overall_risk_level"] == "MODERATE"

    # Module 7: Vessels
    assert client.get("/api/v1/vessels/health").status_code == 200
    assert client.get("/api/v1/vessels/fishing-activity?start_date=2025-01-01&end_date=2025-01-31").status_code == 503
    r7s = client.get("/api/v1/vessels/snapshot?page=1&page_size=2")
    assert r7s.status_code == 200
    assert len(r7s.json()["records"]) == 2
    assert r7s.json()["total_snapshot_records"] == 5

    # Module 8: Illegal fishing
    assert client.get("/api/v1/illegal-fishing/health").status_code == 200
    r8a = client.post(
        "/api/v1/illegal-fishing/analyze",
        json={
            "events": [
                {
                    "id": "evt-test-1",
                    "type": "fishing",
                    "vessel": {"name": "TEST_VESSEL", "ssvid": "123456789", "flag": "ARG"},
                    "fishing": {
                        "potentialRisk": True,
                        "vesselPublicAuthorizationStatus": "not_matching_relevant_public_authorization",
                    },
                    "regions": {"mpa": ["555643566"]},
                    "position": {"lat": -53.5, "lon": -62.0},
                }
            ]
        },
    )
    assert r8a.status_code == 200
    assert r8a.json()["illegal_activity_confirmed"] is False
    assert r8a.json()["results"]["review_required"] == 1
    assert client.get("/api/v1/illegal-fishing/assessments-snapshot").json()["total_records"] == 5
    assert client.get("/api/v1/illegal-fishing/mpa-reference?q=Burdwood").status_code == 200

    # Module 9: Honest status
    assert client.get("/api/v1/coral-health/health").status_code == 200
