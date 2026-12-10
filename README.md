# Customer Health Score Lab

Which accounts will churn, and why? This lab builds a customer health score you can defend:
explicit weights, a reason for every score, and a check against who actually renewed.
It uses made-up (synthetic) data only. Shows the method, not real company or customer figures.

**What you're looking at.** 500 made-up customer accounts, each scored from 0 to 100 and put
in a Green, Yellow or Red band, with the points each signal added. An interactive page lets you
change the weights and cut-offs and see the results update.

**Why it matters.** Health scores are everywhere in customer success, and they are often
opaque: weights picked in a workshop, a color nobody can explain, and no check that Red
accounts actually leave more often than Green ones. A score never tested against renewals is
an opinion with a traffic light on it.

**What it solves.** It tests the score against renewals before anyone acts on it. Key result:
of the 50 lowest-scored accounts, 24 did not renew (48%), 2.42 times the average rate of 19.8%. Red accounts
left at 43.5%, Green at 7.8%.

**Live demo:** <https://mliemann.github.io/customer-health-score-lab/> (goes live once the
public copy of this repo is published; until then, open `docs/index.html` locally).

![Demo with default weights](docs/screenshots/demo-default.png)

## What it does

In short: the lab makes up accounts, scores them, then checks the scores against who renewed.

| Step | Module | What you get |
|---|---|---|
| Generate | `healthlab/generate.py` | 500 synthetic accounts (seed 42) with usage trend, seat utilization, ticket volume and severity, survey score, onboarding completion, exec sponsor engagement, days to renewal, and a renewed/churned outcome driven by a hidden latent risk |
| Score | `healthlab/score.py` | 0-100 score from weights in [`weights.json`](healthlab/weights.json), Green/Yellow/Red bands with configurable thresholds, and the points each signal contributed |
| Backtest | `healthlab/backtest.py` | AUC, churn rate by band, precision and lift in the lowest-N scores, a calibration table by score decile, and a side-by-side comparison of two weight sets |
| Demo | `healthlab/demo.py` | A single static page ([`docs/index.html`](docs/index.html)) with weight and threshold sliders that recompute scores, bands and backtest metrics in the browser |

The synthetic book behaves like a real one: about 20% of accounts churn, small
customers churn more often than enterprise ones (24% vs 10%), larger customers more
often have an engaged executive sponsor, and every signal leans the believable way
(churned accounts have falling usage, lower seat utilization, more and more severe
tickets, and slightly lower survey scores). A test keeps it that way.

On the default seed the behavior-led default weights reach **AUC 0.750** and the
lowest 50 scores hold **2.42x** the base churn rate (48% vs 19.8%). Red accounts churn
at 43.5%, Green at 7.8%. A "naive" survey-led weight set scores AUC 0.709 and 1.92x
lift on the same accounts, which is the point of backtesting before trusting.

## How to run

Needs Python 3.11 or newer and nothing else to run the lab (no third-party packages).

```bash
python -m healthlab generate          # writes data/accounts.csv (gitignored)
python -m healthlab score --explain ACCT-0007
python -m healthlab backtest --compare healthlab/weights_naive.json
python -m healthlab demo              # writes docs/index.html, open it in any browser
```

On Windows use `py` instead of `python` if `python` is not on your PATH; on macOS and
Linux you may need `python3`.

### Development and checks

For developers: how to set up and run the tests and checks.

```bash
python -m venv .venv
# Windows:        .venv\Scripts\activate
# macOS / Linux:  source .venv/bin/activate
python -m pip install pytest ruff
python tools/install_git_hooks.py     # pre-commit privacy scan
python scripts/check.py               # ruff + pytest + privacy scan
```

`scripts/check.py` is the single entry point and behaves the same on Windows, macOS
and Linux (`make check` is an optional wrapper). The test suite covers the generator,
scoring math, AUC against a brute-force pairwise definition, the CLI end to end,
that the committed demo page is up to date, that the browser JavaScript produces the
same AUC and bands as the Python (when Node is installed), and the privacy scanner
itself. A GitHub Actions workflow runs the checks on Ubuntu, Windows and macOS with
Python 3.11 and 3.12. In the organization working repo the jobs run on self-hosted
runners (Python from uv); in this public copy they run on GitHub-hosted runners. Pull
requests from forks never reach a self-hosted runner.

## What it shows about the method

1. **Explicit weights.** Weights live in a reviewed JSON file, not in someone's head.
   They are relative, validated (no unknown or missing signals, no negatives), and
   normalization bounds are fixed, so one account's score does not shift because
   other accounts changed.
2. **Explainable contributions.** Every score breaks down into points per signal,
   ordered by the biggest gap, so a CSM can see *why* an account is Red and what
   would move it.
3. **Backtest before trust.** A new weight set has to beat the current one on past
   renewals (AUC, lift, band separation, calibration) before it ships. The demo
   makes the cost of a plausible-looking but weaker weighting visible.
4. **Humans own the thresholds.** Band cut-offs are a business decision about where
   to spend team time. The lab shows the churn rate each band would carry; a
   person reviews and signs off.

![Naive weights compared](docs/screenshots/demo-naive.png)

The page follows the system light/dark setting and has a toggle:

![Dark mode](docs/screenshots/demo-default-dark.png)

## Data and privacy

All data is generated by `healthlab/generate.py` from a fixed seed. No data file is
committed, and no real company, customer, metric or person appears anywhere. The
repo carries a standard-library privacy scan (`tools/privacy_scan.py`) that runs as a
pre-commit hook and over the full history before each push.

## Releasing

Work happens in a private working repo; a release copy receives fast-forwards of its
`main` only after a full-history privacy scan. See [docs/releasing.md](docs/releasing.md).

## About

Built by a customer success leader who builds governed AI and analytics systems:
[marlonliemann.com](https://marlonliemann.com)

MIT licensed.
