import json

import pytest

from healthlab.generate import generate_accounts
from healthlab.score import (
    SIGNAL_KEYS,
    SIGNALS,
    Config,
    band_for,
    explain,
    load_config,
    normalize,
    score_account,
)


def cfg(**overrides):
    weights = {k: 1.0 for k in SIGNAL_KEYS}
    weights.update(overrides)
    return Config(weights, 70, 50).validate()


def test_default_weights_load_and_cover_every_signal():
    c = load_config()
    assert set(c.weights) == set(SIGNAL_KEYS)
    assert c.yellow_min < c.green_min


def test_normalize_clamps_and_flips():
    usage = next(s for s in SIGNALS if s.key == "usage_trend")
    tickets = next(s for s in SIGNALS if s.key == "tickets_per_month")
    assert normalize(usage, 1.0) == 1.0
    assert normalize(usage, -1.0) == 0.0
    assert normalize(usage, 0.0) == pytest.approx(0.5)
    assert normalize(tickets, 0) == 1.0  # fewer tickets is healthier
    assert normalize(tickets, 50) == 0.0


def test_contributions_sum_to_score_and_respect_max():
    c = load_config()
    for a in generate_accounts(100):
        s = score_account(a, c)
        assert sum(s.contributions.values()) == pytest.approx(s.score)
        assert sum(s.max_points.values()) == pytest.approx(100)
        assert 0 <= s.score <= 100
        for k in SIGNAL_KEYS:
            assert 0 <= s.contributions[k] <= s.max_points[k] + 1e-9


def test_weights_are_relative():
    a = generate_accounts(1)[0]
    one = score_account(a, cfg()).score
    ten = score_account(a, Config({k: 10.0 for k in SIGNAL_KEYS}, 70, 50)).score
    assert one == pytest.approx(ten)


def test_zero_weight_signal_has_no_effect():
    a = generate_accounts(1)[0]
    c = cfg(survey_score=0.0)
    assert score_account(a, c).contributions["survey_score"] == 0


def test_bands_use_thresholds():
    c = cfg()
    assert band_for(70, c) == "Green"
    assert band_for(69.99, c) == "Yellow"
    assert band_for(50, c) == "Yellow"
    assert band_for(49.9, c) == "Red"


@pytest.mark.parametrize(
    "weights, green, yellow",
    [
        ({**{k: 1.0 for k in SIGNAL_KEYS}, "survey_score": -1.0}, 70, 50),
        ({k: 0.0 for k in SIGNAL_KEYS}, 70, 50),
        ({k: 1.0 for k in SIGNAL_KEYS if k != "exec_sponsor"}, 70, 50),
        ({**{k: 1.0 for k in SIGNAL_KEYS}, "made_up": 1.0}, 70, 50),
        ({k: 1.0 for k in SIGNAL_KEYS}, 50, 70),
    ],
)
def test_invalid_configs_rejected(weights, green, yellow):
    with pytest.raises(ValueError):
        Config(weights, green, yellow).validate()


def test_load_config_from_file(tmp_path):
    path = tmp_path / "w.json"
    path.write_text(json.dumps({"weights": {k: 2 for k in SIGNAL_KEYS},
                                "bands": {"green_min": 80, "yellow_min": 40}}))
    c = load_config(path)
    assert c.name == "w" and c.green_min == 80


def test_explain_lists_every_signal():
    s = score_account(generate_accounts(1)[0], load_config())
    text = explain(s)
    assert s.account.account_id in text
    assert all(sig.label in text for sig in SIGNALS)
