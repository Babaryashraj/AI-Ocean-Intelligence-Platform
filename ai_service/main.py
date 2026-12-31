"""AI Ocean Intelligence Platform — FastAPI Backend Service.

Refactored from the original Colab deployment script (backed up at
`ai_service/_backups/main.py`) to:
- Eliminate hardcoded Google Drive Colab paths via `config.py`
- Load each model safely inside FastAPI lifespan without taking down other modules
- Enable configurable CORS for local React/Vite development
- Preserve all existing inference endpoints and response schemas
- Expose optional visual outputs (annotated images / PNG masks / WGS84 bounds)
- Mount Module 6 (Weather), Module 7 (Vessels), Module 8 (Illegal Fishing + MongoDB),
  and honest status endpoints for Modules 5, 9, and 10
"""

from __future__ import annotations

import base64
import asyncio
import colorsys
import contextvars
import io
import logging
import os
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import rasterio
import segmentation_models_pytorch as smp
import timm
import torch
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from PIL import Image, ImageDraw
from rasterio.io import MemoryFile
from rasterio.warp import transform_bounds
from transformers import SegformerForSemanticSegmentation, SegformerImageProcessor
from ultralytics import YOLO

from config import (
    CORAL_BLEACHING_BASE_DIR,
    CORAL_BLEACHING_MODEL_PATH,
    CORAL_REEF_MODEL_DIR,
    CORS_ORIGINS,
    HAB_MODEL_PATH,
    ILLEGAL_FISHING_MODULE_DIR,
    LAZY_LOAD_MODELS,
    MARINE_ANIMALS_MODEL_PATH,
    MARINE_DEBRIS_MODEL_PATH,
    MAX_UPLOAD_BYTES,
    MAX_UPLOAD_MB,
    MODELS_DIR,
    OIL_SPILL_MODEL_PATH,
    OUTPUTS_DIR,
    PROJECT_ROOT,
    REQUESTED_DEVICE,
    configure_tls_environment,
    has_env,
)
from routers.illegal_fishing_router import router as illegal_fishing_extra_router
from routers.unloaded_modules_router import router as unloaded_modules_router
from routers.vessels_router import router as vessel_router
from routers.weather_router import router as weather_router

# ------------------------------------------------------------------
# LOGGING (never log secrets)
# ------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("ai_ocean_intelligence")
request_id_context = contextvars.ContextVar("ocean_request_id", default="-")

# Keep CPU inference off the ASGI event loop and serialize large model calls.
# A single worker avoids multiplying the memory footprint of ViT-H/14 / MiT-B5.
INFERENCE_LIMITER = asyncio.Semaphore(1)
MODEL_LOAD_LOCK = threading.RLock()

# ------------------------------------------------------------------
# DEVICE & GLOBAL MODEL REGISTRY
# ------------------------------------------------------------------

if REQUESTED_DEVICE in ("cpu", "cuda"):
    DEVICE = REQUESTED_DEVICE if (REQUESTED_DEVICE != "cuda" or torch.cuda.is_available()) else "cpu"
else:
    DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

if DEVICE == "cpu":
    cpu_threads = max(1, int(os.environ.get("OCEAN_TORCH_NUM_THREADS", min(8, os.cpu_count() or 1))))
    torch.set_num_threads(cpu_threads)
    logger.info("Configured PyTorch CPU threads=%d", cpu_threads)

STATUS: Dict[str, str] = {}
MODEL_DETAILS: Dict[str, Dict[str, Any]] = {}
MODELS: Dict[str, Any] = {}
OIL_NORM: Dict[str, Any] = {}
CORAL_PROCESSOR: Optional[SegformerImageProcessor] = None
BLEACHING_PREPROCESS: Any = None
BLEACHING_META: Dict[str, Any] = {}
MARINE_ANIMAL_CLASSES: List[str] = []
REGISTERED_ROUTERS: List[str] = []
DB_STATUS: Dict[str, Any] = {
    "configured": False,
    "backend": "unknown",
    "connected": False,
    "status": "not_checked",
    "error_type": None,
    "error_detail": None,
    "indexes": {},
}


# ------------------------------------------------------------------
# SAFE MODEL LOADERS
# ------------------------------------------------------------------

def _record_loaded(key: str, path: Path, architecture: str, started_at: float) -> None:
    duration_s = round(time.perf_counter() - started_at, 3)
    STATUS[key] = "loaded"
    MODEL_DETAILS[key] = {
        "status": "loaded",
        "architecture": architecture,
        "checkpoint": str(path.relative_to(PROJECT_ROOT)) if path.is_relative_to(PROJECT_ROOT) else path.name,
        "device": DEVICE,
        "load_time_seconds": duration_s,
        "loaded_at": datetime.now(timezone.utc).isoformat(),
        "error": None,
    }
    logger.info("Model '%s' loaded (%s) in %.2fs on %s", key, architecture, duration_s, DEVICE)


def _record_failed(key: str, path: Path, architecture: str, error: Exception) -> None:
    msg = f"{type(error).__name__}: {error}"
    STATUS[key] = f"unavailable ({type(error).__name__})"
    MODEL_DETAILS[key] = {
        "status": "unavailable",
        "architecture": architecture,
        "checkpoint": str(path.relative_to(PROJECT_ROOT)) if path.is_relative_to(PROJECT_ROOT) else path.name,
        "device": DEVICE,
        "load_time_seconds": None,
        "loaded_at": None,
        "error": msg,
    }
    logger.error("Model '%s' failed to load: %s", key, msg, exc_info=(type(error), error, error.__traceback__))


def load_marine_model() -> None:
    path = MARINE_DEBRIS_MODEL_PATH
    arch = "YOLOv8x (FathomNet Trash Detector)"
    started = time.perf_counter()
    try:
        if not path.is_file():
            raise FileNotFoundError(f"Checkpoint not found: {path.name}")
        model = YOLO(str(path))
        MODELS["marine_debris"] = model
        _record_loaded("marine_debris", path, arch, started)
    except Exception as exc:
        _record_failed("marine_debris", path, arch, exc)


