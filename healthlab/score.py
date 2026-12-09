"""Explainable health score: explicit weights, fixed normalization, visible contributions.

Each signal is mapped to 0..1 with FIXED bounds (not fitted to the data), so an
account's score does not move because other accounts changed. Lower-is-better
signals are flipped. The score is the weighted average times 100, and each
signal's contribution in points is reported so anyone can see why an account
is Red.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .generate import Account

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_WEIGHTS_PATH = PACKAGE_DIR / "weights.json"
NAIVE_WEIGHTS_PATH = PACKAGE_DIR / "weights_naive.json"


@dataclass(frozen=True)
class Signal:
    key: str
    label: str
    lo: float
    hi: float
    higher_is_better: bool


SIGNALS: list[Signal] = [
    Signal("usage_trend", "Product usage trend (90d)", -0.4, 0.4, True),
    Signal("seat_utilization", "Seat utilization", 0.0, 1.0, True),
    Signal("tickets_per_month", "Support ticket volume", 0.0, 10.0, False),
    Signal("high_sev_share", "High-severity ticket share", 0.0, 0.6, False),
    Signal("survey_score", "Survey score (0-10)", 0.0, 10.0, True),
    Signal("onboarding_completion", "Onboarding completion", 0.0, 1.0, True),
    Signal("exec_sponsor", "Exec sponsor engaged", 0.0, 1.0, True),
]
SIGNAL_KEYS = [s.key for s in SIGNALS]
BANDS = ("Green", "Yellow", "Red")


@dataclass(frozen=True)
class Config:
    weights: dict[str, float]
    green_min: float
    yellow_min: float
    name: str = "custom"

    def validate(self) -> Config:
        unknown = set(self.weights) - set(SIGNAL_KEYS)
        if unknown:
            raise ValueError(f"unknown signals in weights: {sorted(unknown)}")
        missing = set(SIGNAL_KEYS) - set(self.weights)
        if missing:
            raise ValueError(f"weights missing for: {sorted(missing)}")
        if any(w < 0 for w in self.weights.values()):
            raise ValueError("weights must be >= 0")
        if sum(self.weights.values()) <= 0:
            raise ValueError("at least one weight must be > 0")
        if not 0 <= self.yellow_min < self.green_min <= 100:
            raise ValueError("thresholds must satisfy 0 <= yellow_min < green_min <= 100")
        return self


def load_config(path: Path | str = DEFAULT_WEIGHTS_PATH) -> Config:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return Config(
        weights={k: float(v) for k, v in data["weights"].items()},
        green_min=float(data["bands"]["green_min"]),
        yellow_min=float(data["bands"]["yellow_min"]),
        name=data.get("name", Path(path).stem),
    ).validate()


def normalize(signal: Signal, value: float) -> float:
    x = (value - signal.lo) / (signal.hi - signal.lo)
    x = max(0.0, min(1.0, x))
    return x if signal.higher_is_better else 1.0 - x


@dataclass(frozen=True)
class ScoredAccount:
    account: Account
    score: float
    band: str
    contributions: dict[str, float]  # points each signal adds to the 0-100 score
    max_points: dict[str, float]  # points each signal could add at its best


def band_for(score: float, cfg: Config) -> str:
    if score >= cfg.green_min:
        return "Green"
    if score >= cfg.yellow_min:
        return "Yellow"
    return "Red"


def score_account(account: Account, cfg: Config) -> ScoredAccount:
    total_w = sum(cfg.weights.values())
    contributions, max_points = {}, {}
    for s in SIGNALS:
        share = cfg.weights[s.key] / total_w
        max_points[s.key] = 100.0 * share
        contributions[s.key] = 100.0 * share * normalize(s, getattr(account, s.key))
    score = sum(contributions.values())
    return ScoredAccount(account, score, band_for(score, cfg), contributions, max_points)


def score_accounts(accounts: list[Account], cfg: Config) -> list[ScoredAccount]:
    return [score_account(a, cfg) for a in accounts]


def explain(scored: ScoredAccount) -> str:
    """Plain-text breakdown, biggest point gaps first."""
    a = scored.account
    lines = [f"{a.account_id} {a.name} ({a.segment}): score {scored.score:.1f} -> {scored.band}"]
    by_gap = sorted(SIGNALS, key=lambda s: scored.contributions[s.key] - scored.max_points[s.key])
    for s in by_gap:
        got, best = scored.contributions[s.key], scored.max_points[s.key]
        lines.append(
            f"  {s.label:<28} value {getattr(a, s.key):>7}  {got:5.1f} / {best:4.1f} pts"
            f"  (gap {best - got:4.1f})"
        )
    return "\n".join(lines)
