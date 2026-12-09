"""Synthetic account generator.

Every account gets a hidden latent risk ``z`` (standard normal). The observable
signals are noisy functions of ``z`` and the renewal outcome is drawn from it
too, so a good health score should rank churners first - but no signal is a
perfect proxy, and the survey signal is deliberately only weakly related to
risk (a common real-world trap: the loudest signal is not the most predictive).

Nothing here is copied from real data. Same seed, same accounts, on any OS.
"""

from __future__ import annotations

import csv
import math
import random
from dataclasses import asdict, dataclass, fields
from pathlib import Path

DEFAULT_SEED = 42
DEFAULT_N = 500

# Account names are coined from invented syllables so they cannot match a real company:
# no dictionary words, places or surnames. The list sizes (16 and 12) are fixed because the
# generator draws one choice from each per account; changing them would change every
# later random draw and therefore the whole dataset.
NAME_PREFIXES = [
    "Vel", "Quin", "Zar", "Bry", "Ost", "Kel", "Dra", "Yev",
    "Tor", "Lum", "Fen", "Cav", "Mir", "Pel", "Sor", "Ix",
]
NAME_SUFFIXES = [
    "mora", "taro", "vex", "dris", "lune", "vani", "zeth", "quor", "bant", "rion", "sela", "dova",
]
# Larger customers are more likely to have an engaged executive sponsor and churn less
# often; small customers churn more. (sponsor log-odds shift, churn log-odds shift)
_SEGMENT_BIAS = {"SMB": (-0.4, 0.35), "Mid-Market": (0.2, 0.0), "Enterprise": (0.8, -0.6)}
_SEGMENTS = [("SMB", 0.5, 5, 40), ("Mid-Market", 0.35, 40, 250), ("Enterprise", 0.15, 250, 2000)]


@dataclass(frozen=True)
class Account:
    account_id: str
    name: str
    segment: str
    seats: int
    usage_trend: float  # change in weekly active usage over 90 days, -0.5..0.5
    seat_utilization: float  # active seats / purchased seats, 0..1
    tickets_per_month: float  # support tickets per month
    high_sev_share: float  # share of the last 90 days' tickets that were high severity
    survey_score: float  # average 0-10 "how likely to recommend" style survey
    onboarding_completion: float  # share of onboarding milestones done, 0..1
    exec_sponsor: int  # 1 if an executive sponsor engaged in the last quarter
    days_to_renewal: int
    renewed: int  # outcome: 1 renewed, 0 churned


FIELDS = [f.name for f in fields(Account)]


def _logistic(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _poisson(rng: random.Random, lam: float) -> int:
    # Knuth's method; fine for the small rates used here.
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def generate_accounts(n: int = DEFAULT_N, seed: int = DEFAULT_SEED) -> list[Account]:
    """Return ``n`` synthetic accounts. Deterministic for a given seed."""
    if n <= 0:
        raise ValueError("n must be positive")
    rng = random.Random(seed)
    accounts = []
    for i in range(1, n + 1):
        z = rng.gauss(0.0, 1.0)  # hidden latent risk: higher = more likely to churn

        r, acc = rng.random(), 0.0
        segment = _SEGMENTS[-1]
        for candidate in _SEGMENTS:
            acc += candidate[1]
            if r <= acc:
                segment = candidate
                break
        seg_name, _, lo, hi = segment
        seats = rng.randint(lo, hi)

        usage_trend = _clamp(0.03 - 0.12 * z + rng.gauss(0, 0.10), -0.5, 0.5)
        seat_util = _clamp(_logistic(0.9 - 0.8 * z + rng.gauss(0, 0.7)), 0.0, 1.0)
        tickets = _poisson(rng, math.exp(0.7 + 0.30 * z + rng.gauss(0, 0.3)))
        high_sev = _clamp(_logistic(-1.6 + 0.6 * z + rng.gauss(0, 0.8)), 0.0, 1.0)
        # Share of the last 90 days' tickets (about 3 months' worth) that were high
        # severity, as a whole number of tickets, so 1 ticket a month gives 0, 1/3, 2/3 or 1.
        tickets_90d = tickets * 3
        high_sev = round(high_sev * tickets_90d) / tickets_90d if tickets_90d else 0.0
        survey = _clamp(7.2 - 0.55 * z + rng.gauss(0, 1.5), 0.0, 10.0)  # weak signal
        onboarding = _clamp(_logistic(1.3 - 0.6 * z + rng.gauss(0, 0.9)), 0.0, 1.0)
        sponsor_bias, churn_bias = _SEGMENT_BIAS[seg_name]
        exec_sponsor = 1 if rng.random() < _logistic(0.2 + sponsor_bias - 0.8 * z) else 0
        days_to_renewal = rng.randint(15, 365)
        churn_p = _logistic(-2.0 + churn_bias + 1.4 * z + rng.gauss(0, 0.5))
        renewed = 0 if rng.random() < churn_p else 1

        accounts.append(
            Account(
                account_id=f"ACCT-{i:04d}",
                name=f"{rng.choice(NAME_PREFIXES)}{rng.choice(NAME_SUFFIXES)} {i:03d}",
                segment=seg_name,
                seats=seats,
                usage_trend=round(usage_trend, 3),
                seat_utilization=round(seat_util, 3),
                tickets_per_month=float(tickets),
                high_sev_share=round(high_sev, 3),
                survey_score=round(survey, 1),
                onboarding_completion=round(onboarding, 3),
                exec_sponsor=exec_sponsor,
                days_to_renewal=days_to_renewal,
                renewed=renewed,
            )
        )
    return accounts


def write_csv(accounts: list[Account], path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for a in accounts:
            writer.writerow(asdict(a))
    return path


_INT_FIELDS = {"seats", "exec_sponsor", "days_to_renewal", "renewed"}
_STR_FIELDS = {"account_id", "name", "segment"}


def read_csv(path: Path) -> list[Account]:
    with Path(path).open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for row in rows:
        kwargs = {}
        for name in FIELDS:
            raw = row[name]
            if name in _STR_FIELDS:
                kwargs[name] = raw
            elif name in _INT_FIELDS:
                kwargs[name] = int(raw)
            else:
                kwargs[name] = float(raw)
        out.append(Account(**kwargs))
    return out
