import numpy as np
import pandas as pd

from fibquant.backtest import Backtester
from fibquant.config import Config
from fibquant.metrics import summarize
from fibquant.signals import compute_signals


def make_ohlcv(n=1500, seed=3):
    rng = np.random.default_rng(seed)
    close = 2000 + np.cumsum(rng.normal(0, 3, n))
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) + np.abs(rng.normal(0, 1.5, n))
    low = np.minimum(open_, close) - np.abs(rng.normal(0, 1.5, n))
    volume = rng.integers(100, 1000, n).astype(float)
    idx = pd.date_range("2021-01-01", periods=n, freq="1h")
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=idx,
    )


def test_backtest_runs_and_equity_reconciles():
    cfg = Config()
    df = make_ohlcv()
    sig = compute_signals(df, cfg)
    trades, groups = Backtester(cfg).run(df, sig)

    assert isinstance(trades, pd.DataFrame)
    assert isinstance(groups, pd.DataFrame)
    if not trades.empty:
        assert (trades["exit_time"] >= trades["entry_time"]).all()
        equity_end = cfg.risk.initial_capital + trades["pnl"].sum()
        summary = summarize(trades, cfg.risk.initial_capital)
        assert abs(summary["net_pnl"] - (equity_end - cfg.risk.initial_capital)) < 1e-6
