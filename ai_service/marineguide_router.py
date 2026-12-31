"""MarineGuide AI — grounded marine-domain assistant using existing Gemini integration.

Guardrails:
- Distinguishes AI-generated guidance from verified platform/official information.
- Grounds location queries in real platform authority directory & verified org polygons.
- Explains incident/report status ONLY for authenticated owners (never leaks other
  users' records or internal-only government remarks).
- Never fabricates emergency numbers, official boundaries, or scientific diagnoses.
- Redacts emails/phone numbers before calling Gemini and enforces sliding-window limits.
"""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

_sleep = time.sleep

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from config import GEMINI_API_KEY, GEMINI_MAX_RETRIES, GEMINI_MODEL, GEMINI_TIMEOUT_SECONDS
from gemini_service import (
    GeminiProvider,
    ProviderError,
    _compute_backoff_seconds,
    _is_timeout_error,
    _retry_after_seconds,
    _status_code,
    get_provider_state,
    record_provider_state,
)
from identity_router import find_matching_organizations
from identity_service import store as identity_store, user_for_token
from location_service import validate_wgs84_point
from portal_router import AUTHORITY_DIRECTORY
from rate_limits import identity_limiter
from storage import StorageUnavailable

router = APIRouter(prefix="/api/v1/marineguide", tags=["MarineGuide AI"])

# In-memory bounded conversation fallback ONLY when MongoDB is unconfigured (never cross-user).
_LOCAL_CONVERSATIONS: dict[str, dict[str, Any]] = {}
_MAX_LOCAL_CONVERSATIONS = 200

SYSTEM_POLICY = (
    "You are MarineGuide AI, an educational and reporting-guidance assistant inside the "
    "AI Ocean Intelligence Platform. Follow these strict rules:\n"
    "1. Cover marine pollution, marine debris ID, oil spills, coral reefs & bleaching, "
    "harmful algal blooms (HAB), marine animal observation, cyclone/weather awareness, "
    "incident submission steps, and authority routing using ONLY supplied grounded data.\n"
    "2. Clearly state that your guidance is AI-generated and does not replace official "
    "warnings, veterinary/emergency advice, or field verification.\n"
    "3. NEVER invent phone numbers, emergency hotlines, official jurisdiction boundaries, "
    "agency contacts, legal violations, satellite measurements, or scientific diagnoses.\n"
    "4. Note explicitly that coral bleaching classification is NOT general coral disease "
    "detection, and marine animal detection covers only 29 deep-sea benthic classes.\n"
    "5. For urgent oil spills, chemical leaks, live marine animal strandings, or severe "
    "cyclones, advise immediate caution, staying clear of hazards, and verifying local "
    "official coastal/disaster authorities directly.\n"
    "6. Respond concisely in structured JSON matching the requested schema."
)

URGENT_KEYWORDS = (
    "oil spill",
    "slick",
    "chemical",
    "cyclone",
    "stranded",
    "stranding",
    "whale",
    "dolphin",
    "turtle",
    "injured",
    "dead fish",
    "fish kill",
    "bloom",
    "toxic",
    "emergency",
    "hazard",
)

