#!/usr/bin/env python3
"""Rebuild docs/screenshots/*.png from docs/index.html with a headless Chromium browser.

    python scripts/screenshots.py [--browser PATH]

Finds Chrome, Chromium or Edge on Windows, macOS or Linux (or use --browser /
the BROWSER_BIN env var). Also checks that the page's in-browser AUC matches the
Python backtest, so the screenshots never show numbers the library disagrees with.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from healthlab.backtest import backtest  # noqa: E402
from healthlab.generate import generate_accounts  # noqa: E402
from healthlab.score import NAIVE_WEIGHTS_PATH, load_config  # noqa: E402

CANDIDATES = [
    "chrome", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]
SHOTS = [
    ("default", "light", "demo-default.png"),
    ("naive", "light", "demo-naive.png"),
    ("default", "dark", "demo-default-dark.png"),
]


def find_browser(explicit: str | None) -> str:
    for c in [explicit, os.environ.get("BROWSER_BIN"), *CANDIDATES]:
        if not c:
            continue
        found = shutil.which(c) or (c if Path(c).is_file() else None)
        if found:
            return found
    raise SystemExit("no Chromium-family browser found; pass --browser PATH")


def headless(browser: str, profile: Path, *args: str) -> str:
    cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-sandbox",
           "--hide-scrollbars", f"--user-data-dir={profile}", "--force-device-scale-factor=2",
           "--force-color-profile=srgb", "--force-prefers-reduced-motion", *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=True).stdout


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser")
    args = ap.parse_args()
    browser = find_browser(args.browser)
    page = (ROOT / "docs" / "index.html").resolve()
    if not page.is_file():
        raise SystemExit("docs/index.html missing: run python -m healthlab demo")
    out_dir = ROOT / "docs" / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    accounts = generate_accounts()
    expected = {"default": backtest(accounts, load_config()).auc,
                "naive": backtest(accounts, load_config(NAIVE_WEIGHTS_PATH)).auc}
    with tempfile.TemporaryDirectory() as tmp:
        profile = Path(tmp)
        for preset, theme, name in SHOTS:
            url = page.as_uri() + f"#preset={preset}&theme={theme}"
            dom = headless(browser, profile, "--virtual-time-budget=3000", "--dump-dom", url)
            m = re.search(r'<body[^>]*data-auc="([\d.]+)"', dom)
            if not m or abs(float(m.group(1)) - expected[preset]) > 1e-6:
                raise SystemExit(f"{preset}: page AUC {m and m.group(1)} != python "
                                 f"{expected[preset]:.6f}")
            headless(browser, profile, "--virtual-time-budget=3000", "--window-size=1440,1200",
                     f"--screenshot={out_dir / name}", url)
            print(f"{preset}/{theme}: AUC {float(m.group(1)):.3f} matches python -> "
                  f"docs/screenshots/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
