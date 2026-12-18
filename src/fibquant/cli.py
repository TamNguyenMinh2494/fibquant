"""Command-line interface: `fibquant backtest ...` and `fibquant funnel ...`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .backtest import Backtester
from .config import load_config
from .data import load_ohlcv
from .metrics import summarize
from .signals import compute_signals


def _prepare(args):
    cfg = load_config(args.config)
    df = load_ohlcv(args.data)
    if args.start:
        df = df.loc[args.start :]
    if args.end:
        df = df.loc[: args.end]
    if df.empty:
        raise SystemExit("No bars left after date filtering.")
    return cfg, df


def cmd_backtest(args) -> None:
    cfg, df = _prepare(args)
    sig = compute_signals(df, cfg)
    trades, groups = Backtester(cfg).run(df, sig)
    summary = summarize(trades, cfg.risk.initial_capital)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    trades.to_csv(out / "trades.csv", index=False)
    groups.to_csv(out / "groups.csv", index=False)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("Funnel:", sig.attrs.get("funnel", {}))
    print(json.dumps(summary, indent=2))
    print(f"Wrote results to {out.resolve()}")


def cmd_funnel(args) -> None:
    cfg, df = _prepare(args)
    sig = compute_signals(df, cfg)
    print("Bars:", len(df))
    for key, val in sorted(sig.attrs.get("funnel", {}).items()):
        print(f"{key}: {val}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fibquant", description="Fibquant toolkit")
    sub = p.add_subparsers(dest="cmd", required=True)

    for name, fn, help_text in (
        ("backtest", cmd_backtest, "Run a backtest and write results."),
        ("funnel", cmd_funnel, "Print filter funnel counts only."),
    ):
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("--data", required=True, help="Path to OHLCV CSV.")
        sp.add_argument("--config", default="config/default.yaml")
        sp.add_argument(
            "--start", default=None, help="Inclusive start, e.g. 2023-01-01"
        )
        sp.add_argument("--end", default=None, help="Inclusive end, e.g. 2024-12-31")
        if name == "backtest":
            sp.add_argument("--out", default="results", help="Output directory.")
        sp.set_defaults(func=fn)
    return p


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
