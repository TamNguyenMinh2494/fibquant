"""Export OHLCV bars from a running MetaTrader 5 terminal to CSV (Windows only).

Requires: pip install MetaTrader5
Caveat: MT5 timestamps are broker server time, not UTC. Check your broker's
offset before comparing against UTC-based data; H4 structure alignment depends on it.
"""

from __future__ import annotations

import argparse
import datetime as dt

import MetaTrader5 as mt5
import pandas as pd

TIMEFRAMES = {
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
}


def main() -> None:
    ap = argparse.ArgumentParser(description="Export MT5 bars to CSV.")
    ap.add_argument("--symbol", required=True, help="e.g. XAUUSD")
    ap.add_argument("--timeframe", default="H1", choices=list(TIMEFRAMES))
    ap.add_argument("--start", required=True, help="YYYY-MM-DD")
    ap.add_argument("--end", default=None, help="YYYY-MM-DD (default: now)")
    ap.add_argument("--out", required=True, help="Output CSV path")
    args = ap.parse_args()

    if not mt5.initialize():
        raise SystemExit(f"MT5 initialize failed: {mt5.last_error()}")
    try:
        start = dt.datetime.fromisoformat(args.start)
        end = dt.datetime.fromisoformat(args.end) if args.end else dt.datetime.now()
        rates = mt5.copy_rates_range(
            args.symbol, TIMEFRAMES[args.timeframe], start, end
        )
        if rates is None or len(rates) == 0:
            raise SystemExit(f"No data returned: {mt5.last_error()}")

        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s")
        df = df.rename(columns={"tick_volume": "volume"})[
            ["time", "open", "high", "low", "close", "volume"]
        ]
        df.to_csv(args.out, index=False)
        print(f"Wrote {len(df)} bars to {args.out}")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
