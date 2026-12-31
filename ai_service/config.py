"""Centralized runtime configuration for the AI Ocean Intelligence FastAPI service.

All paths and credentials are read from environment variables (with safe local
defaults derived relative to the repository root). No secrets are logged or
hardcoded here.
"""

from __future__ import annotations

import os
import ssl
from pathlib import Path
from typing import List

import certifi
from dotenv import load_dotenv

AI_SERVICE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = Path(os.environ.get("PROJECT_ROOT", str(AI_SERVICE_DIR.parent))).resolve()

# Load ai_service/.env first, then project-root .env without overriding real env vars
load_dotenv(AI_SERVICE_DIR / ".env", override=False)
load_dotenv(PROJECT_ROOT / ".env", override=False)

MODELS_DIR = Path(os.environ.get("MODELS_DIR", str(PROJECT_ROOT / "models"))).resolve()
OUTPUTS_DIR = Path(os.environ.get("OUTPUTS_DIR", str(AI_SERVICE_DIR / "outputs"))).resolve()
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)


def get_cors_origins() -> List[str]:
    raw = os.environ.get(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    )
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or ["http://localhost:3000"]


CORS_ORIGINS: List[str] = get_cors_origins()
LAZY_LOAD_MODELS: bool = os.environ.get("LAZY_LOAD_MODELS", "false").strip().lower() in (
    "1",
    "true",
    "yes",
)
REQUESTED_DEVICE: str = os.environ.get("MODEL_DEVICE", "").strip().lower()
MAX_UPLOAD_MB: int = max(1, int(os.environ.get("MAX_UPLOAD_MB", "100")))
MAX_UPLOAD_BYTES: int = MAX_UPLOAD_MB * 1024 * 1024
GEMINI_API_KEY: str = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash").strip()
GEMINI_TIMEOUT_SECONDS: float = max(5.0, float(os.environ.get("GEMINI_TIMEOUT_SECONDS", "45")))
GEMINI_MAX_RETRIES: int = min(3, max(0, int(os.environ.get("GEMINI_MAX_RETRIES", "2"))))
INTELLIGENCE_API_TOKEN: str = os.environ.get("INTELLIGENCE_API_TOKEN", "").strip()
OCEAN_CA_BUNDLE: str = os.environ.get("OCEAN_CA_BUNDLE", "").strip()


def get_identity_settings() -> dict[str, str | int]:
    """Read identity settings at request time so deployment environment overrides remain effective."""
    return {
        "session_secret": os.environ.get("AUTH_SESSION_SECRET", ""),
        "smtp_host": os.environ.get("AUTH_SMTP_HOST", "").strip(),
        "smtp_port": int(os.environ.get("AUTH_SMTP_PORT", "587")),
        "smtp_user": os.environ.get("AUTH_SMTP_USER", "").strip(),
        "smtp_password": os.environ.get("AUTH_SMTP_PASSWORD", ""),
        "email_from": os.environ.get("AUTH_EMAIL_FROM", "").strip(),
        "public_base_url": os.environ.get("AUTH_PUBLIC_BASE_URL", "http://localhost:5173").strip(),
    }


def get_platform_admin_emails() -> set[str]:
    return {item.strip().lower() for item in os.environ.get("PLATFORM_ADMIN_EMAILS", "").split(",") if item.strip()}

# Model paths (all relative to MODELS_DIR so Colab or local Windows both work)
MARINE_DEBRIS_MODEL_PATH = MODELS_DIR / "marine_debris" / "fathomnet_trash_yolov8x.pt"
OIL_SPILL_MODEL_PATH = MODELS_DIR / "oil_spill" / "oil_unet_best.pt"
HAB_MODEL_PATH = MODELS_DIR / "HAB" / "amfitrite_universal_model.pth"
CORAL_REEF_MODEL_DIR = MODELS_DIR / "coral_reef"
CORAL_BLEACHING_MODEL_PATH = Path(
    os.environ.get(
        "CORAL_BLEACHING_MODEL_PATH",
        str(MODELS_DIR / "coral_bleaching" / "bleaching_bioclip_lora_best.pt"),
    )
).resolve()
CORAL_BLEACHING_BASE_DIR = Path(
    os.environ.get(
        "CORAL_BLEACHING_BASE_DIR",
        str(MODELS_DIR / "coral_bleaching" / "bioclip-2.5-vith14"),
    )
).resolve()
CORAL_HEALTH_MODEL_DIR = Path(
    os.environ.get("CORAL_HEALTH_MODEL_DIR", str(MODELS_DIR / "coral_health"))
).resolve()
MARINE_ANIMALS_MODEL_DIR = Path(
    os.environ.get("MARINE_ANIMALS_MODEL_DIR", str(MODELS_DIR / "marine_animals"))
).resolve()
MARINE_ANIMALS_MODEL_PATH = Path(
    os.environ.get(
        "MARINE_ANIMALS_MODEL_PATH",
        str(MARINE_ANIMALS_MODEL_DIR / "mbari_benthic_supercategory_yolo11x.pt"),
    )
).resolve()

VESSEL_MODULE_DIR = MODELS_DIR / "vessel_tracking"
ILLEGAL_FISHING_MODULE_DIR = MODELS_DIR / "illegal_fishing"
WEATHER_MODULE_DIR = MODELS_DIR / "cyclone_weather"

# Optional external service flags (boolean checks only; values never exposed)
def has_env(name: str) -> bool:
    val = os.environ.get(name, "")
    return bool(val and val.strip())


def get_mongodb_db_name() -> str:
    return os.environ.get("MONGODB_DB_NAME", "ai_ocean_intelligence").strip() or "ai_ocean_intelligence"


def get_ca_bundle_path() -> str:
    """Return the validated CA bundle path for strict TLS verification.

    Uses OCEAN_CA_BUNDLE when set (raising a clear FileNotFoundError if missing)
    and falls back to certifi.where() only when OCEAN_CA_BUNDLE is unset.
    """
    configured = os.environ.get("OCEAN_CA_BUNDLE", "").strip()
    if configured:
        bundle_path = Path(configured).expanduser().resolve()
        if not bundle_path.is_file():
            raise FileNotFoundError(
                f"OCEAN_CA_BUNDLE is configured but the file was not found: {bundle_path}. "
                "Generate it with `python ai_service/scripts/build_ca_bundle.py` or fix OCEAN_CA_BUNDLE."
            )
        return str(bundle_path)
    return certifi.where()


def configure_tls_environment() -> str:
    """Validate and align TLS CA environment variables before SDK/HTTP client init."""
    ca_bundle = get_ca_bundle_path()
    if os.environ.get("OCEAN_CA_BUNDLE", "").strip():
        os.environ["SSL_CERT_FILE"] = ca_bundle
        os.environ["REQUESTS_CA_BUNDLE"] = ca_bundle
    return ca_bundle


def create_strict_ssl_context() -> ssl.SSLContext:
    """Create a strict TLS context (CERT_REQUIRED + hostname validation) using the configured CA bundle."""
    ca_bundle = configure_tls_environment()
    ctx = ssl.create_default_context(cafile=ca_bundle)
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.check_hostname = True
    return ctx