TOPIC_GROUNDING: dict[str, dict[str, Any]] = {
    "marine_debris": {
        "module": "Module 1 — YOLOv8x FathomNet Trash Detector",
        "accepted_inputs": "RGB image (JPEG, PNG, WEBP)",
        "limitation": "Detects trained trash classes from imagery; zero detections do not prove an area is clean.",
    },
    "oil_spill": {
        "module": "Module 2 — U-Net++ (Sentinel-1 2-band GeoTIFF)",
        "accepted_inputs": "2-band Sentinel-1 SAR GeoTIFF",
        "limitation": "Predictions distinguish look-alike vs mineral oil candidates only — never confirmed spills.",
    },
    "hab": {
        "module": "Module 3 — AMFITRITE ResNet18 (10-band Sentinel-2 GeoTIFF)",
        "accepted_inputs": "10-band 256×256 Sentinel-2 GeoTIFF",
        "limitation": "Patch classification requiring field water-sampling validation; not a bloom boundary map.",
    },
    "coral_reef": {
        "module": "Module 4 — SegFormer MiT-B5 (CoralscapesV2)",
        "accepted_inputs": "Underwater RGB image",
        "limitation": "Semantic segmentation across 96 taxonomy IDs; not a coral disease classifier.",
    },
    "coral_bleaching": {
        "module": "Module 5 — BioCLIP 2.5 ViT-H/14 + ReefNet LoRA",
        "accepted_inputs": "Underwater coral RGB image",
        "limitation": "Binary healthy vs bleached hard coral ONLY — NOT general coral disease detection (Module 9 remains unavailable).",
    },
    "marine_animals": {
        "module": "Module 10 — YOLO11x MBARI Benthic Supercategory Detector",
        "accepted_inputs": "RGB image",
        "limitation": "29 deep-sea benthic supercategories only; does NOT detect whales, dolphins, sea turtles, or seabirds.",
    },
    "weather": {
        "module": "Module 6 — IMD cityforecast API + color risk classifier",
        "accepted_inputs": "Station metadata / IMD JSON (live requires IMD credentials + IP whitelist)",
        "limitation": "Always verify cyclone/marine alerts directly with official IMD bulletins.",
    },
}


class MarineGuideResponse(BaseModel):
    answer: str
    disclaimer: str = "AI-generated guidance only — verify critical actions with official authorities and field evidence."
    grounding_sources: list[str] = Field(default_factory=list)
    recommended_steps: list[str] = Field(default_factory=list)
    safety_escalation: str | None = None
    uncertainty_note: str | None = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=128)
    topic: Literal[
        "general",
        "marine_debris",
        "oil_spill",
        "hab",
        "coral_reef",
        "coral_bleaching",
        "marine_animals",
        "weather",
        "reporting",
    ] = "general"
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    state: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=120)
    incident_id: str | None = Field(default=None, max_length=128)
    report_id: str | None = Field(default=None, max_length=128)


def scrub_pii(text: str) -> str:
    cleaned = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email redacted]", text or "")
    cleaned = re.sub(r"(?<!\w)(?:\+?\d[\d ()-]{7,}\d)(?!\w)", "[phone redacted]", cleaned)
    return cleaned


def detect_urgency(text: str) -> str | None:
    low = (text or "").lower()
    if any(k in low for k in URGENT_KEYWORDS):
        return (
            "If this involves an active spill, chemical hazard, severe weather, or live stranded wildlife, "
            "keep a safe distance, avoid handling oil or distressed animals, and contact verified local "
            "coastal/disaster authorities directly. MarineGuide does not dispatch emergency services."
        )
    return None


def _optional_user(authorization: str | None = Header(default=None)) -> dict[str, Any] | None:
    if not authorization:
        return None
    scheme, _, raw = authorization.partition(" ")
    if scheme.lower() != "bearer" or not raw:
        return None
    try:
        return user_for_token(raw)
    except Exception:
        return None


def _require_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    user = _optional_user(authorization)
    if not user:
        raise HTTPException(401, "Account session required to manage saved conversations.")
    return user


def _enforce_chat_limit(request: Request, user: dict[str, Any] | None) -> None:
    peer = request.client.host if request.client else "unknown"
    key = f"marineguide:user:{user['id']}" if user else f"marineguide:ip:{peer}"
    retry = identity_limiter.consume(key, limit=25, window_seconds=300)
    if retry is not None:
        raise HTTPException(
            429,
            "MarineGuide rate limit reached. Please wait briefly before sending another message.",
            headers={"Retry-After": str(retry)},
        )


