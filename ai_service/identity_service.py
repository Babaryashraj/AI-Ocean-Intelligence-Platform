"""Identity primitives: opaque revocable sessions, password hashing and email delivery."""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any

from pymongo.errors import DuplicateKeyError

from config import get_identity_settings, get_platform_admin_emails
from storage import StorageUnavailable, get_mongo_database, shared_document_store

logger = logging.getLogger("ai_ocean_intelligence.identity")


class MongoIdentityStore:
    """Identity persistence must not fall through to SQLite in any runtime mode."""

    def __init__(self):
        self._store = shared_document_store()

    @property
    def backend(self):
        if self._store.backend != "mongodb":
            raise StorageUnavailable("Identity requires MongoDB; SQLite and in-memory persistence are disabled.")
        return "mongodb"

    def claim_token(self, digest: str, purpose: str, now_iso: str) -> dict[str, Any] | None:
        """Atomically mark an unused, unexpired identity token as consumed on MongoDB."""
        _ = self.backend
        try:
            doc = get_mongo_database()["identity_tokens"].find_one_and_update(
                {
                    "_id": digest,
                    "purpose": purpose,
                    "used_at": None,
                    "expires_at": {"$gt": now_iso},
                },
                {"$set": {"used_at": now_iso}},
                projection={"_id": 0},
            )
            return doc
        except StorageUnavailable:
            raise
        except Exception as exc:
            raise StorageUnavailable(f"MongoDB token claim failed ({type(exc).__name__})") from exc

    def __getattr__(self, name):
        _ = self.backend
        return getattr(self._store, name)


store = MongoIdentityStore()
SESSION_TTL_HOURS = 12
VERIFY_TTL_HOURS = 24
RESET_TTL_MINUTES = 30
INVITE_TTL_HOURS = 48

