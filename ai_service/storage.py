"""Shared persistence connection and small document repository for intelligence."""
from __future__ import annotations

import json
import os
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any

from pymongo import MongoClient
from pymongo.server_api import ServerApi

from config import OUTPUTS_DIR, configure_tls_environment, get_mongodb_db_name


class StorageUnavailable(RuntimeError):
    pass


def _sanitize_mongo_error(exc: Exception) -> str:
    """Return a concise, secret-free diagnostic category for a MongoDB/TLS failure."""
    text = str(exc)
    low = text.lower()
    if "unexpected_eof_while_reading" in low:
        return "tls_handshake_eof (often caused by unallowlisted public IP on Atlas or TLS inspection)"
    if "certificate_verify_failed" in low or "ssl" in low and "cert" in low:
        return "tls_certificate_verify_failed (check OCEAN_CA_BUNDLE / certifi trust store)"
    if "authentication failed" in low or "bad auth" in low:
        return "authentication_failed (check database credentials in MONGODB_URI)"
    if "dnspython" in low or "resolution lifetime expired" in low or "nxdomain" in low:
        return "dns_srv_resolution_failed (check network/DNS access to Atlas SRV host)"
    if "timed out" in low or "serverselectiontimeouterror" in type(exc).__name__.lower():
        return "server_selection_timeout (verify Atlas IP Network Access allowlist and outbound port 27017)"
    return f"{type(exc).__name__}"


@lru_cache(maxsize=1)
def get_mongo_client() -> MongoClient:
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        raise StorageUnavailable("MONGODB_URI is not configured")
    try:
        ca_bundle = configure_tls_environment()
        client = MongoClient(
            uri,
            server_api=ServerApi("1"),
            tlsCAFile=ca_bundle,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
        )
        client.admin.command("ping")
        return client
    except FileNotFoundError:
        raise
    except Exception as exc:
        reason = _sanitize_mongo_error(exc)
        raise StorageUnavailable(f"MongoDB is unavailable ({type(exc).__name__}: {reason})") from exc


def reset_mongo_client() -> None:
    """Clear cached MongoClient (e.g. after transient failure or env change)."""
    get_mongo_client.cache_clear()


def check_mongo_health(timeout_ms: int = 3000) -> dict[str, Any]:
    """Perform a sanitized MongoDB connectivity check without leaking secrets."""
    import time

    uri = os.environ.get("MONGODB_URI", "").strip()
    db_name = get_mongodb_db_name()
    ca_custom = bool(os.environ.get("OCEAN_CA_BUNDLE", "").strip())
    if not uri:
        return {
            "configured": False,
            "backend": "sqlite_non_identity_fallback",
            "connected": False,
            "status": "not_configured",
            "db_name": db_name,
            "tls_ca_configured": ca_custom,
            "latency_ms": None,
            "error_type": None,
            "error_detail": "MONGODB_URI is not set; identity/portal routes require MongoDB.",
        }
    started = time.perf_counter()
    try:
        ca_bundle = configure_tls_environment()
        client = MongoClient(
            uri,
            server_api=ServerApi("1"),
            tlsCAFile=ca_bundle,
            serverSelectionTimeoutMS=timeout_ms,
            connectTimeoutMS=timeout_ms,
        )
        try:
            client.admin.command("ping")
        finally:
            client.close()
        return {
            "configured": True,
            "backend": "mongodb",
            "connected": True,
            "status": "connected",
            "db_name": db_name,
            "tls_ca_configured": ca_custom,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            "error_type": None,
            "error_detail": None,
        }
    except Exception as exc:
        return {
            "configured": True,
            "backend": "mongodb",
            "connected": False,
            "status": "unavailable",
            "db_name": db_name,
            "tls_ca_configured": ca_custom,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            "error_type": type(exc).__name__,
            "error_detail": _sanitize_mongo_error(exc),
        }


def get_mongo_database():
    return get_mongo_client()[get_mongodb_db_name()]


def ensure_location_indexes() -> None:
    """Create the shared GeoJSON index without changing incident documents."""
    get_mongo_database()["incidents"].create_index(
        [("location_geojson", "2dsphere")], name="incidents_location_2dsphere"
    )