def load_oil_model() -> None:
    global OIL_NORM
    path = OIL_SPILL_MODEL_PATH
    arch = "U-Net++ (timm-efficientnet-b0, 3 classes)"
    started = time.perf_counter()
    try:
        if not path.is_file():
            raise FileNotFoundError(f"Checkpoint not found: {path.name}")
        checkpoint = torch.load(path, map_location=DEVICE, weights_only=False)
        model = smp.UnetPlusPlus(
            encoder_name="timm-efficientnet-b0",
            encoder_weights=None,
            in_channels=3,
            classes=3,
        )
        model.load_state_dict(checkpoint["state_dict"], strict=True)
        model.to(DEVICE).eval()
        meta = checkpoint["meta"]
        OIL_NORM = meta["normalisation"]
        MODELS["oil_spill"] = model
        _record_loaded("oil_spill", path, arch, started)
    except Exception as exc:
        _record_failed("oil_spill", path, arch, exc)


def load_hab_model() -> None:
    path = HAB_MODEL_PATH
    arch = "ResNet18 (AMFITRITE, 10-band Sentinel-2)"
    started = time.perf_counter()
    try:
        if not path.is_file():
            raise FileNotFoundError(f"Checkpoint not found: {path.name}")
        model = timm.create_model(
            "resnet18",
            pretrained=False,
            num_classes=2,
            in_chans=10,
        )
        state = torch.load(path, map_location=DEVICE, weights_only=False)
        model.load_state_dict(state, strict=True)
        model.to(DEVICE).eval()
        MODELS["hab"] = model
        _record_loaded("hab", path, arch, started)
    except Exception as exc:
        _record_failed("hab", path, arch, exc)


def load_coral_model() -> None:
    global CORAL_PROCESSOR
    path = CORAL_REEF_MODEL_DIR
    arch = "SegFormer MiT-B5 (CoralscapesV2, 95 classes + unlabeled)"
    started = time.perf_counter()
    try:
        if not path.is_dir():
            raise FileNotFoundError(f"Model directory not found: {path.name}")
        model = SegformerForSemanticSegmentation.from_pretrained(
            str(path),
            local_files_only=True,
        )
        processor = SegformerImageProcessor.from_pretrained(
            str(path),
            local_files_only=True,
        )
        model.to(DEVICE).eval()
        MODELS["coral_reef"] = model
        CORAL_PROCESSOR = processor
        _record_loaded("coral_reef", path, arch, started)
    except Exception as exc:
        _record_failed("coral_reef", path, arch, exc)


def load_coral_bleaching() -> None:
    global BLEACHING_PREPROCESS, BLEACHING_META
    path = CORAL_BLEACHING_MODEL_PATH
    base_dir = CORAL_BLEACHING_BASE_DIR
    arch = "BioCLIP 2.5 ViT-H/14 + ReefNet Bleaching LoRA (r=32, alpha=64)"
    started = time.perf_counter()
    try:
        if not path.is_file():
            raise FileNotFoundError(f"Checkpoint not found: {path.name}")
        base_weights = base_dir / "open_clip_model.safetensors"
        base_cfg = base_dir / "open_clip_config.json"
        if not base_weights.is_file() or not base_cfg.is_file():
            raise FileNotFoundError(
                f"Base BioCLIP 2.5 weights not yet available in {base_dir.name}/"
            )
        from models_impl.coral_bleaching_model import load_coral_bleaching_model

        model, preprocess, meta = load_coral_bleaching_model(
            lora_checkpoint_path=path,
            base_model_dir=base_dir,
            device=DEVICE,
        )
        MODELS["coral_bleaching"] = model
        BLEACHING_PREPROCESS = preprocess
        BLEACHING_META = meta
        _record_loaded("coral_bleaching", path, arch, started)
        MODEL_DETAILS["coral_bleaching"]["strict_verification"] = meta
    except Exception as exc:
        _record_failed("coral_bleaching", path, arch, exc)


def load_marine_animals_model() -> None:
    global MARINE_ANIMAL_CLASSES
    path = MARINE_ANIMALS_MODEL_PATH
    arch = "YOLO11x (FathomNet 2025 MBARI Benthic Supercategory Detector, 29 classes)"
    started = time.perf_counter()
    try:
        if not path.is_file():
            raise FileNotFoundError(f"Checkpoint not found: {path.name}")
        model = YOLO(str(path))
        if not getattr(model, "names", None):
            raise RuntimeError("YOLO11x checkpoint contains no class mapping (model.names is empty).")
        classes = [str(model.names[i]).strip() for i in sorted(model.names.keys())]
        if len(classes) != 29:
            raise RuntimeError(f"Expected 29 MBARI benthic classes in checkpoint, found {len(classes)}.")
        MODELS["marine_animals"] = model
        MARINE_ANIMAL_CLASSES = classes
        _record_loaded("marine_animals", path, arch, started)
        MODEL_DETAILS["marine_animals"]["num_classes"] = len(MARINE_ANIMAL_CLASSES)
        MODEL_DETAILS["marine_animals"]["license"] = "CC-BY-4.0"
    except Exception as exc:
        _record_failed("marine_animals", path, arch, exc)


def ensure_model_loaded(key: str) -> Any:
    with MODEL_LOAD_LOCK:
        if key in MODELS:
            return MODELS[key]
        loaders = {
            "marine_debris": load_marine_model,
            "oil_spill": load_oil_model,
            "hab": load_hab_model,
            "coral_reef": load_coral_model,
            "coral_bleaching": load_coral_bleaching,
            "marine_animals": load_marine_animals_model,
        }
        if LAZY_LOAD_MODELS and key in loaders:
            loaders[key]()
    if key not in MODELS:
        detail = MODEL_DETAILS.get(key, {}).get("error", "Model not loaded")
        raise HTTPException(
            status_code=503,
            detail=f"Model '{key}' is currently unavailable: {detail}",
        )
    return MODELS[key]


async def run_inference(module: str, function, *args, **kwargs):
    """Run CPU/GPU model work in a worker and cap concurrent model execution."""
    started = time.perf_counter()
    async with INFERENCE_LIMITER:
        try:
            result = await run_in_threadpool(function, *args, **kwargs)
        except Exception:
            logger.exception(
                "request_id=%s module=%s inference_failed duration_ms=%.1f",
                request_id_context.get(), module, (time.perf_counter() - started) * 1000,
            )
            raise
    logger.info("request_id=%s module=%s inference_ms=%.1f", request_id_context.get(), module, (time.perf_counter() - started) * 1000)
    return result


