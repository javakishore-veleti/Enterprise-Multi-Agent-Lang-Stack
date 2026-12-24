"""CLI: generate one patient batch folder (JSON Lines files) and print the result.

Usage:
    python scripts/generate_patient_batches.py --total 50000 [--base-dir DIR] [--batch-size 10000] [--seed 42]
"""

from __future__ import annotations

import argparse
import json
import os
import sys

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from core.config import get_settings  # noqa: E402
from services.patient_batch_generator import MAX_RECORDS_PER_FILE, generate_batch  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a patient batch folder.")
    parser.add_argument("--total", type=int, default=50000, help="Number of patient records (default 50000).")
    parser.add_argument(
        "--base-dir",
        default=None,
        help="Folder to create the batch in (default: patients_default_staging_dir from settings).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=MAX_RECORDS_PER_FILE,
        help=f"Max records per file (1-{MAX_RECORDS_PER_FILE}, default {MAX_RECORDS_PER_FILE}).",
    )
    parser.add_argument("--seed", type=int, default=None, help="Optional RNG seed for reproducible data.")
    args = parser.parse_args(argv)

    base_dir = args.base_dir or get_settings()["patients_default_staging_dir"]
    try:
        result = generate_batch(
            args.total,
            base_dir,
            seed=args.seed,
            batch_size=args.batch_size,
        )
    except (ValueError, FileExistsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
