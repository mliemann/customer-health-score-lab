"""Backtest a health score against actual renewal outcomes.

The question a score has to answer before anyone trusts it: do accounts it
calls risky actually churn more often? Metrics:

- AUC: probability a random churned account scores lower than a random renewed one.
  0.5 is a coin flip, 1.0 is perfect ranking.
- Churn rate by band: Red should churn far more than Green.
- Precision and lift at top-N: of the N lowest-scoring accounts, how many churned,
  compared with the base churn rate.
- Calibration table: churn rate per score decile.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .score import BANDS, Config, ScoredAccount, score_accounts


def auc(scores: list[float], positives: list[int]) -> float:
    """ROC AUC via the rank-sum (Mann-Whitney U) formula, ties averaged.

    ``positives[i]`` is 1 for the class that should get HIGHER ``scores[i]``.
    """
    if len(scores) != len(positives):
        raise ValueError("scores and labels differ in length")
    n_pos = sum(1 for p in positives if p)
    n_neg = len(positives) - n_pos
    if n_pos == 0 or n_neg == 0:
        raise ValueError("AUC needs both classes")
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    ranks = [0.0] * len(scores)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        avg_rank = (i + j) / 2 + 1  # 1-based
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    rank_sum = sum(r for r, p in zip(ranks, positives, strict=True) if p)
    return (rank_sum - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)


@dataclass
class BandRow:
    band: str
    accounts: int
    churned: int

    @property
    def churn_rate(self) -> float:
        return self.churned / self.accounts if self.accounts else 0.0


@dataclass
class CalibrationRow:
    bucket: int
    score_min: float
    score_max: float
    accounts: int
    churn_rate: float


@dataclass
class BacktestResult:
    config_name: str
    accounts: int
    base_churn_rate: float
    auc: float
    top_n: int
    precision_at_n: float
    lift_at_n: float
    bands: list[BandRow] = field(default_factory=list)
    calibration: list[CalibrationRow] = field(default_factory=list)

    def summary(self) -> str:
        lines = [
            f"Weights: {self.config_name}  ({self.accounts} accounts, "
            f"base churn {self.base_churn_rate:.1%})",
            f"  AUC (score ranks churners lower): {self.auc:.3f}",
            f"  Lowest {self.top_n} scores: {self.precision_at_n:.1%} churned "
            f"(lift {self.lift_at_n:.2f}x)",
            "  Band        accounts  churned  churn rate",
        ]
        for b in self.bands:
            lines.append(f"  {b.band:<10} {b.accounts:>9} {b.churned:>8}  {b.churn_rate:>9.1%}")
        lines.append("  Calibration (score deciles, low to high):")
        for c in self.calibration:
            lines.append(
                f"    {c.score_min:5.1f}-{c.score_max:5.1f}  n={c.accounts:<4} "
                f"churn {c.churn_rate:6.1%}"
            )
        return "\n".join(lines)


def backtest_scored(
    scored: list[ScoredAccount], config_name: str = "custom", top_n: int = 50, buckets: int = 10
) -> BacktestResult:
    if not scored:
        raise ValueError("no accounts to backtest")
    top_n = max(1, min(top_n, len(scored)))
    churned = [1 - s.account.renewed for s in scored]
    scores = [s.score for s in scored]
    base = sum(churned) / len(churned)
    # Churners should have LOW scores, so rank by risk = -score.
    area = auc([-x for x in scores], churned)

    # Stable tie-break by account id so results do not depend on input order.
    ordered = sorted(scored, key=lambda s: (s.score, s.account.account_id))
    top = ordered[:top_n]
    precision = sum(1 - s.account.renewed for s in top) / top_n
    lift = precision / base if base else 0.0

    bands = []
    for band in BANDS:
        members = [s for s in scored if s.band == band]
        bands.append(BandRow(band, len(members), sum(1 - s.account.renewed for s in members)))

    calibration = []
    n = len(ordered)
    for b in range(buckets):
        chunk = ordered[b * n // buckets : (b + 1) * n // buckets]
        if not chunk:
            continue
        calibration.append(
            CalibrationRow(
                bucket=b + 1,
                score_min=chunk[0].score,
                score_max=chunk[-1].score,
                accounts=len(chunk),
                churn_rate=sum(1 - s.account.renewed for s in chunk) / len(chunk),
            )
        )
    return BacktestResult(config_name, n, base, area, top_n, precision, lift, bands, calibration)


def backtest(accounts, cfg: Config, top_n: int = 50) -> BacktestResult:
    return backtest_scored(score_accounts(accounts, cfg), cfg.name, top_n=top_n)


def compare(accounts, cfg_a: Config, cfg_b: Config, top_n: int = 50) -> str:
    a, b = backtest(accounts, cfg_a, top_n), backtest(accounts, cfg_b, top_n)
    better = a if a.auc >= b.auc else b
    return "\n\n".join(
        [
            a.summary(),
            b.summary(),
            f"Comparison: AUC {a.config_name} {a.auc:.3f} vs {b.config_name} {b.auc:.3f}; "
            f"lift@{top_n} {a.lift_at_n:.2f}x vs {b.lift_at_n:.2f}x. "
            f"'{better.config_name}' ranks risk better on this backtest. A human still reviews "
            "thresholds before any weights go live.",
        ]
    )