def load_all_models() -> None:
    logger.info("Using MODELS_DIR=%s | DEVICE=%s", MODELS_DIR, DEVICE)
    load_marine_model()
    load_oil_model()
    load_hab_model()
    load_coral_model()
    load_marine_animals_model()
    load_coral_bleaching()


# ------------------------------------------------------------------
# APP LIFESPAN & MIDDLEWARE
# ------------------------------------------------------------------

@asynccontextmanager
async def lifespan(_app: FastAPI):
    global DB_STATUS
    ca_bundle = configure_tls_environment()
    logger.info("Strict TLS CA bundle configured (custom=%s).", bool(os.environ.get("OCEAN_CA_BUNDLE", "").strip()))
    from storage import check_mongo_health

    db_health = check_mongo_health(timeout_ms=5000)
    db_health["indexes"] = {}
    if db_health["configured"]:
        if db_health["connected"]:
            for label, fn_import in (
                ("location_index", lambda: __import__("storage", fromlist=["ensure_location_indexes"]).ensure_location_indexes()),
                ("identity_indexes", lambda: __import__("identity_router", fromlist=["ensure_identity_indexes"]).ensure_identity_indexes()),
                ("portal_indexes", lambda: __import__("portal_router", fromlist=["ensure_portal_indexes"]).ensure_portal_indexes()),
            ):
                try:
                    fn_import()
                    db_health["indexes"][label] = "ready"
                    logger.info("MongoDB %s ready.", label)
                except Exception as exc:
                    db_health["indexes"][label] = f"failed ({type(exc).__name__})"
                    logger.warning("MongoDB %s unavailable (%s: %s).", label, type(exc).__name__, str(exc)[:200])
        else:
            logger.warning(
                "MongoDB unreachable on startup (%s: %s). Skipping index initialization; identity/portal routes remain fail-closed.",
                db_health.get("error_type"),
                db_health.get("error_detail"),
            )
            for label in ("location_index", "identity_indexes", "portal_indexes"):
                db_health["indexes"][label] = "skipped_db_unavailable"
    DB_STATUS = db_health
    try:
        from identity_service import identity_configuration_warnings
        for warning in identity_configuration_warnings():
            logger.warning("Identity configuration: %s", warning)
    except Exception as exc:
        logger.warning("Identity configuration validation unavailable (%s).", type(exc).__name__)
    if LAZY_LOAD_MODELS:
        logger.info("LAZY_LOAD_MODELS=true — deferring model load until first inference request.")
    else:
        load_all_models()
    try:
        from ingestion_router import start_scheduler

        sched = start_scheduler()
        logger.info("Ingestion scheduler initialized (enabled=%s, running=%s, interval=%ss).", sched.get("enabled"), sched.get("running"), sched.get("interval_seconds"))
    except Exception as exc:
        logger.warning("Ingestion scheduler startup skipped (%s).", type(exc).__name__)
    yield
    try:
        from ingestion_router import stop_scheduler

        stop_scheduler(timeout=3.0)
    except Exception as exc:
        logger.warning("Ingestion scheduler shutdown warning (%s).", type(exc).__name__)
    logger.info("Shutting down AI Ocean Intelligence API.")


app = FastAPI(
    title="AI Ocean Intelligence API",
    version="1.1.0",
    description=(
        "Marine Environment Monitoring & Prediction API integrating verified "
        "computer vision, SAR/multispectral remote sensing, vessel tracking, "
        "illegal-fishing screening, and weather risk modules."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key"],
    expose_headers=["X-Request-ID", "Retry-After"],
)


@app.middleware("http")
async def request_observability(request, call_next):
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    request.state.request_id = request_id
    token = request_id_context.set(request_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if any(
            request.url.path.startswith(prefix)
            for prefix in ("/api/v1/identity", "/api/v1/portal", "/api/v1/government", "/api/v1/marineguide", "/api/v1/ingestion")
        ):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
        logger.info(
            "request_id=%s method=%s path=%s status=%d duration_ms=%.1f",
            request_id, request.method, request.url.path, response.status_code,
            (time.perf_counter() - started) * 1000,
        )
        return response
    except Exception:
        logger.exception(
            "request_id=%s method=%s path=%s failed duration_ms=%.1f",
            request_id, request.method, request.url.path,
            (time.perf_counter() - started) * 1000,
        )
        raise
    finally:
        request_id_context.reset(token)


# ------------------------------------------------------------------
# SAFE UPLOAD & OUTPUT HELPERS
# ------------------------------------------------------------------

async def read_upload_bytes(file: UploadFile, max_bytes: int = MAX_UPLOAD_BYTES) -> bytes:
    """Read UploadFile safely with empty and max-size validation."""
    chunks: List[bytes] = []
    total = 0
    chunk_size = 1024 * 1024
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds maximum allowed size of {MAX_UPLOAD_MB} MB.",
            )
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    return data


# ------------------------------------------------------------------
# VISUALIZATION & GEOSPATIAL HELPERS
# ------------------------------------------------------------------

def _image_to_data_url(image: Image.Image, fmt: str = "PNG") -> str:
    buf = io.BytesIO()
    image.save(buf, format=fmt)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/{fmt.lower()};base64,{b64}"


def _class_color_rgb(class_id: int) -> Tuple[int, int, int]:
    """Deterministic distinct RGB color for semantic segmentation legend/masks."""
    if class_id == 0:
        return (15, 23, 42)
    hue = (class_id * 0.618033988749895) % 1.0
    sat = 0.72
    val = 0.92
    r, g, b = colorsys.hsv_to_rgb(hue, sat, val)
    return int(r * 255), int(g * 255), int(b * 255)


def _extract_geospatial_meta(src) -> Dict[str, Any]:
    """Extract CRS and WGS84 bounds if the uploaded GeoTIFF is georeferenced."""
    meta: Dict[str, Any] = {
        "width": int(src.width),
        "height": int(src.height),
        "band_count": int(src.count),
        "crs": str(src.crs) if src.crs else None,
        "bounds_native": list(src.bounds) if src.bounds else None,
        "bounds_wgs84": None,
        "leaflet_bounds_wgs84": None,
    }
    if src.crs and src.bounds:
        try:
            west, south, east, north = transform_bounds(
                src.crs, "EPSG:4326", *src.bounds, densify_pts=21
            )
            meta["bounds_wgs84"] = {
                "west": round(float(west), 6),
                "south": round(float(south), 6),
                "east": round(float(east), 6),
                "north": round(float(north), 6),
            }
            # Leaflet ImageOverlay expects [[south, west], [north, east]]
            meta["leaflet_bounds_wgs84"] = [
                [round(float(south), 6), round(float(west), 6)],
                [round(float(north), 6), round(float(east), 6)],
            ]
        except Exception as exc:
            meta["wgs84_conversion_error"] = str(exc)
    return meta


def _render_debris_annotated(
    image: Image.Image,
    detections: List[Dict[str, Any]],
    outline_rgb: Tuple[int, int, int] = (34, 211, 238),
) -> Image.Image:
    annotated = image.copy()
    draw = ImageDraw.Draw(annotated)
    for det in detections:
        bbox = det.get("bbox")
        if not bbox or len(bbox) != 4:
            continue
        x1, y1, x2, y2 = bbox
        label = f"{det['class_name']} {det['confidence'] * 100:.1f}%"
        draw.rectangle([x1, y1, x2, y2], outline=outline_rgb, width=3)
        text_pos = (max(0, x1 + 2), max(0, y1 - 14 if y1 >= 16 else y1 + 2))
        draw.rectangle([text_pos[0] - 2, text_pos[1] - 1, text_pos[0] + len(label) * 6 + 4, text_pos[1] + 13], fill=(15, 23, 42))
        draw.text(text_pos, label, fill=(224, 242, 254))
    return annotated


def _render_oil_mask_rgba(prediction: np.ndarray, valid: np.ndarray, max_dim: int = 1024) -> Image.Image:
    """Create RGBA PNG preview: transparent sea/nodata, cyan look_alike, amber mineral_oil."""
    h, w = prediction.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    look_alike = (prediction == 1) & valid
    mineral_oil = (prediction == 2) & valid
    rgba[look_alike] = [56, 189, 248, 170]
    rgba[mineral_oil] = [245, 158, 11, 225]
    img = Image.fromarray(rgba, mode="RGBA")
    if max(h, w) > max_dim:
        scale = max_dim / float(max(h, w))
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.NEAREST)
    return img


