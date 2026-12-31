"""Module 8: Illegal fishing risk-screening extra routes & MPA reference lookup.

Complements the preserved original routers in `models/illegal_fishing/`:
- `illegal_fishing_routes.py` (`GET /health`, `POST /analyze`)
- `illegal_fishing_persistence_routes.py` (`POST /save`, `GET /history`)
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from config import ILLEGAL_FISHING_MODULE_DIR

if str(ILLEGAL_FISHING_MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(ILLEGAL_FISHING_MODULE_DIR))

router = APIRouter(
    prefix="/api/v1/illegal-fishing",
    tags=["Illegal Fishing Detection"],
)

FINAL_ASSESSMENT_PATH = ILLEGAL_FISHING_MODULE_DIR / "final_fishing_assessment.json"
SPATIAL_RESULTS_PATH = ILLEGAL_FISHING_MODULE_DIR / "protected_area_spatial_results.json"
MPA_REFERENCE_PATH = ILLEGAL_FISHING_MODULE_DIR / "gfw_mpa_reference.json"


@lru_cache(maxsize=1)
def _load_mpa_reference():
    if not MPA_REFERENCE_PATH.is_file():
        return []
    with open(MPA_REFERENCE_PATH, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data if isinstance(data, list) else []


@router.get("/assessments-snapshot")
def get_assessments_snapshot():
    """Return the previously saved historical screening outputs with spatial coordinates."""
    if not FINAL_ASSESSMENT_PATH.is_file() and not SPATIAL_RESULTS_PATH.is_file():
        raise HTTPException(
            status_code=404,
            detail="No saved illegal-fishing assessment snapshot files found.",
        )

    assessments = []
    spatial = []

    if FINAL_ASSESSMENT_PATH.is_file():
        with open(FINAL_ASSESSMENT_PATH, "r", encoding="utf-8") as fh:
            assessments = json.load(fh)

    if SPATIAL_RESULTS_PATH.is_file():
        with open(SPATIAL_RESULTS_PATH, "r", encoding="utf-8") as fh:
            spatial = json.load(fh)

    spatial_by_mmsi = {str(item.get("mmsi")): item for item in spatial if item.get("mmsi")}
    merged = []
    for item in assessments:
        coord = spatial_by_mmsi.get(str(item.get("mmsi"))) or {}
        merged.append(
            {
                **item,
                "latitude": coord.get("latitude"),
                "longitude": coord.get("longitude"),
                "protected_area_matches": coord.get("protected_area_matches", []),
                "illegal_activity_confirmed": False,
            }
        )

    return {
        "source": "Saved assessment artifacts (models/illegal_fishing/)",
        "data_mode": "saved_historical_assessment",
        "is_live": False,
        "polygon_geometries_present": False,
        "polygon_note": (
            "The workspace includes gfw_mpa_reference.json (IDs and labels only). "
            "Original GeoJSON polygon boundary files for the two checked Argentine MPAs "
            "are not present in this directory."
        ),
        "total_records": len(merged),
        "records": merged,
        "illegal_activity_confirmed": False,
        "notice": (
            "Preliminary screening indicators do NOT prove illegal fishing. "
            "Independent verification against official records and MPA boundaries is required."
        ),
    }


@router.get("/mpa-reference")
def search_mpa_reference(
    q: Optional[str] = Query(None, description="Case-insensitive substring search on MPA label"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    """Search the 17,524-entry Global Fishing Watch MPA reference table (IDs and labels)."""
    entries = _load_mpa_reference()
    if not entries:
        raise HTTPException(status_code=404, detail="gfw_mpa_reference.json not found.")

    if q and q.strip():
        needle = q.strip().lower()
        filtered = [
            e
            for e in entries
            if needle in str(e.get("label", "")).lower() or needle == str(e.get("id", "")).lower()
        ]
    else:
        filtered = entries

    total = len(filtered)
    start = (page - 1) * page_size
    return {
        "source": "models/illegal_fishing/gfw_mpa_reference.json",
        "contains_polygon_geometry": False,
        "query": q,
        "page": page,
        "page_size": page_size,
        "total_entries": total,
        "total_pages": (total + page_size - 1) // page_size if total else 0,
        "entries": filtered[start : start + page_size],
    }
