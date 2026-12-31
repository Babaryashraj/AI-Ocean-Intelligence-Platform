"""Location intelligence API routes: reverse geocoding, GeoJSON validation, boundary registry, and routing preview."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from identity_router import find_matching_organizations, require_roles
from identity_service import store as identity_store
from location_service import (
    get_boundary_dataset_registry,
    get_imported_boundary_dataset,
    get_reverse_geocode_status,
    haversine_km,
    reverse_geocode,
    save_imported_boundary_dataset,
    validate_geojson_geometry,
    validate_wgs84_point,
)
from portal_router import AUTHORITY_DIRECTORY
from storage import StorageUnavailable

router = APIRouter(prefix="/api/v1/location", tags=["Location Intelligence"])


class GeojsonValidationRequest(BaseModel):
    geometry: dict[str, Any]


class RoutePreviewRequest(BaseModel):
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    state: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=80)


@router.get("/health")
def location_health():
    return {
        "module": "Location Intelligence",
        "crs": "EPSG:4326",
        "reverse_geocode": get_reverse_geocode_status(),
        "supported_geojson": ["Point", "Polygon", "MultiPolygon"],
        "official_boundaries_bundled": False,
        "note": "Official coastline/EEZ/CRZ boundaries are not bundled; routing uses verified admin-supplied GeoJSON polygons with manual fallback.",
    }


@router.get("/reverse-geocode")
def reverse_geocode_endpoint(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
):
    try:
        return reverse_geocode(latitude, longitude)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/validate-geojson")
def validate_geojson_endpoint(payload: GeojsonValidationRequest):
    try:
        normalized = validate_geojson_geometry(payload.geometry)
        return {"valid": True, "crs": "EPSG:4326", "geometry": normalized}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/datasets")
def list_boundary_datasets():
    orgs: list[dict[str, Any]] = []
    try:
        if getattr(identity_store, "backend", None) == "mongodb":
            orgs = identity_store.list_where("organizations", {"verification_status": "verified"}, limit=200)
    except Exception:
        orgs = []
    datasets = get_boundary_dataset_registry(orgs)
    return {"datasets": datasets, "count": len(datasets)}


class BoundaryDatasetImportRequest(BaseModel):
    dataset_id: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=3, max_length=160)
    source_name: str = Field(min_length=3, max_length=180)
    coverage: str = Field(min_length=3, max_length=240)
    source_url: str | None = Field(default=None, max_length=300)
    dataset_date: str | None = Field(default=None, max_length=40)
    license: str | None = Field(default=None, max_length=120)
    limitations: str | None = Field(default=None, max_length=600)
    geojson: dict[str, Any]


@router.post("/datasets/import", status_code=201)
def import_boundary_dataset(
    payload: BoundaryDatasetImportRequest,
    user: dict[str, Any] = Depends(require_roles("platform_admin")),
):
    """Import an admin-supplied EPSG:4326 Polygon/MultiPolygon FeatureCollection with full provenance."""
    try:
        saved = save_imported_boundary_dataset(
            dataset_id=payload.dataset_id,
            name=payload.name,
            source_name=payload.source_name,
            coverage=payload.coverage,
            source_url=payload.source_url,
            dataset_date=payload.dataset_date,
            license_name=payload.license,
            limitations=payload.limitations,
            geojson=payload.geojson,
            imported_by=user.get("id"),
        )
        return {"status": "imported", "dataset": saved}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/datasets/{dataset_id}/geojson")
def get_boundary_dataset_geojson(dataset_id: str):
    doc = get_imported_boundary_dataset(dataset_id)
    if not doc:
        raise HTTPException(404, "Imported boundary dataset not found.")
    return {
        "id": doc["id"],
        "name": doc["name"],
        "source_name": doc.get("source_name"),
        "coverage": doc.get("coverage"),
        "dataset_date": doc.get("dataset_date"),
        "license": doc.get("license"),
        "limitations": doc.get("limitations"),
        "verified": bool(doc.get("verified", False)),
        "geojson": doc["geojson"],
    }


@router.get("/authorities/nearby")
def nearby_authorities(
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    state: str | None = Query(default=None),
    district: str | None = Query(default=None),
    category: str | None = Query(default=None),
):
    lat, lon = validate_wgs84_point(latitude, longitude)
    matched_orgs: list[dict[str, Any]] = []
    try:
        if getattr(identity_store, "backend", None) == "mongodb":
            matched_orgs = find_matching_organizations(lat, lon, state, district, active_store=identity_store)
    except Exception:
        matched_orgs = []

    geo_matches = [o for o in matched_orgs if o.get("match_method") == "geojson_polygon"]
    routing_status = (
        "geojson_polygon_matched"
        if geo_matches
        else ("metadata_match_only" if matched_orgs else "manual_verification_required")
    )

    if category:
        needle = category.strip().lower().replace("_", " ")
        filtered = [
            item
            for item in AUTHORITY_DIRECTORY
            if needle in str(item.get("category", "")).lower()
            or needle in str(item.get("name", "")).lower()
            or needle in str(item.get("jurisdiction", "")).lower()
        ]
        channels = filtered or list(AUTHORITY_DIRECTORY)
    else:
        channels = list(AUTHORITY_DIRECTORY)
    return {
        "coordinates": {"latitude": lat, "longitude": lon, "crs": "EPSG:4326"},
        "routing_status": routing_status,
        "matched_organizations": matched_orgs,
        "official_channels": channels,
        "note": (
            "Assisted manual channels are listed from verified public reference URLs only. "
            "No official boundaries or emergency contacts are fabricated."
        ),
    }


@router.post("/route-preview")
def route_preview(payload: RoutePreviewRequest):
    matches: list[dict[str, Any]] = []
    storage_available = False
    try:
        if getattr(identity_store, "backend", None) == "mongodb":
            matches = find_matching_organizations(
                payload.latitude, payload.longitude, payload.state, payload.district, active_store=identity_store
            )
            storage_available = True
    except StorageUnavailable:
        storage_available = False

    geo_matches = [m for m in matches if m.get("match_method") == "geojson_polygon"]
    if len(geo_matches) == 1:
        decision = "auto_route_geojson"
    elif len(geo_matches) > 1:
        decision = "manual_routing_required_ambiguous_overlap"
    elif len(matches) == 1:
        decision = "manual_routing_suggested_metadata_only"
    else:
        decision = "manual_routing_required"

    return {
        "storage_available": storage_available,
        "decision": decision,
        "matched_organizations": matches,
        "auto_route_eligible": decision == "auto_route_geojson",
        "note": "Automatic routing occurs only when exactly one verified GeoJSON jurisdiction polygon matches.",
    }


@router.get("/incidents/geojson")
def public_incidents_geojson(
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
    radius_km: float = Query(default=100.0, gt=0, le=500),
    category: str | None = Query(default=None),
    state: str | None = Query(default=None),
):
    """Return explicitly public incident GeoJSON points with optional radius/category/state filters."""
    try:
        if getattr(identity_store, "backend", None) != "mongodb":
            raise HTTPException(503, "Incident location search requires MongoDB storage.")
        docs = identity_store.list("incidents", limit=500)
    except HTTPException:
        raise
    except StorageUnavailable as exc:
        raise HTTPException(503, "Incident storage is currently unavailable.") from exc

    features: list[dict[str, Any]] = []
    for doc in docs:
        if doc.get("location_visibility") != "public":
            continue
        loc = doc.get("location") or {}
        if loc.get("latitude") is None or loc.get("longitude") is None:
            continue
        if category and doc.get("category") != category:
            continue
        if state and (loc.get("state") or "").strip().lower() != state.strip().lower():
            continue
        dist = None
        if latitude is not None and longitude is not None:
            dist = round(haversine_km(latitude, longitude, float(loc["latitude"]), float(loc["longitude"])), 2)
            if dist > radius_km:
                continue
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [float(loc["longitude"]), float(loc["latitude"])]},
                "properties": {
                    "incident_id": doc.get("id"),
                    "title": doc.get("title"),
                    "category": doc.get("category"),
                    "state": doc.get("state"),
                    "priority": doc.get("priority"),
                    "routing_status": doc.get("routing_status"),
                    "location_verification_status": loc.get("verification_status", "unverified"),
                    "distance_km": dist,
                    "created_at": doc.get("created_at"),
                },
            }
        )
    return {"type": "FeatureCollection", "features": features, "count": len(features)}