# ------------------------------------------------------------------
# BASIC ROUTES
# ------------------------------------------------------------------

@app.get("/")
def home():
    return {
        "service": "AI Ocean Intelligence API",
        "version": app.version,
        "status": "running",
        "device": DEVICE,
        "docs_url": "/docs",
        "models": STATUS,
        "routers": REGISTERED_ROUTERS,
    }


CORE_MODEL_KEYS = ("marine_debris", "oil_spill", "hab", "coral_reef")
EXTENDED_MODEL_KEYS = ("coral_bleaching", "marine_animals")


def _model_checkpoint_status(key: str) -> Tuple[bool, bool]:
    """Return (primary_checkpoint_present, all_required_assets_present)."""
    if key == "marine_debris":
        ok = MARINE_DEBRIS_MODEL_PATH.is_file()
        return ok, ok
    if key == "oil_spill":
        ok = OIL_SPILL_MODEL_PATH.is_file()
        return ok, ok
    if key == "hab":
        ok = HAB_MODEL_PATH.is_file()
        return ok, ok
    if key == "coral_reef":
        ok = CORAL_REEF_MODEL_DIR.is_dir() and (CORAL_REEF_MODEL_DIR / "model.safetensors").is_file()
        return ok, ok
    if key == "coral_bleaching":
        ckpt = CORAL_BLEACHING_MODEL_PATH.is_file()
        base_ok = (
            (CORAL_BLEACHING_BASE_DIR / "open_clip_model.safetensors").is_file()
            and (CORAL_BLEACHING_BASE_DIR / "open_clip_config.json").is_file()
        )
        return ckpt, (ckpt and base_ok)
    if key == "marine_animals":
        ok = MARINE_ANIMALS_MODEL_PATH.is_file()
        return ok, ok
    return False, False


def _single_model_status(key: str) -> str:
    """Return honest runtime status without claiming unloaded checkpoints are loaded."""
    if key in MODELS and STATUS.get(key) == "loaded":
        return "loaded"
    recorded = STATUS.get(key, "")
    if recorded.startswith("unavailable"):
        return recorded
    _ckpt_present, assets_ready = _model_checkpoint_status(key)
    if not assets_ready:
        return "checkpoint_missing"
    return "not_loaded"


def _compute_health_payload(db_health: Dict[str, Any]) -> Dict[str, Any]:
    all_keys = CORE_MODEL_KEYS + EXTENDED_MODEL_KEYS
    model_states = {k: _single_model_status(k) for k in all_keys}
    core_loaded = sum(1 for k in CORE_MODEL_KEYS if model_states[k] == "loaded")
    ext_loaded = sum(1 for k in EXTENDED_MODEL_KEYS if model_states[k] == "loaded")
    core_ready = sum(1 for k in CORE_MODEL_KEYS if model_states[k] in ("loaded", "not_loaded"))
    ext_ready = sum(1 for k in EXTENDED_MODEL_KEYS if model_states[k] in ("loaded", "not_loaded"))
    failed_count = sum(1 for s in model_states.values() if s.startswith("unavailable"))
    missing_count = sum(1 for s in model_states.values() if s == "checkpoint_missing")

    db_configured = bool(db_health.get("configured"))
    db_connected = bool(db_health.get("connected"))
    db_failed = db_configured and not db_connected

    any_available = (core_loaded + ext_loaded) > 0 or (core_ready + ext_ready) > 0

    if db_failed or not any_available:
        overall = "degraded"
    elif failed_count == 0 and core_loaded == len(CORE_MODEL_KEYS) and ext_loaded == len(EXTENDED_MODEL_KEYS):
        overall = "healthy"
    elif (
        LAZY_LOAD_MODELS
        and failed_count == 0
        and missing_count == 0
        and core_ready == len(CORE_MODEL_KEYS)
        and ext_ready == len(EXTENDED_MODEL_KEYS)
    ):
        overall = "ready_lazy"
    else:
        overall = "partial"

    try:
        from ingestion_router import get_scheduler_status

        sched_status = get_scheduler_status()
    except Exception:
        sched_status = {"enabled": False, "running": False}

    return {
        "status": overall,
        "device": DEVICE,
        "models": model_states,
        "model_details": MODEL_DETAILS,
        "summary": {
            "core_models_loaded": core_loaded,
            "core_models_ready": core_ready,
            "core_models_expected": len(CORE_MODEL_KEYS),
            "extended_models_loaded": ext_loaded,
            "extended_models_ready": ext_ready,
            "extended_models_expected": len(EXTENDED_MODEL_KEYS),
            "models_failed": failed_count,
            "models_missing_assets": missing_count,
            "lazy_load_enabled": LAZY_LOAD_MODELS,
            "gfw_token_configured": has_env("GFW_API_TOKEN"),
            "imd_credentials_configured": has_env("IMD_JWT_TOKEN") and has_env("IMD_API_KEY"),
            "mongodb_configured": db_configured,
            "mongodb_connected": db_connected,
            "mongodb_status": db_health.get("status", "unknown"),
            "ingestion_scheduler_running": bool(sched_status.get("running")),
        },
        "database": db_health,
        "ingestion_scheduler": sched_status,
        "routers": REGISTERED_ROUTERS,
    }