_DUMMY_PASSWORD_HASH: str | None = None


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def parse_utc_iso(value: str | None) -> datetime | None:
    """Parse an ISO timestamp string into a timezone-aware UTC datetime."""
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except (ValueError, TypeError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def normalize_email(value: str) -> str:
    return str(value).strip().lower()


def is_duplicate_key_error(exc: Exception) -> bool:
    return isinstance(exc, DuplicateKeyError) or "DuplicateKey" in type(exc).__name__


def hash_password(password: str) -> str:
    if len(password) < 12 or len(password) > 256:
        raise ValueError("Password must be 12–256 characters.")
    if not password.strip():
        raise ValueError("Password cannot be only whitespace.")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt$16384$8$1${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, n, r, p, salt_hex, digest_hex = encoded.split("$")
        if algorithm != "scrypt":
            return False
        digest = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def dummy_verify_password(password: str) -> None:
    """Burn comparable scrypt time when an account does not exist to reduce timing leaks."""
    global _DUMMY_PASSWORD_HASH
    if _DUMMY_PASSWORD_HASH is None:
        _DUMMY_PASSWORD_HASH = hash_password("dummy-timing-equalization-value")
    verify_password(password or "dummy", _DUMMY_PASSWORD_HASH)


def token_pair() -> tuple[str, str]:
    raw = secrets.token_urlsafe(48)
    return raw, hashlib.sha256(raw.encode()).hexdigest()


def session_digest(raw: str) -> str:
    secret = str(get_identity_settings()["session_secret"])
    if len(secret) < 32:
        raise RuntimeError("AUTH_SESSION_SECRET must be configured with at least 32 characters.")
    return hmac.new(secret.encode(), raw.encode(), hashlib.sha256).hexdigest()


def _sanitize_header(value: str, label: str) -> str:
    cleaned = str(value).strip()
    if "\r" in cleaned or "\n" in cleaned or not cleaned:
        raise ValueError(f"Invalid email {label} header value.")
    return cleaned


def send_email(to_email: str, subject: str, body: str) -> None:
    settings = get_identity_settings()
    host = str(settings["smtp_host"])
    sender = _sanitize_header(str(settings["email_from"]), "sender")
    if not host or not sender:
        raise RuntimeError("Email delivery is not configured (AUTH_SMTP_HOST and AUTH_EMAIL_FROM).")
    recipient = _sanitize_header(to_email, "recipient")
    clean_subject = _sanitize_header(subject, "subject")
    port = int(settings["smtp_port"])
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = clean_subject
    message.set_content(body)
    context = ssl.create_default_context()
    with smtplib.SMTP(host, port, timeout=15) as smtp:
        smtp.ehlo()
        smtp.starttls(context=context)
        smtp.ehlo()
        username = str(settings["smtp_user"])
        password = str(settings["smtp_password"])
        if username:
            smtp.login(username, password)
        smtp.send_message(message)


def send_email_safe(sender_fn, to_email: str, subject: str, body: str) -> str:
    """Attempt outbound delivery and return 'sent', 'failed', or 'not_configured'.

    Never logs credentials, recipient addresses, or message bodies/tokens.
    """
    if not email_delivery_configured():
        return "not_configured"
    try:
        sender_fn(to_email, subject, body)
        return "sent"
    except Exception as exc:
        logger.warning("Identity email delivery failed (%s).", type(exc).__name__)
        return "failed"


def email_delivery_configured() -> bool:
    settings = get_identity_settings()
    return bool(settings["smtp_host"] and settings["email_from"])


def require_session_secret() -> None:
    if len(str(get_identity_settings()["session_secret"])) < 32:
        raise RuntimeError("AUTH_SESSION_SECRET must be configured with at least 32 characters.")


def require_identity_config() -> None:
    """Compatibility helper for operations that need both sessions and outbound email."""
    require_session_secret()
    if not email_delivery_configured():
        raise RuntimeError("AUTH_SMTP_HOST and AUTH_EMAIL_FROM must be configured for email delivery.")


def identity_configuration_warnings() -> list[str]:
    """Return safe setting-name-only startup warnings; never include configured values."""
    warnings: list[str] = []
    try:
        settings = get_identity_settings()
    except (TypeError, ValueError):
        settings = {"session_secret": "", "smtp_host": "", "smtp_port": 587, "smtp_user": "", "smtp_password": "", "email_from": "", "public_base_url": ""}
        warnings.append("AUTH_SMTP_PORT is invalid; use an integer port such as 587.")
    if len(str(settings["session_secret"])) < 32:
        warnings.append("AUTH_SESSION_SECRET is missing or shorter than 32 characters; login sessions are disabled.")
    if not settings["smtp_host"]:
        warnings.append("AUTH_SMTP_HOST is missing; verification, reset, and invitation email delivery is disabled.")
    if not settings["email_from"]:
        warnings.append("AUTH_EMAIL_FROM is missing; outbound email delivery is disabled.")
    if bool(settings["smtp_user"]) != bool(settings["smtp_password"]):
        warnings.append("AUTH_SMTP_USER and AUTH_SMTP_PASSWORD must be configured together.")
    elif not settings["smtp_user"]:
        warnings.append("AUTH_SMTP_USER and AUTH_SMTP_PASSWORD are unset; configure both unless the SMTP relay intentionally allows unauthenticated STARTTLS.")
    if not settings["public_base_url"]:
        warnings.append("AUTH_PUBLIC_BASE_URL is missing; email links need a public frontend URL.")
    if not get_platform_admin_emails():
        warnings.append("PLATFORM_ADMIN_EMAILS is missing; platform-admin bootstrap and application notices are disabled.")
    return warnings


def verify_smtp_connection() -> dict[str, str]:
    """Perform an authenticated STARTTLS handshake without sending a message."""
    if not email_delivery_configured():
        return {"status": "not_configured"}
    settings = get_identity_settings()
    context = ssl.create_default_context()
    with smtplib.SMTP(str(settings["smtp_host"]), int(settings["smtp_port"]), timeout=15) as smtp:
        smtp.ehlo()
        smtp.starttls(context=context)
        smtp.ehlo()
        if settings["smtp_user"]:
            smtp.login(str(settings["smtp_user"]), str(settings["smtp_password"]))
            return {"status": "connected", "authentication": "authenticated"}
        return {"status": "connected", "authentication": "unauthenticated_relay"}


def issue_session(user: dict) -> tuple[str, datetime]:
    raw = secrets.token_urlsafe(48)
    digest = session_digest(raw)
    now = utcnow()
    expires = now + timedelta(hours=SESSION_TTL_HOURS)
    store.save(
        "user_sessions",
        {
            "id": digest,
            "token_hash": digest,
            "user_id": user["id"],
            "created_at": now.isoformat(),
            "expires_at": expires.isoformat(),
            "revoked_at": None,
        },
    )
    return raw, expires


def revoke_user_sessions(user_id: str, active_store=None) -> int:
    """Revoke every active session belonging to a user and return count revoked."""
    target_store = active_store or store
    now_iso = utcnow().isoformat()
    revoked = 0
    for session in target_store.list_where("user_sessions", {"user_id": user_id}, limit=500):
        if not session.get("revoked_at"):
            session["revoked_at"] = now_iso
            target_store.save("user_sessions", session)
            revoked += 1
    return revoked


def invalidate_unused_tokens(user_id: str, purpose: str, active_store=None) -> int:
    """Mark all unused tokens for a user/purpose as consumed."""
    target_store = active_store or store
    now_iso = utcnow().isoformat()
    count = 0
    for prior in target_store.list_where("identity_tokens", {"user_id": user_id, "purpose": purpose}, limit=200):
        if not prior.get("used_at"):
            prior["used_at"] = now_iso
            target_store.save("identity_tokens", prior)
            count += 1
    return count


def user_for_token(raw: str) -> dict | None:
    if not raw or len(raw) > 256:
        return None
    digest = session_digest(raw)
    session = store.get("user_sessions", digest)
    if not session or session.get("revoked_at"):
        return None
    expires_at = parse_utc_iso(session.get("expires_at"))
    if expires_at is None or expires_at <= utcnow():
        return None
    user = store.get("users", session.get("user_id", ""))
    if not user or user.get("status") != "active" or not user.get("email_verified"):
        return None
    return user
