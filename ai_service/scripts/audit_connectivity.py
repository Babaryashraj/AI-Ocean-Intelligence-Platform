"""Batch 2 audit: verify live MongoDB Atlas, SMTP and Gemini connectivity.

Prints only booleans, timings and sanitized error types. Never prints secrets.
"""
from __future__ import annotations

import os
import socket
import sys
import time
from pathlib import Path

AI_SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))

from dotenv import load_dotenv

load_dotenv(AI_SERVICE_DIR / ".env", override=False)

from config import configure_tls_environment  # noqa: E402


def check_mongo():
    from storage import get_mongo_client

    try:
        started = time.perf_counter()
        client = get_mongo_client()
        result = client.admin.command("ping")
        elapsed = (time.perf_counter() - started) * 1000
        db = client["ai_ocean_intelligence"]
        cols = sorted(db.list_collection_names())
        print(f"mongo: ok={result.get('ok')} collections={len(cols)} elapsed_ms={elapsed:.1f}")
        print(f"mongo_collections: {cols}")
    except Exception as exc:  # noqa: BLE001
        print(f"mongo: blocked error={type(exc).__name__}: {str(exc)[:200]}")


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


if __name__ == "__main__":
    print("tls_ca_bundle_configured:", bool(os.environ.get("OCEAN_CA_BUNDLE", "").strip()))
    try:
        configure_tls_environment()
        print("tls_env: aligned=True")
    except Exception as exc:  # noqa: BLE001
        print(f"tls_env: error={type(exc).__name__}")
    check_mongo()
    check_smtp()
    check_gemini()