@app.get("/api/health")
def health(check_db: bool = Query(default=False, description="Re-ping MongoDB when true")):
    global DB_STATUS
    db_health = DB_STATUS
    if check_db or db_health.get("status") == "not_checked":
        from storage import check_mongo_health

        fresh = check_mongo_health(timeout_ms=3000)
        fresh["indexes"] = dict(DB_STATUS.get("indexes") or {})
        DB_STATUS = fresh
        db_health = fresh
    return _compute_health_payload(db_health)


@app.get("/api/outputs/{filename}")
def download_output_artifact(filename: str):
    """Safely serve generated GeoTIFF mask artifacts from OUTPUTS_DIR only."""
    import re

    if not re.fullmatch(r"oil_mask_[a-f0-9]{8}\.tif", filename):
        raise HTTPException(status_code=400, detail="Invalid artifact filename.")
    target = (OUTPUTS_DIR / filename).resolve()
    if target.parent != OUTPUTS_DIR.resolve() or not target.is_file():
        raise HTTPException(status_code=404, detail="Output artifact not found.")
    return FileResponse(path=str(target), media_type="image/tiff", filename=filename)


# ------------------------------------------------------------------
# MODULE 1: MARINE DEBRIS DETECTION (YOLOv8x FathomNet)
# ------------------------------------------------------------------

@app.post("/api/marine-debris/detect")
async def marine_debris_detect(
    file: UploadFile = File(...),
    conf: float = Query(0.25, ge=0.01, le=0.99, description="Minimum detection confidence threshold"),
    include_annotated: bool = Query(
        False, description="When true, also return annotated PNG as base64 data URL"
    ),
):
    model = ensure_model_loaded("marine_debris")
    started = time.perf_counter()

    content = await read_upload_bytes(file)
    try:
        image = Image.open(io.BytesIO(content)).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image upload: {exc}")

    try:
        results = await run_inference("marine_debris", model.predict, image, conf=conf, verbose=False)

        detections: List[Dict[str, Any]] = []
        for result in results:
            for box in result.boxes:
                class_id = int(box.cls.item())
                detections.append(
                    {
                        "class_id": class_id,
                        "class_name": result.names[class_id],
                        "confidence": round(float(box.conf.item()), 4),
                        "bbox": [round(float(x), 2) for x in box.xyxy[0].tolist()],
                    }
                )

        payload: Dict[str, Any] = {
            "model": "FathomNet Trash Detector YOLOv8x",
            "image_size": list(image.size),
            "detections": detections,
            "detection_count": len(detections),
            "inference_time_ms": round((time.perf_counter() - started) * 1000, 1),
        }

        if include_annotated:
            annotated_img = _render_debris_annotated(image, detections)
            payload["annotated_image"] = _image_to_data_url(annotated_img, fmt="PNG")

        return payload
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Marine debris inference error")
        raise HTTPException(status_code=500, detail=str(exc))


# ------------------------------------------------------------------
# MODULE 2: OIL SPILL DETECTION (U-Net++ EfficientNet-B0)
# ------------------------------------------------------------------

def tile_positions(length: int, tile: int = 512, overlap: int = 64) -> List[int]:
    if length <= tile:
        return [0]
    stride = tile - overlap
    positions = list(range(0, length - tile + 1, stride))
    if positions[-1] != length - tile:
        positions.append(length - tile)
    return positions


def make_taper(size: int = 512, overlap: int = 64) -> np.ndarray:
    ramp = np.ones(size, dtype=np.float32)
    if overlap > 0:
        edge = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, overlap, dtype=np.float32))
        ramp[:overlap] = edge
        ramp[-overlap:] = edge[::-1]
    return np.outer(ramp, ramp)


def oil_inference(array: np.ndarray, model: Any) -> Tuple[np.ndarray, np.ndarray]:
    """Run overlapping cosine-tapered tiled inference (cross-pol then co-pol)."""
    mean_db = float(OIL_NORM["mean_db"])
    std_db = float(OIL_NORM["std_db"])

    cross = np.nan_to_num(array[0], nan=mean_db)
    co = np.nan_to_num(array[1], nan=mean_db)

    height, width = cross.shape
    tile = 512
    overlap = 64

    ys = tile_positions(height, tile, overlap)
    xs = tile_positions(width, tile, overlap)

    accumulated = np.zeros((3, height, width), dtype=np.float32)
    weights = np.zeros((height, width), dtype=np.float32)
    taper = make_taper(tile, overlap)

    batch: List[np.ndarray] = []
    locations: List[Tuple[int, int]] = []

    def run_batch() -> None:
        nonlocal batch, locations
        if not batch:
            return
        tensor = torch.from_numpy(np.stack(batch)).float().to(DEVICE)
        with torch.no_grad():
            logits = model(tensor)
            probs = torch.softmax(logits, dim=1).cpu().numpy()
        for probability, (y, x) in zip(probs, locations):
            h = min(tile, height - y)
            w = min(tile, width - x)
            accumulated[:, y : y + h, x : x + w] += probability[:, :h, :w] * taper[:h, :w]
            weights[y : y + h, x : x + w] += taper[:h, :w]
        batch = []
        locations = []

    for y in ys:
        for x in xs:
            c = cross[y : y + tile, x : x + tile]
            v = co[y : y + tile, x : x + tile]
            h, w = c.shape
            if h < tile or w < tile:
                c = np.pad(c, ((0, tile - h), (0, tile - w)), mode="edge")
                v = np.pad(v, ((0, tile - h), (0, tile - w)), mode="edge")
            image = np.stack([c, v, c], axis=0)
            image = (image - mean_db) / max(std_db, 1e-8)
            batch.append(image.astype(np.float32))
            locations.append((y, x))
            if len(batch) == 4:
                run_batch()

    run_batch()
    probabilities = accumulated / np.maximum(weights, 1e-8)[None, :, :]
    prediction = probabilities.argmax(axis=0)
    return prediction, probabilities


