"""Sideways / chop filter: ADX hysteresis, EMA cross count, EMA slope."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import RegimeConfig
from .indicators import dmi_adx, ema


def regime_frame(df: pd.DataFrame, cfg: RegimeConfig, atr_s: pd.Series) -> pd.DataFrame:
    close = df["close"]
    ema_s = ema(close, cfg.ema_len)
    _, _, adx = dmi_adx(df, cfg.adx_len)

    trend = np.zeros(len(df), dtype=bool)
    on = False
    for i, a in enumerate(adx.tolist()):
        on = (a >= cfg.adx_exit) if on else (a >= cfg.adx_enter)
        trend[i] = on
    trend_s = pd.Series(trend, index=df.index)

    prev_c = close.shift(1)
    prev_e = ema_s.shift(1)
    cross = ((close > ema_s) & (prev_c <= prev_e)) | (
        (close < ema_s) & (prev_c >= prev_e)
    )
    cross_count = cross.astype(float).rolling(cfg.chop_len).sum()

    slope = (ema_s - ema_s.shift(cfg.slope_len)) / (atr_s * cfg.slope_len)
    slope = slope.where(atr_s > 0, 0.0)

    is_chop = (cross_count >= cfg.chop_max_cross).fillna(False)
    is_flat = (slope.abs() < cfg.slope_min).fillna(False)

    bad = is_chop.copy()
    if cfg.use_flat_gate:
        bad |= is_flat
    if cfg.use_adx_gate:
        bad |= ~trend_s
    if not cfg.enabled:
        bad[:] = False

    return pd.DataFrame(
        {
            "trend_on": trend_s,
            "cross_count": cross_count,
            "is_chop": is_chop,
            "is_flat": is_flat,
            "regime_bad": bad,
        },
        index=df.index,
    )
