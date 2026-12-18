# Fibquant

A swing-trading strategy for XAUUSD and BTC research, built around higher-timeframe
structure, Fibonacci pullback limit entries, RSI timing, a chop/regime filter, and
causal volume-profile context. Long and short.

> **Status: research prototype. No validated edge yet.**
> Earlier TradingView tests were on very small samples (11 trades on the most recent run).
> Do not treat any figure in this repository as evidence of profitability.
> Results must be reported out-of-sample, across multiple non-overlapping periods, with
> realistic costs.

## Contents

- [Features](#features)
- [Installation](#installation)
- [Data](#data)
- [Usage](#usage)
- [Configuration](#configuration)
- [Strategy logic](#strategy-logic)
- [Modeling assumptions](#modeling-assumptions)
- [Deviations from the original Pine script](#deviations-from-the-original-pine-script)
- [Testing](#testing)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License and attribution](#license-and-attribution)
- [Disclaimer](#disclaimer)

## Features

- **Causal by construction.** Every indicator, pivot, structure state and volume profile
  at bar *i* uses only bars 0..*i*. A test enforces this by comparing truncated and full runs.
- **Long and short.** Symmetric structure, leg, level and filter logic.
- **Two-layer limit entries** at Fibonacci levels of the current leg, with independent layer
  management, breakeven on layer 2 after TP1, and cancellation rules for unfilled layers.
- **Regime filter.** Chop detection from EMA cross count, optional ADX hysteresis and EMA slope gates.
- **Volume profile context.** POC, Value Area High and Low on a rolling window, computed causally.
- **Filter funnel diagnostics.** See exactly which condition removes setups.
- **Trade and group logs.** CSV output for every layer fill and exit, and every group outcome.

## Installation

Requires Python 3.10 or newer.

```bash
git clone https://github.com/TamNguyenMinh2494/fibquant.git fibquant
cd fibquant
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows (PowerShell)
.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
```

Optional, Windows only, for MT5 export:

```bash
pip install -e ".[mt5]"
```

## Data

The backtester reads CSV files with these columns (case-insensitive):

| Column | Required | Notes |
|---|---|---|
| `time` (or `datetime`, `date`, `timestamp`) | yes | ISO string or Unix seconds/milliseconds. Treated as UTC. |
| `open`, `high`, `low`, `close` | yes | |
| `volume` | yes | Tick volume is acceptable for FX and CFD symbols, but it is only a relative measure. |

Example:

```csv
time,open,high,low,close,volume
2023-01-02 00:00:00,1824.10,1828.55,1819.30,1826.40,15342
```

Where to get data:

- **XAUUSD:** export from MetaTrader 5 with `scripts/export_mt5.py` (Windows), or from your broker's history download. Check the broker's server-time offset.
- **BTC:** exchange OHLCV via a library such as `ccxt`. A downloader is on the roadmap.

Store files under `data/`. They are git-ignored.

## Usage

Run a backtest:

```bash
fibquant backtest --data data/XAUUSD_H1.csv --config config/default.yaml --out results/xauusd_h1
```

Restrict the date range:

```bash
fibquant backtest --data data/XAUUSD_H1.csv --start 2023-01-01 --end 2023-12-31 --out results/xauusd_2023
```

Print only the filter funnel:

```bash
fibquant funnel --data data/XAUUSD_H1.csv
```

Outputs in the `--out` directory:

- `trades.csv`: one row per layer exit (side, layer, entry and exit time and price, quantity, PnL, reason).
- `groups.csv`: one row per setup, with outcome (`TP2`, `TP1`, `SL`, `CANCELLED`, `EOD`).
- `summary.json`: totals, win rate, profit factor, average win and loss, drawdown, split by side.

Equivalent without installing the entry point:

```bash
python -m fibquant.cli backtest --data data/XAUUSD_H1.csv
```

## Configuration

All parameters live in `config/default.yaml`. Each section maps to a dataclass in
`src/fibquant/config.py`. Unknown keys are rejected, so typos fail loudly.

| Section | Controls |
|---|---|
| `structure` | Higher-timeframe pivot length and timeframe, leg pivot length, minimum ATR % |
| `fib` | Confirmation zone (near/far), layer 1 and layer 2 entry levels, risk split |
| `timing` | RSI length, lookback, oversold/overbought thresholds, minimum wick |
| `risk` | ATR, stop buffer, minimum reward/risk, TP2 extension, breakeven, expiry, cooldown, sizing |
| `regime` | EMA length, ADX gates, chop window, cross limit, slope gate |
| `volume_profile` | Window, rows, value area, update frequency, proximity, hard filter |
| `costs` | Commission (percent per side), slippage (price units) |

Guidance for common parameters:

- **`structure.structure_tf`** must be a fixed-length intraday or daily timeframe (for example `"4h"` or `"1D"`) and should be a clear multiple of the base timeframe. Weekly is not supported.
- **`volume_profile.filter_by_vp`** defaults to `false`. Enable it only after you have compared with and without it on the same out-of-sample data.
- **`costs.slippage_px`** is in price units. For gold, set it to a value that reflects your broker's typical fill quality rather than a tick count.

## Strategy logic

**Market structure (higher timeframe).** A pivot high or low is confirmed `struct_pivot_len` bars after it occurs. For longs, the last two confirmed highs and lows must be higher (HL and HH). For shorts, they must be lower (LH and LL). Higher-timeframe bars only contribute after they close.

**Leg (base timeframe).** For a long, the leg runs from the lowest confirmed low to the highest confirmed high that came after it. It is valid when its range is at least one ATR and ATR % exceeds the minimum. Shorts use the mirror construction.

**Levels.**

- Long entry 1 at `legHi - entry1 × range`, entry 2 at `legHi - entry2 × range`.
- Stop at `legLo - sl_buffer × ATR`.
- TP1 at the leg high, TP2 at `legLo + tp2_ext × range`.
- Short levels are the mirror image.

**Filter funnel (cumulative, long shown).**

1. Higher-timeframe structure is HL-HH.
2. Leg is valid.
3. Bar is bullish and closes inside the Fibonacci zone.
4. Lower wick is at least `wick_min` of the bar range.
5. RSI was at or below the oversold level within the lookback and is turning up.
6. Reward/risk to TP1 from the average entry is at least `rr_min`.
7. Regime is not chop (and passes optional flat or ADX gates).
8. Optional: entry is near POC or VAL.

**Execution.** On a valid signal with no open or pending group and past cooldown, two limit orders are placed for the two layers, sized to `risk_pct` of equity. The group ends when every layer has closed or been cancelled. Only one group is active at a time.

## Modeling assumptions

These are the simplifications the engine makes. Each one can move results, so read them before interpreting any backtest.

- **Limit fills.** A limit fills when the bar's low (long) or high (short) reaches the level. The fill price is the better of the open and the level, so gaps fill at the open. No slippage is applied to limit fills.
- **Same-bar ordering.** If a fill and an exit could both occur on one bar, the engine assumes the fill happened first and checks the stop. Take-profit is not checked on the bar a layer fills. This is conservative.
- **Stop priority.** If the stop and a take-profit are both touched on one bar, the stop wins.
- **Stops and slippage.** Stop exits incur `slippage_px` adversely. Gapped stops fill at the open.
- **Commission.** Charged on entry and exit notional, percent per side.
- **Sizing.** Based on equity from closed trades only, not mark-to-market.
- **Drawdown.** Computed from closed-trade equity, so it understates intra-trade drawdown.
- **EMA seeding.** `pandas` EWM seeds from the first value, whereas TradingView seeds EMA and RMA with an SMA. Values differ slightly during the first few hundred bars.
- **Volume profile.** A bar-level approximation: each bar's volume is spread evenly over the rows it touches. It is not a tick-level or lower-timeframe profile.
- **Session alignment.** Higher-timeframe bars are built with `resample` from the first bar in the file. For swing timeframes this may not align with broker session boundaries. Check your data's alignment.
- **No spread, swap or funding** is modeled.

## Deviations from the original Pine script

The Python version keeps the original intent but changes a few behaviors on purpose:

1. **`cancel_unfilled_on_break`** (default `true`). The Pine version stops applying pending-order cancellation once any layer fills, which can leave an unfilled layer 2 working after the structure has broken. The Python engine cancels unfilled layers on a close beyond the leg edge.
2. **Layer stop after a stop-out.** When a layer is stopped out, any unfilled layer is cancelled rather than left working.
3. **TP not checked on the fill bar.** Same as Pine's effective behavior, but stated explicitly here.

Set `cancel_unfilled_on_break: false` to match the Pine behavior more closely for comparison.

## Testing

```bash
pytest
```

- `test_indicators.py` checks pivot confirmation timing and RSI bounds.
- `test_causality.py` runs the signal engine on full and truncated data and requires identical values on the shared bars. This is the most important test. Run it after any change to the signal code.
- `test_backtest_smoke.py` runs the full engine and checks that PnL reconciles with equity.

## Roadmap

- Crypto data downloader (for example via `ccxt`) with pagination and caching.
- Walk-forward evaluation with fixed train and test windows, and a report that lists each window.
- Lower-timeframe volume profile (true volume-at-price) as an optional mode.
- Optional HVN and LVN node detection for the volume profile.
- Mark-to-market equity curve and intra-trade drawdown.
- Parameter sensitivity sweeps, reported with multiple-comparison warnings.

## Contributing

1. Open an issue before large changes, so the design can be discussed.
2. Keep signal code causal. Any new feature must pass `test_causality.py` with your new columns added to `COMPARE_COLS`.
3. Add or update tests for behavior changes.
4. Run `pytest` before opening a pull request.
5. Do not add performance claims to documentation or issues without out-of-sample data and the exact configuration used.

## License

This project is licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). See [LICENSE](LICENSE).

You may share and adapt it for non-commercial purposes, with attribution, under the same license. Commercial use, including paid signals, paid access, or invite-only groups that charge fees, is not permitted.

## Attribution

- **Volume profile** (volume distribution per price row, Value Area expansion from POC, volume peak detection): adapted from LuxAlgo's *Volume Profile with Node Detection*, (c) LuxAlgo, CC BY-NC-SA 4.0. https://www.tradingview.com/script/
- **Regime filter** (ADX hysteresis, EMA cross count, EMA slope): inspired by the author's own Pine Script work, *Quant AI Trend & Anomaly*.
- **Structure, Fibonacci pullback entries, RSI timing**: inspired by the author's own Pine Script work, *FibPB H1 Long*.

## Disclaimer

This software is provided for research and education only. It is not financial advice and
does not recommend any security or trading action. Backtests are simulations with
simplified fills and costs and do not predict future results. Trading leveraged instruments
such as gold CFDs and crypto futures carries a high risk of loss. You are solely
responsible for any decision you make.