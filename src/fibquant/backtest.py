"""Bar-by-bar execution engine.

Order of operations on each bar j, using the bar's open, high, low, close:
  1. Fill unfilled limit layers touched by the bar (fill at min(open, level) for long).
  2. Check protective stops on open layers (stop wins if SL and TP are both touched).
  3. Mark TP1 touched; cancel unfilled layers on TP1, structure break, or expiry.
  4. Take profits on layers filled on earlier bars (layers filled on bar j do not TP on bar j).
  5. Close the group when every layer is closed or cancelled.
Then, if flat and off cooldown, the signal on bar j's close may create a new group.

Known simplifications are documented in README "Modeling assumptions".
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

from .config import Config


@dataclass
class Layer:
    side: int
    idx: int
    level: float
    qty: float
    is_open: bool = False
    is_closed: bool = False
    entry_px: float = math.nan
    entry_bar: int = -1
    entry_time: object = None
    entry_fee: float = 0.0

    @property
    def is_unfilled(self) -> bool:
        return not self.is_open and not self.is_closed


@dataclass
class Group:
    side: int
    signal_bar: int
    signal_time: object
    edge: float
    sl: float
    tp1: float
    tp2: float
    be_level: float
    layers: list = field(default_factory=list)
    filled_any: bool = False
    tp1_hit: bool = False
    reasons: list = field(default_factory=list)


class Backtester:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.equity = cfg.risk.initial_capital
        self.comm = cfg.costs.commission_pct / 100.0
        self.slip = cfg.costs.slippage_px
        self.trades: list[dict] = []
        self.groups: list[dict] = []
        self.equity_curve: list[tuple] = []
        self.group: Group | None = None
        self.cooldown_until = -1

    def run(self, df: pd.DataFrame, sig: pd.DataFrame):
        S = {col: sig[col].tolist() for col in sig.columns}
        o = df["open"].tolist()
        h = df["high"].tolist()
        l = df["low"].tolist()
        c = df["close"].tolist()
        times = df.index

        for j in range(len(df)):
            if self.group is not None:
                self._step(j, times[j], o[j], h[j], l[j], c[j])
            if self.group is None and j > self.cooldown_until:
                if S["long_ok"][j]:
                    self._open(j, 1, S, times[j])
                elif S["short_ok"][j]:
                    self._open(j, -1, S, times[j])

        if self.group is not None:
            self._end_of_data(len(df) - 1, times[-1], c[-1])

        return pd.DataFrame(self.trades), pd.DataFrame(self.groups)

    # ------------------------------------------------------------------ open
    def _open(self, j: int, side: int, S: dict, t) -> None:
        p = "l_" if side == 1 else "s_"
        r, f = self.cfg.risk, self.cfg.fib
        e1, e2 = S[p + "e1"][j], S[p + "e2"][j]
        risk1, risk2 = S[p + "risk1"][j], S[p + "risk2"][j]
        if risk1 <= 0 or risk2 <= 0 or e1 <= 0 or e2 <= 0:
            return

        eq = self.equity
        q1 = min(eq * r.risk_pct / 100 / risk1, eq * r.max_position_pct / 100 / e1)
        q1 *= f.layer1_pct / 100
        q2 = min(eq * r.risk_pct / 100 / risk2, eq * r.max_position_pct / 100 / e2)
        q2 *= (100 - f.layer1_pct) / 100

        layers = []
        if q1 > 0:
            layers.append(Layer(side, 1, e1, q1))
        if q2 > 0:
            layers.append(Layer(side, 2, e2, q2))
        if not layers:
            return

        self.group = Group(
            side=side,
            signal_bar=j,
            signal_time=t,
            edge=S[p + "edge"][j],
            sl=S[p + "sl"][j],
            tp1=S[p + "tp1"][j],
            tp2=S[p + "tp2"][j],
            be_level=e2,
            layers=layers,
        )

    # ------------------------------------------------------------------ step
    def _step(self, j: int, t, o: float, h: float, l: float, c: float) -> None:
        g = self.group
        is_long = g.side == 1
        r = self.cfg.risk

        # 1. Fills
        for ly in g.layers:
            if not ly.is_unfilled:
                continue
            touched = l <= ly.level if is_long else h >= ly.level
            if touched:
                px = min(o, ly.level) if is_long else max(o, ly.level)
                ly.is_open = True
                ly.entry_px = px
                ly.entry_bar = j
                ly.entry_time = t
                ly.entry_fee = ly.qty * px * self.comm
                g.filled_any = True

        # 2. Protective stops (stop in force at the start of the bar)
        for ly in list(g.layers):
            if not ly.is_open:
                continue
            stop = g.sl
            if ly.idx == 2 and g.tp1_hit and r.use_breakeven:
                stop = max(g.sl, g.be_level) if is_long else min(g.sl, g.be_level)
            hit = l <= stop if is_long else h >= stop
            if hit:
                px = (
                    (min(o, stop) - self.slip)
                    if is_long
                    else (max(o, stop) + self.slip)
                )
                self._close(ly, j, t, px, "SL")

        # 3. TP1 touch, structure break, expiry
        tp1_touch = h >= g.tp1 if is_long else l <= g.tp1
        if tp1_touch:
            g.tp1_hit = True
            self._cancel_unfilled(g, "TP1")

        cl_break = c < g.edge if is_long else c > g.edge
        if cl_break and (not g.filled_any or r.cancel_unfilled_on_break):
            self._cancel_unfilled(g, "CL")
            if not g.filled_any:
                self.cooldown_until = j + self.cfg.risk.cooldown_bars

        expired = (not g.filled_any) and (j - g.signal_bar > r.pending_max_bars)
        if expired:
            self._cancel_unfilled(g, "EXP")

        # 4. Take profits (layers filled on earlier bars only)
        for ly in list(g.layers):
            if not ly.is_open or ly.entry_bar == j:
                continue
            if ly.idx == 1 and tp1_touch:
                px = max(o, g.tp1) if is_long else min(o, g.tp1)
                self._close(ly, j, t, px, "TP1")
            elif ly.idx == 2:
                tp2_touch = h >= g.tp2 if is_long else l <= g.tp2
                if tp2_touch:
                    px = max(o, g.tp2) if is_long else min(o, g.tp2)
                    self._close(ly, j, t, px, "TP2")

        # 5. Finish group when no layer remains live
        if all(ly.is_closed for ly in g.layers):
            self._finish(j, t)

    # --------------------------------------------------------------- helpers
    def _close(self, ly: Layer, j: int, t, px: float, reason: str) -> None:
        ly.is_open = False
        ly.is_closed = True
        exit_fee = ly.qty * px * self.comm
        gross = (px - ly.entry_px) * ly.qty * ly.side
        pnl = gross - ly.entry_fee - exit_fee
        self.equity += pnl
        self.group.reasons.append(reason)
        self.trades.append(
            {
                "side": ly.side,
                "layer": ly.idx,
                "entry_time": ly.entry_time,
                "exit_time": t,
                "entry_px": ly.entry_px,
                "exit_px": px,
                "qty": ly.qty,
                "pnl": pnl,
                "reason": reason,
                "bars_held": j - ly.entry_bar,
            }
        )
        self.equity_curve.append((t, self.equity))

    def _cancel_unfilled(self, g: Group, reason: str) -> None:
        for ly in g.layers:
            if ly.is_unfilled:
                ly.is_closed = True
                g.reasons.append("CANCEL_" + reason)

    def _outcome(self, reasons: list[str]) -> str:
        if "TP2" in reasons:
            return "TP2"
        if "TP1" in reasons:
            return "TP1"
        if "SL" in reasons:
            return "SL"
        if "EOD" in reasons:
            return "EOD"
        return "CANCELLED"

    def _finish(self, j: int, t) -> None:
        g = self.group
        self.groups.append(
            {
                "side": g.side,
                "signal_time": g.signal_time,
                "end_time": t,
                "bars": j - g.signal_bar,
                "outcome": self._outcome(g.reasons),
                "reasons": ";".join(g.reasons),
            }
        )
        self.group = None

    def _end_of_data(self, j: int, t, c: float) -> None:
        g = self.group
        for ly in list(g.layers):
            if ly.is_open:
                self._close(ly, j, t, c, "EOD")
        self._cancel_unfilled(g, "EOD")
        self._finish(j, t)
