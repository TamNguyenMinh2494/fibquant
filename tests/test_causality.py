"""Causality check: signals on a truncated series must match the full series
for every bar that exists in both. Any mismatch means lookahead."""

import numpy as np
import pandas as pd
import pytest

from fibquant.config import Config
from fibquant.signals import compute_signals

COMPARE_COLS = [
    "atr",
    "poc",
    "vah",
    "val",
    "l_e1",
    "l_e2",
    "l_sl",
    "l_tp1",
    "l_tp2",
    "s_e1",
    "s_e2",
    "s_sl",
    "s_tp1",
    "s_tp2",
    "regime_bad",
    "struct_up",
    "struct_dn",
    "long_ok",
    "short_ok",
]


def make_ohlcv(n=900, seed=0):
    rng = np.random.default_rng(seed)
    close = 2000 + np.cumsum(rng.normal(0, 2, n))
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) + np.abs(rng.normal(0, 1, n))
    low = np.minimum(open_, close) - np.abs(rng.normal(0, 1, n))
    volume = rng.integers(100, 1000, n).astype(float)
    idx = pd.date_range("2022-01-01", periods=n, freq="1h")
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=idx,
    )


@pytest.mark.parametrize("cut", [400, 650])
def test_signals_are_causal(cut):
    cfg = Config()
    df = make_ohlcv()
    full = compute_signals(df, cfg)
    part = compute_signals(df.iloc[:cut], cfg)
    pd.testing.assert_frame_equal(
        full[COMPARE_COLS].iloc[:cut],
        part[COMPARE_COLS],
        check_dtype=False,
    )
