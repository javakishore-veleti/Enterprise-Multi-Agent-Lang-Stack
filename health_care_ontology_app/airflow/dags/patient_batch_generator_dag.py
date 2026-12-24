"""Airflow DAG (manual trigger) that generates a patient batch folder.

Set HC_APP_DIR to the deployed app directory (default /opt/healthcare_ontology_app).
"""

from __future__ import annotations

import os
from datetime import datetime

from airflow import DAG
from airflow.operators.bash import BashOperator

APP_DIR = os.environ.get("HC_APP_DIR", "/opt/healthcare_ontology_app")

with DAG(
    dag_id="patient_batch_generator",
    schedule=None,
    catchup=False,
    start_date=datetime(2026, 1, 1),
    params={"total_records": 50000},
    tags=["healthcare", "v2"],
) as dag:
    generate_batch = BashOperator(
        task_id="generate_batch",
        bash_command=(
            'python "' + APP_DIR + '/scripts/generate_patient_batches.py"'
            " --total {{ params.total_records }}"
        ),
    )
