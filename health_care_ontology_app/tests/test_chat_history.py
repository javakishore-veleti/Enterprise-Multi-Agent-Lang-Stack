"""Chat history on the local file system, and per-node timings from the v2 agent (offline)."""

import json

import pytest

from services import chat_history_store as store
from services import patient_agent_v2 as v2

SCHEMA = {"labels": {"Patient": ["patient_id", "treatment"]}, "relationships": ["HAS_DIAGNOSIS"]}


@pytest.fixture
def history_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "root_dir", lambda: tmp_path)
    return tmp_path


def reply(text, **extra):
    return {"answer": text, "answer_id": "a" + text, "supported": True, "input_rejected": False,
            "gate": None, "steps": [], "suggestions": [], "timings": {"total_seconds": 1.5, "nodes": {"plan": 0.4}}, **extra}


def test_turn_is_saved_as_user_then_agent_messages(history_dir):
    turn_id = store.append_turn("P1", "What diagnoses?", reply("Diabetes."))
    files = sorted((history_dir / "P1").glob("chat_*.jsonl"))
    assert [f.name for f in files] == ["chat_000001.jsonl"]
    messages = [json.loads(line) for line in files[0].read_text().splitlines()]
    assert [m["seq"] for m in messages] == [1, 2]
    assert [m["role"] for m in messages] == ["user", "agent"]
    assert all(m["turn_id"] == turn_id for m in messages)
    assert messages[1]["timings"]["total_seconds"] == 1.5


def test_list_returns_newest_first_and_pages(history_dir):
    for i in range(12):
        store.append_turn("P1", f"Question {i}?", reply(f"Answer {i}."))
    first = store.list_turns("P1", limit=10, offset=0)
    assert first["total_turns"] == 12
    assert [t["question"] for t in first["turns"]][:2] == ["Question 11?", "Question 10?"]
    assert len(first["turns"]) == 10
    second = store.list_turns("P1", limit=10, offset=10)
    assert [t["question"] for t in second["turns"]] == ["Question 1?", "Question 0?"]
    assert second["turns"][0]["timings"]["nodes"] == {"plan": 0.4}


def test_each_file_holds_at_most_1000_messages_and_sequence_continues(history_dir, monkeypatch):
    monkeypatch.setattr(store, "MESSAGES_PER_FILE", 4)
    for i in range(3):  # 6 messages -> two files of 4 and 2
        store.append_turn("P1", f"Q{i}?", reply(f"A{i}."))
    files = sorted((history_dir / "P1").glob("chat_*.jsonl"))
    counts = [len(f.read_text().splitlines()) for f in files]
    assert counts == [4, 2]
    seqs = [json.loads(line)["seq"] for f in files for line in f.read_text().splitlines()]
    assert seqs == [1, 2, 3, 4, 5, 6]


def test_patient_folder_name_must_be_safe(history_dir):
    with pytest.raises(ValueError):
        store.append_turn("../etc", "Q?", reply("A."))
    with pytest.raises(ValueError):
        store.list_turns("a/b")
    assert not (history_dir / "..").resolve().joinpath("etc").exists()


def test_empty_history_lists_nothing(history_dir):
    assert store.list_turns("P-new") == {"patient_id": "P-new", "total_turns": 0, "limit": 10, "offset": 0, "turns": []}


def test_agent_reports_seconds_for_each_node_it_ran():
    replies = iter([{"tool": "finish", "args": {}}, {"supported": True, "reason": "ok"}])
    out = v2._ask_patient_agent_v2_impl(
        "P1", "What treatment was recorded?", schema=SCHEMA,
        generate_json=lambda prompt: next(replies), answer_text=lambda prompt: "None recorded.",
        run_query=lambda cypher, params: [{"treatment": None}], embed=lambda t: None,
    )
    nodes = out["timings"]["nodes"]
    assert {"plan", "answer", "check"} <= set(nodes)
    assert all(isinstance(v, float) and v >= 0 for v in nodes.values())
