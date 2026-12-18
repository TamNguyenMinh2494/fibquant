"""Per-bar signal generation. Every value at bar i uses only bars 0..i.

Signals are evaluated on the close of bar i. The backtester places orders
that can only fill on bars after i.
"""

from __future__ import annotations

import math
from collections import Counter

import numpy as np
import pandas as pd

from .config import Config
from .indicators import atr, pivot_high, pivot_low, rsi
from .regime import regime_frame
from .structure import htf_structure
from .volume_profile import compute_profile

NAN = math.nan
FLOAT_COLS = [
    "atr",
    "poc",
    "vah",
    "val",
    "l_e1",
    "l_e2",
    "l_sl",
    "l_tp1",
    "l_tp2",
    "l_risk1",
    "l_risk2",
    "l_edge",
    "s_e1",
    "s_e2",
    "s_sl",
    "s_tp1",
    "s_tp2",
    "s_risk1",
    "s_risk2",
    "s_edge",
]
BOOL_COLS = [
    "regime_bad",
    "struct_up",
    "struct_dn",
    "leg_valid_l",
    "leg_valid_s",
    "long_ok",
    "short_ok",
]


def _isn(x: float) -> bool:
    return x != x


def _near(px: float, level_a: float, level_b: float, tol: float) -> bool:
    """True if px is within tol of level_a or level_b (NaN levels never match)."""
    if _isn(px):
        return False
    if not _isn(level_a) and abs(px - level_a) <= tol:
        return True
    return (not _isn(level_b)) and abs(px - level_b) <= tol


