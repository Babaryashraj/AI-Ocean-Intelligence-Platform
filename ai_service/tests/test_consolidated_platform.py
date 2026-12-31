"""Consolidated integration tests for location intelligence, MarineGuide AI,
unified ingestion, model orchestration, submission adapters, and rate limiting.

Designed to run via pytest when FastAPI/MongoDB test deps are installed, e.g.:
    pytest ai_service/tests/test_consolidated_platform.py
"""
from __future__ import annotations

import unittest
from pathlib import Path
import sys

AI_SERVICE_DIR = Path(__file__).resolve().parent.parent
if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))


class TestRateLimitingAndLocationPureLogic(unittest.TestCase):
    def test_sliding_window_limiter(self):
        from rate_limits import SlidingWindowLimiter

        limiter = SlidingWindowLimiter()
        self.assertIsNone(limiter.consume("user:1", limit=2, window_seconds=60))
        self.assertIsNone(limiter.consume("user:1", limit=2, window_seconds=60))
        retry = limiter.consume("user:1", limit=2, window_seconds=60)
        self.assertIsInstance(retry, int)
        self.assertGreaterEqual(retry, 1)

    def test_validate_geojson_point_polygon_multipolygon(self):
        from location_service import haversine_km, validate_geojson_geometry, validate_wgs84_point

        lat, lon = validate_wgs84_point(19.076, 72.8777)
        self.assertAlmostEqual(lat, 19.076, places=4)
        self.assertAlmostEqual(lon, 72.8777, places=4)

        with self.assertRaises(ValueError):
            validate_wgs84_point(95.0, 72.0)

        pt = validate_geojson_geometry({"type": "Point", "coordinates": [72.87, 19.07]})
        self.assertEqual(pt["type"], "Point")

        poly = validate_geojson_geometry(
            {
                "type": "Polygon",
                "coordinates": [[[72.0, 18.0], [73.0, 18.0], [73.0, 19.0], [72.0, 19.0], [72.0, 18.0]]],
            }
        )
        self.assertEqual(poly["type"], "Polygon")

        with self.assertRaises(ValueError):
            validate_geojson_geometry(
                {
                    "type": "Polygon",
                    "coordinates": [[[72.0, 18.0], [73.0, 18.0], [73.0, 19.0], [72.0, 19.0]]],
                }
            )

        mp = validate_geojson_geometry(
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [[[72.0, 18.0], [72.5, 18.0], [72.5, 18.5], [72.0, 18.5], [72.0, 18.0]]],
                ],
            }
        )
        self.assertEqual(mp["type"], "MultiPolygon")

        dist = haversine_km(19.076, 72.8777, 18.922, 72.8347)
        self.assertGreater(dist, 15.0)
        self.assertLess(dist, 22.0)

    def test_submission_adapter_honesty(self):
        from submission_adapters import build_assisted_submission_package, list_submission_adapters

        adapters = list_submission_adapters()
        ids = {a["id"] for a in adapters}
        self.assertIn("cpgrams_manual", ids)
        self.assertIn("cpcb_pwm_manual", ids)
        self.assertIn("state_pcb_manual", ids)
        for a in adapters:
            self.assertFalse(a["api_supported"])
            self.assertEqual(a["mode"], "assisted_manual")

        pkg = build_assisted_submission_package(
            "cpgrams_manual",
            {"id": "inc-1", "title": "Coastal debris", "category": "marine_debris", "description": "Sample test"},
            attachments=[],
            reports=[],
            evidence=[],
        )
        self.assertFalse(pkg["official_submission_performed"])
        self.assertEqual(pkg["adapter_id"], "cpgrams_manual")


class TestFastApiConsolidatedEndpoints(unittest.TestCase):
    """Integration tests requiring fastapi + httpx TestClient (skipped if unavailable)."""

    @classmethod
    def setUpClass(cls):
        try:
            from fastapi.testclient import TestClient  # noqa: F401
        except Exception as exc:
            raise unittest.SkipTest(f"fastapi TestClient unavailable: {exc}")

    def test_marineguide_scrub_and_urgency(self):
        from marineguide_router import detect_urgency, scrub_pii

        scrubbed = scrub_pii("Email me at jane.doe@example.org or +91 98765 43210")
        self.assertNotIn("jane.doe@example.org", scrubbed)
        self.assertNotIn("98765", scrubbed)
        self.assertIn("[email redacted]", scrubbed)
        self.assertIn("[phone redacted]", scrubbed)

        self.assertIsNotNone(detect_urgency("There is a large oil spill near the harbor"))
        self.assertIsNone(detect_urgency("How do I upload a reef photograph?"))

    def test_ingestion_bbox_and_dedup(self):
        from ingestion_router import compute_dedup_key, normalize_bbox_epsg4326

        bbox = normalize_bbox_epsg4326(18.0, 19.5, 72.0, 73.5)
        self.assertEqual(bbox["crs"], "EPSG:4326")
        self.assertEqual(bbox["geojson"]["type"], "Polygon")

        with self.assertRaises(ValueError):
            normalize_bbox_epsg4326(20.0, 19.0, 72.0, 73.0)

        k1 = compute_dedup_key("sentinel1_sar", bbox, "2026-01-01", "2026-01-05", None)
        k2 = compute_dedup_key("sentinel1_sar", bbox, "2026-01-01", "2026-01-05", None)
        k3 = compute_dedup_key("sentinel2_optical", bbox, "2026-01-01", "2026-01-05", None)
        self.assertEqual(k1, k2)
        self.assertNotEqual(k1, k3)

    def test_model_inventory_module_9_separation(self):
        from routers.model_orchestration_router import inspect_models_inventory

        inv = inspect_models_inventory(verify_sha256=False)
        self.assertEqual(inv["models_expected"], 6)
        self.assertIn("coral_disease_module_9", inv)
        self.assertIn("NOT", inv["coral_disease_module_9"]["note"].upper())


if __name__ == "__main__":
    unittest.main()
