"""Per-patient chat history on the local file system.

Layout: <chat_history_dir>/<patient_id>/chat_000001.jsonl, chat_000002.jsonl, ...
Each line is one message. A turn is two messages: the user's question, then the agent's reply.
Messages are numbered by seq (1, 2, 3, ...). A file holds at most MESSAGES_PER_FILE messages, then the next file starts.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.config import get_settings

MESSAGES_PER_FILE = 1000
_PATIENT_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_FILE = re.compile(r"^chat_(\d{6})\.jsonl$")
_lock = threading.Lock()


def root_dir() -> Path:
    return Path(get_settings()["chat_history_dir"]).expanduser()


def valid_patient_id(patient_id: str) -> bool:
    return bool(_PATIENT_ID.fullmatch(patient_id or ""))


def _patient_dir(patient_id: str) -> Path:
    if not valid_patient_id(patient_id):
        raise ValueError("patient id must be letters, digits, '-' or '_' (1 to 64 characters)")
    return root_dir() / patient_id


def _chat_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if _FILE.match(p.name))


def _read_messages(folder: Path) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    for path in _chat_files(folder):
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    messages.append(json.loads(line))
    return messages


def _file_for(folder: Path, seq: int) -> Path:
    return folder / f"chat_{(seq - 1) // MESSAGES_PER_FILE + 1:06d}.jsonl"


def append_turn(patient_id: str, question: str, reply: dict[str, Any]) -> str:
    """Save one question and its reply. Returns the turn id."""
    folder = _patient_dir(patient_id)
    turn_id = uuid.uuid4().hex
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    agent_fields = {
        "answer_id": reply.get("answer_id"),
        "supported": reply.get("supported"),
        "input_rejected": bool(reply.get("input_rejected")),
        "gate": reply.get("gate"),
        "steps": reply.get("steps") or [],
        "suggestions": reply.get("suggestions") or [],
        "timings": reply.get("timings") or {},
        "model": reply.get("model"),
    }
    with _lock:
        folder.mkdir(parents=True, exist_ok=True)
        last = _read_messages(folder)
        seq = (last[-1]["seq"] if last else 0)
        for role, text, extra in (
            ("user", question, {}),
            ("agent", reply.get("answer", ""), agent_fields),
        ):
            seq += 1
            message = {"seq": seq, "turn_id": turn_id, "role": role, "ts": now, "text": text, **extra}
            with _file_for(folder, seq).open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(message, ensure_ascii=False, default=str) + "\n")
    return turn_id


def list_turns(patient_id: str, limit: int = 10, offset: int = 0) -> dict[str, Any]:
    """Newest turns first. limit and offset page through the history."""
    folder = _patient_dir(patient_id)
    with _lock:
        messages = _read_messages(folder)
    by_turn: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for message in messages:
        turn = by_turn.get(message["turn_id"])
        if turn is None:
            turn = {"turn_id": message["turn_id"], "ts": message["ts"], "question": "", "answer": ""}
            by_turn[message["turn_id"]] = turn
            order.append(message["turn_id"])
        if message["role"] == "user":
            turn["question"] = message["text"]
            turn["ts"] = message["ts"]
        else:
            turn["answer"] = message["text"]
            for key in ("answer_id", "supported", "input_rejected", "gate", "steps", "suggestions", "timings", "model"):
                turn[key] = message.get(key)
    newest_first = [by_turn[t] for t in reversed(order)]
    page = newest_first[offset: offset + limit]
    return {"patient_id": patient_id, "total_turns": len(order), "limit": limit, "offset": offset, "turns": page}
