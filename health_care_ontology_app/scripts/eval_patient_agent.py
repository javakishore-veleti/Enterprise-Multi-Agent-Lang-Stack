"""Run the patient agent over the question set against the live Neo4j data.

Usage (from health_care_ontology_app/, with Neo4j and Ollama running):
    ../.venv/bin/python scripts/eval_patient_agent.py [--agent v1|v2] [cases.json]

Prints one line per case and the pass rate. Exit code is 0 even when cases fail;
the pass rate is the result. With --post, the result is also sent to the API
(POST /v2/eval/results), which keeps it for the Prometheus pass-rate gauge.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.metrics_llm import set_eval_pass_rate  # noqa: E402
from enterprise.observability import configure_observability, trace_span  # noqa: E402
from services import patient_agent, patient_agent_v2, patient_eval  # noqa: E402


def post_result(api_base: str, agent: str, total: int, passed: int, versions: dict | None) -> None:
    """Send the eval result to the API. The API key is read from the environment only, never from .env."""
    body = json.dumps({
        "agent": agent,
        "total": total,
        "passed": passed,
        "prompt_versions": versions or {},
        "ran_at": datetime.now(timezone.utc).isoformat(),
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("API_KEY")
    if api_key:
        headers["X-API-Key"] = api_key
    req = urllib.request.Request(f"{api_base.rstrip('/')}/v2/eval/results", data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            print(f"posted to {api_base} (HTTP {resp.status})")
    except urllib.error.URLError as exc:
        print(f"could not post to {api_base}: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", nargs="?", default=str(ROOT / "tests/patient_agent_eval/cases.json"))
    parser.add_argument("--agent", choices=["v1", "v2"], default="v2")
    parser.add_argument("--post", action="store_true", help="send the result to the API")
    parser.add_argument("--api", default="http://127.0.0.1:8000", help="API base URL for --post")
    args = parser.parse_args()

    configure_observability()
    cases = patient_eval.load_cases(args.cases)
    ask = patient_agent_v2.ask_patient_agent_v2 if args.agent == "v2" else patient_agent.ask_patient_agent
    with trace_span("eval.run", {"agent": args.agent, "total": len(cases)}) as sp:
        report = patient_eval.run_cases(cases, lambda pid, q: ask(pid, q))
        if sp is not None:
            sp.set_attribute("passed", report["passed"])
    if report["total"]:
        set_eval_pass_rate("patient_v2" if args.agent == "v2" else "patient_v1", report["passed"] / report["total"])
    for r in report["results"]:
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"{mark}  {r['question']}")
        print(f"      answer: {r['answer']}")
    print(f"\n{report['passed']} of {report['total']} passed ({args.agent})")
    if args.post:
        agent_name = "patient_v2" if args.agent == "v2" else "patient_v1"
        versions = patient_agent_v2.prompt_versions() if args.agent == "v2" else None
        post_result(args.api, agent_name, report["total"], report["passed"], versions)


if __name__ == "__main__":
    main()