@app.post("/api/oil-spill/detect")
async def oil_spill_detect(
    file: UploadFile = File(...),
    include_mask: bool = Query(
        False, description="When true, return RGBA PNG segmentation preview as base64 data URL"
    ),
    save_geotiff: bool = Query(
        False, description="When true, save georeferenced predicted class mask GeoTIFF in outputs/"
    ),
):
    model = ensure_model_loaded("oil_spill")
    started = time.perf_counter()

    content = await read_upload_bytes(file)
    try:
        with MemoryFile(content) as memfile:
            with memfile.open() as src:
                if src.count != 2:
                    raise ValueError("Expected a two-band Sentinel-1 GeoTIFF")
                raw = src.read().astype(np.float32)
                nodata = src.nodata
                src_profile = src.profile.copy()
                geo_meta = _extract_geospatial_meta(src)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    try:
        # Order bands by ascending median, matching model preprocessing
        medians = []
        for band in raw:
            valid_b = np.isfinite(band) & (band != 0)
            if nodata is not None:
                valid_b &= band != nodata
            medians.append(float(np.median(band[valid_b])) if valid_b.any() else 0.0)

        order = np.argsort(medians)
        raw = raw[order]

        prediction, probabilities = await run_inference("oil_spill", oil_inference, raw, model)

        valid = np.all(np.isfinite(raw), axis=0)
        valid &= np.any(raw != 0, axis=0)
        if nodata is not None:
            valid &= np.all(raw != nodata, axis=0)

        predicted_oil = (prediction == 2) & valid
        predicted_look_alike = (prediction == 1) & valid
        valid_count = int(valid.sum())
        oil_count = int(predicted_oil.sum())
        look_alike_count = int(predicted_look_alike.sum())

        mean_probability = float(probabilities[2][valid].mean()) if valid_count else 0.0

        payload: Dict[str, Any] = {
            "model": "TideTrace Oil U-Net++",
            "classes": ["sea", "look_alike", "mineral_oil"],
            "tile_count": len(tile_positions(raw.shape[1])) * len(tile_positions(raw.shape[2])),
            "valid_pixels": valid_count,
            "nodata_pixels": int(valid.size - valid_count),
            "predicted_look_alike_pixels": look_alike_count,
            "predicted_oil_pixels": oil_count,
            "predicted_oil_percent": round(oil_count / max(valid_count, 1) * 100, 4),
            "mean_oil_probability": round(mean_probability, 5),
            "geospatial": geo_meta,
            "inference_time_ms": round((time.perf_counter() - started) * 1000, 1),
            "warning": "Predictions are not confirmed oil spills.",
        }

        if include_mask:
            mask_img = _render_oil_mask_rgba(prediction, valid)
            payload["mask_image"] = _image_to_data_url(mask_img, fmt="PNG")
            payload["mask_legend"] = [
                {"class_id": 1, "class_name": "look_alike", "color": "#38bdf8"},
                {"class_id": 2, "class_name": "mineral_oil", "color": "#f59e0b"},
            ]

        if save_geotiff:
            out_name = f"oil_mask_{uuid.uuid4().hex[:8]}.tif"
            out_path = OUTPUTS_DIR / out_name
            out_mask = np.where(valid, prediction, 255).astype(np.uint8)
            profile = {
                **src_profile,
                "driver": "GTiff",
                "count": 1,
                "dtype": "uint8",
                "nodata": 255,
                "compress": "lzw",
            }
            with rasterio.open(out_path, "w", **profile) as dst:
                dst.write(out_mask, 1)
            payload["saved_mask_geotiff"] = out_name

        return payload
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Oil spill inference error")
        raise HTTPException(status_code=500, detail=str(exc))


# ------------------------------------------------------------------
# MODULE 3: HAB DETECTION (AMFITRITE ResNet18, 10-band Sentinel-2)
# ------------------------------------------------------------------

