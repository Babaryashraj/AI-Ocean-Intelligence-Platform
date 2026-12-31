"""Module 6: Cyclone and Weather router wrapping models/cyclone_weather."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Union

import requests
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from config import WEATHER_MODULE_DIR, has_env

if str(WEATHER_MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(WEATHER_MODULE_DIR))

import imd_api  # noqa: E402
import weather_risk  # noqa: E402

router = APIRouter(
    prefix="/api/v1/weather",
    tags=["Cyclone and Weather Monitoring"],
)


class WeatherRiskRequest(BaseModel):
    payload: Union[Dict[str, Any], List[Dict[str, Any]]] = Field(
        ...,
        description="IMD cityforecast JSON object or list of station records.",
    )
    station_name: Optional[str] = None
    station_code: Optional[str] = None


def _is_imd_configured() -> bool:
    return has_env("IMD_JWT_TOKEN") and has_env("IMD_API_KEY")


@router.get("/health")
def weather_health():
    configured = _is_imd_configured()
    return {
        "module": "Cyclone and Weather Monitoring",
        "status": "configured" if configured else "credentials_required",
        "data_provider": "India Meteorological Department (IMD) cityforecast API",
        "implementation": "External API + rule-based color warning classifier (no ML model checkpoint)",
        "credentials_configured": configured,
        "required_env_vars": ["IMD_JWT_TOKEN", "IMD_API_KEY"],
        "known_note": (
            "IMD API enforces IP whitelisting; unauthorized source IPs may return HTTP 403."
        ),
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/forecast")
def get_weather_forecast(
    station_id: Optional[str] = Query(None, description="Optional IMD station ID"),
    station_name: Optional[str] = Query(None, description="Optional station name filter"),
    station_code: Optional[str] = Query(None, description="Optional station code filter"),
):
    if not _is_imd_configured():
        raise HTTPException(
            status_code=503,
            detail=(
                "IMD API credentials are not configured on the server. "
                "Set IMD_JWT_TOKEN and IMD_API_KEY in ai_service/.env. "
                "No live weather data was fabricated."
            ),
        )

    jwt_token = os.environ["IMD_JWT_TOKEN"].strip()
    api_key = os.environ["IMD_API_KEY"].strip()

    try:
        raw_data = imd_api.fetch_city_forecast(
            jwt_token=jwt_token,
            api_key=api_key,
            station_id=station_id,
        )
    except requests.exceptions.Timeout:
        raise HTTPException(
            status_code=504,
            detail=(
                "IMD API request timed out. Check network connectivity and IMD endpoint responsiveness. "
                "No live weather data was fabricated."
            ),
        )
    except requests.exceptions.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else 502
        if status_code == 403:
            raise HTTPException(
                status_code=403,
                detail=(
                    "IMD API returned HTTP 403 Forbidden. This typically indicates IP authorization "
                    "is pending or rejected for the server's outbound IP address. "
                    "No live weather data was fabricated."
                ),
            )
        if status_code == 429:
            raise HTTPException(
                status_code=429,
                detail=(
                    "IMD API returned HTTP 429 Too Many Requests (rate limit exceeded). "
                    "Retry after backing off. No live weather data was fabricated."
                ),
            )
        if status_code >= 500:
            raise HTTPException(
                status_code=502,
                detail=(
                    f"IMD API server error (HTTP {status_code}). "
                    "No live weather data was fabricated."
                ),
            )
        raise HTTPException(
            status_code=502,
            detail=f"IMD API HTTP error ({status_code}). Check IMD endpoint availability and credentials.",
        )
    except requests.exceptions.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Unable to reach IMD API: {type(exc).__name__}",
        )

    try:
        if station_name or station_code:
            matched = imd_api_station = weather_risk.find_station(
                raw_data, station_name=station_name, station_code=station_code
            )
            stations = [imd_api_station] if matched else []
        else:
            stations = weather_risk.process_forecast(raw_data)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to parse IMD forecast payload: {exc}",
        )

    return {
        "source": "India Meteorological Department (IMD) cityforecast API",
        "data_mode": "live_imd_api",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "station_count": len(stations),
        "stations": stations,
        "risk_levels_legend": {
            "green": "LOW",
            "yellow": "MODERATE",
            "orange": "HIGH",
            "red": "SEVERE",
        },
        "warning": (
            "Advisory risk levels are derived from IMD warning colors using rule-based mapping. "
            "Verify critical cyclone/marine alerts directly with official IMD bulletins."
        ),
    }


@router.post("/assess-risk")
def assess_weather_risk(request: WeatherRiskRequest):
    """Evaluate IMD warning risk levels on a real user-supplied IMD JSON payload."""
    try:
        if request.station_name or request.station_code:
            matched = weather_risk.find_station(
                request.payload,
                station_name=request.station_name,
                station_code=request.station_code,
            )
            stations = [matched] if matched else []
        else:
            stations = weather_risk.process_forecast(request.payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Risk assessment failed: {exc}")

    return {
        "source": "User-supplied IMD cityforecast payload",
        "data_mode": "offline_payload_evaluation",
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "station_count": len(stations),
        "stations": stations,
        "warning": (
            "Evaluated offline from the provided payload; this is NOT a live weather fetch."
        ),
    }
