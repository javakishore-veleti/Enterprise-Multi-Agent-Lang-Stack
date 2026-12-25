"""Run the patient agent over the question set against the live Neo4j data.

Usage (from health_care_ontology_app/, with Neo4j and Ollama running):
    ../.venv/bin/python scripts/eval_patient_agent.py [cases.json]

Prints one line per case and the pass rate. Exit code is 0 even when cases fail;
the pass rate is the result.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services import patient_agent_v2, patient_eval  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", nargs="?", default=str(ROOT / "tests/patient_agent_eval/cases.json"))
    args = parser.parse_args()

    cases = patient_eval.load_cases(args.cases)
    report = patient_eval.run_cases(cases, patient_agent_v2.ask_patient_agent_v2)
    for r in report["results"]:
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"{mark}  {r['question']}")
        print(f"      answer: {r['answer']}")
    print(f"\n{report['passed']} of {report['total']} passed (v2)")


if __name__ == "__main__":
    main()
