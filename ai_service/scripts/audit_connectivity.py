"""Standalone diagnostic script: verify MongoDB Atlas (+ safe temp CRUD), SMTP,
Gemini config, TLS CA bundle, and Module 5/10 local checkpoint integrity.

Prints only booleans, timings, hashes, and sanitized error types. Never prints secrets.
"""
from __future__ import annotations

import hashlib
import os
import socket
import sys
import time
import urllib.request
import uuid
from pathlib import Path

AI_SERVICE_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = AI_SERVICE_DIR.parent
if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))

from dotenv import load_dotenv

load_dotenv(AI_SERVICE_DIR / ".env", override=False)
load_dotenv(PROJECT_ROOT / ".env", override=False)

from config import (  # noqa: E402
    CORAL_BLEACHING_BASE_DIR,
    CORAL_BLEACHING_MODEL_PATH,
    LAZY_LOAD_MODELS,
    MARINE_ANIMALS_MODEL_PATH,
    configure_tls_environment,
    get_mongodb_db_name,
    has_env,
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def check_env_overview():
    print("env_files:", {
        "ai_service_env_exists": (AI_SERVICE_DIR / ".env").is_file(),
        "root_env_exists": (PROJECT_ROOT / ".env").is_file(),
    })
    print("env_flags:", {
        "MONGODB_URI_set": has_env("MONGODB_URI"),
        "MONGODB_DB_NAME": get_mongodb_db_name(),
        "OCEAN_CA_BUNDLE_set": has_env("OCEAN_CA_BUNDLE"),
        "LAZY_LOAD_MODELS": LAZY_LOAD_MODELS,
        "GEMINI_API_KEY_set": has_env("GEMINI_API_KEY"),
    })
    try:
        with urllib.request.urlopen("https://api.ipify.org", timeout=5) as resp:
            print("public_ipv4:", resp.read().decode("utf-8", errors="ignore").strip())
    except Exception:
        print("public_ipv4: unavailable")


def check_mongo():
    from storage import check_mongo_health, get_mongo_database

    health = check_mongo_health(timeout_ms=5000)
    print("mongo_health:", health)
    if not health["connected"]:
        return

    probe_id = f"connectivity_probe_{uuid.uuid4().hex[:12]}"
    db = get_mongo_database()
    coll = db["_connectivity_probes"]
    try:
        started = time.perf_counter()
        coll.replace_one({"_id": probe_id}, {"_id": probe_id, "probe": True}, upsert=True)
        fetched = coll.find_one({"_id": probe_id}, {"_id": 0})
        elapsed = (time.perf_counter() - started) * 1000
        cols = sorted(db.list_collection_names())
        print(f"mongo_crud: ok={bool(fetched and fetched.get('probe'))} collections={len(cols)} elapsed_ms={elapsed:.1f}")
        print(f"mongo_collections: {cols}")
    except Exception as exc:  # noqa: BLE001
        print(f"mongo_crud: failed error={type(exc).__name__}: {str(exc)[:200]}")
    finally:
        try:
            coll.delete_one({"_id": probe_id})
        except Exception:
            pass


def check_checkpoints():
    targets = [
        (
            "coral_bleaching_lora",
            CORAL_BLEACHING_MODEL_PATH,
            "D77B7A9737A66BE714FAF3CC4CCDC96EC403990604187F49C35128BA4AC005E3",
        ),
        (
            "coral_bleaching_base_weights",
            CORAL_BLEACHING_BASE_DIR / "open_clip_model.safetensors",
            "C38FB71167ECC4D150E29EEE15D3D7F48AA52B4CD06968E63785C9048E57A48E",
        ),
        (
            "marine_animals_yolo11x",
            MARINE_ANIMALS_MODEL_PATH,
            "65DFBFAD13CA1BD6DDF70268761D8E9FBC66B7605112A5975296B07ABA1AFD22",
        ),
    ]
    for label, path, expected_sha in targets:
        if not path.is_file():
            print(f"checkpoint[{label}]: MISSING ({path})")
            continue
        size = path.stat().st_size
        actual = _sha256(path)
        print(f"checkpoint[{label}]: PRESENT bytes={size} sha256_match={actual == expected_sha}")


def check_smtp():
    try:
        host = os.environ.get("AUTH_SMTP_HOST", "").strip()
        port = int(os.environ.get("AUTH_SMTP_PORT", "587"))
        if not host:
            print("smtp: blocked (AUTH_SMTP_HOST not set)")
            return
        started = time.perf_counter()
        with socket.create_connection((host, port), timeout=10) as sock:
            banner = sock.recv(1024)
        elapsed = (time.perf_counter() - started) * 1000
        print(f"smtp_tcp: ok=True host={host} port={port} elapsed_ms={elapsed:.1f} banner_prefix={banner[:20]!r}")
        print(
            "smtp_config: host_set=%s user_set=%s password_set=%s sender_set=%s"
            % (
                bool(host),
                bool(os.environ.get("AUTH_SMTP_USER", "").strip()),
                bool(os.environ.get("AUTH_SMTP_PASSWORD", "")),
                bool(os.environ.get("AUTH_EMAIL_FROM", "").strip()),
            )
        )
    except Exception as exc:  # noqa: BLE001
        print(f"smtp: blocked error={type(exc).__name__}: {str(exc)[:200]}")


def check_gemini():
    try:
        import gemini_service

        print(
            "gemini_config: api_key_set=%s model=%s"
            % (bool(os.environ.get("GEMINI_API_KEY", "").strip()), os.environ.get("GEMINI_MODEL", ""))
        )
        print("gemini_provider_state_before:", gemini_service.get_provider_state()["status"])
    except Exception as exc:  # noqa: BLE001
        print(f"gemini: error={type(exc).__name__}: {str(exc)[:200]}")


def check_isolated_model_loads():
    import importlib.metadata
    import traceback

    pkgs = ("torch", "torchvision", "open-clip-torch", "peft", "safetensors", "ultralytics", "transformers", "timm", "pymongo", "fastapi")
    versions = {}
    for pkg in pkgs:
        try:
            versions[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            versions[pkg] = "NOT_INSTALLED"
    print("ml_dependency_versions:", versions)

    # Module 5: Coral Bleaching isolated strict load
    print("--- isolated_load[coral_bleaching] ---")
    try:
        import torch
        from models_impl.coral_bleaching_model import load_coral_bleaching_model

        device = "cuda" if torch.cuda.is_available() else "cpu"
        model, _prep, meta = load_coral_bleaching_model(
            lora_checkpoint_path=CORAL_BLEACHING_MODEL_PATH,
            base_model_dir=CORAL_BLEACHING_BASE_DIR,
            device=device,
        )
        del model
        print("coral_bleaching_load: OK", meta)
    except Exception:
        print("coral_bleaching_load: FAILED")
        traceback.print_exc()

    # Module 10: Marine Animals YOLO11x isolated load
    print("--- isolated_load[marine_animals] ---")
    try:
        from ultralytics import YOLO

        model = YOLO(str(MARINE_ANIMALS_MODEL_PATH))
        names = getattr(model, "names", {}) or {}
        print(f"marine_animals_load: OK num_classes={len(names)}")
        del model
    except Exception:
        print("marine_animals_load: FAILED")
        traceback.print_exc()


if __name__ == "__main__":
    check_env_overview()
    try:
        ca_path = configure_tls_environment()
        print("tls_env: aligned=True ca_exists=%s" % Path(ca_path).is_file())
    except Exception as exc:  # noqa: BLE001
        print(f"tls_env: error={type(exc).__name__}: {str(exc)[:180]}")
    check_mongo()
    check_checkpoints()
    check_smtp()
    check_gemini()
    if "--load-models" in sys.argv:
        check_isolated_model_loads()
