from healthlab.cli import main


def test_cli_end_to_end(tmp_path, capsys):
    data = tmp_path / "accounts.csv"
    assert main(["generate", "--n", "120", "--out", str(data)]) == 0
    assert data.is_file()
    out_csv = tmp_path / "scores.csv"
    assert main(["score", "--data", str(data), "--out", str(out_csv)]) == 0
    assert len(out_csv.read_text(encoding="utf-8").splitlines()) == 121
    assert main(["score", "--data", str(data), "--explain", "ACCT-0001"]) == 0
    assert main(["score", "--data", str(data), "--explain", "NOPE"]) == 1
    assert main(["backtest", "--data", str(data)]) == 0
    assert "AUC" in capsys.readouterr().out
    page = tmp_path / "site" / "index.html"
    assert main(["demo", "--out", str(page)]) == 0
    assert page.is_file()