class DocumentStore:
    """Mongo when configured; local SQLite for development when no URI is set."""
    def __init__(self, sqlite_path: Path | None = None):
        self.sqlite_path = sqlite_path or (OUTPUTS_DIR / "intelligence.sqlite3")

    @property
    def backend(self) -> str:
        return "mongodb" if os.environ.get("MONGODB_URI", "").strip() else "sqlite"

    def _connect(self):
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.sqlite_path, timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE IF NOT EXISTS documents (collection TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(collection, id))")
        return conn

    def save(self, collection: str, doc: dict[str, Any]) -> None:
        key = str(doc.get("id") or doc.get("_id") or "")
        if not key:
            raise ValueError("Stored documents require a stable id")
        payload = {**doc, "id": key}
        if self.backend == "mongodb":
            try:
                get_mongo_database()[collection].replace_one({"_id": key}, {**payload, "_id": key}, upsert=True)
            except StorageUnavailable:
                raise
            except Exception as exc:
                raise StorageUnavailable(f"MongoDB write failed ({type(exc).__name__})") from exc
            return
        with self._connect() as conn:
            conn.execute("INSERT INTO documents(collection,id,payload) VALUES(?,?,?) ON CONFLICT(collection,id) DO UPDATE SET payload=excluded.payload",
                         (collection, key, json.dumps(payload, ensure_ascii=False, separators=(",", ":"))))

    def get(self, collection: str, key: str) -> dict[str, Any] | None:
        if self.backend == "mongodb":
            try:
                doc = get_mongo_database()[collection].find_one({"_id": key}, {"_id": 0})
                return doc
            except StorageUnavailable:
                raise
            except Exception as exc:
                raise StorageUnavailable(f"MongoDB read failed ({type(exc).__name__})") from exc
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM documents WHERE collection=? AND id=?", (collection, key)).fetchone()
        return json.loads(row[0]) if row else None

    def list(self, collection: str, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        if self.backend == "mongodb":
            try:
                return list(get_mongo_database()[collection].find({}, {"_id": 0}).sort("created_at", -1).limit(limit))
            except StorageUnavailable:
                raise
            except Exception as exc:
                raise StorageUnavailable(f"MongoDB list failed ({type(exc).__name__})") from exc
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM documents WHERE collection=?", (collection,)).fetchall()
        docs = [json.loads(row[0]) for row in rows]
        docs.sort(key=lambda doc: str(doc.get("created_at", "")), reverse=True)
        return docs[:limit]

    def list_where(
        self,
        collection: str,
        filters: dict[str, Any],
        limit: int = 200,
        sort_field: str = "created_at",
        descending: bool = True,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        if self.backend == "mongodb":
            try:
                direction = -1 if descending else 1
                return list(
                    get_mongo_database()[collection]
                    .find(filters, {"_id": 0})
                    .sort(sort_field, direction)
                    .limit(limit)
                )
            except StorageUnavailable:
                raise
            except Exception as exc:
                raise StorageUnavailable(f"MongoDB query failed ({type(exc).__name__})") from exc
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM documents WHERE collection=?", (collection,)).fetchall()
        docs = [json.loads(row[0]) for row in rows]
        matched = [
            doc for doc in docs
            if all(doc.get(k) == v for k, v in filters.items())
        ]
        matched.sort(key=lambda doc: str(doc.get(sort_field, "")), reverse=descending)
        return matched[:limit]

    def count(self, collection: str, filters: dict[str, Any] | None = None) -> int:
        query = filters or {}
        if self.backend == "mongodb":
            try:
                return int(get_mongo_database()[collection].count_documents(query))
            except StorageUnavailable:
                raise
            except Exception as exc:
                raise StorageUnavailable(f"MongoDB count failed ({type(exc).__name__})") from exc
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM documents WHERE collection=?", (collection,)).fetchall()
        if not query:
            return len(rows)
        docs = [json.loads(row[0]) for row in rows]
        return sum(1 for doc in docs if all(doc.get(k) == v for k, v in query.items()))

    def delete(self, collection: str, key: str) -> bool:
        """Delete one explicitly identified document from the configured backend."""
        if self.backend == "mongodb":
            try:
                result = get_mongo_database()[collection].delete_one({"_id": key})
                return bool(result.deleted_count)
            except StorageUnavailable:
                raise
            except Exception as exc:
                raise StorageUnavailable(f"MongoDB delete failed ({type(exc).__name__})") from exc
        with self._connect() as conn:
            result = conn.execute("DELETE FROM documents WHERE collection=? AND id=?", (collection, key))
            return bool(result.rowcount)


def shared_document_store() -> DocumentStore:
    return DocumentStore()