@app.post("/api/hab/detect")
async def hab_detect(file: UploadFile = File(...)):
    model = ensure_model_loaded("hab")
    started = time.perf_counter()

    content = await read_upload_bytes(file)
    try:
        with MemoryFile(content) as memfile:
            with memfile.open() as src:
                if src.count != 10:
                    raise ValueError("Expected exactly 10 Sentinel-2 bands")
                if src.width != 256 or src.height != 256:
                    raise ValueError("Expected a 256x256 image")
                image = src.read().astype(np.float32)
                geo_meta = _extract_geospatial_meta(src)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    try:
        image = np.nan_to_num(image, nan=0.0) / 10000.0
        tensor = torch.from_numpy(image).unsqueeze(0).float().to(DEVICE)

        with torch.no_grad():
            logits = await run_inference("hab", model, tensor)
            probabilities = torch.softmax(logits, dim=1)[0].cpu().numpy()

        hab_probability = float(probabilities[1])
        non_hab_probability = float(probabilities[0])

        return {
            "model": "AMFITRITE Sentinel-2 HAB ResNet18",
            "prediction": "HAB" if hab_probability >= 0.5 else "NON-HAB",
            "hab_probability": round(hab_probability, 5),
            "non_hab_probability": round(non_hab_probability, 5),
            "input_bands": 10,
            "image_size": "256x256",
            "geospatial": geo_meta,
            "inference_time_ms": round((time.perf_counter() - started) * 1000, 1),
            "warning": "Model classification requires field validation.",
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("HAB inference error")
        raise HTTPException(status_code=500, detail=str(exc))


# ------------------------------------------------------------------
# MODULE 4: CORAL REEF SEGMENTATION (SegFormer MiT-B5 CoralscapesV2)
# ------------------------------------------------------------------

@app.post("/api/coral-reef/segment")
async def coral_reef_segment(
    file: UploadFile = File(...),
    include_mask: bool = Query(
        False, description="When true, return colorized PNG mask overlay as base64 data URL"
    ),
):
    model = ensure_model_loaded("coral_reef")
    if CORAL_PROCESSOR is None:
        raise HTTPException(status_code=503, detail="Coral reef image processor not loaded.")

    started = time.perf_counter()

    content = await read_upload_bytes(file)
    try:
        image = Image.open(io.BytesIO(content)).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image upload: {exc}")

    try:
        preprocess_started = time.perf_counter()
        inputs = CORAL_PROCESSOR(images=image, return_tensors="pt")
        inputs = {key: value.to(DEVICE) for key, value in inputs.items()}
        preprocess_ms = (time.perf_counter() - preprocess_started) * 1000

        inference_started = time.perf_counter()
        with torch.no_grad():
            outputs = await run_inference("coral_reef", model, **inputs)
        inference_ms = (time.perf_counter() - inference_started) * 1000

        post_started = time.perf_counter()
        mask = (
            CORAL_PROCESSOR.post_process_semantic_segmentation(
                outputs, target_sizes=[(image.height, image.width)]
            )[0]
            .cpu()
            .numpy()
        )

        class_ids, counts = np.unique(mask, return_counts=True)
        labels = model.config.id2label

        class_results = []
        for class_id, count in zip(class_ids, counts):
            cid = int(class_id)
            name = labels.get(cid, labels.get(str(cid), f"Class {cid}"))
            rgb = _class_color_rgb(cid)
            class_results.append(
                {
                    "class_id": cid,
                    "class_name": name,
                    "pixel_count": int(count),
                    "percentage": round(float(count / mask.size * 100), 4),
                    "color": f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}",
                }
            )

        # Sort descending by percentage for cleaner visualization
        class_results.sort(key=lambda item: item["percentage"], reverse=True)

        payload: Dict[str, Any] = {
            "model": "SegFormer MiT-B5 CoralscapesV2",
            "image_size": [image.width, image.height],
            "mask_size": list(mask.shape),
            "unique_predicted_classes": len(class_ids),
            "segmentation": class_results,
            "inference_time_ms": round((time.perf_counter() - started) * 1000, 1),
            "timing_ms": {
                "preprocessing": round(preprocess_ms, 1),
                "model_forward": round(inference_ms, 1),
                "postprocessing": round((time.perf_counter() - post_started) * 1000, 1),
            },
            "warning": "Segmentation predictions require validation.",
        }

        if include_mask:
            color_lut = np.array([_class_color_rgb(i) for i in range(max(int(mask.max()) + 1, 96))], dtype=np.uint8)
            rgb_mask = color_lut[mask]
            mask_img = Image.fromarray(rgb_mask, mode="RGB")
            payload["mask_image"] = _image_to_data_url(mask_img, fmt="PNG")

        return payload
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Coral reef segmentation error")
        raise HTTPException(status_code=500, detail=str(exc))


# ------------------------------------------------------------------
# MODULE ROUTERS (Modules 5, 6, 7, 8, 9, 10)
# ------------------------------------------------------------------

# Module 6: Cyclone & Weather (IMD API + rule-based risk classifier)
app.include_router(weather_router)
REGISTERED_ROUTERS.append("/api/v1/weather")

# Module 7: Vessel Tracking & Fishing Activity (GFW API v3 + saved snapshot)
app.include_router(vessel_router)
REGISTERED_ROUTERS.append("/api/v1/vessels")

# Module 8: Illegal Fishing Screening (restore existing routes + MongoDB persistence + extras)
if str(ILLEGAL_FISHING_MODULE_DIR) not in sys.path:
    sys.path.insert(0, str(ILLEGAL_FISHING_MODULE_DIR))

try:
    from illegal_fishing_routes import router as illegal_fishing_core_router

    app.include_router(illegal_fishing_core_router)
    REGISTERED_ROUTERS.append("/api/v1/illegal-fishing (core)")
except Exception as exc:
    logger.error("Could not load illegal_fishing_routes: %s", exc)

try:
    from illegal_fishing_persistence_routes import router as illegal_fishing_mongo_router

    app.include_router(illegal_fishing_mongo_router)
    REGISTERED_ROUTERS.append("/api/v1/illegal-fishing (mongodb)")
except Exception as exc:
    logger.error("Could not load illegal_fishing_persistence_routes: %s", exc)

app.include_router(illegal_fishing_extra_router)
REGISTERED_ROUTERS.append("/api/v1/illegal-fishing (snapshots & mpa-reference)")

# ------------------------------------------------------------------
# MODULE 5: CORAL BLEACHING (BioCLIP 2.5 ViT-H/14 + ReefNet LoRA)
# ------------------------------------------------------------------

@app.get("/api/v1/coral-bleaching/health")
def coral_bleaching_health():
    base_present = (
        (CORAL_BLEACHING_BASE_DIR / "open_clip_model.safetensors").is_file()
        and (CORAL_BLEACHING_BASE_DIR / "open_clip_config.json").is_file()
    )
    loaded = "coral_bleaching" in MODELS
    return {
        "module": "Coral Bleaching Detection",
        "status": _single_model_status("coral_bleaching"),
        "lazy_load_enabled": LAZY_LOAD_MODELS,
        "model": "BioCLIP 2.5 ViT-H/14 ReefNet Bleaching LoRA",
        "source_repo": "TsinghuaCorals/bioclip-2.5-reefnet-bleaching-lora",
        "base_model": "imageomics/bioclip-2.5-vith14",
        "checkpoint_present": CORAL_BLEACHING_MODEL_PATH.is_file(),
        "base_weights_present": base_present,
        "labels": ["healthy hard coral", "bleached hard coral"],
        "attention_fix": (
            "CompatibleMultiheadAttention splits fused in_proj_weight into "
            "q_proj, k_proj, v_proj before PEFT LoRA wrapping (matches species_atlas)."
        ),
        "strict_verification": BLEACHING_META if loaded else None,
        "error": None if loaded else MODEL_DETAILS.get("coral_bleaching", {}).get("error"),
    }


