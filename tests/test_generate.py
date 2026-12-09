from healthlab.generate import FIELDS, generate_accounts, read_csv, write_csv


def test_deterministic_for_seed():
    assert generate_accounts(50, seed=42) == generate_accounts(50, seed=42)
    assert generate_accounts(50, seed=42) != generate_accounts(50, seed=7)


def test_default_shape_and_ranges():
    accounts = generate_accounts()
    assert len(accounts) == 500
    assert len({a.account_id for a in accounts}) == 500
    for a in accounts:
        assert -0.5 <= a.usage_trend <= 0.5
        assert 0 <= a.seat_utilization <= 1
        assert 0 <= a.high_sev_share <= 1
        assert 0 <= a.survey_score <= 10
        assert 0 <= a.onboarding_completion <= 1
        assert a.exec_sponsor in (0, 1)
        assert a.renewed in (0, 1)
        assert 15 <= a.days_to_renewal <= 365
        assert a.name.endswith(a.account_id[-3:])  # numbered, obviously synthetic


def test_churn_rate_is_plausible():
    accounts = generate_accounts()
    churn = sum(1 - a.renewed for a in accounts) / len(accounts)
    assert 0.10 < churn < 0.30


def test_csv_round_trip(tmp_path):
    accounts = generate_accounts(25)
    path = write_csv(accounts, tmp_path / "sub" / "accounts.csv")
    assert path.read_text(encoding="utf-8").splitlines()[0] == ",".join(FIELDS)
    assert read_csv(path) == accounts


def test_signals_are_coherent_like_a_real_book():
    from statistics import mean

    accounts = generate_accounts()
    churned = [a for a in accounts if not a.renewed]
    renewed = [a for a in accounts if a.renewed]
    for a in accounts:
        tickets_90d = a.tickets_per_month * 3
        if tickets_90d == 0:
            assert a.high_sev_share == 0
        else:  # a whole number of high-severity tickets
            count = a.high_sev_share * tickets_90d
            assert abs(count - round(count)) < 0.01
    # every signal points the believable way on average
    assert mean(a.usage_trend for a in churned) < mean(a.usage_trend for a in renewed)
    assert mean(a.seat_utilization for a in churned) < mean(a.seat_utilization for a in renewed)
    assert mean(a.tickets_per_month for a in churned) > mean(a.tickets_per_month for a in renewed)
    assert mean(a.high_sev_share for a in churned) > mean(a.high_sev_share for a in renewed)
    assert mean(a.survey_score for a in churned) < mean(a.survey_score for a in renewed)
    assert mean(a.onboarding_completion for a in churned) < mean(
        a.onboarding_completion for a in renewed
    )
    assert mean(a.exec_sponsor for a in churned) < mean(a.exec_sponsor for a in renewed)

    def churn(seg):
        members = [a for a in accounts if a.segment == seg]
        return mean(1 - a.renewed for a in members)

    assert churn("SMB") > churn("Mid-Market") > churn("Enterprise")
