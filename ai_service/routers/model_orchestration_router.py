"""AI model orchestration, real-time checkpoint audit, and combined service readiness router."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from config import (
    CORAL_BLEACHING_BASE_DIR,
    CORAL_BLEACHING_MODEL_PATH,
    CORAL_HEALTH_MODEL_DIR,
    CORAL_REEF_MODEL_DIR,
    GEMINI_API_KEY,
    HAB_MODEL_PATH,
    LAZY_LOAD_MODELS,
    MARINE_ANIMALS_MODEL_PATH,
    MARINE_DEBRIS_MODEL_PATH,
    OIL_SPILL_MODEL_PATH,
    PROJECT_ROOT,
    has_env,
)
from gemini_service import get_provider_state
from identity_router import require_roles
from location_service import get_reverse_geocode_status
from rate_limits import get_rate_limiter_status

router = APIRouter(prefix="/api/v1/models", tags=["Model Orchestration"])

_SHA256_CACHE: dict[str, tuple[int, int, str]] = {}

MODEL_SPECS: list[dict[str, Any]] = [
    {
        "key": "marine_debris",
        "module": 1,
        "name": "Marine Debris Detection",
        "architecture": "YOLOv8x (FathomNet Trash Detector)",
        "checkpoint_path": MARINE_DEBRIS_MODEL_PATH,
        "input_format": "RGB image (JPEG, PNG, WEBP)",
        "endpoint": "/api/marine-debris/detect",
        "class_mapping_note": "Classes read dynamically from checkpoint model.names.",
        "historical_sha256": "DEEBCCED65EC08042D982522DD5326B0137B0B7935BF41ED51A10E714D54226E",
    },
    {
        "key": "oil_spill",
        "module": 2,
        "name": "Oil Spill Segmentation",
        "architecture": "U-Net++ (timm-efficientnet-b0, 3 classes)",
        "checkpoint_path": OIL_SPILL_MODEL_PATH,
        "input_format": "2-band Sentinel-1 SAR GeoTIFF",
        "endpoint": "/api/oil-spill/detect",
        "class_mapping_note": "0=sea, 1=look_alike, 2=mineral_oil",
        "historical_sha256": "3CD5D7FDF973DF7C547A5032BB02D625E40D93A6F7A77C4E0C536C288F3A112F",
    },
    {
        "key": "hab",
        "module": 3,
        "name": "Harmful Algal Bloom (HAB)",
        "architecture": "ResNet18 (AMFITRITE, 10-band Sentinel-2)",
        "checkpoint_path": HAB_MODEL_PATH,
        "input_format": "10-band 256×256 Sentinel-2 GeoTIFF",
        "endpoint": "/api/hab/detect",
        "class_mapping_note": "Binary patch classification: NON-HAB vs HAB",
        "historical_sha256": "EE1A893B443A7E5A668AE5AD77EBD9223453ED43A2A82A46BFFBD92B41539476",
    },
    {
        "key": "coral_reef",
        "module": 4,
        "name": "Coral Reef Segmentation",
        "architecture": "SegFormer MiT-B5 (CoralscapesV2)",
        "checkpoint_path": CORAL_REEF_MODEL_DIR / "model.safetensors",
        "input_format": "Underwater RGB image",
        "endpoint": "/api/coral-reef/segment",
        "class_mapping_note": "96 taxonomy IDs (0-95 incl. unlabeled) from config.json.",
        "historical_sha256": "B5699F60197F199B45904353DF4C6A163C5C4AB03357EE88BFC28BE152D207AC",
    },
    {
        "key": "coral_bleaching",
        "module": 5,
        "name": "Coral Bleaching Detection",
        "architecture": "BioCLIP 2.5 ViT-H/14 + ReefNet LoRA (r=32, alpha=64)",
        "checkpoint_path": CORAL_BLEACHING_MODEL_PATH,
        "extra_required_path": CORAL_BLEACHING_BASE_DIR / "open_clip_model.safetensors",
        "input_format": "Underwater coral RGB image",
        "endpoint": "/api/v1/coral-bleaching/detect",
        "class_mapping_note": "Binary: healthy hard coral vs bleached hard coral (NOT general coral disease).",
        "historical_sha256": "D77B7A9737A66BE714FAF3CC4CCDC96EC403990604187F49C35128BA4AC005E3",
    },
    {
        "key": "marine_animals",
        "module": 10,
        "name": "Marine Animal Detection",
        "architecture": "YOLO11x (FathomNet 2025 MBARI Benthic Supercategory)",
        "checkpoint_path": MARINE_ANIMALS_MODEL_PATH,
        "input_format": "RGB image",
        "endpoint": "/api/v1/marine-animals/detect",
        "class_mapping_note": "29 deep-sea benthic supercategories (no mammals/turtles/seabirds).",
        "historical_sha256": "65DFBFAD13CA1BD6DDF70268761D8E9FBC66B7605112A5975296B07ABA1AFD22",
    },
]


def _sha256_file(path: Path) -> str:
    stat = path.stat()
    cache_key = str(path)
    cached = _SHA256_CACHE.get(cache_key)
    if cached and cached[0] == stat.st_size and cached[1] == stat.st_mtime_ns:
        return cached[2]
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    hex_digest = digest.hexdigest().upper()
    _SHA256_CACHE[cache_key] = (stat.st_size, stat.st_mtime_ns, hex_digest)
    return hex_digest


def inspect_models_inventory(verify_sha256: bool = False) -> dict[str, Any]:
    try:
        import main as api_main

        status_map = dict(api_main.STATUS)
        details_map = dict(api_main.MODEL_DETAILS)
        device = api_main.DEVICE
    except Exception:
        status_map = {}
        details_map = {}
        device = "unknown"

    items = []
    present_count = 0
    for spec in MODEL_SPECS:
        ckpt: Path = spec["checkpoint_path"]
        exists = ckpt.is_file()
        extra_path: Path | None = spec.get("extra_required_path")
        extra_exists = extra_path.is_file() if extra_path else True
        if exists:
            present_count += 1
        rel = str(ckpt.relative_to(PROJECT_ROOT)) if ckpt.is_relative_to(PROJECT_ROOT) else ckpt.name
        size_bytes = ckpt.stat().st_size if exists else None
        actual_sha = _sha256_file(ckpt) if (exists and verify_sha256) else None
        sha_match = (actual_sha == spec["historical_sha256"]) if actual_sha else None
        if status_map and spec["key"] in status_map and str(status_map[spec["key"]]).startswith(("loaded", "unavailable")):
            runtime_status = status_map[spec["key"]]
        else:
            runtime_status = "not_loaded" if (exists and extra_exists) else "checkpoint_missing"
        items.append(
            {
                "key": spec["key"],
                "module": spec["module"],
                "name": spec["name"],
                "architecture": spec["architecture"],
                "checkpoint_path": rel,
                "checkpoint_present": exists,
                "extra_base_weights_present": extra_exists if extra_path else None,
                "size_bytes": size_bytes,
                "historical_sha256": spec["historical_sha256"],
                "verified_sha256": actual_sha,
                "sha256_matches_historical": sha_match,
                "runtime_status": runtime_status,
                "runtime_details": details_map.get(spec["key"]),
                "input_format": spec["input_format"],
                "endpoint": spec["endpoint"],
                "class_mapping_note": spec["class_mapping_note"],
            }
        )

    coral_disease_assets = CORAL_HEALTH_MODEL_DIR.exists() and any(CORAL_HEALTH_MODEL_DIR.iterdir())
    return {
        "device": device,
        "lazy_load_enabled": LAZY_LOAD_MODELS,
        "models_present": present_count,
        "models_expected": len(MODEL_SPECS),
        "models": items,
        "coral_disease_module_9": {
            "status": "assets_found_unverified" if coral_disease_assets else "not_implemented_model_not_selected",
            "assets_present": coral_disease_assets,
            "note": (
                "General multi-class coral disease detection (e.g., black band, white band, SCTLD) "
                "is NOT implemented or available. Module 5 binary coral bleaching detection is "
                "NOT a substitute for general coral disease classification."
            ),
        },
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/inventory")
def get_model_inventory(verify_sha256: bool = Query(default=False)):
    return inspect_models_inventory(verify_sha256=verify_sha256)


@router.get("/readiness")
def get_combined_readiness():
    inv = inspect_models_inventory(verify_sha256=False)
    return {
        "models_summary": {
            "present": inv["models_present"],
            "expected": inv["models_expected"],
            "device": inv["device"],
            "lazy_load_enabled": inv["lazy_load_enabled"],
        },
        "external_services": {
            "mongodb": {"configured": has_env("MONGODB_URI")},
            "smtp": {"configured": has_env("AUTH_SMTP_HOST") and has_env("AUTH_EMAIL_FROM")},
            "gemini": {"configured": bool(GEMINI_API_KEY), "state": get_provider_state()},
            "imd_weather": {"configured": has_env("IMD_JWT_TOKEN") and has_env("IMD_API_KEY")},
            "gfw_vessels": {"configured": has_env("GFW_API_TOKEN")},
            "reverse_geocode": get_reverse_geocode_status(),
            "rate_limiter": get_rate_limiter_status(),
        },
        "coral_disease_module_9": inv["coral_disease_module_9"],
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


@router.post("/{model_key}/probe")
def probe_model_load(
    model_key: str,
    _user: dict[str, Any] = Depends(require_roles("platform_admin")),
):
    valid_keys = {m["key"] for m in MODEL_SPECS}
    if model_key not in valid_keys:
        raise HTTPException(404, f"Unknown model key '{model_key}'.")
    import main as api_main

    try:
        api_main.ensure_model_loaded(model_key)
        return {"model_key": model_key, "status": api_main.STATUS.get(model_key), "details": api_main.MODEL_DETAILS.get(model_key)}
    except HTTPException as exc:
        return {"model_key": model_key, "status": "unavailable", "detail": exc.detail, "details": api_main.MODEL_DETAILS.get(model_key)}
