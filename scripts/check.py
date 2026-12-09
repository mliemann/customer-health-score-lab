#!/usr/bin/env python3
"""Run every check the repo requires: ruff, pytest, privacy scan.

    python scripts/check.py

Same command on Windows, macOS and Linux. Exits non-zero if any check fails.
Locally the privacy scan requires your personal-terms list (PRIVACY_TERMS_FILE,
kept outside the repo); in CI (env CI set) it runs the pattern checks only.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    py = sys.executable
    scan = [py, "tools/privacy_scan.py"]
    if not os.environ.get("CI"):
        scan.append("--require-terms")
    steps = [
        ("ruff", [py, "-m", "ruff", "check", "."]),
        ("pytest", [py, "-m", "pytest"]),
        ("privacy scan", scan),
    ]
    failed = []
    for name, cmd in steps:
        print(f"\n== {name} ==", flush=True)
        if subprocess.run(cmd, cwd=ROOT).returncode != 0:
            failed.append(name)
    print("\n== summary ==")
    for name, _ in steps:
        print(f"  {'FAIL' if name in failed else 'ok  '}  {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
