"""Command line: python -m healthlab generate|score|backtest|demo"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from .backtest import backtest, compare
from .demo import write_demo
from .generate import DEFAULT_N, DEFAULT_SEED, generate_accounts, read_csv, write_csv
from .score import DEFAULT_WEIGHTS_PATH, SIGNAL_KEYS, explain, load_config, score_accounts

DEFAULT_DATA = Path("data") / "accounts.csv"


def _load_accounts(path: Path, seed: int):
    if path.is_file():
        return read_csv(path)
    print(f"(no {path.as_posix()} yet: generating {DEFAULT_N} accounts in memory, seed {seed})")
    return generate_accounts(DEFAULT_N, seed)


def cmd_generate(args) -> int:
    path = write_csv(generate_accounts(args.n, args.seed), args.out)
    print(f"wrote {args.n} synthetic accounts to {path.as_posix()} (seed {args.seed})")
    return 0


def cmd_score(args) -> int:
    cfg = load_config(args.weights)
    scored = score_accounts(_load_accounts(args.data, args.seed), cfg)
    if args.explain:
        match = [s for s in scored if s.account.account_id == args.explain]
        if not match:
            print(f"no account {args.explain}")
            return 1
        print(explain(match[0]))
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["account_id", "name", "score", "band", *[f"pts_{k}" for k in SIGNAL_KEYS]])
        for s in sorted(scored, key=lambda s: s.score):
            w.writerow([s.account.account_id, s.account.name, f"{s.score:.2f}", s.band,
                        *[f"{s.contributions[k]:.2f}" for k in SIGNAL_KEYS]])
    counts = {b: sum(1 for s in scored if s.band == b) for b in ("Green", "Yellow", "Red")}
    print(f"scored {len(scored)} accounts with '{cfg.name}' weights -> {args.out.as_posix()}")
    print("  " + ", ".join(f"{b}: {n}" for b, n in counts.items()))
    print("  lowest score: " + explain(min(scored, key=lambda s: s.score)).splitlines()[0])
    return 0


def cmd_backtest(args) -> int:
    accounts = _load_accounts(args.data, args.seed)
    cfg = load_config(args.weights)
    if args.compare:
        print(compare(accounts, cfg, load_config(args.compare), top_n=args.top_n))
    else:
        print(backtest(accounts, cfg, top_n=args.top_n).summary())
    return 0


def cmd_demo(args) -> int:
    out = write_demo(args.out, seed=args.seed)
    print(f"wrote {out.as_posix()}; open it in any browser (no server needed)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="healthlab", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="write synthetic accounts to CSV")
    g.add_argument("--n", type=int, default=DEFAULT_N)
    g.add_argument("--seed", type=int, default=DEFAULT_SEED)
    g.add_argument("--out", type=Path, default=DEFAULT_DATA)
    g.set_defaults(func=cmd_generate)

    for name, func, helptext in (("score", cmd_score, "score accounts and write a CSV"),
                                 ("backtest", cmd_backtest, "backtest scores against renewals")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--data", type=Path, default=DEFAULT_DATA)
        s.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS_PATH)
        s.add_argument("--seed", type=int, default=DEFAULT_SEED)
        s.set_defaults(func=func)
    sub.choices["score"].add_argument("--out", type=Path, default=Path("out") / "scores.csv")
    sub.choices["score"].add_argument("--explain", metavar="ACCOUNT_ID")
    sub.choices["backtest"].add_argument("--compare", type=Path, metavar="WEIGHTS_JSON")
    sub.choices["backtest"].add_argument("--top-n", type=int, default=50)

    d = sub.add_parser("demo", help="build the static demo page")
    d.add_argument("--out", type=Path, default=Path("docs") / "index.html")
    d.add_argument("--seed", type=int, default=DEFAULT_SEED)
    d.set_defaults(func=cmd_demo)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
