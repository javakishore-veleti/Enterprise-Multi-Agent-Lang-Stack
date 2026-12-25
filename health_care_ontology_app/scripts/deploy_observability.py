#!/usr/bin/env python3
"""Deploy this app's Grafana dashboard and Prometheus alert rules to the on-demand LLM-ops stack.

The stack lives in the separate containers repo (CICD/Local/Observability/LLM-Ops), which
knows nothing about this app. This script owns everything app-specific:

- Dashboard: uploaded to Grafana through its HTTP API, in folder "Healthcare ontology".
- Alert rules: copied to <stack>/prometheus/rules/, then Prometheus is reloaded.
- Scrape target: written to <stack>/prometheus/targets/, which the stack reads as file discovery.

Environment (no defaults for secrets):
  LLM_OPS_STACK_DIR   path to the LLM-Ops folder (or pass --stack-dir)
  GRAFANA_PASSWORD    Grafana admin password (required)
  GRAFANA_URL         default http://127.0.0.1:3000
  GRAFANA_USER        default admin
  PROMETHEUS_URL      default http://127.0.0.1:9091
  APP_METRICS_TARGET  default host.docker.internal:8000 (the API as seen from the Prometheus container)
"""
import argparse
import base64
import json
import os
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

OBS_DIR = Path(__file__).resolve().parent.parent / "observability"
FOLDER_TITLE = "Healthcare ontology"


def grafana_call(method, url, user, password, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode())
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode(errors="replace")


def ensure_folder(base, user, password):
    status, folders = grafana_call("GET", f"{base}/api/folders", user, password)
    if status != 200:
        sys.exit(f"Grafana folders request failed: HTTP {status} {folders}")
    for folder in folders:
        if folder["title"] == FOLDER_TITLE:
            return folder["uid"]
    status, created = grafana_call("POST", f"{base}/api/folders", user, password, {"title": FOLDER_TITLE})
    if status not in (200, 201):
        sys.exit(f"Could not create Grafana folder: HTTP {status} {created}")
    return created["uid"]


def deploy_dashboard(base, user, password):
    dashboard = json.loads((OBS_DIR / "grafana" / "healthcare-llm-ops.json").read_text())
    dashboard["id"] = None
    folder_uid = ensure_folder(base, user, password)
    status, result = grafana_call(
        "POST", f"{base}/api/dashboards/db", user, password,
        {"dashboard": dashboard, "folderUid": folder_uid, "overwrite": True,
         "message": "Deployed from health_care_ontology_app"},
    )
    if status != 200:
        sys.exit(f"Dashboard deploy failed: HTTP {status} {result}")
    print(f"dashboard: {base}{result.get('url')} (version {result.get('version')})")


def reload_prometheus(url):
    req = urllib.request.Request(f"{url}/-/reload", data=b"", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            print(f"prometheus reload: HTTP {resp.status}")
    except urllib.error.HTTPError as err:
        sys.exit(f"Prometheus reload failed: HTTP {err.code}. Is the stack running with --web.enable-lifecycle?")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stack-dir", default=os.environ.get("LLM_OPS_STACK_DIR"))
    args = parser.parse_args()
    if not args.stack_dir:
        sys.exit("Set LLM_OPS_STACK_DIR or pass --stack-dir")
    stack = Path(args.stack_dir).expanduser()
    if not (stack / "prometheus").is_dir():
        sys.exit(f"{stack} has no prometheus/ folder; is it the LLM-Ops folder?")
    password = os.environ.get("GRAFANA_PASSWORD")
    if not password:
        sys.exit("Set GRAFANA_PASSWORD (the Grafana admin password of the stack)")
    grafana = os.environ.get("GRAFANA_URL", "http://127.0.0.1:3000").rstrip("/")
    user = os.environ.get("GRAFANA_USER", "admin")
    prometheus = os.environ.get("PROMETHEUS_URL", "http://127.0.0.1:9091").rstrip("/")
    target = os.environ.get("APP_METRICS_TARGET", "host.docker.internal:8000")

    deploy_dashboard(grafana, user, password)

    rules_dir = stack / "prometheus" / "rules"
    targets_dir = stack / "prometheus" / "targets"
    rules_dir.mkdir(exist_ok=True)
    targets_dir.mkdir(exist_ok=True)
    shutil.copy(OBS_DIR / "prometheus" / "healthcare-alerts.yml", rules_dir / "healthcare-alerts.yml")
    print(f"alert rules: {rules_dir / 'healthcare-alerts.yml'}")
    scrape = [{"targets": [target], "labels": {"app": "healthcare-ontology-api"}}]
    (targets_dir / "healthcare-ontology-api.json").write_text(json.dumps(scrape, indent=2) + "\n")
    print(f"scrape target: {target}")
    reload_prometheus(prometheus)


if __name__ == "__main__":
    main()
