"""Higher-timeframe market structure, mapped to base bars without lookahead."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .indicators import pivot_high, pivot_low


def htf_structure(base: pd.DataFrame, tf: str, piv_len: int) -> tuple[list, list]:
    """Return (struct_up, struct_down) lists aligned with base bars.

    A higher-timeframe bar contributes to structure only after it has closed, i.e.
    for base bars whose open time is at or after that HTF bar's close time.
    """
    htf = (
        base.resample(tf, label="left", closed="left")
        .agg(
            open=("open", "first"),
            high=("high", "max"),
            low=("low", "min"),
            close=("close", "last"),
            volume=("volume", "sum"),
        )
        .dropna(subset=["open"])
    )

    ph = pivot_high(htf["high"], piv_len).to_numpy(float)
    pl = pivot_low(htf["low"], piv_len).to_numpy(float)

    up = np.zeros(len(htf), dtype=bool)
    dn = np.zeros(len(htf), dtype=bool)
    hi1 = hi0 = lo1 = lo0 = math.nan
    for k in range(len(htf)):
        if not math.isnan(ph[k]):
            hi0, hi1 = hi1, ph[k]
        if not math.isnan(pl[k]):
            lo0, lo1 = lo1, pl[k]
        if not any(math.isnan(x) for x in (hi0, hi1, lo0, lo1)):
            up[k] = hi1 > hi0 and lo1 > lo0
            dn[k] = hi1 < hi0 and lo1 < lo0

    avail = pd.DataFrame(
        {"t": htf.index + pd.Timedelta(tf), "up": up, "dn": dn}
    ).sort_values("t")
    base_t = pd.DataFrame({"t": base.index})
    merged = pd.merge_asof(
        base_t, avail, on="t", direction="backward", allow_exact_matches=True
    )
    merged["up"] = merged["up"].astype("boolean").fillna(False).astype(bool)
    merged["dn"] = merged["dn"].astype("boolean").fillna(False).astype(bool)
    up_out = merged["up"].tolist()
    dn_out = merged["dn"].tolist()
    return up_out, dn_out
