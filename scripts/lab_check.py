#!/usr/bin/env python3
"""Launch pinned kernel suites, the native record audit and Store replay."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mncs_lab.common import REPO, LabError, application_cli, find_executor, library_path
from mncs_lab.store_link import replay_record

SUITES = (
    "tests/lab/outcome_tests.mncs",
    "tests/lab/comparison_tests.mncs",
    "tests/lab/variant_tests.mncs",
    "tests/lab/session_tests.mncs",
)


def main() -> int:
    executor = find_executor()
    env = dict(os.environ, MNCS_LIBRARY_PATH=library_path())
    with tempfile.TemporaryDirectory(prefix="lab-suites-") as work:
        reports = []
        for suite in SUITES:
            completed = subprocess.run(
                [executor, "test", str(REPO / suite), "--format", "json"],
                env=env, capture_output=True, timeout=600, check=False)
            if completed.returncode:
                error = completed.stderr[-1500:].decode("utf-8", errors="replace")
                raise LabError(f"{suite}: test failed: {error}")
            name = Path(suite).stem + ".json"
            (Path(work) / name).write_bytes(completed.stdout)
            reports.append(name)

        subprocess.run(
            [application_cli(), "run-app", str(REPO / "applications/audit.json"),
             "--grant-structured", "records", "--grant-fs", f"catalog={REPO / 'experiments/records'}",
             "--grant-fs", f"sources={REPO / 'mncs'}", "--grant-fs", f"evidence={REPO / 'evidence'}",
             "--grant-fs", f"pressure={REPO / 'pressure'}", "--step-budget", "60000000",
             "--", *reports],
            cwd=work, check=True, timeout=600)
    configured = os.environ.get("MNCS_LAB_STORE")
    with tempfile.TemporaryDirectory(prefix="lab-store-check-") as work:
        store = Path(configured).expanduser() if configured else Path(work) / "store"
        for record in sorted((REPO / "experiments/records").glob("LAB-EXP-*.json")):
            if record.name.endswith(".store.json") or not record.with_suffix(".store.json").is_file():
                continue
            replay_record(record, store)
            print(f"{record.name}: store round-trip ok")
    print("lab boundary green")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (LabError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"lab_check FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
