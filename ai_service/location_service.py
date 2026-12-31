"""Location intelligence, reverse geocoding, GeoJSON validation, and dataset provenance.

No official government boundaries, addresses, or authority contacts are fabricated.
Reverse geocoding uses only an explicitly configured provider with strict TLS and
returns an honest `not_configured` status otherwise.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any

import requests

from config import ILLEGAL_FISHING_MODULE_DIR, get_ca_bundle_path

_CACHE_LOCK = threading.Lock()
_GEOCODE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 3600
_CACHE_MAX_ENTRIES = 1000


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def validate_wgs84_point(lat: Any, lon: Any) -> tuple[float, float]:
    if not _is_finite_number(lat) or not _is_finite_number(lon):
        raise ValueError("Latitude and longitude must be finite numeric values.")
    flat, flon = float(lat), float(lon)
    if flat < -90.0 or flat > 90.0:
        raise ValueError("Latitude must be within [-90, 90] (EPSG:4326).")
    if flon < -180.0 or flon > 180.0:
        raise ValueError("Longitude must be within [-180, 180] (EPSG:4326).")
    return round(flat, 6), round(flon, 6)


def validate_geojson_geometry(geometry: dict[str, Any]) -> dict[str, Any]:
    """Validate EPSG:4326 GeoJSON Point, Polygon, or MultiPolygon."""
    if not isinstance(geometry, dict):
        raise ValueError("GeoJSON geometry must be an object.")
    geom_type = str(geometry.get("type") or "").strip()
    coords = geometry.get("coordinates")

    if geom_type == "Point":
        if not isinstance(coords, list) or len(coords) < 2:
            raise ValueError("Point coordinates must be [longitude, latitude].")
        lat, lon = validate_wgs84_point(coords[1], coords[0])
        return {"type": "Point", "coordinates": [lon, lat]}

    if geom_type == "Polygon":
        if not isinstance(coords, list) or len(coords) == 0:
            raise ValueError("Polygon coordinates must be a non-empty list of linear rings.")
        normalized_rings = [_validate_ring(ring) for ring in coords]
        return {"type": "Polygon", "coordinates": normalized_rings}

    if geom_type == "MultiPolygon":
        if not isinstance(coords, list) or len(coords) == 0:
            raise ValueError("MultiPolygon coordinates must be a non-empty list of polygons.")
        normalized_polys = []
        for poly in coords:
            if not isinstance(poly, list) or len(poly) == 0:
                raise ValueError("Each MultiPolygon member must be a non-empty list of linear rings.")
            normalized_polys.append([_validate_ring(ring) for ring in poly])
        return {"type": "MultiPolygon", "coordinates": normalized_polys}

    raise ValueError(f"Unsupported GeoJSON geometry type '{geom_type}'. Allowed: Point, Polygon, MultiPolygon.")


def _validate_ring(ring: Any) -> list[list[float]]:
    if not isinstance(ring, list) or len(ring) < 4:
        raise ValueError("A GeoJSON linear ring must contain at least 4 [lon, lat] positions.")
    out: list[list[float]] = []
    for pos in ring:
        if not isinstance(pos, list) or len(pos) < 2:
            raise ValueError("Each ring position must be [longitude, latitude].")
        lat, lon = validate_wgs84_point(pos[1], pos[0])
        out.append([lon, lat])
    if out[0] != out[-1]:
        raise ValueError("GeoJSON linear ring must be closed (first and last coordinate must match).")
    return out


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def get_reverse_geocode_status() -> dict[str, Any]:
    provider = os.environ.get("REVERSE_GEOCODE_PROVIDER", "none").strip().lower() or "none"
    key_configured = bool(os.environ.get("REVERSE_GEOCODE_API_KEY", "").strip())
    supported = {"none", "nominatim", "opencage", "mapbox"}
    if provider not in supported:
        return {"provider": provider, "configured": False, "status": "unsupported_provider", "supported": sorted(supported)}
    if provider == "none":
        return {
            "provider": "none",
            "configured": False,
            "status": "not_configured",
            "note": "Set REVERSE_GEOCODE_PROVIDER (nominatim, opencage, or mapbox) to enable live coordinate-to-address conversion.",
        }
    if provider in {"opencage", "mapbox"} and not key_configured:
        return {
            "provider": provider,
            "configured": False,
            "status": "credentials_required",
            "note": f"REVERSE_GEOCODE_API_KEY is required for provider '{provider}'.",
        }
    return {"provider": provider, "configured": True, "status": "configured", "note": "Live provider configured (strict TLS enabled)."}


def reverse_geocode(lat: float, lon: float) -> dict[str, Any]:
    """Convert EPSG:4326 coordinates to address metadata via configured provider."""
    flat, flon = validate_wgs84_point(lat, lon)
    status_info = get_reverse_geocode_status()
    if not status_info["configured"]:
        return {
            "coordinates": {"latitude": flat, "longitude": flon, "crs": "EPSG:4326"},
            "status": status_info["status"],
            "provider": status_info["provider"],
            "address": None,
            "display_name": None,
            "note": status_info["note"],
        }

    cache_key = f"{status_info['provider']}:{round(flat, 4)}:{round(flon, 4)}"
    now = time.monotonic()
    with _CACHE_LOCK:
        hit = _GEOCODE_CACHE.get(cache_key)
        if hit and now - hit[0] < _CACHE_TTL_SECONDS:
            return {**hit[1], "cached": True}

    provider = status_info["provider"]
    api_key = os.environ.get("REVERSE_GEOCODE_API_KEY", "").strip()
    user_agent = os.environ.get("REVERSE_GEOCODE_USER_AGENT", "AI-Ocean-Intelligence-Platform/1.0").strip()
    timeout = max(3.0, min(15.0, float(os.environ.get("REVERSE_GEOCODE_TIMEOUT_SECONDS", "8"))))
    ca_bundle = get_ca_bundle_path()

    try:
        if provider == "nominatim":
            base = os.environ.get("REVERSE_GEOCODE_BASE_URL", "https://nominatim.openstreetmap.org").rstrip("/")
            resp = requests.get(
                f"{base}/reverse",
                params={"format": "jsonv2", "lat": flat, "lon": flon, "zoom": 14, "addressdetails": 1},
                headers={"User-Agent": user_agent},
                timeout=timeout,
                verify=ca_bundle,
            )
            resp.raise_for_status()
            data = resp.json()
            addr = data.get("address") or {}
            result = {
                "coordinates": {"latitude": flat, "longitude": flon, "crs": "EPSG:4326"},
                "status": "resolved",
                "provider": "nominatim",
                "display_name": data.get("display_name"),
                "address": {
                    "country": addr.get("country"),
                    "country_code": (addr.get("country_code") or "").upper() or None,
                    "state": addr.get("state") or addr.get("state_district"),
                    "district": addr.get("county") or addr.get("district") or addr.get("city") or addr.get("town"),
                    "locality": addr.get("suburb") or addr.get("village") or addr.get("hamlet"),
                    "postcode": addr.get("postcode"),
                },
                "note": "Reverse-geocoded via OpenStreetMap Nominatim (attribution required); not an official jurisdiction boundary.",
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
            }
        elif provider == "opencage":
            resp = requests.get(
                "https://api.opencagedata.com/geocode/v1/json",
                params={"q": f"{flat},{flon}", "key": api_key, "no_annotations": 0, "limit": 1},
                timeout=timeout,
                verify=ca_bundle,
            )
            resp.raise_for_status()
            first = ((resp.json().get("results") or [{}])[0]) if resp.json().get("results") else {}
            comp = first.get("components") or {}
            result = {
                "coordinates": {"latitude": flat, "longitude": flon, "crs": "EPSG:4326"},
                "status": "resolved" if first else "no_match",
                "provider": "opencage",
                "display_name": first.get("formatted"),
                "address": {
                    "country": comp.get("country"),
                    "country_code": (comp.get("country_code") or "").upper() or None,
                    "state": comp.get("state"),
                    "district": comp.get("state_district") or comp.get("county") or comp.get("city"),
                    "locality": comp.get("suburb") or comp.get("town") or comp.get("village"),
                    "postcode": comp.get("postcode"),
                },
                "note": "Reverse-geocoded via OpenCage; administrative labels are not official marine jurisdiction boundaries.",
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
            }
        else:  # mapbox
            resp = requests.get(
                f"https://api.mapbox.com/geocoding/v5/mapbox.places/{flon},{flat}.json",
                params={"access_token": api_key, "limit": 1},
                timeout=timeout,
                verify=ca_bundle,
            )
            resp.raise_for_status()
            feat = ((resp.json().get("features") or [{}])[0]) if resp.json().get("features") else {}
            ctx = {c.get("id", "").split(".")[0]: c.get("text") for c in feat.get("context") or []}
            result = {
                "coordinates": {"latitude": flat, "longitude": flon, "crs": "EPSG:4326"},
                "status": "resolved" if feat else "no_match",
                "provider": "mapbox",
                "display_name": feat.get("place_name"),
                "address": {
                    "country": ctx.get("country"),
                    "country_code": None,
                    "state": ctx.get("region"),
                    "district": ctx.get("district") or ctx.get("place"),
                    "locality": ctx.get("locality") or ctx.get("neighborhood"),
                    "postcode": ctx.get("postcode"),
                },
                "note": "Reverse-geocoded via Mapbox; administrative labels are not official marine jurisdiction boundaries.",
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
            }
    except requests.exceptions.RequestException as exc:
        return {
            "coordinates": {"latitude": flat, "longitude": flon, "crs": "EPSG:4326"},
            "status": "provider_error",
            "provider": provider,
            "address": None,
            "display_name": None,
            "note": f"Reverse geocoding request failed ({type(exc).__name__}). No address was fabricated.",
        }

    with _CACHE_LOCK:
        if len(_GEOCODE_CACHE) >= _CACHE_MAX_ENTRIES:
            oldest = min(_GEOCODE_CACHE, key=lambda k: _GEOCODE_CACHE[k][0])
            _GEOCODE_CACHE.pop(oldest, None)
        _GEOCODE_CACHE[cache_key] = (now, result)
    return {**result, "cached": False}


def get_boundary_dataset_registry(org_docs: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Return honest provenance records for available boundary/reference datasets."""
    datasets: list[dict[str, Any]] = []
    mpa_path = ILLEGAL_FISHING_MODULE_DIR / "gfw_mpa_reference.json"
    mpa_count = 0
    if mpa_path.is_file():
        try:
            with open(mpa_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            mpa_count = len(raw) if isinstance(raw, list) else len(raw.get("records", []))
        except Exception:
            mpa_count = 0
    datasets.append(
        {
            "id": "gfw_mpa_reference",
            "name": "Global Fishing Watch MPA Labels & IDs",
            "source": "models/illegal_fishing/gfw_mpa_reference.json",
            "geometry_included": False,
            "record_count": mpa_count,
            "crs": None,
            "verified": False,
            "date": "2025 (bundled historical reference)",
            "coverage": "Global MPA identifier labels only",
            "limitations": "Contains label/ID entries only — NO GeoJSON polygon geometry. Cannot perform point-in-polygon MPA checks.",
        }
    )

    verified_org_boundaries = []
    unverified_org_boundaries = []
    for org in org_docs or []:
        if org.get("jurisdiction"):
            entry = {
                "organization_id": org.get("id"),
                "department_name": org.get("department_name"),
                "state": org.get("state"),
                "district": org.get("district"),
                "geometry_type": org["jurisdiction"].get("type"),
                "source_note": org.get("jurisdiction_source_note"),
                "updated_at": org.get("jurisdiction_updated_at"),
                "pilot_label": bool(org.get("pilot_label", True)),
            }
            if org.get("jurisdiction_verified"):
                verified_org_boundaries.append(entry)
            else:
                unverified_org_boundaries.append(entry)

    datasets.append(
        {
            "id": "organization_admin_geojson",
            "name": "Administrator-Supplied Organization Jurisdiction Boundaries",
            "source": "MongoDB organizations collection",
            "geometry_included": bool(verified_org_boundaries or unverified_org_boundaries),
            "record_count": len(verified_org_boundaries),
            "unverified_count": len(unverified_org_boundaries),
            "crs": "EPSG:4326",
            "verified": bool(verified_org_boundaries),
            "date": datetime.now(timezone.utc).date().isoformat(),
            "coverage": "Only organizations with explicitly supplied Polygon/MultiPolygon geometries",
            "limitations": "Pilot-labelled organization boundaries supplied by admins; no official national coastline, EEZ, or CRZ polygons are bundled.",
            "verified_boundaries": verified_org_boundaries,
        }
    )
    datasets.append(
        {
            "id": "official_coastal_eez_crz",
            "name": "Official Coastal / EEZ / CRZ Statutory Boundaries",
            "source": None,
            "geometry_included": False,
            "record_count": 0,
            "crs": None,
            "verified": False,
            "date": None,
            "coverage": "Not bundled",
            "limitations": "No licensed official coastal, state maritime boundary, EEZ, or CRZ polygon dataset is bundled. Administrators can import verified EPSG:4326 GeoJSON FeatureCollections via POST /api/v1/location/datasets/import.",
        }
    )
    for imported in list_imported_boundary_datasets():
        datasets.append(
            {
                "id": imported["id"],
                "name": imported["name"],
                "source": imported.get("source_name"),
                "source_url": imported.get("source_url"),
                "geometry_included": True,
                "record_count": imported.get("feature_count", 0),
                "crs": "EPSG:4326",
                "verified": bool(imported.get("verified", False)),
                "date": imported.get("dataset_date"),
                "coverage": imported.get("coverage"),
                "license": imported.get("license"),
                "limitations": imported.get("limitations"),
                "imported": True,
            }
        )
    return datasets


def _boundary_datasets_dir():
    from config import OUTPUTS_DIR

    d = (OUTPUTS_DIR / "boundary_datasets").resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_imported_boundary_dataset(
    *,
    dataset_id: str,
    name: str,
    source_name: str,
    coverage: str,
    geojson: dict[str, Any],
    source_url: str | None = None,
    dataset_date: str | None = None,
    license_name: str | None = None,
    limitations: str | None = None,
    imported_by: str | None = None,
) -> dict[str, Any]:
    """Validate and atomically store an admin-supplied EPSG:4326 Polygon/MultiPolygon FeatureCollection."""
    import re
    import uuid

    clean_id = re.sub(r"[^a-z0-9_-]", "_", (dataset_id or f"dataset_{uuid.uuid4().hex[:8]}").strip().lower())[:64]
    if not clean_id:
        raise ValueError("Invalid dataset_id.")
    if not isinstance(geojson, dict) or geojson.get("type") != "FeatureCollection":
        raise ValueError("Boundary dataset must be a GeoJSON FeatureCollection.")
    raw_features = geojson.get("features")
    if not isinstance(raw_features, list) or not raw_features:
        raise ValueError("FeatureCollection must contain at least one feature.")
    if len(raw_features) > 500:
        raise ValueError("FeatureCollection exceeds maximum of 500 features per import.")

    validated_features: list[dict[str, Any]] = []
    for idx, feat in enumerate(raw_features):
        if not isinstance(feat, dict) or feat.get("type") != "Feature":
            raise ValueError(f"Item {idx} is not a valid GeoJSON Feature.")
        geom = validate_geojson_geometry(feat.get("geometry"))
        if geom["type"] not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"Feature {idx} must be Polygon or MultiPolygon (got {geom['type']}).")
        props = feat.get("properties") if isinstance(feat.get("properties"), dict) else {}
        validated_features.append({"type": "Feature", "geometry": geom, "properties": props})

    record = {
        "id": clean_id,
        "name": name.strip()[:160],
        "source_name": source_name.strip()[:180],
        "source_url": source_url.strip()[:300] if source_url else None,
        "coverage": coverage.strip()[:240],
        "dataset_date": dataset_date.strip()[:40] if dataset_date else None,
        "license": license_name.strip()[:120] if license_name else None,
        "limitations": (
            limitations.strip()[:600]
            if limitations
            else "Admin-imported boundary dataset; verify legal status against authoritative government sources."
        ),
        "crs": "EPSG:4326",
        "verified": False,
        "feature_count": len(validated_features),
        "imported_by": imported_by,
        "imported_at": datetime.now(timezone.utc).isoformat(),
        "geojson": {"type": "FeatureCollection", "features": validated_features},
    }

    target_dir = _boundary_datasets_dir()
    target = (target_dir / f"{clean_id}.json").resolve()
    if target.parent != target_dir:
        raise ValueError("Invalid dataset storage path.")
    tmp = (target_dir / f".{clean_id}.json.tmp").resolve()
    try:
        tmp.write_text(json.dumps(record), encoding="utf-8")
        tmp.replace(target)
    except Exception:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise

    return {k: v for k, v in record.items() if k != "geojson"}


def list_imported_boundary_datasets() -> list[dict[str, Any]]:
    target_dir = _boundary_datasets_dir()
    out: list[dict[str, Any]] = []
    for path in sorted(target_dir.glob("*.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            out.append({k: v for k, v in doc.items() if k != "geojson"})
        except Exception:
            continue
    return out


def get_imported_boundary_dataset(dataset_id: str) -> dict[str, Any] | None:
    import re

    clean_id = re.sub(r"[^a-z0-9_-]", "", (dataset_id or "").strip().lower())
    if not clean_id:
        return None
    target_dir = _boundary_datasets_dir()
    target = (target_dir / f"{clean_id}.json").resolve()
    if target.parent != target_dir or not target.is_file():
        return None
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return None