def _save_conversation(conv: dict[str, Any]) -> str:
    if getattr(identity_store, "backend", None) == "mongodb":
        identity_store.save("marineguide_conversations", conv)
        return "mongodb"
    if len(_LOCAL_CONVERSATIONS) >= _MAX_LOCAL_CONVERSATIONS:
        oldest = min(_LOCAL_CONVERSATIONS, key=lambda k: str(_LOCAL_CONVERSATIONS[k].get("updated_at", "")))
        _LOCAL_CONVERSATIONS.pop(oldest, None)
    _LOCAL_CONVERSATIONS[conv["id"]] = conv
    return "ephemeral_memory"


def _get_conversation(conv_id: str) -> dict[str, Any] | None:
    if getattr(identity_store, "backend", None) == "mongodb":
        try:
            return identity_store.get("marineguide_conversations", conv_id)
        except StorageUnavailable:
            return None
    row = _LOCAL_CONVERSATIONS.get(conv_id)
    return dict(row) if row else None


def _build_grounding_context(payload: ChatRequest, user: dict[str, Any] | None) -> tuple[dict[str, Any], list[str]]:
    sources: list[str] = ["AI Ocean Intelligence Platform module specifications"]
    ctx: dict[str, Any] = {
        "topic": payload.topic,
        "topic_details": TOPIC_GROUNDING.get(payload.topic) if payload.topic != "general" else TOPIC_GROUNDING,
        "official_channels": [
            {"id": item.get("id"), "name": item.get("name"), "url": item.get("url"), "submission_mode": item.get("submission_mode")}
            for item in AUTHORITY_DIRECTORY[:6]
        ],
    }
    if payload.latitude is not None and payload.longitude is not None:
        lat, lon = validate_wgs84_point(payload.latitude, payload.longitude)
        matched_orgs: list[dict[str, Any]] = []
        try:
            if getattr(identity_store, "backend", None) == "mongodb":
                matched_orgs = find_matching_organizations(lat, lon, payload.state, payload.district, active_store=identity_store)
        except Exception:
            matched_orgs = []
        ctx["location_context"] = {
            "latitude": lat,
            "longitude": lon,
            "state_unverified": payload.state,
            "district_unverified": payload.district,
            "matched_verified_organizations": matched_orgs,
            "note": "Official coastal/EEZ/CRZ polygon boundaries are not bundled; verify authority jurisdiction manually.",
        }
        sources.append("Location & authority directory lookup (verified org polygons only)")

    if payload.incident_id and user:
        try:
            inc = identity_store.get("incidents", payload.incident_id)
            if inc and inc.get("owner_user_id") == user["id"]:
                public_remarks = [
                    r.get("remark")
                    for r in (inc.get("official_remarks") or [])
                    if r.get("public_visible", True) is not False
                ]
                ctx["owned_incident_status"] = {
                    "incident_id": inc.get("id"),
                    "title": inc.get("title"),
                    "category": inc.get("category"),
                    "state": inc.get("state"),
                    "priority": inc.get("priority"),
                    "routing_status": inc.get("routing_status"),
                    "assigned_organization_name": inc.get("assigned_organization_name"),
                    "resolution_note": inc.get("resolution_note"),
                    "rejection_reason": inc.get("rejection_reason"),
                    "public_official_remarks": public_remarks[-5:],
                    "actions_taken_count": len(inc.get("actions_taken") or []),
                }
                sources.append(f"Authenticated user incident record ({inc.get('id')})")
        except Exception:
            pass

    if payload.report_id and user:
        try:
            rep = identity_store.get("environmental_reports", payload.report_id)
            if rep and rep.get("owner_user_id") == user["id"]:
                ctx["owned_report_status"] = {
                    "report_id": rep.get("id"),
                    "version": rep.get("version"),
                    "state": rep.get("state"),
                    "human_review_status": (rep.get("report") or {}).get("human_review_status"),
                }
                sources.append(f"Authenticated user report record ({rep.get('id')})")
        except Exception:
            pass

    return ctx, sources