@app.post("/api/v1/coral-bleaching/detect")
async def coral_bleaching_detect(file: UploadFile = File(...)):
    model = ensure_model_loaded("coral_bleaching")
    if BLEACHING_PREPROCESS is None:
        raise HTTPException(status_code=503, detail="Coral bleaching preprocessor not loaded.")

    started = time.perf_counter()
    content = await read_upload_bytes(file)
    try:
        image = Image.open(io.BytesIO(content)).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image upload: {exc}")

    try:
        from models_impl.coral_bleaching_model import predict_bleaching

        result = await run_inference(
            "coral_bleaching", predict_bleaching, model, BLEACHING_PREPROCESS, image, device=DEVICE
        )
        result["image_size"] = [image.width, image.height]
        result["inference_time_ms"] = round((time.perf_counter() - started) * 1000, 1)
        result["strict_tensors_loaded"] = BLEACHING_META.get("checkpoint_tensors_total")
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Coral bleaching inference error")
        raise HTTPException(status_code=500, detail=str(exc))


# ------------------------------------------------------------------
# MODULE 10: MARINE ANIMAL DETECTION (FathomNet 2025 MBARI YOLO11x)
# ------------------------------------------------------------------

@app.get("/api/v1/marine-animals/health")
def marine_animals_health():
    loaded = "marine_animals" in MODELS
    return {
        "module": "Marine Animal Detection",
        "status": _single_model_status("marine_animals"),
        "lazy_load_enabled": LAZY_LOAD_MODELS,
        "model": "FathomNet 2025 MBARI Benthic Supercategory Object Detector (YOLO11x)",
        "source_repo": "FathomNet/2025-MBARI-Benthic-Supercategory-Object-Detector",
        "license": "CC-BY-4.0",
        "checkpoint_present": MARINE_ANIMALS_MODEL_PATH.is_file(),
        "num_classes": len(MARINE_ANIMAL_CLASSES),
        "classes": MARINE_ANIMAL_CLASSES,
        "limitations": (
            "Trained on deep-sea benthic ROV imagery (29 invertebrate, coral, sponge, "
            "and demersal fish supercategories). Does NOT detect surface/pelagic marine "
            "mammals (whales, dolphins, seals), sea turtles, seabirds, or human divers."
        ),
        "error": None if loaded else MODEL_DETAILS.get("marine_animals", {}).get("error"),
    }


@app.post("/api/v1/marine-animals/detect")
async def marine_animals_detect(
    file: UploadFile = File(...),
    conf: float = Query(0.25, ge=0.01, le=0.99, description="Minimum confidence threshold"),
    include_annotated: bool = Query(
        False, description="When true, return annotated PNG as base64 data URL"
    ),
    abstain_below: float = Query(0.65, ge=0.01, le=0.99,
        description="Minimum confidence for a detection to be presented as reliable"),
):
    model = ensure_model_loaded("marine_animals")
    started = time.perf_counter()

    content = await read_upload_bytes(file)
    try:
        image = Image.open(io.BytesIO(content)).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image upload: {exc}")

    try:
        results = await run_inference("marine_animals", model.predict, image, conf=conf, verbose=False)
        detections: List[Dict[str, Any]] = []
        for result in results:
            for box in result.boxes:
                class_id = int(box.cls.item())
                detections.append(
                    {
                        "class_id": class_id,
                        "class_name": str(result.names[class_id]).strip(),
                        "confidence": round(float(box.conf.item()), 4),
                        "bbox": [round(float(x), 2) for x in box.xyxy[0].tolist()],
                        "accepted": float(box.conf.item()) >= abstain_below,
                    }
                )

        payload: Dict[str, Any] = {
            "model": "FathomNet 2025 MBARI Benthic Supercategory Detector (YOLO11x)",
            "license": "CC-BY-4.0",
            "image_size": [image.width, image.height],
            "detections": detections,
            "detection_count": sum(1 for item in detections if item["accepted"]),
            "raw_detection_count": len(detections),
            "abstain_below": abstain_below,
            "supported_class_count": len(MARINE_ANIMAL_CLASSES),
            "inference_time_ms": round((time.perf_counter() - started) * 1000, 1),
            "warning": (
                "Deep-sea benthic supercategory detector (29 classes only). "
                "It does not cover marine mammals, sea turtles, or seabirds. "
                + ("Low-confidence boxes are shown as unverified and excluded from detection_count." if any(not d["accepted"] for d in detections) else "")
            ),
        }

        if include_annotated:
            annotated_img = _render_debris_annotated(
                image, detections, outline_rgb=(45, 212, 191)
            )
            payload["annotated_image"] = _image_to_data_url(annotated_img, fmt="PNG")

        return payload
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Marine animal detection inference error")
        raise HTTPException(status_code=500, detail=str(exc))


# Module 9: Honest status endpoint (no standalone multi-class coral disease checkpoint)
app.include_router(unloaded_modules_router)
REGISTERED_ROUTERS.extend(
    ["/api/v1/coral-bleaching", "/api/v1/coral-health", "/api/v1/marine-animals"]
)

from routers.intelligence_router import router as intelligence_router

app.include_router(intelligence_router)
REGISTERED_ROUTERS.append("/api/v1/intelligence & reporting")

from identity_router import router as identity_router

app.include_router(identity_router)
REGISTERED_ROUTERS.append("/api/v1/identity")

from portal_router import router as portal_router

app.include_router(portal_router)
REGISTERED_ROUTERS.append("/api/v1/portal")

from government_router import router as government_router

app.include_router(government_router)
REGISTERED_ROUTERS.append("/api/v1/government")

from routers.location_router import router as location_router

app.include_router(location_router)
REGISTERED_ROUTERS.append("/api/v1/location")

from marineguide_router import router as marineguide_router

app.include_router(marineguide_router)
REGISTERED_ROUTERS.append("/api/v1/marineguide")

from ingestion_router import router as ingestion_router

app.include_router(ingestion_router)
REGISTERED_ROUTERS.append("/api/v1/ingestion")

from routers.model_orchestration_router import router as model_orchestration_router

app.include_router(model_orchestration_router)
REGISTERED_ROUTERS.append("/api/v1/models")

