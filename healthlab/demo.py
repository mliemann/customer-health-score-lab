"""Build the self-contained static demo page (docs/index.html).

The page embeds the synthetic accounts and both weight presets as JSON and
re-implements scoring and the backtest in plain JavaScript, so it opens from
file:// or GitHub Pages with no server and no network requests.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .backtest import backtest
from .generate import DEFAULT_N, DEFAULT_SEED, Account, generate_accounts
from .score import DEFAULT_WEIGHTS_PATH, NAIVE_WEIGHTS_PATH, SIGNALS, Config, load_config

TEMPLATE = Path(__file__).resolve().parent / "templates" / "demo.html"
PLACEHOLDER = "/*__LAB_DATA__*/"


def _preset(cfg: Config) -> dict:
    return {"weights": cfg.weights, "green_min": cfg.green_min, "yellow_min": cfg.yellow_min}


def lab_data(accounts: list[Account], seed: int) -> dict:
    default, naive = load_config(DEFAULT_WEIGHTS_PATH), load_config(NAIVE_WEIGHTS_PATH)
    equal = Config({s.key: 10.0 for s in SIGNALS}, default.green_min, default.yellow_min, "equal")
    ref = backtest(accounts, default)
    return {
        "seed": seed,
        "signals": [asdict(s) for s in SIGNALS],
        "presets": {"default": _preset(default), "naive": _preset(naive), "equal": _preset(equal)},
        "reference": {
            "default": {
                "auc": round(ref.auc, 6),
                "precision_at_n": ref.precision_at_n,
                "lift_at_n": round(ref.lift_at_n, 6),
            }
        },
        "accounts": [
            [a.account_id, a.name, a.segment, *(getattr(a, s.key) for s in SIGNALS), a.renewed]
            for a in accounts
        ],
    }


def build_demo_html(accounts: list[Account] | None = None, seed: int = DEFAULT_SEED) -> str:
    if accounts is None:
        accounts = generate_accounts(DEFAULT_N, seed)
    payload = json.dumps(lab_data(accounts, seed), separators=(",", ":"))
    payload = payload.replace("</", "<\\/")  # never let data close the <script> tag
    template = TEMPLATE.read_text(encoding="utf-8")
    if PLACEHOLDER not in template:
        raise RuntimeError("demo template is missing its data placeholder")
    for key, value in intro_numbers(accounts).items():
        template = template.replace("{{" + key + "}}", str(value))
    return template.replace(PLACEHOLDER, payload)


def intro_numbers(accounts: list[Account]) -> dict[str, int | str]:
    """Numbers quoted in the intro and glossary, from the same backtest the page shows."""
    cfg = load_config(DEFAULT_WEIGHTS_PATH)
    default = backtest(accounts, cfg)
    naive = backtest(accounts, load_config(NAIVE_WEIGHTS_PATH))
    return {
        "ACCOUNTS": len(accounts),
        "CHURNERS": sum(1 - a.renewed for a in accounts),
        "DEFAULT_RED_CHURNED": default.bands[2].churned,
        "NAIVE_RED_CHURNED": naive.bands[2].churned,
        "LOWEST_N": default.top_n,
        "LOWEST_N_CHURNED": round(default.precision_at_n * default.top_n),
        "LIFT": f"{default.lift_at_n:.2f}",
        "GREEN_MIN": f"{cfg.green_min:g}",
        "YELLOW_MIN": f"{cfg.yellow_min:g}",
    }


def write_demo(out: Path, accounts: list[Account] | None = None, seed: int = DEFAULT_SEED) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(build_demo_html(accounts, seed).encode("utf-8"))  # LF on every OS
    return out
