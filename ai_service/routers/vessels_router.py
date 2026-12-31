"""Module 7: Vessel tracking & historical fishing-activity router.

Preserves and extends `models/vessel_tracking/` (`gfw_api.py`, `vessel_service.py`,
`vessel_routes.py`). Never claims live AIS tracking when serving GFW historical events.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests
from fastapi import APIRouter, HTTPException, Query

from config import VESSEL_MODULE_DIR, has_env

if str(VESSEL_MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(VESSEL_MODULE_DIR))

import gfw_api  # noqa: E402
from vessel_service import get_vessel_activity  # noqa: E402

router = APIRouter(
    prefix="/api/v1/vessels",
    tags=["Vessel Intelligence"],
)

SNAPSHOT_PATH = VESSEL_MODULE_DIR / "gfw_activity_snapshot.json"
HISTORY_SAMPLE_PATH = VESSEL_MODULE_DIR / "vessel_history.json"


def _load_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


@router.get("/health")
def vessel_health():
    return {
        "module": "Vessel Detection and Tracking",
        "status": "available",
        "data_provider": "Global Fishing Watch",
        "data_mode_note": (
            "Provides historical fishing-event retrieval from GFW API v3 "
            "and saved historical snapshots (NOT live AIS telemetry)."
        ),
        "credentials_configured": has_env("GFW_API_TOKEN"),
        "snapshot_available": SNAPSHOT_PATH.is_file(),
        "history_sample_available": HISTORY_SAMPLE_PATH.is_file(),
        "required_env_vars": ["GFW_API_TOKEN"],
    }


@router.get("/fishing-activity")
def fishing_activity(
    start_date: str = Query(..., description="YYYY-MM-DD"),
    end_date: str = Query(..., description="YYYY-MM-DD"),
    flag: Optional[str] = Query(None, description="Optional ISO3 flag filter, e.g. ARG or IND"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    min_lat: Optional[float] = Query(None, ge=-90, le=90),
    max_lat: Optional[float] = Query(None, ge=-90, le=90),
    min_lon: Optional[float] = Query(None, ge=-180, le=180),
    max_lon: Optional[float] = Query(None, ge=-180, le=180),
):
    if not has_env("GFW_API_TOKEN"):
        raise HTTPException(
            status_code=503,
            detail=(
                "GFW_API_TOKEN is not configured on the server. Set it in ai_service/.env "
                "to query live Global Fishing Watch historical events, or inspect "
                "GET /api/v1/vessels/snapshot for the previously saved historical snapshot."
            ),
        )

    try:
        datetime.strptime(start_date, "%Y-%m-%d")
        datetime.strptime(end_date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="start_date and end_date must use YYYY-MM-DD format.",
        )

    if start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="start_date must be earlier than or equal to end_date.",
        )

    try:
        if offset == 0:
            result = get_vessel_activity(
                start_date=start_date,
                end_date=end_date,
                flags=[flag] if flag else None,
                limit=limit,
            )
            records = result.get("records", [])
        else:
            response = gfw_api.get_fishing_events(
                start_date=start_date,
                end_date=end_date,
                flags=[flag] if flag else None,
                limit=limit,
                offset=offset,
            )
            raw_events = response.get("entries", [])
            records = [
                {
                    **gfw_api.normalize_fishing_event(event),
                    "screening": gfw_api.screen_fishing_risk(event),
                }
                for event in raw_events
            ]
            result = {
                "source": "Global Fishing Watch",
                "dataset": response.get("metadata", {}).get("datasets"),
                "date_range": {"start": start_date, "end": end_date},
                "total_matching_events": response.get("total", 0),
                "events_retrieved": len(records),
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "records": records,
            }
    except requests.exceptions.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else 502
        raise HTTPException(
            status_code=502,
            detail=f"Global Fishing Watch API HTTP error ({code}).",
        )
    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"Fishing activity provider error: {error}",
        )

    # Optional bounding-box filtering applied cleanly when coordinates are present
    if any(v is not None for v in (min_lat, max_lat, min_lon, max_lon)):
        filtered: List[Dict[str, Any]] = []
        for rec in result.get("records", []):
            lat = rec.get("latitude")
            lon = rec.get("longitude")
            if lat is None or lon is None:
                continue
            if min_lat is not None and lat < min_lat:
                continue
            if max_lat is not None and lat > max_lat:
                continue
            if min_lon is not None and lon < min_lon:
                continue
            if max_lon is not None and lon > max_lon:
                continue
            filtered.append(rec)
        result["records"] = filtered
        result["events_retrieved"] = len(filtered)
        result["bbox_filter"] = {
            "min_lat": min_lat,
            "max_lat": max_lat,
            "min_lon": min_lon,
            "max_lon": max_lon,
        }

    result["data_mode"] = "historical_gfw_api"
    result["pagination"] = {"limit": limit, "offset": offset}
    result["notice"] = (
        "Historical fishing events retrieved from Global Fishing Watch API v3. "
        "This is NOT live AIS tracking."
    )
    return result


@router.get("/snapshot")
def vessel_snapshot(
    flag: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    """Serve the verified historical GFW snapshot stored in models/vessel_tracking/."""
    if not SNAPSHOT_PATH.is_file():
        raise HTTPException(status_code=404, detail="Saved GFW snapshot file not found.")

    data = _load_json(SNAPSHOT_PATH)
    records = data.get("records", [])
    if flag:
        records = [r for r in records if (r.get("flag") or "").upper() == flag.upper()]

    total = len(records)
    start = (page - 1) * page_size
    paged = records[start : start + page_size]

    return {
        **data,
        "data_mode": "saved_historical_snapshot",
        "is_live": False,
        "total_snapshot_records": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size if total else 0,
        "records": paged,
        "notice": (
            "Saved historical snapshot from models/vessel_tracking/gfw_activity_snapshot.json. "
            "NOT live AIS tracking."
        ),
    }


@router.get("/history-sample")
def vessel_history_sample():
    """Return the sample AIS track fixture stored in models/vessel_tracking/vessel_history.json."""
    if not HISTORY_SAMPLE_PATH.is_file():
        raise HTTPException(status_code=404, detail="Sample vessel history file not found.")

    data = _load_json(HISTORY_SAMPLE_PATH)
    return {
        "source": "models/vessel_tracking/vessel_history.json",
        "data_mode": "sample_fixture",
        "is_live": False,
        "vessels": data,
        "notice": "Static sample fixture for testing track processing — NOT live vessel positions.",
    }
