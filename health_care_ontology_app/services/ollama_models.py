"""Which Ollama models can chat. Embedding models are left out, because the agents need completions.

Asks the server (/api/tags, then /api/show for each model's capabilities). Cached for a short time.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

_CACHE_SECONDS = 60.0
_cache: dict[str, Any] = {"at": 0.0, "url": None, "models": None}


def _get(url: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if body is not None else "GET")
    if body is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read() or b"{}")


def chat_models(base_url: str) -> list[str]:
    """Installed models that report the completion capability. Empty when the server cannot be reached."""
    now = time.monotonic()
    if _cache["url"] == base_url and _cache["models"] is not None and now - _cache["at"] < _CACHE_SECONDS:
        return list(_cache["models"])
    base = base_url.rstrip("/")
    try:
        names = [m["name"] for m in _get(base + "/api/tags").get("models", []) if m.get("name")]
    except (urllib.error.URLError, OSError, ValueError, KeyError):
        return []
    chat = []
    for name in names:
        try:
            caps = _get(base + "/api/show", {"model": name}).get("capabilities") or []
        except (urllib.error.URLError, OSError, ValueError):
            continue
        if "completion" in caps:
            chat.append(name)
    _cache.update({"at": now, "url": base_url, "models": chat})
    return list(chat)
