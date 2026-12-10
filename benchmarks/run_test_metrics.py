#!/usr/bin/env python3
"""Capture pytest count and coverage percentage for README documentation."""

from __future__ import annotations

import json
import os
import platform
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = REPO_ROOT / "benchmarks" / "results"
_PYTEST_ENV = {**os.environ, "PYTEST_ADDOPTS": ""}


def _count_collected_tests() -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q"],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
        env=_PYTEST_ENV,
    )
    total = 0
    for line in (proc.stdout + proc.stderr).splitlines():
        match = re.match(r"tests/.+\.py:\s+(\d+)\s*$", line.strip())
        if match:
            total += int(match.group(1))
    return total


def main() -> int:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    tests_collected = _count_collected_tests()

    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "--cov=deckforge",
        "--cov-report=json",
        "--cov-fail-under=80",
    ]
    proc = subprocess.run(
        cmd,
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
        env=_PYTEST_ENV,
    )
    cov_path = REPO_ROOT / "coverage.json"
    if not cov_path.exists():
        print(proc.stdout)
        print(proc.stderr, file=sys.stderr)
        return proc.returncode or 1

    cov_data = json.loads(cov_path.read_text(encoding="utf-8"))
    totals = cov_data.get("totals", {})
    combined = proc.stdout + proc.stderr
    match = re.search(r"(\d+)\s+passed", combined)
    tests_passed = (
        int(match.group(1)) if match else (tests_collected if proc.returncode == 0 else None)
    )

    captured_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    date_stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    payload = {
        "benchmark": "deckforge_test_metrics",
        "captured_at": captured_at,
        "hardware_note": (
            f"{platform.system()} {platform.release()} ({platform.machine()}); "
            f"Python {platform.python_version()}"
        ),
        "commands": ["python benchmarks/run_test_metrics.py"],
        "results": {
            "tests_collected": tests_collected,
            "tests_passed": tests_passed,
            "coverage_percent": round(float(totals.get("percent_covered", 0.0)), 2),
            "statements_covered": totals.get("covered_lines", 0),
            "statements_total": totals.get("num_statements", 0),
            "pytest_exit_code": proc.returncode,
        },
    }

    out_json = RESULTS_DIR / f"test_metrics_{date_stamp}.json"
    out_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    latest = RESULTS_DIR / "test_metrics_latest.json"
    latest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    print(f"Wrote {out_json}")
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
