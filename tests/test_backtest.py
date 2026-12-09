import pytest

from healthlab.backtest import auc, backtest, compare
from healthlab.generate import generate_accounts
from healthlab.score import NAIVE_WEIGHTS_PATH, load_config


def test_auc_known_values():
    assert auc([1, 2, 3, 4], [0, 0, 1, 1]) == 1.0
    assert auc([1, 2, 3, 4], [1, 1, 0, 0]) == 0.0
    assert auc([1, 1, 1, 1], [0, 1, 0, 1]) == 0.5  # all ties
    assert auc([1, 2, 2, 3], [0, 1, 0, 1]) == pytest.approx(0.875)


def test_auc_matches_pairwise_definition():
    import random

    rng = random.Random(1)
    scores = [rng.randint(0, 20) for _ in range(60)]
    labels = [rng.randint(0, 1) for _ in range(60)]
    pos = [s for s, y in zip(scores, labels, strict=True) if y]
    neg = [s for s, y in zip(scores, labels, strict=True) if not y]
    pairs = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    assert auc(scores, labels) == pytest.approx(pairs / (len(pos) * len(neg)))


def test_auc_needs_both_classes():
    with pytest.raises(ValueError):
        auc([1, 2], [1, 1])


@pytest.fixture(scope="module")
def accounts():
    return generate_accounts()


def test_default_weights_beat_coin_flip_and_order_bands(accounts):
    r = backtest(accounts, load_config())
    assert r.auc > 0.70
    assert r.lift_at_n > 1.5
    rates = {b.band: b.churn_rate for b in r.bands}
    assert rates["Red"] > rates["Yellow"] > rates["Green"]
    assert sum(b.accounts for b in r.bands) == len(accounts)
    assert sum(c.accounts for c in r.calibration) == len(accounts)
    # lowest decile churns more than highest decile
    assert r.calibration[0].churn_rate > r.calibration[-1].churn_rate


def test_default_beats_naive_on_this_seed(accounts):
    default = backtest(accounts, load_config())
    naive = backtest(accounts, load_config(NAIVE_WEIGHTS_PATH))
    assert default.auc > naive.auc


def test_backtest_independent_of_input_order(accounts):
    a = backtest(accounts, load_config())
    b = backtest(list(reversed(accounts)), load_config())
    assert a.auc == pytest.approx(b.auc)
    assert a.precision_at_n == b.precision_at_n


def test_compare_text_mentions_both(accounts):
    text = compare(accounts, load_config(), load_config(NAIVE_WEIGHTS_PATH))
    assert "default" in text and "naive" in text and "human" in text