def compute_signals(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    f, t, r, vp, s = cfg.fib, cfg.timing, cfg.risk, cfg.volume_profile, cfg.structure
    n = len(df)

    o = df["open"].tolist()
    h = df["high"].tolist()
    l = df["low"].tolist()
    c = df["close"].tolist()
    v = df["volume"].to_numpy(float)

    atr_s = atr(df, r.atr_len)
    a_arr = atr_s.tolist()
    atr_pct = (atr_s / df["close"] * 100.0).tolist()
    rsi_arr = rsi(df["close"], t.rsi_len).tolist()

    reg_bad = regime_frame(df, cfg.regime, atr_s)["regime_bad"].tolist()
    struct_up, struct_dn = htf_structure(df, s.structure_tf, s.struct_pivot_len)

    ph = pivot_high(df["high"], s.leg_pivot_len).tolist()
    pl = pivot_low(df["low"], s.leg_pivot_len).tolist()

    zn, zf = f.zone_near, f.zone_far
    e1f, e2f = f.entry1, f.entry2
    ext2, sb, rr_min = r.tp2_ext, r.sl_buffer, r.rr_min
    va = vp.value_area_pct / 100.0
    nl = s.leg_pivot_len
    lb = t.rsi_lookback

    rec = {name: [] for name in FLOAT_COLS + BOOL_COLS}
    counts: Counter = Counter()

    poc = vah = val = NAN
    L_hi = L_lo = NAN
    L_hi_i = L_lo_i = -1
    S_hi = S_lo = NAN
    S_hi_i = S_lo_i = -1

    for i in range(n):
        a = a_arr[i]
        close_i, open_i = c[i], o[i]

        # Volume profile, recomputed on the update grid over a window ending at bar i.
        if i >= vp.length and i % vp.update_every == 0:
            w = slice(i - vp.length + 1, i + 1)
            res = compute_profile(np.asarray(h[w]), np.asarray(l[w]), v[w], vp.rows, va)
            if res is not None:
                poc, vah, val, _ = res

        # Leg state machines, mirroring the Pine logic.
        if not _isn(pl[i]):
            L_lo = pl[i]
            L_lo_i = i - nl
            L_hi = NAN
        if not _isn(ph[i]) and (_isn(L_hi) or ph[i] > L_hi):
            L_hi = ph[i]
            L_hi_i = i - nl

        if not _isn(ph[i]):
            S_hi = ph[i]
            S_hi_i = i - nl
            S_lo = NAN
        if not _isn(pl[i]) and (_isn(S_lo) or pl[i] < S_lo):
            S_lo = pl[i]
            S_lo_i = i - nl

        volat = atr_pct[i] >= s.min_atr_pct

        # LONG leg and levels
        rng = L_hi - L_lo
        leg_l = (
            (not _isn(L_hi))
            and (not _isn(L_lo))
            and L_hi_i > L_lo_i
            and rng >= a
            and volat
        )
        zt = L_hi - zn * rng
        zb = L_hi - zf * rng
        e1 = L_hi - e1f * rng
        e2 = L_hi - e2f * rng
        avg = (e1 + e2) / 2.0
        sl = L_lo - sb * a
        rk1, rk2, rka = e1 - sl, e2 - sl, avg - sl
        tp1 = L_hi
        tp2 = L_lo + ext2 * rng
        rr_l = rk1 > 0 and rk2 > 0 and rka > 0 and (tp1 - avg) / rka >= rr_min

        # SHORT leg and levels
        srng = S_hi - S_lo
        leg_s = (
            (not _isn(S_hi))
            and (not _isn(S_lo))
            and S_lo_i > S_hi_i
            and srng >= a
            and volat
        )
        szb = S_lo + zn * srng
        szt = S_lo + zf * srng
        se1 = S_lo + e1f * srng
        se2 = S_lo + e2f * srng
        savg = (se1 + se2) / 2.0
        ssl = S_hi + sb * a
        srk1, srk2, srka = ssl - se1, ssl - se2, ssl - savg
        stp1 = S_lo
        stp2 = S_hi - ext2 * srng
        rr_s = srk1 > 0 and srk2 > 0 and srka > 0 and (savg - stp1) / srka >= rr_min

        # RSI timing
        ri = rsi_arr[i]
        rp = rsi_arr[i - 1] if i > 0 else NAN
        win = rsi_arr[max(0, i - lb + 1) : i + 1]
        rsi_l = any(x <= t.rsi_os for x in win) and ri > rp
        rsi_s = any(x >= t.rsi_ob for x in win) and ri < rp

        # Confirmation candle
        bar_rng = max(h[i] - l[i], 1e-9)
        lower_wick = (min(open_i, close_i) - l[i]) / bar_rng
        upper_wick = (h[i] - max(open_i, close_i)) / bar_rng
        bull = close_i > open_i
        bear = close_i < open_i
        in_zone_l = zb <= close_i <= zt
        in_zone_s = szb <= close_i <= szt

        tol = vp.near_atr * a
        vp_l = _near(e1, poc, val, tol) or _near(e2, poc, val, tol)
        vp_s = _near(se1, poc, vah, tol) or _near(se2, poc, vah, tol)

        # LONG funnel (cumulative)
        lf1 = cfg.enable_long and struct_up[i]
        lf2 = lf1 and leg_l
        lf3 = lf2 and bull and in_zone_l
        lf4 = lf3 and lower_wick >= t.wick_min
        lf5 = lf4 and rsi_l
        lf6 = lf5 and rr_l
        lf7 = lf6 and not reg_bad[i]
        lf8 = lf7 and (not vp.filter_by_vp or vp_l)

        # SHORT funnel (cumulative)
        sf1 = cfg.enable_short and struct_dn[i]
        sf2 = sf1 and leg_s
        sf3 = sf2 and bear and in_zone_s
        sf4 = sf3 and upper_wick >= t.wick_min
        sf5 = sf4 and rsi_s
        sf6 = sf5 and rr_s
        sf7 = sf6 and not reg_bad[i]
        sf8 = sf7 and (not vp.filter_by_vp or vp_s)

        for key, flag in zip(
            ["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8"],
            [lf1, lf2, lf3, lf4, lf5, lf6, lf7, lf8],
        ):
            counts[key] += int(bool(flag))
        for key, flag in zip(
            ["S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"],
            [sf1, sf2, sf3, sf4, sf5, sf6, sf7, sf8],
        ):
            counts[key] += int(bool(flag))

        rec["atr"].append(a)
        rec["poc"].append(poc)
        rec["vah"].append(vah)
        rec["val"].append(val)
        rec["l_e1"].append(e1)
        rec["l_e2"].append(e2)
        rec["l_sl"].append(sl)
        rec["l_tp1"].append(tp1)
        rec["l_tp2"].append(tp2)
        rec["l_risk1"].append(rk1)
        rec["l_risk2"].append(rk2)
        rec["l_edge"].append(L_lo)
        rec["s_e1"].append(se1)
        rec["s_e2"].append(se2)
        rec["s_sl"].append(ssl)
        rec["s_tp1"].append(stp1)
        rec["s_tp2"].append(stp2)
        rec["s_risk1"].append(srk1)
        rec["s_risk2"].append(srk2)
        rec["s_edge"].append(S_hi)
        rec["regime_bad"].append(bool(reg_bad[i]))
        rec["struct_up"].append(bool(struct_up[i]))
        rec["struct_dn"].append(bool(struct_dn[i]))
        rec["leg_valid_l"].append(bool(leg_l))
        rec["leg_valid_s"].append(bool(leg_s))
        rec["long_ok"].append(bool(lf8))
        rec["short_ok"].append(bool(sf8) and not bool(lf8))

    out = pd.DataFrame(rec, index=df.index)
    for col in BOOL_COLS:
        out[col] = out[col].astype(bool)
    out.attrs["funnel"] = dict(counts)
    return out
