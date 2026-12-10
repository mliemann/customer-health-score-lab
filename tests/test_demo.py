import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from healthlab.backtest import backtest
from healthlab.demo import PLACEHOLDER, TEMPLATE, build_demo_html, lab_data
from healthlab.generate import generate_accounts
from healthlab.score import NAIVE_WEIGHTS_PATH, load_config

ROOT = Path(__file__).resolve().parent.parent


def test_page_is_self_contained():
    html = build_demo_html()
    assert PLACEHOLDER not in html
    # no external scripts, styles, fonts or fetches: opens from file:// anywhere
    assert not re.search(r"<script[^>]+src=", html)
    assert not re.search(r"<link[^>]+stylesheet", html)
    assert "fetch(" not in html and "@import" not in html


def test_embedded_data_round_trips():
    html = build_demo_html()
    m = re.search(r'<script id="lab-data" type="application/json">(.*?)</script>', html, re.S)
    data = json.loads(m.group(1))
    assert data["seed"] == 42 and len(data["accounts"]) == 500
    assert set(data["presets"]) == {"default", "naive", "equal"}


def test_committed_demo_is_up_to_date():
    committed = (ROOT / "docs" / "index.html").read_bytes().decode("utf-8")
    assert committed == build_demo_html(), "run: python -m healthlab demo"


def _core_js() -> str:
    text = TEMPLATE.read_text(encoding="utf-8")
    return text[text.index("// --- core:start"): text.index("// --- core:end")]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("preset, weights_path", [("default", None), ("naive", NAIVE_WEIGHTS_PATH)])
def test_browser_math_matches_python(tmp_path, preset, weights_path):
    accounts = generate_accounts()
    data = lab_data(accounts, 42)
    script = tmp_path / "parity.js"
    script.write_text(
        f"globalThis.__LAB__ = {json.dumps(data)};\n{_core_js()}\n"
        f"const p = LAB.presets[{json.dumps(preset)}];\n"
        "state.weights = p.weights; state.green_min = p.green_min;\n"
        "state.yellow_min = p.yellow_min;\n"
        "const r = backtest(scoreAll());\n"
        "console.log(JSON.stringify({auc: r.auc, prec: r.prec, bands: r.bands.map(b => b.n)}));\n",
        encoding="utf-8",
    )
    out = subprocess.run(["node", str(script)], capture_output=True, text=True, check=True).stdout
    js = json.loads(out)
    py = backtest(accounts, load_config(weights_path) if weights_path else load_config())
    assert js["auc"] == pytest.approx(py.auc, abs=1e-9)
    assert js["prec"] == pytest.approx(py.precision_at_n)
    assert js["bands"] == [b.accounts for b in py.bands]


def test_intro_is_present_and_says_synthetic():
    html = build_demo_html()
    m = re.search(r'<section class="intro" id="intro".*?</section>', html, re.S)
    assert m, "intro section missing"
    intro = re.sub(r"\s+", " ", m.group(0))
    assert "synthetic" in intro.lower()
    assert "Try this:" in intro and "NAIVE" in intro
    assert re.search(r'data-preset="naive"[^>]*>Naive<', html)  # the button the intro points at


def test_intro_claim_holds_for_naive_preset():
    """The intro says: under NAIVE, AUC drops and the Red band catches fewer churners."""
    accounts = generate_accounts()
    default = backtest(accounts, load_config())
    naive = backtest(accounts, load_config(NAIVE_WEIGHTS_PATH))
    churners = sum(1 - a.renewed for a in accounts)
    assert naive.auc < default.auc
    assert naive.bands[2].churned < default.bands[2].churned

    intro = re.sub(r"\s+", " ", build_demo_html())
    assert "{{" not in intro, "an intro placeholder was left unfilled"
    m = re.search(
        r'catch <span id="i-naive-red">(\d+)</span> of the <span id="i-churners">(\d+)</span> '
        r'churners \(accounts that did not renew\) instead of '
        r'<span id="i-default-red">(\d+)</span>',
        intro,
    )
    assert m, "intro numbers missing"
    shown = tuple(int(x) for x in m.groups())
    assert shown == (naive.bands[2].churned, churners, default.bands[2].churned)
    assert shown == (12, 99, 54)  # seed 42: the numbers in the agreed wording


def test_plain_english_sections_and_glossary():
    html = build_demo_html()
    text = re.sub(r"\s+", " ", html)
    headings = (
        "What you're looking at", "Why it matters", "What it solves", "What the numbers mean"
    )
    for heading in headings:
        assert f">{heading}</h2>" in text, heading
    assert "Shows the method, not real company or customer figures" in text

    accounts = generate_accounts()
    default = backtest(accounts, load_config())
    m = re.search(r"Of the (\d+) lowest scores here, (\d+) did not renew: ([\d.]+) times", text)
    assert m, "plain-English result missing"
    assert int(m.group(1)) == default.top_n
    assert int(m.group(2)) / default.top_n == pytest.approx(default.precision_at_n)
    assert m.group(3) == f"{default.lift_at_n:.2f}"
    cfg = load_config()
    assert f"Green is {cfg.green_min:g} or more, Yellow is {cfg.yellow_min:g} up to" in text
