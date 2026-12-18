import numpy as np
import pandas as pd

from fibquant.indicators import pivot_high, pivot_low, rsi


def test_pivot_high_is_confirmed_n_bars_later():
    high = pd.Series([1, 2, 5, 3, 1, 1, 1], dtype=float)
    ph = pivot_high(high, 2)
    # Pivot at index 2 (value 5) is confirmed at index 4.
    assert ph.iloc[4] == 5.0
    assert ph.drop(index=4).isna().all()


def test_pivot_low_is_confirmed_n_bars_later():
    low = pd.Series([5, 4, 1, 3, 5, 5, 5], dtype=float)
    pl = pivot_low(low, 2)
    assert pl.iloc[4] == 1.0
    assert pl.drop(index=4).isna().all()


def test_rsi_bounded():
    rng = np.random.default_rng(1)
    close = pd.Series(100 + np.cumsum(rng.normal(0, 1, 300)))
    r = rsi(close, 8).dropna()
    assert (r >= 0).all() and (r <= 100).all()
