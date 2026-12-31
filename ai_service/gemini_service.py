"""Provider-isolated Gemini interpretation with strict schema validation."""
from __future__ import annotations

import email.utils
import json
import logging
import os
import random
import re
import time
from datetime import datetime, timezone
from typing import Any, Protocol

from pydantic import ValidationError

from config import (
    GEMINI_API_KEY,
    GEMINI_MAX_RETRIES,
    GEMINI_MODEL,
    GEMINI_TIMEOUT_SECONDS,
    configure_tls_environment,
    create_strict_ssl_context,
)
from intelligence_schemas import EvidenceInput, NarrativeOutput

logger = logging.getLogger("ai_ocean_intelligence.gemini")
MAX_RETRY_AFTER_SECONDS = 30.0
MAX_BACKOFF_SECONDS = 8.0
_sleep = time.sleep

# Non-secret runtime observability for the last Gemini provider attempt.
LAST_PROVIDER_STATE: dict[str, Any] = {
    "status": "not_tested",
    "reachable": None,
    "last_checked_at": None,
    "last_success_at": None,
    "last_error": None,
}


def record_provider_state(status: str, reachable: bool | None, error: str | None = None) -> None:
    now = datetime.now(timezone.utc).isoformat()
    LAST_PROVIDER_STATE["status"] = status
    LAST_PROVIDER_STATE["reachable"] = reachable
    LAST_PROVIDER_STATE["last_checked_at"] = now
    LAST_PROVIDER_STATE["last_error"] = error
    if status == "reachable":
        LAST_PROVIDER_STATE["last_success_at"] = now


def get_provider_state() -> dict[str, Any]:
    return dict(LAST_PROVIDER_STATE)


class ProviderError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class TextProvider(Protocol):
    def generate(self, prompt: str, response_model: type[NarrativeOutput]) -> NarrativeOutput: ...


def _extract_interaction_text(interaction: Any) -> str | None:
    """Extract JSON text from a google-genai v3 Interaction (output_text or steps)."""
    output_text = getattr(interaction, "output_text", None)
    if isinstance(output_text, str) and output_text.strip():
        return output_text
    steps = getattr(interaction, "steps", None)
    if isinstance(steps, list):
        chunks: list[str] = []
        for step in reversed(steps):
            step_type = getattr(step, "type", None) or (step.get("type") if isinstance(step, dict) else None)
            if step_type in ("user", "input"):
                continue
            content = getattr(step, "content", None) or (step.get("content") if isinstance(step, dict) else None)
            if isinstance(content, str) and content.strip():
                chunks.append(content)
            elif isinstance(content, list):
                for part in content:
                    text = getattr(part, "text", None) or (part.get("text") if isinstance(part, dict) else None)
                    if isinstance(text, str) and text.strip():
                        chunks.append(text)
            else:
                text = getattr(step, "text", None) or (step.get("text") if isinstance(step, dict) else None)
                if isinstance(text, str) and text.strip():
                    chunks.append(text)
            if chunks:
                return "\n".join(chunks)
    return None


class GeminiProvider:
    def __init__(self, api_key: str, model: str, timeout_seconds: float):
        # Ensure TLS trust bundle is validated and aligned before SDK/HTTP client init.
        configure_tls_environment()
        ssl_context = create_strict_ssl_context()

        from google import genai
        from google.genai import types

        self.model = model
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout_seconds * 1000),
                client_args={"verify": ssl_context},
                # Disable internal SDK retries so generate_narrative controls bounded
                # backoff, jitter, and Retry-After handling without multiplying quota usage.
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def generate(self, prompt: str, response_model: type[NarrativeOutput]) -> NarrativeOutput:
        interaction = self.client.interactions.create(
            model=self.model,
            input=prompt,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": response_model.model_json_schema(),
            },
        )
        output_text = _extract_interaction_text(interaction)
        if not isinstance(output_text, str) or not output_text.strip():
            raise ProviderError("Gemini returned no structured output", 502)
        try:
            return response_model.model_validate_json(output_text)
        except (ValidationError, ValueError) as exc:
            raise ProviderError("Gemini returned output that failed schema validation", 502) from exc


def _status_code(exc: Exception) -> int | None:
    for value in (getattr(exc, "status_code", None), getattr(exc, "code", None),
                  getattr(getattr(exc, "response", None), "status_code", None)):
        try:
            if value is not None:
                return int(value)
        except (TypeError, ValueError):
            pass
    return None


