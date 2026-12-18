"""Summary statistics from closed-trade records."""

from __future__ import annotations

import pandas as pd


def summarize(trades: pd.DataFrame, initial_capital: float) -> dict:
    if trades.empty:
        return {"trades": 0}

    pnl = trades["pnl"]
    wins = pnl[pnl > 0]
    losses = pnl[pnl <= 0]
    gross_win = float(wins.sum())
    gross_loss = float(-losses.sum())

    equity = initial_capital + pnl.cumsum()
    peak = equity.cummax()
    max_dd = float(((peak - equity) / peak).max() * 100.0)

    out = {
        "trades": int(len(trades)),
        "net_pnl": float(pnl.sum()),
        "net_pct": float(pnl.sum() / initial_capital * 100.0),
        "win_rate_pct": float((pnl > 0).mean() * 100.0),
        "profit_factor": gross_win / gross_loss if gross_loss > 0 else float("inf"),
        "avg_win": float(wins.mean()) if len(wins) else 0.0,
        "avg_loss": float(losses.mean()) if len(losses) else 0.0,
        # Computed on closed-trade equity, so it understates intra-trade drawdown.
        "max_drawdown_pct_closed": max_dd,
    }
    for side, name in ((1, "long"), (-1, "short")):
        sub = trades[trades["side"] == side]
        out[f"{name}_trades"] = int(len(sub))
        out[f"{name}_net_pnl"] = float(sub["pnl"].sum())
    return out