def _generate_guided_reply(prompt: str, *, provider=None) -> tuple[MarineGuideResponse, dict[str, Any]]:
    api_key = os.environ.get("GEMINI_API_KEY", GEMINI_API_KEY).strip()
    if not api_key and provider is None:
        raise ProviderError("GEMINI_API_KEY is not configured on the backend; MarineGuide live generation is unavailable.", 503)
    model = os.environ.get("GEMINI_MODEL", GEMINI_MODEL).strip() or "gemini-3.8-flash"
    if provider is None:
        try:
            provider = GeminiProvider(api_key, model, GEMINI_TIMEOUT_SECONDS)
        except ImportError as exc:
            raise ProviderError("Install the google-genai package to enable MarineGuide AI.", 503) from exc

    started = time.perf_counter()
    retries = 0
    for attempt in range(GEMINI_MAX_RETRIES + 1):
        try:
            res = provider.generate(prompt, MarineGuideResponse)
            if not isinstance(res, MarineGuideResponse):
                res = MarineGuideResponse.model_validate(res)
            duration = round((time.perf_counter() - started) * 1000, 1)
            record_provider_state("reachable", True, None)
            return res, {"provider": "google-gemini", "model": model, "duration_ms": duration, "retries": retries}
        except ProviderError:
            raise
        except Exception as exc:
            status = _status_code(exc)
            is_timeout = _is_timeout_error(exc)
            if status in (401, 403):
                record_provider_state("auth_failed", False, "Gemini rejected the configured API key.")
                raise ProviderError("Gemini rejected the configured API key.", 502) from exc
            if status in (400, 404):
                raise ProviderError(f"Gemini request failed (HTTP {status}).", 502) from exc
            if (status in (408, 429, 500, 502, 503, 504) or is_timeout) and attempt < GEMINI_MAX_RETRIES:
                retries += 1
                _sleep(_compute_backoff_seconds(attempt, _retry_after_seconds(exc)))
                continue
            raise ProviderError(
                "MarineGuide AI request timed out." if is_timeout else "MarineGuide AI provider is temporarily unavailable.",
                504 if is_timeout else (status or 502),
            ) from exc
    raise ProviderError("MarineGuide AI request failed.", 502)


@router.get("/health")
def marineguide_health():
    api_configured = bool(os.environ.get("GEMINI_API_KEY", GEMINI_API_KEY).strip())
    return {
        "module": "MarineGuide AI",
        "status": "configured" if api_configured else "credentials_required",
        "provider": "google-gemini",
        "model": os.environ.get("GEMINI_MODEL", GEMINI_MODEL).strip(),
        "api_key_configured": api_configured,
        "provider_state": get_provider_state(),
        "persistence_mode": "mongodb" if getattr(identity_store, "backend", None) == "mongodb" else "ephemeral_memory",
        "guardrails": [
            "AI guidance clearly distinguished from verified information",
            "PII redacted before external provider calls",
            "Authenticated ownership check on incident/report status queries",
            "Internal government remarks never exposed",
            "No fabricated contacts, boundaries, or diagnoses",
        ],
    }


