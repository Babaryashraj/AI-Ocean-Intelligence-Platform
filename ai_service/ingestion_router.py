"""Unified marine data ingestion architecture with deduplication, CRS normalization, retries, and failure logs.

Never fabricates live satellite scenes, Copernicus datasets, or AIS telemetry.
External adapters transparently report credentials_required / package_required when unavailable.
"""
from __future__ import annotations

import hashlib
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from config import has_env
from identity_router import require_roles
from identity_service import store as identity_store
from location_service import validate_wgs84_point
from storage import StorageUnavailable

router = APIRouter(prefix="/api/v1/ingestion", tags=["Marine Data Ingestion"])

_LOCAL_JOBS: dict[str, dict[str, Any]] = {}
_MAX_LOCAL_JOBS = 200

_SCHEDULER_LOCK = threading.Lock()
_SCHEDULER_STOP_EVENT = threading.Event()
_SCHEDULER_THREAD: threading.Thread | None = None
_ACTIVE_SOURCE_RUNS: set[str] = set()
_SCHEDULER_STATE: dict[str, Any] = {
    "enabled": os.environ.get("INGESTION_SCHEDULER_ENABLED", "false").strip().lower() in ("1", "true", "yes"),
    "interval_seconds": max(30, int(os.environ.get("INGESTION_SCHEDULER_INTERVAL_SECONDS", "300") or "300")),
    "running": False,
    "cycle_count": 0,
    "last_run_at": None,
    "last_run_summary": None,
    "next_run_at": None,
    "last_error": None,
}

SOURCE_SPECS: dict[str, dict[str, Any]] = {
    "manual_image_upload": {
        "name": "Manual RGB Image Upload",
        "kind": "upload",
        "crs": "Optional user-supplied EPSG:4326 point",
        "required_env": [],
        "description": "Direct JPEG/PNG/WEBP evidence uploads through /api/v1/portal and module inference routes.",
    },
    "geotiff_upload": {
        "name": "GeoTIFF Satellite/SAR Upload",
        "kind": "upload",
        "crs": "Normalized to EPSG:4326 bounds via rasterio",
        "required_env": [],
        "description": "Sentinel-1 (2-band) and Sentinel-2 (10-band) GeoTIFF uploads with bounds normalization.",
    },
    "sentinel1_sar": {
        "name": "Copernicus Data Space — Sentinel-1 SAR (STAC)",
        "kind": "satellite_stac",
        "crs": "EPSG:4326 bbox",
        "required_env": ["CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET"],
        "alt_env": ["CDSE_ACCESS_TOKEN"],
        "endpoint": "https://stac.dataspace.copernicus.eu/v1/",
        "description": "Adapter for Sentinel-1 SAR oil-spill monitoring product discovery.",
    },
    "sentinel2_optical": {
        "name": "Copernicus Data Space — Sentinel-2 Optical (STAC)",
        "kind": "satellite_stac",
        "crs": "EPSG:4326 bbox",
        "required_env": ["CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET"],
        "alt_env": ["CDSE_ACCESS_TOKEN"],
        "endpoint": "https://stac.dataspace.copernicus.eu/v1/",
        "description": "Adapter for Sentinel-2 multispectral HAB monitoring product discovery.",
    },
    "copernicus_marine": {
        "name": "Copernicus Marine Service (CMEMS Toolbox)",
        "kind": "ocean_product",
        "crs": "EPSG:4326 bbox",
        "required_env": ["COPERNICUSMARINE_SERVICE_USERNAME", "COPERNICUSMARINE_SERVICE_PASSWORD"],
        "description": "Adapter metadata for Copernicus Marine Python Toolbox (no direct REST API assumed).",
    },
    "imd_weather": {
        "name": "India Meteorological Department (IMD cityforecast)",
        "kind": "weather_api",
        "crs": "Station coordinates",
        "required_env": ["IMD_JWT_TOKEN", "IMD_API_KEY"],
        "description": "Existing Module 6 integration (requires credentials + outbound IP whitelisting).",
    },
    "gfw_vessels": {
        "name": "Global Fishing Watch (Historical Fishing Events)",
        "kind": "vessel_api",
        "crs": "EPSG:4326 point/bbox",
        "required_env": ["GFW_API_TOKEN"],
        "description": "Existing Module 7 historical event API (not live AIS; snapshot fallback available).",
    },
}


