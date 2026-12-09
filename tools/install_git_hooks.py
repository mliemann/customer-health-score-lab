#!/usr/bin/env python3
"""Install the pre-commit privacy hook into this clone (Windows, macOS, Linux).

The hook runs `tools/privacy_scan.py --staged --require-terms` before every
commit. A failing scan blocks the commit.
"""

from __future__ import annotations

import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HOOK = """#!/bin/sh
# Installed by tools/install_git_hooks.py: blocks commits that fail the privacy scan.
cd "$(git rev-parse --show-toplevel)" || exit 1
for py in python3 python py; do
  if command -v "$py" >/dev/null 2>&1 \
    && "$py" -c "import sys; sys.exit(sys.version_info < (3, 9))" >/dev/null 2>&1; then
    exec "$py" tools/privacy_scan.py --staged --require-terms
  fi
done
echo "pre-commit: Python 3.9+ not found; cannot run the privacy scan" >&2
exit 1
"""


def main() -> int:
    hooks_dir = subprocess.run(
        ["git", "rev-parse", "--git-path", "hooks"], cwd=ROOT, capture_output=True, text=True,
        check=True,
    ).stdout.strip()
    hook = (ROOT / hooks_dir) / "pre-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_bytes(HOOK.encode())  # LF line endings on every OS
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print("installed pre-commit privacy hook")
    return 0


if __name__ == "__main__":
    sys.exit(main())
