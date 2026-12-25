"""Latest eval result per agent, stored as one JSON file (atomic write).

Read on every GET /metrics/prometheus scrape to set healthcare_eval_pass_rate{agent}.
A missing file means no series.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_lock = threading.Lock()
RUNTIME_DIR: Path | None = None  # tests may point this at a temp folder
ALLOWED_AGENTS = ("patient_v1", "patient_v2", "multi_agent")


def _path() -> Path:
    if RUNTIME_DIR is not None:
        return RUNTIME_DIR / "eval_results.json"
    from core.config import get_settings

    return Path(get_settings()["system_runtime_dir"]) / "eval_results.json"


def _read_unlocked(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_result(agent: str, total: int, passed: int, prompt_versions: dict | None, ran_at: str | None) -> dict[str, Any]:
    if agent not in ALLOWED_AGENTS:
        raise ValueError(f"agent must be one of {ALLOWED_AGENTS}")
    if total < 0 or passed < 0 or passed > total:
        raise ValueError("passed must be between 0 and total")
    result = {
        "agent": agent,
        "total": total,
        "passed": passed,
        "pass_rate": (passed / total) if total else None,
        "prompt_versions": prompt_versions or {},
        "ran_at": ran_at or datetime.now(timezone.utc).isoformat(),
        "stored_at": datetime.now(timezone.utc).isoformat(),
    }
    path = _path()
    with _lock:
        data = _read_unlocked(path)
        data[agent] = result
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    return result


def latest() -> dict[str, Any]:
    with _lock:
        return _read_unlocked(_path())
