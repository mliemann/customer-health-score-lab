#!/usr/bin/env python3
"""Publish the working repo's main to the release copy. Standard library only.

The organisation repo is where all work happens. The release copy only ever receives
fast-forwards of the organisation's main, after these checks pass:

  1. `origin/main` is fetched, the local `main` equals it exactly, and the working tree is clean.
  2. The full-history privacy scan passes with the personal-terms list (kept outside the repo).
     That scan also requires every commit's author and committer email to be an allowed
     identity (tools/privacy_identities.txt, or GitHub's own web-flow committer).
  3. Every commit on `main` is checked again here against the allowed identities.
  4. The target's `main` (if it exists) is an ancestor of the local `main`, so the push is a
     fast-forward.

Dry run is the default: it prints what would be pushed. `--push` does the push. It never
force-pushes. Exit codes: 0 ok, 1 refused or a git step failed (reason printed), 2 usage error.

    python tools/publish_release.py          # dry run against the default target
    python tools/publish_release.py --push   # push main to the release copy
"""

from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
from pathlib import Path

DEFAULT_TARGET = "https://github.com/mliemann/customer-health-score-lab.git"
WEB_FLOW_EMAIL = "noreply@github.com"
TOOLS = Path(__file__).resolve().parent


class Refused(Exception):
    pass


def git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                         encoding="utf-8")
    if out.returncode != 0:
        raise Refused(f"git {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout.strip()


def _load_privacy_scan():
    if "privacy_scan" in sys.modules:
        return sys.modules["privacy_scan"]
    spec = importlib.util.spec_from_file_location("privacy_scan", TOOLS / "privacy_scan.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["privacy_scan"] = module  # dataclasses need the module registered
    spec.loader.exec_module(module)
    return module


def allowed_identities(root: Path) -> set[str]:
    scan = _load_privacy_scan()
    path = root / scan.IDENTITIES_NAME
    return {e.lower() for e in scan.load_lines(path)} | {WEB_FLOW_EMAIL}


def check_clean_and_current(root: Path, branch: str) -> str:
    git(root, "fetch", "--quiet", "origin", branch)
    local = git(root, "rev-parse", f"refs/heads/{branch}")
    remote = git(root, "rev-parse", f"refs/remotes/origin/{branch}")
    if local != remote:
        raise Refused(f"local {branch} ({local[:8]}) is not origin/{branch} ({remote[:8]})")
    if git(root, "status", "--porcelain"):
        raise Refused("working tree is not clean")
    return local


def check_privacy(root: Path) -> None:
    if _load_privacy_scan().run(["--history", "--require-terms", "--repo", str(root)]) != 0:
        raise Refused("privacy scan failed (see findings above)")


def check_identities(root: Path, branch: str, allowed: set[str]) -> int:
    log = git(root, "log", branch, "--format=%h%x00%ae%x00%ce")
    bad, count = [], 0
    for line in filter(None, log.splitlines()):
        sha, author, committer = line.split("\x00")
        count += 1
        for role, addr in (("author", author), ("committer", committer)):
            if addr.lower() not in allowed:
                bad.append(f"{sha} {role} is not an allowed identity")
    if bad:
        raise Refused("commit identities: " + "; ".join(bad))
    return count


def check_fast_forward(root: Path, target: str, branch: str, local_sha: str) -> str | None:
    """Return the target's current sha (None for an empty target). Refuse if not a fast-forward."""
    heads = git(root, "ls-remote", target, f"refs/heads/{branch}")
    if not heads:
        return None
    target_sha = heads.split()[0]
    if target_sha == local_sha:
        return target_sha
    git(root, "fetch", "--quiet", target, f"+refs/heads/{branch}:refs/release-check/{branch}")
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", target_sha, local_sha], cwd=root
    ).returncode
    if ancestor != 0:
        raise Refused(
            f"target {branch} ({target_sha[:8]}) is not an ancestor of {branch} "
            f"({local_sha[:8]}): the release copy has diverged; resolve it by hand"
        )
    return target_sha


def publish(root: Path, target: str, branch: str, push: bool) -> str:
    local_sha = check_clean_and_current(root, branch)
    check_privacy(root)
    commits = check_identities(root, branch, allowed_identities(root))
    target_sha = check_fast_forward(root, target, branch, local_sha)
    before = target_sha[:8] if target_sha else "(empty)"
    plan = f"{branch}: {before} -> {local_sha[:8]} ({commits} commits checked)"
    if target_sha == local_sha:
        return f"up to date: {plan}"
    if not push:
        return f"dry run, would push to {target}: {plan}"
    git(root, "push", target, f"refs/heads/{branch}:refs/heads/{branch}")  # never --force
    return f"pushed to {target}: {plan}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("target", nargs="?", default=DEFAULT_TARGET,
                    help=f"release remote URL (default {DEFAULT_TARGET})")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="check and show the plan (default)")
    mode.add_argument("--push", action="store_true", help="really push (never forced)")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--root", default=str(TOOLS.parent))
    args = ap.parse_args(argv)
    try:
        print(publish(Path(args.root).resolve(), args.target, args.branch, args.push))
    except Refused as err:
        print(f"publish refused: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
