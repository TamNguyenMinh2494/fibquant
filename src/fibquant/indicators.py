"""Causal technical indicators. Every value at bar i depends only on bars 0..i.

Note: pandas ewm seeds differently from TradingView's ta.ema (which seeds with SMA),
so the first few hundred values will differ slightly. Steady-state values are close.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def ema(x: pd.Series, n: int) -> pd.Series:
    return x.ewm(span=n, adjust=False).mean()


def rma(x: pd.Series, n: int) -> pd.Series:
    """Wilder smoothing, as used by ta.rsi, ta.atr and ta.dmi."""
    return x.ewm(alpha=1.0 / n, adjust=False).mean()


def true_range(df: pd.DataFrame) -> pd.Series:
    prev_close = df["close"].shift(1)
    ranges = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    )
    return ranges.max(axis=1)


def atr(df: pd.DataFrame, n: int) -> pd.Series:
    return rma(true_range(df), n)


def rsi(close: pd.Series, n: int) -> pd.Series:
    delta = close.diff()
    up = rma(delta.clip(lower=0.0), n)
    down = rma((-delta).clip(lower=0.0), n)
    return 100.0 - 100.0 / (1.0 + up / down)


def dmi_adx(df: pd.DataFrame, n: int) -> tuple[pd.Series, pd.Series, pd.Series]:
    up = df["high"].diff()
    down = -df["low"].diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=df.index)
    tr_s = rma(true_range(df), n)
    plus_di = 100.0 * rma(plus_dm, n) / tr_s
    minus_di = 100.0 * rma(minus_dm, n) / tr_s
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    return plus_di, minus_di, rma(dx, n)


def pivot_high(high: pd.Series, n: int) -> pd.Series:
    """Pivot high, placed on the bar where it becomes confirmed (n bars after the pivot).

    Equivalent to ta.pivothigh(high, n, n): no value is available before confirmation.
    """
    window_max = high.rolling(2 * n + 1, center=True).max()
    is_pivot = high == window_max
    return high.where(is_pivot).shift(n)


def pivot_low(low: pd.Series, n: int) -> pd.Series:
    window_min = low.rolling(2 * n + 1, center=True).min()
    is_pivot = low == window_min
    return low.where(is_pivot).shift(n)
