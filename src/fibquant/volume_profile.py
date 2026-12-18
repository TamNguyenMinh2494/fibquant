# Volume profile concept (volume spread across price rows, Value Area expansion
# from POC) adapted from LuxAlgo "Volume Profile with Node Detection"
# (c) LuxAlgo, CC BY-NC-SA 4.0. Source: https://www.tradingview.com/script/
# This file is distributed under CC BY-NC-SA 4.0. See LICENSE.

from __future__ import annotations

import numpy as np


def compute_profile(
    high: np.ndarray,
    low: np.ndarray,
    volume: np.ndarray,
    rows: int,
    value_area_pct: float,
):
    """Return (poc, vah, val, volumes) or None if the window has no price range.

    Each bar's volume is spread evenly across the price rows it touches.
    Value Area expands from the POC toward the side with more volume.
    This is a simplified, bar-based approximation, not a tick- or LTF-based profile.
    """
    hi = float(np.max(high))
    lo = float(np.min(low))
    step = (hi - lo) / rows
    if not step > 0:
        return None

    vols = np.zeros(rows)
    for bh, bl, bv in zip(high, low, volume):
        bv = 1.0 if np.isnan(bv) else float(bv)
        s = max(int(np.floor((bl - lo) / step)), 0)
        e = min(int(np.floor((bh - lo) / step)), rows - 1)
        span = max(e - s + 1, 1)
        vols[s : e + 1] += bv / span

    poc = int(np.argmax(vols))
    target = vols.sum() * value_area_pct
    acc = vols[poc]
    hi_i = lo_i = poc
    while acc < target and (hi_i < rows - 1 or lo_i > 0):
        v_up = vols[hi_i + 1] if hi_i < rows - 1 else 0.0
        v_dn = vols[lo_i - 1] if lo_i > 0 else 0.0
        if v_up == 0.0 and v_dn == 0.0:
            break
        if v_up >= v_dn:
            hi_i += 1
            acc += v_up
        else:
            lo_i -= 1
            acc += v_dn

    poc_px = lo + (poc + 0.5) * step
    vah = lo + (hi_i + 1.0) * step
    val = lo + lo_i * step
    return poc_px, vah, val, vols