class IngestionJobRequest(BaseModel):
    source_id: Literal[
        "manual_image_upload",
        "geotiff_upload",
        "sentinel1_sar",
        "sentinel2_optical",
        "copernicus_marine",
        "imd_weather",
        "gfw_vessels",
    ]
    min_lat: float | None = Field(default=None, ge=-90, le=90)
    max_lat: float | None = Field(default=None, ge=-90, le=90)
    min_lon: float | None = Field(default=None, ge=-180, le=180)
    max_lon: float | None = Field(default=None, ge=-180, le=180)
    start_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    source_crs: str = Field(default="EPSG:4326", max_length=40)
    schedule_cron: str | None = Field(default=None, max_length=64)
    content_sha256: str | None = Field(default=None, min_length=16, max_length=64)
    max_attempts: int = Field(default=3, ge=1, le=5)
    note: str | None = Field(default=None, max_length=400)


def _source_readiness(source_id: str) -> dict[str, Any]:
    spec = SOURCE_SPECS[source_id]
    req_env = spec.get("required_env", [])
    alt_env = spec.get("alt_env", [])
    if not req_env:
        ready = True
        status = "available"
    else:
        primary_ok = all(has_env(name) for name in req_env)
        alt_ok = bool(alt_env) and all(has_env(name) for name in alt_env)
        ready = primary_ok or alt_ok
        status = "configured" if ready else "credentials_required"
    return {
        "id": source_id,
        **spec,
        "credentials_configured": ready,
        "status": status,
        "live_scheduler_running": bool(_SCHEDULER_STATE.get("running")),
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


def normalize_bbox_epsg4326(
    min_lat: float | None,
    max_lat: float | None,
    min_lon: float | None,
    max_lon: float | None,
) -> dict[str, Any] | None:
    vals = (min_lat, max_lat, min_lon, max_lon)
    if all(v is None for v in vals):
        return None
    if any(v is None for v in vals):
        raise ValueError("Provide all four bbox bounds (min_lat, max_lat, min_lon, max_lon) or none.")
    s_lat, w_lon = validate_wgs84_point(min_lat, min_lon)
    n_lat, e_lon = validate_wgs84_point(max_lat, max_lon)
    if s_lat > n_lat or w_lon > e_lon:
        raise ValueError("Bounding box requires min_lat <= max_lat and min_lon <= max_lon.")
    return {
        "crs": "EPSG:4326",
        "min_lat": s_lat,
        "max_lat": n_lat,
        "min_lon": w_lon,
        "max_lon": e_lon,
        "geojson": {
            "type": "Polygon",
            "coordinates": [[[w_lon, s_lat], [e_lon, s_lat], [e_lon, n_lat], [w_lon, n_lat], [w_lon, s_lat]]],
        },
    }


def compute_dedup_key(source_id: str, bbox: dict[str, Any] | None, start_date: str | None, end_date: str | None, content_sha256: str | None) -> str:
    payload = f"{source_id}|{start_date or ''}|{end_date or ''}|{content_sha256 or ''}|{bbox['min_lat'] if bbox else ''}|{bbox['max_lat'] if bbox else ''}|{bbox['min_lon'] if bbox else ''}|{bbox['max_lon'] if bbox else ''}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _save_job(job: dict[str, Any]) -> str:
    if getattr(identity_store, "backend", None) == "mongodb":
        identity_store.save("ingestion_jobs", job)
        return "mongodb"
    if len(_LOCAL_JOBS) >= _MAX_LOCAL_JOBS:
        oldest = min(_LOCAL_JOBS, key=lambda k: str(_LOCAL_JOBS[k].get("created_at", "")))
        _LOCAL_JOBS.pop(oldest, None)
    _LOCAL_JOBS[job["id"]] = job
    return "ephemeral_memory"


def _list_jobs(limit: int = 100) -> list[dict[str, Any]]:
    if getattr(identity_store, "backend", None) == "mongodb":
        return identity_store.list("ingestion_jobs", limit=limit)
    rows = [dict(j) for j in _LOCAL_JOBS.values()]
    rows.sort(key=lambda r: str(r.get("created_at", "")), reverse=True)
    return rows[:limit]


def _get_job(job_id: str) -> dict[str, Any] | None:
    if getattr(identity_store, "backend", None) == "mongodb":
        return identity_store.get("ingestion_jobs", job_id)
    row = _LOCAL_JOBS.get(job_id)
    return dict(row) if row else None


@router.get("/sources")
def list_ingestion_sources():
    sources = [_source_readiness(sid) for sid in SOURCE_SPECS]
    running = bool(_SCHEDULER_STATE.get("running"))
    return {
        "sources": sources,
        "count": len(sources),
        "persistence_mode": "mongodb" if getattr(identity_store, "backend", None) == "mongodb" else "ephemeral_memory",
        "scheduler": get_scheduler_status(),
        "scheduler_note": (
            f"Background scheduler is RUNNING every {_SCHEDULER_STATE['interval_seconds']}s."
            if running
            else "Background scheduler is DISABLED (default for low-memory hosts). Enable via INGESTION_SCHEDULER_ENABLED=true or admin /scheduler/configure."
        ),
    }


def _run_due_jobs_once(trigger: str = "scheduler") -> dict[str, Any]:
    """Process due queued jobs with per-source concurrency protection (never fabricates live data)."""
    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()
    processed = 0
    skipped_concurrent = 0
    blocked_credentials = 0
    queued_checked = 0

    try:
        jobs = _list_jobs(limit=200)
    except Exception as exc:
        err_msg = f"Failed to read ingestion jobs ({type(exc).__name__})."
        with _SCHEDULER_LOCK:
            _SCHEDULER_STATE["last_run_at"] = now_iso
            _SCHEDULER_STATE["last_error"] = err_msg
        return {"trigger": trigger, "status": "storage_unavailable", "error": err_msg, "ran_at": now_iso}

    for job in jobs:
        if job.get("status") != "queued":
            continue
        queued_checked += 1
        next_retry = job.get("next_retry_at")
        if next_retry and trigger == "scheduler":
            try:
                due_dt = datetime.fromisoformat(str(next_retry).replace("Z", "+00:00"))
                if due_dt > now_dt:
                    continue
            except Exception:
                pass
        source_id = str(job.get("source_id") or "")
        if source_id not in SOURCE_SPECS:
            continue
        with _SCHEDULER_LOCK:
            if source_id in _ACTIVE_SOURCE_RUNS:
                skipped_concurrent += 1
                continue
            _ACTIVE_SOURCE_RUNS.add(source_id)
        try:
            readiness = _source_readiness(source_id)
            job["updated_at"] = datetime.now(timezone.utc).isoformat()
            job["last_attempt_trigger"] = trigger
            if not readiness["credentials_configured"]:
                blocked_credentials += 1
                job["status"] = "failed"
                job["next_retry_at"] = None
                job["error_message"] = (
                    f"Required credentials not configured ({', '.join(readiness.get('required_env', []))}). "
                    "No external data was fabricated."
                )
            else:
                # Adapter credentials exist; remote connector execution remains explicitly tracked
                # until live provider client download is triggered by the operator.
                job["status"] = "ready_for_connector"
                job["next_retry_at"] = None
                job["error_message"] = None
            _save_job(job)
            processed += 1
        finally:
            with _SCHEDULER_LOCK:
                _ACTIVE_SOURCE_RUNS.discard(source_id)

    summary = {
        "trigger": trigger,
        "ran_at": now_iso,
        "queued_checked": queued_checked,
        "processed": processed,
        "skipped_concurrent": skipped_concurrent,
        "blocked_credentials": blocked_credentials,
    }
    with _SCHEDULER_LOCK:
        _SCHEDULER_STATE["cycle_count"] = int(_SCHEDULER_STATE.get("cycle_count", 0)) + 1
        _SCHEDULER_STATE["last_run_at"] = now_iso
        _SCHEDULER_STATE["last_run_summary"] = summary
        _SCHEDULER_STATE["last_error"] = None
        if _SCHEDULER_STATE.get("running"):
            _SCHEDULER_STATE["next_run_at"] = (
                now_dt + timedelta(seconds=int(_SCHEDULER_STATE["interval_seconds"]))
            ).isoformat()
    return summary


def _scheduler_loop() -> None:
    while not _SCHEDULER_STOP_EVENT.is_set():
        with _SCHEDULER_LOCK:
            enabled = bool(_SCHEDULER_STATE.get("enabled"))
            interval = max(30, int(_SCHEDULER_STATE.get("interval_seconds", 300)))
            _SCHEDULER_STATE["next_run_at"] = (
                datetime.now(timezone.utc) + timedelta(seconds=interval)
            ).isoformat() if enabled else None
        if _SCHEDULER_STOP_EVENT.wait(timeout=interval):
            break
        if enabled:
            _run_due_jobs_once(trigger="scheduler")
    with _SCHEDULER_LOCK:
        _SCHEDULER_STATE["running"] = False
        _SCHEDULER_STATE["next_run_at"] = None


def get_scheduler_status() -> dict[str, Any]:
    with _SCHEDULER_LOCK:
        return {
            **_SCHEDULER_STATE,
            "active_sources": sorted(_ACTIVE_SOURCE_RUNS),
        }


def start_scheduler() -> dict[str, Any]:
    global _SCHEDULER_THREAD
    with _SCHEDULER_LOCK:
        if not _SCHEDULER_STATE.get("enabled"):
            _SCHEDULER_STATE["running"] = False
            _SCHEDULER_STATE["next_run_at"] = None
            return {**_SCHEDULER_STATE, "active_sources": sorted(_ACTIVE_SOURCE_RUNS)}
        if _SCHEDULER_THREAD is not None and _SCHEDULER_THREAD.is_alive():
            _SCHEDULER_STATE["running"] = True
            return {**_SCHEDULER_STATE, "active_sources": sorted(_ACTIVE_SOURCE_RUNS)}
        _SCHEDULER_STOP_EVENT.clear()
        _SCHEDULER_THREAD = threading.Thread(
            target=_scheduler_loop,
            name="ocean-ingestion-scheduler",
            daemon=True,
        )
        _SCHEDULER_STATE["running"] = True
        _SCHEDULER_STATE["next_run_at"] = (
            datetime.now(timezone.utc) + timedelta(seconds=int(_SCHEDULER_STATE["interval_seconds"]))
        ).isoformat()
        _SCHEDULER_THREAD.start()
        return {**_SCHEDULER_STATE, "active_sources": sorted(_ACTIVE_SOURCE_RUNS)}


def stop_scheduler(timeout: float = 3.0) -> None:
    global _SCHEDULER_THREAD
    _SCHEDULER_STOP_EVENT.set()
    thread = _SCHEDULER_THREAD
    if thread is not None and thread.is_alive():
        thread.join(timeout=timeout)
    with _SCHEDULER_LOCK:
        _SCHEDULER_STATE["running"] = False
        _SCHEDULER_STATE["next_run_at"] = None
        _SCHEDULER_THREAD = None


class SchedulerConfigRequest(BaseModel):
    enabled: bool
    interval_seconds: int = Field(default=300, ge=30, le=86400)


@router.get("/scheduler")
def read_scheduler_status():
    return get_scheduler_status()


@router.post("/scheduler/configure")
def configure_scheduler(
    payload: SchedulerConfigRequest,
    _user: dict[str, Any] = Depends(require_roles("platform_admin")),
):
    with _SCHEDULER_LOCK:
        _SCHEDULER_STATE["enabled"] = bool(payload.enabled)
        _SCHEDULER_STATE["interval_seconds"] = int(payload.interval_seconds)
    if payload.enabled:
        return start_scheduler()
    stop_scheduler()
    return get_scheduler_status()


@router.post("/scheduler/run-now")
def trigger_scheduler_once(
    _user: dict[str, Any] = Depends(require_roles("government_admin", "platform_admin")),
):
    with _SCHEDULER_LOCK:
        if _ACTIVE_SOURCE_RUNS:
            raise HTTPException(
                409,
                f"Ingestion already running for: {', '.join(sorted(_ACTIVE_SOURCE_RUNS))}. Duplicate concurrent run blocked.",
            )
    return _run_due_jobs_once(trigger="manual_admin")


@router.post("/jobs", status_code=201)
def create_ingestion_job(
    payload: IngestionJobRequest,
    user: dict[str, Any] = Depends(require_roles("researcher", "government_admin", "platform_admin")),
):
    try:
        bbox = normalize_bbox_epsg4326(payload.min_lat, payload.max_lat, payload.min_lon, payload.max_lon)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if payload.start_date and payload.end_date and payload.start_date > payload.end_date:
        raise HTTPException(400, "start_date must be earlier than or equal to end_date.")

    dedup_key = compute_dedup_key(payload.source_id, bbox, payload.start_date, payload.end_date, payload.content_sha256)
    try:
        existing_jobs = _list_jobs(limit=200)
        duplicate = next((j for j in existing_jobs if j.get("dedup_key") == dedup_key and j.get("status") != "failed"), None)
        if duplicate:
            return {"status": "duplicate_skipped", "duplicate_of": duplicate["id"], "job": duplicate}

        readiness = _source_readiness(payload.source_id)
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        if not readiness["credentials_configured"]:
            status = "failed"
            error_msg = f"Required credentials not configured: {', '.join(readiness.get('required_env', []))}. No live data was fabricated."
            next_retry_at = None
        elif payload.source_id in {"manual_image_upload", "geotiff_upload"}:
            status = "ready_for_upload"
            error_msg = None
            next_retry_at = None
        else:
            status = "queued"
            error_msg = None
            next_retry_at = (now_dt + timedelta(minutes=5)).isoformat()

        job = {
            "id": str(uuid.uuid4()),
            "source_id": payload.source_id,
            "source_name": readiness["name"],
            "requested_by": user["id"],
            "status": status,
            "dedup_key": dedup_key,
            "source_crs": payload.source_crs,
            "normalized_bbox_epsg4326": bbox,
            "date_range": {"start": payload.start_date, "end": payload.end_date} if payload.start_date else None,
            "schedule_cron": payload.schedule_cron,
            "attempt_count": 1,
            "max_attempts": payload.max_attempts,
            "next_retry_at": next_retry_at,
            "error_message": error_msg,
            "note": payload.note,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        mode = _save_job(job)
        return {"status": job["status"], "persistence_mode": mode, "job": job}
    except StorageUnavailable as exc:
        raise HTTPException(503, "Ingestion job storage unavailable.") from exc


@router.get("/jobs")
def list_ingestion_jobs(
    status: str | None = Query(default=None),
    source_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _user: dict[str, Any] = Depends(require_roles("researcher", "government_admin", "platform_admin")),
):
    try:
        rows = _list_jobs(limit=limit)
        if status:
            rows = [r for r in rows if r.get("status") == status]
        if source_id:
            rows = [r for r in rows if r.get("source_id") == source_id]
        return {"jobs": rows, "count": len(rows)}
    except StorageUnavailable as exc:
        raise HTTPException(503, "Ingestion job storage unavailable.") from exc


@router.get("/jobs/{job_id}")
def get_ingestion_job(
    job_id: str,
    _user: dict[str, Any] = Depends(require_roles("researcher", "government_admin", "platform_admin")),
):
    job = _get_job(job_id)
    if not job:
        raise HTTPException(404, "Ingestion job not found.")
    return job


@router.post("/jobs/{job_id}/retry")
def retry_ingestion_job(
    job_id: str,
    _user: dict[str, Any] = Depends(require_roles("government_admin", "platform_admin")),
):
    job = _get_job(job_id)
    if not job:
        raise HTTPException(404, "Ingestion job not found.")
    if int(job.get("attempt_count", 1)) >= int(job.get("max_attempts", 3)):
        raise HTTPException(409, "Maximum retry attempts reached for this ingestion job.")
    readiness = _source_readiness(job["source_id"])
    now_dt = datetime.now(timezone.utc)
    job["attempt_count"] = int(job.get("attempt_count", 1)) + 1
    job["updated_at"] = now_dt.isoformat()
    if not readiness["credentials_configured"]:
        job["status"] = "failed"
        job["error_message"] = f"Retry blocked: missing credentials ({', '.join(readiness.get('required_env', []))})."
        job["next_retry_at"] = None
    else:
        job["status"] = "queued"
        job["error_message"] = None
        job["next_retry_at"] = (now_dt + timedelta(minutes=5 * job["attempt_count"])).isoformat()
    _save_job(job)
    return {"job": job}


@router.get("/failures")
def list_ingestion_failures(
    _user: dict[str, Any] = Depends(require_roles("researcher", "government_admin", "platform_admin")),
):
    rows = [j for j in _list_jobs(limit=200) if j.get("status") == "failed"]
    return {"failures": rows, "count": len(rows)}
