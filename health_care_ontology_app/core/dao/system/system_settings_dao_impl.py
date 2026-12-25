"""System settings DAO: JSON file (default) or SQLite table, behind one cache.

Mode comes from SYSTEM_SETTINGS_STORE: "json" (default) or "db".
- json: the whole store is one file, written atomically (temp file + os.replace).
- db: table system_settings(key TEXT PRIMARY KEY, value TEXT JSON, updated_at TEXT).
Reads come from the in-memory cache. Writes update the cache and then persist.
"""

import json
import os
import sqlite3
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from common.dtos.app_dtos import AppReqCtx
from core.config import get_settings
from core.dao.system.system_settings_dao import SystemSettingsDao

_TABLE_DDL = (
    "CREATE TABLE IF NOT EXISTS system_settings ("
    "key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)"
)


def _require_ctx(ctx: Any) -> AppReqCtx:
    if not isinstance(ctx, AppReqCtx):
        raise TypeError("system settings DAO methods require an AppReqCtx")
    return ctx


class SystemSettingsDaoImpl(SystemSettingsDao):
    """Singleton: ObjectsFactory creates one instance and shares it."""

    _instance: "SystemSettingsDaoImpl | None" = None
    _instance_lock = threading.Lock()

    def __new__(cls, *args: Any, **kwargs: Any):
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self, store: str | None = None, json_path: str | Path | None = None, db_path: str | Path | None = None):
        if self._initialized:
            return
        settings = get_settings()
        self._store = (store or settings["system_settings_store"]).lower()
        if self._store not in ("json", "db"):
            raise ValueError(f"SYSTEM_SETTINGS_STORE must be 'json' or 'db', got {self._store!r}")
        self._json_path = Path(json_path or settings["system_settings_json_path"])
        self._db_path = Path(db_path or settings["system_settings_db_path"])
        self._lock = threading.RLock()
        self._cache: dict[str, Any] = {}
        self._loaded = False
        self._initialized = True

    @classmethod
    def reset_for_tests(cls) -> None:
        with cls._instance_lock:
            cls._instance = None

    # ----- storage

    def _read_json(self) -> dict[str, Any]:
        if not self._json_path.exists():
            return {}
        text = self._json_path.read_text(encoding="utf-8").strip()
        if not text:
            return {}
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError(f"{self._json_path} must hold a JSON object")
        return data

    def _write_json(self, data: dict[str, Any]) -> None:
        self._json_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self._json_path.parent, prefix=".system_settings.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, sort_keys=True)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self._json_path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def _connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path)
        conn.execute(_TABLE_DDL)
        return conn

    def _read_db(self) -> dict[str, Any]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT key, value FROM system_settings").fetchall()
        finally:
            conn.close()
        return {key: json.loads(value) for key, value in rows}

    def _write_db(self, key: str, value: Any) -> None:
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    "INSERT INTO system_settings(key, value, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    (key, json.dumps(value), datetime.now(timezone.utc).isoformat()),
                )
        finally:
            conn.close()

    def _read_store(self) -> dict[str, Any]:
        return self._read_db() if self._store == "db" else self._read_json()

    # ----- SystemSettingsDao

    def load_all(self, ctx: AppReqCtx) -> dict[str, Any]:
        _require_ctx(ctx)
        with self._lock:
            self._cache = self._read_store()
            self._loaded = True
            return dict(self._cache)

    def refresh_cache(self, ctx: AppReqCtx) -> dict[str, Any]:
        return self.load_all(ctx)

    def get_settings(self, ctx: AppReqCtx) -> dict[str, Any]:
        _require_ctx(ctx)
        with self._lock:
            if not self._loaded:
                self._cache = self._read_store()
                self._loaded = True
            return dict(self._cache)

    def get_setting(self, ctx: AppReqCtx) -> Any:
        _require_ctx(ctx)
        key = str(ctx.req.ctxData.get("key", ""))
        return self.get_settings(ctx).get(key)

    def set_setting(self, ctx: AppReqCtx) -> None:
        _require_ctx(ctx)
        key = str(ctx.req.ctxData.get("key", "")).strip()
        if not key:
            raise ValueError("set_setting needs a non-empty 'key' in ctx.req.ctxData")
        if "value" not in ctx.req.ctxData:
            raise ValueError("set_setting needs 'value' in ctx.req.ctxData")
        value = ctx.req.ctxData["value"]
        json.dumps(value)  # reject values that are not JSON-serialisable before touching the cache
        with self._lock:
            if not self._loaded:
                self._cache = self._read_store()
                self._loaded = True
            previous = dict(self._cache)
            self._cache[key] = value
            try:
                if self._store == "db":
                    self._write_db(key, value)
                else:
                    self._write_json(self._cache)
            except BaseException:
                self._cache = previous
                raise


def load_system_settings_cache() -> dict[str, Any]:
    """Called from the API lifespan at startup to fill the cache."""
    from core.dao.objects_factory import get_dao

    ctx = AppReqCtx()
    return get_dao(SystemSettingsDao).load_all(ctx)
