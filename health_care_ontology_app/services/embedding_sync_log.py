"""Append-only history of embedding sync runs, stored as a JSON file.

The file is gitignored (see the repo .gitignore). Writes are atomic
(temp file + os.replace) and serialized with a lock so concurrent syncs
cannot corrupt the log. A missing or unreadable file is treated as empty.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.config import get_settings

logger = logging.getLogger("healthcare_ontology.embedding_sync")

_lock = threading.Lock()


def _log_path() -> Path:
    return Path(get_settings()["embedding_sync_log_path"])


def _read_entries(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.warning("Embedding sync log at %s is unreadable; starting fresh", path)
        return []
    return data if isinstance(data, list) else []


def _write_entries(path: Path, entries: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".sync_log_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(entries, fh, indent=2)
        os.replace(tmp_name, path)
    except BaseException:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record_sync_run(entry: dict[str, Any]) -> dict[str, Any]:
    """Append one sync run. Adds `id` and returns the stored record."""
    record = {"id": uuid.uuid4().hex, **entry}
    with _lock:
        path = _log_path()
        entries = _read_entries(path)
        entries.append(record)
        _write_entries(path, entries)
    return record


def list_sync_runs(limit: int = 50) -> list[dict[str, Any]]:
    """Return the most recent runs first."""
    with _lock:
        entries = _read_entries(_log_path())
    return list(reversed(entries))[:limit]
