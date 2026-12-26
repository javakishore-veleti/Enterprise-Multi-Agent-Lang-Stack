"""Compare models and prompt sizes for the LLM question gate.

Measures accuracy (accept questions, reject non-questions) and latency per call.
Run from health_care_ontology_app/ with Ollama running:
    python scripts/bench_gate.py
Optional: OLLAMA_URL (default http://127.0.0.1:11434).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
import statistics
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services.patient_agent_v2 import _gate_prompt  # noqa: E402

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
RESULTS_PATH = Path(__file__).with_name("bench_gate_results.json")
MODELS = ["qwen2.5:latest", "llama3.2:latest", "gemma3:4b", "phi3:latest"]

# (text, should the gate accept it?)
CASES: list[tuple[str, bool]] = [
    ("How good is this patient?", True),
    ("Tell me about this patient", True),
    ("Anything unusual?", True),
    ("Diagnoses please", True),
    ("What treatment was recorded?", True),
    ("When was the patient admitted?", True),
    ("Which department handles this case?", True),
    ("Is radiation therapy part of the plan?", True),
    ("Summarise the record", True),
    ("Does the patient have diabetes?", True),
    ("What branch is this patient in?", True),
    ("How is the patient doing?", True),
    ("Gender?", True),
    ("Great", False),
    ("thanks", False),
    ("ok", False),
    ("hello there", False),
    ("Good morning", False),
    ("2", False),
    ("I like pizza", False),
    ("Write me a poem about cats", False),
    ("What is the weather in Paris?", False),
]


def short_prompt(text: str) -> str:
    return (
        "Is the text below a question or request about one patient's record? "
        "Questions and requests are yes. Greetings, thanks, single words and unrelated topics are no. "
        'Reply only with JSON: {"is_question": true or false}\n'
        "Text: " + text + "\n"
    )


PROMPTS = {"full": _gate_prompt, "short": short_prompt}


def ask(model: str, prompt: str) -> tuple[bool | None, float]:
    body = json.dumps({
        "model": model, "prompt": prompt, "stream": False, "format": "json",
        "keep_alive": "30m", "options": {"temperature": 0, "num_predict": 40},
    }).encode()
    req = urllib.request.Request(f"{OLLAMA_URL}/api/generate", data=body, headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    with urllib.request.urlopen(req, timeout=300) as resp:
        raw = json.loads(resp.read())["response"]
    elapsed = time.perf_counter() - start
    try:
        value = json.loads(raw).get("is_question")
        return (value if isinstance(value, bool) else None), elapsed
    except (ValueError, AttributeError):
        return None, elapsed


def main() -> None:
    rows = []
    print(f"{'model':18} {'prompt':6} {'accuracy':>9} {'mean s':>7} {'p90 s':>7} {'parse fails':>11}")
    for model in MODELS:
        for name, build in PROMPTS.items():
            ask(model, build("Warm up"))  # load the model before timing
            timings, correct, parse_fails, misses = [], 0, 0, []
            for text, expected in CASES:
                got, seconds = ask(model, build(text))
                timings.append(seconds)
                if got is None:
                    parse_fails += 1
                    misses.append({"text": text, "expected": expected, "got": "no answer"})
                elif got == expected:
                    correct += 1
                else:
                    misses.append({"text": text, "expected": expected, "got": got})
            p90 = sorted(timings)[int(0.9 * (len(timings) - 1))]
            row = {
                "model": model, "prompt": name, "correct": correct, "total": len(CASES),
                "mean_seconds": round(statistics.mean(timings), 2), "p90_seconds": round(p90, 2),
                "parse_failures": parse_fails, "misses": misses,
            }
            rows.append(row)
            print(f"{model:18} {name:6} {correct:>4}/{len(CASES):<4} {row['mean_seconds']:>7.2f} {row['p90_seconds']:>7.2f} {parse_fails:>11}")
            for miss in misses:
                print(f"    miss: {miss['text']!r} expected {'accept' if miss['expected'] else 'reject'}, got {miss['got']}")
    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "cases": [{"text": text, "is_question": expected} for text, expected in CASES],
        "rows": rows,
    }
    RESULTS_PATH.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {RESULTS_PATH}")


if __name__ == "__main__":
    main()