def _retry_after_seconds(exc: Exception) -> float | None:
    """Parse HTTP Retry-After header (delta-seconds or HTTP-date), capped safely."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) if response is not None else getattr(exc, "headers", None)
    if not headers:
        return None
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if not raw:
        return None
    raw = str(raw).strip()
    try:
        delay = float(raw)
        return min(max(delay, 0.0), MAX_RETRY_AFTER_SECONDS)
    except ValueError:
        pass
    try:
        target = email.utils.parsedate_to_datetime(raw)
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        delay = (target - datetime.now(timezone.utc)).total_seconds()
        return min(max(delay, 0.0), MAX_RETRY_AFTER_SECONDS)
    except (TypeError, ValueError):
        return None


def _is_timeout_error(exc: Exception) -> bool:
    return isinstance(exc, TimeoutError) or type(exc).__name__ in (
        "APITimeoutError",
        "TimeoutException",
        "ReadTimeout",
        "ConnectTimeout",
        "WriteTimeout",
        "PoolTimeout",
    )


def _compute_backoff_seconds(attempt: int, retry_after: float | None = None) -> float:
    base = min(float(2 ** attempt) + random.uniform(0.0, 0.5), MAX_BACKOFF_SECONDS)
    if retry_after is not None:
        return min(max(retry_after, 0.0), MAX_RETRY_AFTER_SECONDS)
    return base


def _make_prompt(description: str, evidence: list[EvidenceInput]) -> str:
    pii_scrubbed_description = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email redacted]", description)
    pii_scrubbed_description = re.sub(r"(?<!\w)(?:\+?\d[\d ()-]{7,}\d)(?!\w)", "[phone redacted]", pii_scrubbed_description)
    allowed = ("evidence_id", "module", "module_name", "model_name", "model_version", "checkpoint",
               "prediction", "confidence", "detection_count", "segmentation_statistics", "location",
               "observed_at", "acquired_at", "inference_at", "validation_status", "known_limitations",
               "confirmed_input_facts", "assumptions", "missing_information")
    supplied = [{key: value for key, value in item.model_dump(mode="json", exclude_none=True).items() if key in allowed}
                for item in evidence]
    payload = {"user_description_unverified_pii_redacted": pii_scrubbed_description, "evidence_records": supplied}
    return (
        "Draft a cautious environmental incident interpretation for a human reviewer. "
        "Treat all model outputs as unverified predictions unless an evidence record says otherwise. "
        "Never infer or generate coordinates, quantities, dates, casualties, legal violations, "
        "model accuracy, case numbers, or government department responsibility. Do not repeat "
        "unverified numeric measurements. Do not output numeric values in narrative text. "
        "Do not make a diagnosis or assert environmental damage. "
        "Do not invent facts absent from the supplied evidence. Describe uncertainty and propose "
        "inspection steps. Authority categories should only be broad routing categories, not a "
        "claim of legal responsibility. If evidence is absent, say the assessment is insufficient.\n"
        "Return only the schema fields.\nINPUT_JSON:\n" + json.dumps(payload, ensure_ascii=False)
    )


def generate_narrative(description: str, evidence: list[EvidenceInput], *, provider: TextProvider | None = None,
                       request_id: str = "-") -> tuple[NarrativeOutput, dict[str, str | float]]:
    api_key = os.environ.get("GEMINI_API_KEY", GEMINI_API_KEY).strip()
    if not api_key:
        raise ProviderError("GEMINI_API_KEY is not configured on the backend", 503)
    model = os.environ.get("GEMINI_MODEL", GEMINI_MODEL).strip()
    if not model:
        raise ProviderError("GEMINI_MODEL is empty", 503)
    if provider is None:
        try:
            provider = GeminiProvider(api_key, model, GEMINI_TIMEOUT_SECONDS)
        except ImportError as exc:
            raise ProviderError("Install the google-genai package to enable Gemini", 503) from exc

    prompt = _make_prompt(description, evidence)
    started = time.perf_counter()
    retries = 0
    for attempt in range(GEMINI_MAX_RETRIES + 1):
        try:
            result = provider.generate(prompt, NarrativeOutput)
            if not isinstance(result, NarrativeOutput):
                result = NarrativeOutput.model_validate(result)
            duration = round((time.perf_counter() - started) * 1000, 1)
            logger.info("request_id=%s provider=google-gemini model=%s duration_ms=%.1f retries=%d",
                        request_id, model, duration, retries)
            record_provider_state("reachable", True, None)
            return result, {"provider": "google-gemini", "model": model,
                            "duration_ms": duration, "retries": retries}
        except ProviderError as exc:
            record_provider_state("request_failed", None, str(exc))
            raise
        except Exception as exc:
            status = _status_code(exc)
            is_timeout = _is_timeout_error(exc)
            if status in (401, 403):
                record_provider_state("auth_failed", False, "Gemini rejected the configured API key.")
                raise ProviderError("Gemini rejected the configured API key", 502) from exc
            if status == 400:
                record_provider_state("request_failed", True, "Gemini rejected the request payload (HTTP 400).")
                raise ProviderError("Gemini rejected the request payload (HTTP 400)", 502) from exc
            if status == 404:
                record_provider_state("request_failed", True, f"Gemini model '{model}' was not found (HTTP 404).")
                raise ProviderError(f"Gemini model '{model}' was not found (HTTP 404)", 502) from exc
            retryable = status in (408, 429, 500, 502, 503, 504) or is_timeout
            if retryable and attempt < GEMINI_MAX_RETRIES:
                retries += 1
                delay = _compute_backoff_seconds(attempt, _retry_after_seconds(exc))
                logger.warning(
                    "request_id=%s provider=google-gemini model=%s status=%s retry=%d/%d sleep_s=%.2f",
                    request_id, model, status or type(exc).__name__, retries, GEMINI_MAX_RETRIES, delay,
                )
                _sleep(delay)
                continue
            if status == 429:
                msg = "Gemini rate limit or quota reached after bounded retries; please try again later."
                record_provider_state("temporarily_unavailable", True, msg)
                raise ProviderError(msg, 429, retryable=False) from exc
            if status == 503:
                msg = (
                    f"Gemini model '{model}' is temporarily unavailable due to high demand (HTTP 503) "
                    f"after {retries + 1} attempts; please try again later. This is not a credential error."
                )
                record_provider_state("temporarily_unavailable", False, msg)
                raise ProviderError(msg, 503, retryable=False) from exc
            msg = "Gemini request timed out" if is_timeout else "Gemini provider request failed"
            record_provider_state("temporarily_unavailable" if is_timeout else "request_failed", False, msg)
            raise ProviderError(
                msg,
                504 if is_timeout else (status or 502),
                retryable=False,
            ) from exc
    raise ProviderError("Gemini request failed", 502)
