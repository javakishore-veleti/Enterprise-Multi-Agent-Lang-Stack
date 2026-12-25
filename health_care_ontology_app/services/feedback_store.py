"""Feedback on patient agent answers, appended as JSON lines.

Stored in <system_runtime_dir>/feedback.jsonl (gitignored runtime data). Each line is one
rating. Comment text is stored here only; it is never put on a span or a metric.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_lock = threading.Lock()
RUNTIME_DIR: Path | None = None  # tests may point this at a temp folder


def _path() -> Path:
    if RUNTIME_DIR is not None:
        return RUNTIME_DIR / "feedback.jsonl"
    from core.config import get_settings

    return Path(get_settings()["system_runtime_dir"]) / "feedback.jsonl"


def add_feedback(record: dict[str, Any]) -> str:
    entry = {
        "id": uuid.uuid4().hex,
        "created_at": datetime.now(timezone.utc).isoformat(),
        **record,
    }
    path = _path()
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry["id"]


def read_all() -> list[dict[str, Any]]:
    path = _path()
    with _lock:
        if not path.exists():
            return []
        lines = path.read_text(encoding="utf-8").splitlines()
    out = []
    for line in lines:
        if line.strip():
            out.append(json.loads(line))
    return out


def _version_key(prompt_versions: dict | None) -> str:
    pv = prompt_versions or {}
    return "|".join(str(pv.get(k) or "-") for k in ("plan", "cypher", "answer", "check"))


def summary() -> dict[str, Any]:
    items = read_all()
    by_version: dict[str, dict[str, int]] = {}
    by_model: dict[str, dict[str, int]] = {}
    up = down = 0
    for it in items:
        rating = it.get("rating")
        bucket = by_version.setdefault(_version_key(it.get("prompt_versions")), {"up": 0, "down": 0})
        model_bucket = by_model.setdefault(str(it.get("model") or "unknown"), {"up": 0, "down": 0})
        if rating in ("up", "down"):
            bucket[rating] += 1
            model_bucket[rating] += 1
        if rating == "up":
            up += 1
        elif rating == "down":
            down += 1
    return {"total": len(items), "up": up, "down": down, "by_prompt_version": by_version, "by_model": by_model}


def export_cases(rating: str | None = None) -> list[dict[str, Any]]:
    cases = []
    for it in read_all():
        if rating and it.get("rating") != rating:
            continue
        cases.append({
            "patient_id": it.get("patient_id"),
            "question": it.get("question"),
            "answer": it.get("answer"),
            "prompt_versions": it.get("prompt_versions"),
            "rating": it.get("rating"),
            "comment": it.get("comment") or "",
            "reviewed": False,
        })
    return cases