@router.post("/chat")
def marineguide_chat(
    payload: ChatRequest,
    request: Request,
    user: dict[str, Any] | None = Depends(_optional_user),
):
    _enforce_chat_limit(request, user)
    if (payload.incident_id or payload.report_id) and not user:
        raise HTTPException(401, "Sign in to ask MarineGuide about a specific incident or report.")

    grounding_ctx, sources = _build_grounding_context(payload, user)
    urgency_note = detect_urgency(payload.message)
    scrubbed_message = scrub_pii(payload.message)

    conv_id = payload.conversation_id or str(uuid.uuid4())
    existing = _get_conversation(conv_id)
    if existing and existing.get("owner_user_id") != (user["id"] if user else None):
        raise HTTPException(404, "Conversation not found.")
    history_messages = list((existing or {}).get("messages") or [])
    recent_turns = [
        {"role": m.get("role"), "content": scrub_pii(str(m.get("content", "")))[:400]}
        for m in history_messages[-6:]
    ]

    prompt = (
        f"{SYSTEM_POLICY}\n\n"
        f"GROUNDED_CONTEXT_JSON:\n{json.dumps(grounding_ctx, ensure_ascii=False)}\n\n"
        f"RECENT_CONVERSATION_JSON:\n{json.dumps(recent_turns, ensure_ascii=False)}\n\n"
        f"USER_MESSAGE:\n{scrubbed_message}"
    )

    try:
        reply, meta = _generate_guided_reply(prompt)
    except ProviderError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc

    final_sources = list(dict.fromkeys([*sources, *(reply.grounding_sources or [])]))
    escalation = urgency_note or reply.safety_escalation
    now_iso = datetime.now(timezone.utc).isoformat()
    assistant_record = {
        "role": "assistant",
        "content": reply.answer,
        "disclaimer": reply.disclaimer,
        "grounding_sources": final_sources,
        "recommended_steps": reply.recommended_steps,
        "safety_escalation": escalation,
        "uncertainty_note": reply.uncertainty_note,
        "created_at": now_iso,
    }
    history_messages.append({"role": "user", "content": scrubbed_message, "created_at": now_iso})
    history_messages.append(assistant_record)

    conv_doc = {
        "id": conv_id,
        "owner_user_id": user["id"] if user else None,
        "title": ((existing or {}).get("title") or scrubbed_message[:60]).strip(),
        "topic": payload.topic,
        "messages": history_messages[-30:],
        "created_at": (existing or {}).get("created_at") or now_iso,
        "updated_at": now_iso,
    }
    persistence_mode = _save_conversation(conv_doc)

    return {
        "conversation_id": conv_id,
        "persistence_mode": persistence_mode,
        "ai_generated": True,
        "provider_meta": meta,
        "reply": {
            "answer": reply.answer,
            "disclaimer": reply.disclaimer,
            "grounding_sources": final_sources,
            "recommended_steps": reply.recommended_steps,
            "safety_escalation": escalation,
            "uncertainty_note": reply.uncertainty_note,
        },
        "message_count": len(conv_doc["messages"]),
    }


@router.get("/conversations")
def list_conversations(user: dict[str, Any] = Depends(_require_user)):
    try:
        if getattr(identity_store, "backend", None) == "mongodb":
            rows = identity_store.list_where("marineguide_conversations", {"owner_user_id": user["id"]}, limit=50)
        else:
            rows = [dict(c) for c in _LOCAL_CONVERSATIONS.values() if c.get("owner_user_id") == user["id"]]
        rows.sort(key=lambda r: str(r.get("updated_at", "")), reverse=True)
        return {
            "conversations": [
                {
                    "id": r.get("id"),
                    "title": r.get("title"),
                    "topic": r.get("topic"),
                    "message_count": len(r.get("messages") or []),
                    "updated_at": r.get("updated_at"),
                }
                for r in rows
            ],
            "count": len(rows),
        }
    except StorageUnavailable as exc:
        raise HTTPException(503, "Conversation storage is unavailable.") from exc


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, user: dict[str, Any] = Depends(_require_user)):
    conv = _get_conversation(conversation_id)
    if not conv or conv.get("owner_user_id") != user["id"]:
        raise HTTPException(404, "Conversation not found.")
    return conv


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, user: dict[str, Any] = Depends(_require_user)):
    conv = _get_conversation(conversation_id)
    if not conv or conv.get("owner_user_id") != user["id"]:
        raise HTTPException(404, "Conversation not found.")
    if getattr(identity_store, "backend", None) == "mongodb":
        identity_store.delete("marineguide_conversations", conversation_id)
    else:
        _LOCAL_CONVERSATIONS.pop(conversation_id, None)
    return {"status": "deleted", "conversation_id": conversation_id}
