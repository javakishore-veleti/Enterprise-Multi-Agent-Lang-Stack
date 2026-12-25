"""Score patient agent answers against a question set.

A case passes when the answer contains at least one ``contains_any`` phrase
(case-insensitive) and none of the ``absent_any`` phrases. The question set is
a JSON list in tests/patient_agent_eval/cases.json.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

REQUIRED_KEYS = ("patient_id", "question", "contains_any")


def load_cases(path: str | Path) -> list[dict[str, Any]]:
    cases = json.loads(Path(path).read_text(encoding="utf-8"))
    for i, case in enumerate(cases):
        missing = [k for k in REQUIRED_KEYS if k not in case]
        if missing:
            raise ValueError(f"case {i} is missing {missing}")
        if not case["contains_any"]:
            raise ValueError(f"case {i} needs at least one contains_any phrase")
    return cases


REFUSAL_MARKERS = ("could not confirm", "cannot be determined", "no information is available")


def score(case: dict[str, Any], answer: str) -> bool:
    text = (answer or "").lower()
    if any(m in text for m in REFUSAL_MARKERS):
        return False  # a refusal is never a pass
    if not any(p.lower() in text for p in case["contains_any"]):
        return False
    return not any(p.lower() in text for p in case.get("absent_any", []))


def run_cases(cases: list[dict[str, Any]], ask: Callable[[str, str], dict]) -> dict[str, Any]:
    results = []
    for case in cases:
        out = ask(case["patient_id"], case["question"])
        results.append({
            "question": case["question"],
            "answer": out.get("answer", ""),
            "passed": score(case, out.get("answer", "")),
            "attempts": out.get("attempts"),
            "supported": out.get("supported"),
        })
    passed = sum(1 for r in results if r["passed"])
    return {"total": len(results), "passed": passed, "results": results}
