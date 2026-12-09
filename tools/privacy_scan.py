#!/usr/bin/env python3
"""Privacy scan: keep personal data and secrets out of git.

Standard library only, runs the same on Windows, macOS and Linux.

What it looks for
  - email addresses (no-reply and example.* addresses are allowed)
  - IPv4 addresses and private-LAN prefixes (loopback and RFC 5737 docs ranges allowed)
  - home-folder paths (C:\\Users\\<name>, /Users/<name>, /home/<name>)
  - API-key / token / private-key shapes
  - personal terms from a list kept OUTSIDE the repo (PRIVACY_TERMS_FILE)

Modes
  (default)   tracked + untracked, non-ignored files in the working tree
  --staged    the staged version of files about to be committed (pre-commit hook)
  --history   every blob in every commit, every commit message and every
              author/committer email (run before each push)

Findings are printed masked; personal terms are never printed, only their
position in the list. Exit code 1 when anything is found (or when
--require-terms is given and no terms list is available).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOW_FILE = Path(__file__).resolve().parent / "privacy_allow.txt"
IDENTITIES_NAME = Path("tools") / "privacy_identities.txt"

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "example.net", "users.noreply.github.com")
ALLOWED_EMAILS = {"noreply@anthropic.com", "noreply@github.com"}
WEB_FLOW = ("GitHub", "noreply@github.com")  # committer of merges made with GitHub's buttons

IPV4_RE = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
LAN_PREFIX_RE = re.compile(r"(?<![\d.])(?:192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}(?![\d])")
ALLOWED_IP_PREFIXES = ("127.", "0.0.0.0", "255.255.255.", "192.0.2.", "198.51.100.", "203.0.113.")

HOME_PATH_RES = [
    re.compile(r"[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}([^\\/\s\"'<>`*|:]+)", re.IGNORECASE),
    re.compile(r"(?<![\w.])/Users/([^/\s\"'<>`*]+)"),
    re.compile(r"(?<![\w.])/home/([^/\s\"'<>`*]+)"),
]
PLACEHOLDER_USERS = {
    "you", "user", "username", "your-name", "yourname", "me", "example", "runner",
    "public", "default", "all users", "<you>", "<user>", "$user", "%username%", "...",
    "name", "someone",
}

TOKEN_RES = [
    ("github token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("github token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}")),
    ("api key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}")),
    ("aws key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("google key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "secret assignment",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret|token|passw(?:or)?d)\b\s*[:=]\s*['\"][^'\"\s]{12,}['\"]"
        ),
    ),
]


@dataclass(frozen=True)
class Finding:
    where: str
    line: int
    kind: str
    shown: str

    def __str__(self) -> str:
        loc = f"{self.where}:{self.line}" if self.line else self.where
        return f"{loc}: {self.kind}: {self.shown}"


def mask(value: str) -> str:
    """Show just enough to locate a value without repeating it."""
    if len(value) <= 4:
        return "*" * len(value)
    return f"{value[:2]}***({len(value)} chars)"


def default_terms_path() -> Path:
    env = os.environ.get("PRIVACY_TERMS_FILE")
    if env:
        return Path(env).expanduser()
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "privacy-guard" / "privacy-terms.txt"


def load_lines(path: Path) -> list[str]:
    if not path.is_file():
        return []
    out = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


class Scanner:
    def __init__(self, terms: Iterable[str] = (), allow: Iterable[str] = ()):
        self.terms = [t for t in terms if len(t) >= 3]
        self._term_res = [re.compile(re.escape(t), re.IGNORECASE) for t in self.terms]
        # Longest first so a long allowed string is blanked before a shorter one inside it.
        self.allow = sorted({a for a in allow if a}, key=len, reverse=True)
        self._allow_res = [re.compile(re.escape(a), re.IGNORECASE) for a in self.allow]

    def _blank_allowed(self, text: str) -> str:
        for rx in self._allow_res:
            text = rx.sub(lambda m: " " * len(m.group(0)), text)
        return text

    def scan_text(self, text: str, where: str) -> list[Finding]:
        findings: list[Finding] = []
        for lineno, line in enumerate(text.splitlines(), start=1):
            findings.extend(self.scan_line(line, where, lineno))
        return findings

    def scan_line(self, line: str, where: str, lineno: int) -> Iterator[Finding]:
        line = self._blank_allowed(line)
        for m in EMAIL_RE.finditer(line):
            email = m.group(0).lower()
            domain = email.rsplit("@", 1)[1]
            if email in ALLOWED_EMAILS or any(
                domain == d or domain.endswith("." + d) for d in ALLOWED_EMAIL_DOMAINS
            ):
                continue
            yield Finding(where, lineno, "email", mask(m.group(0)))
        ip_spans = []
        for m in IPV4_RE.finditer(line):
            ip = m.group(0)
            if any(int(o) > 255 for o in ip.split(".")):
                continue
            ip_spans.append(m.span())
            if ip.startswith(ALLOWED_IP_PREFIXES):
                continue
            yield Finding(where, lineno, "ip address", mask(ip))
        for m in LAN_PREFIX_RE.finditer(line):
            if any(s <= m.start() < e for s, e in ip_spans):
                continue
            yield Finding(where, lineno, "lan prefix", mask(m.group(0)))
        for rx in HOME_PATH_RES:
            for m in rx.finditer(line):
                user = m.group(1).strip().lower()
                if user in PLACEHOLDER_USERS or user.startswith(("<", "{", "$", "%", "(", "[")):
                    continue
                yield Finding(where, lineno, "home path", mask(m.group(0)))
        for kind, rx in TOKEN_RES:
            for m in rx.finditer(line):
                yield Finding(where, lineno, kind, mask(m.group(0)))
        for idx, rx in enumerate(self._term_res, start=1):
            if rx.search(line):
                yield Finding(where, lineno, "personal term", f"term #{idx} from the terms list")


# --------------------------------------------------------------------------- git helpers


def git(*args: str, cwd: Path = ROOT, binary: bool = False) -> bytes | str:
    res = subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=True)
    return res.stdout if binary else res.stdout.decode("utf-8", errors="replace")


def decode_text(blob: bytes) -> str | None:
    if b"\0" in blob[:8192]:
        return None  # binary
    return blob.decode("utf-8", errors="replace")


def iter_worktree(cwd: Path) -> Iterator[tuple[str, str]]:
    out = git("ls-files", "-z", "--cached", "--others", "--exclude-standard", cwd=cwd)
    for rel in sorted({p for p in str(out).split("\0") if p}):
        path = cwd / rel
        if not path.is_file():
            continue
        text = decode_text(path.read_bytes())
        if text is not None:
            yield rel, text


def iter_staged(cwd: Path) -> Iterator[tuple[str, str]]:
    out = git("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR", cwd=cwd)
    for rel in [p for p in str(out).split("\0") if p]:
        blob = git("show", f":{rel}", cwd=cwd, binary=True)
        text = decode_text(bytes(blob))
        if text is not None:
            yield rel, text


def iter_history(cwd: Path) -> Iterator[tuple[str, str]]:
    try:
        git("rev-parse", "--verify", "HEAD", cwd=cwd)
    except subprocess.CalledProcessError:
        return
    objects = str(git("rev-list", "--all", "--objects", cwd=cwd))
    seen: dict[str, str] = {}
    for line in objects.splitlines():
        sha, _, path = line.partition(" ")
        if path and sha not in seen:
            seen[sha] = path
    if seen:
        kinds = str(
            subprocess.run(
                ["git", "cat-file", "--batch-check=%(objectname) %(objecttype)"],
                cwd=cwd, input="\n".join(seen).encode(), capture_output=True, check=True,
            ).stdout.decode()
        )
        for row in kinds.splitlines():
            sha, _, kind = row.partition(" ")
            if kind != "blob":
                continue
            text = decode_text(bytes(git("cat-file", "blob", sha, cwd=cwd, binary=True)))
            if text is not None:
                yield f"{seen[sha]}@{sha[:8]}", text
    log = str(git("log", "--all", "--format=%H%x00%an%x00%ae%x00%cn%x00%ce%x00%B%x01", cwd=cwd))
    for entry in log.split("\x01"):
        entry = entry.strip("\n")
        if not entry:
            continue
        sha, an, ae, cn, ce, body = entry.split("\x00", 5)
        yield f"commit {sha[:8]} author", f"{an}\x00{ae}"
        yield f"commit {sha[:8]} committer", f"{cn}\x00{ce}"
        yield f"commit {sha[:8]} message", body


def check_identity(scanner: Scanner, where: str, name: str, email: str,
                   allowed: set[str]) -> list[Finding]:
    """Author/committer fields: only the listed no-reply addresses (or GitHub's web-flow
    committer) may appear. Next to an allowed address the name is exempt, because
    GitHub's merge and revert buttons write the account's display name there."""
    if email.lower() in allowed or (name, email.lower()) == WEB_FLOW:
        return []
    found = [Finding(where, 0, "identity email not allowed", mask(email))]
    return found + scanner.scan_text(name, where)


# --------------------------------------------------------------------------- main


def run(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="scan staged changes")
    mode.add_argument("--history", action="store_true", help="scan all commits")
    ap.add_argument("--require-terms", action="store_true",
                    help="fail if no personal-terms list is available")
    ap.add_argument("--repo", type=Path, default=ROOT, help="repository root (default: this repo)")
    args = ap.parse_args(argv)

    terms_path = default_terms_path()
    terms = load_lines(terms_path)
    if args.require_terms and not terms:
        print("privacy scan: no personal-terms list found. Set PRIVACY_TERMS_FILE to a file "
              "outside the repo (one term per line).", file=sys.stderr)
        return 1
    repo = args.repo.resolve()
    identities_file = repo / IDENTITIES_NAME
    if not identities_file.is_file():
        identities_file = ROOT / IDENTITIES_NAME
    allowed = {e.lower() for e in load_lines(identities_file)}
    # The exact allowed addresses may also appear in text (this list, docs); the handle
    # on its own is still caught.
    scanner = Scanner(terms=terms, allow=[*load_lines(ALLOW_FILE), *allowed])

    if args.staged:
        source, label = iter_staged(repo), "staged changes"
    elif args.history:
        source, label = iter_history(repo), "full history"
    else:
        source, label = iter_worktree(repo), "working tree"

    findings: list[Finding] = []
    count = 0
    for where, text in source:
        count += 1
        if where.endswith((" author", " committer")):
            name, _, email = text.partition("\x00")
            findings.extend(check_identity(scanner, where, name, email, allowed))
            continue
        findings.extend(scanner.scan_text(text, where))

    terms_note = f"{len(scanner.terms)} personal terms" if scanner.terms else "NO personal terms"
    if findings:
        print(f"privacy scan FAILED ({label}, {count} items, {terms_note}):", file=sys.stderr)
        for f in findings:
            print(f"  {f}", file=sys.stderr)
        return 1
    print(f"privacy scan OK ({label}, {count} items, {terms_note})")
    return 0


if __name__ == "__main__":
    sys.exit(run())
