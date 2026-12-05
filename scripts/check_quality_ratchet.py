#!/usr/bin/env python3
"""Quality ratchet for #350.

Fails when advisory Ruff debt or mypy error count regresses above the recorded
baseline. The baseline is a point-in-time snapshot, not a target: decrease
counts by fixing debt, then update docs/engineering/quality-debt-baseline.json
in the same PR.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = ROOT / "docs/engineering/quality-debt-baseline.json"
SCOPES = ("api", "audiobook", "scripts", "tests")


def tracked_py_files() -> list[str]:
    r = subprocess.run(
        ["git", "ls-files", "--", *SCOPES],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    return [p for p in r.stdout.splitlines() if p.endswith(".py")]


def ruff_counts(select: list[str], paths: list[str]) -> tuple[int, dict[str, int]]:
    cmd = [sys.executable, "-m", "ruff", "check", "--select", ",".join(select),
           "--exit-zero", "--statistics", *paths]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    counts: dict[str, int] = {}
    total = 0
    for line in r.stdout.splitlines():
        m = re.match(r"\s*(\d+)\s+([A-Z0-9]+)\s+", line)
        if m:
            n, code = int(m.group(1)), m.group(2)
            counts[code] = n
            total += n
    if r.returncode not in (0, 1):
        print(r.stdout)
        print(r.stderr, file=sys.stderr)
        raise SystemExit(r.returncode)
    return total, dict(sorted(counts.items()))


def mypy_error_count() -> tuple[int, int]:
    r = subprocess.run([sys.executable, "-m", "mypy"], cwd=ROOT, capture_output=True, text=True, check=False)
    m = re.search(r"Found (\d+) errors? in (\d+) files? \(checked (\d+) source files?\)", r.stdout)
    if m:
        return int(m.group(1)), int(m.group(2))
    if "Success: no issues found" in r.stdout:
        return 0, 0
    print(r.stdout[-2000:])
    print(r.stderr[-2000:], file=sys.stderr)
    raise SystemExit(r.returncode or 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--skip-mypy", action="store_true")
    args = parser.parse_args()

    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    paths = tracked_py_files()
    failures: list[str] = []

    ruff_base = baseline["ruff"]["advisory"]
    total, counts = ruff_counts(ruff_base["select"], paths)
    base_total = ruff_base["total"]
    base_counts = ruff_base["counts"]
    print(f"Ruff advisory: {total} (baseline {base_total})")
    if total > base_total:
        failures.append(f"Ruff advisory total increased: {total} > baseline {base_total}")
    for code, n in sorted(counts.items()):
        old = base_counts.get(code, 0)
        if n > old:
            failures.append(f"Ruff {code} increased: {n} > baseline {old}")
    for code, old in sorted(base_counts.items()):
        if code not in counts and old > 0:
            print(f"  promoted/cleared: {code} {old} -> 0")

    if not args.skip_mypy:
        errors, files = mypy_error_count()
        base_errors = baseline["mypy"]["errors"]
        print(f"mypy: {errors} errors in {files} files (baseline {base_errors})")
        if errors > base_errors:
            failures.append(f"mypy errors increased: {errors} > baseline {base_errors}")

    if failures:
        print("\nQuality ratchet FAILED:")
        for f in failures:
            print(f" - {f}")
        print("\nIf this is an intentional debt paydown, update the baseline in the same PR.")
        print("If debt increased, fix the regression or split/refactor to avoid it.")
        return 1

    print("Quality ratchet OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
