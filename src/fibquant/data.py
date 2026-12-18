"""OHLCV loading. All timestamps are converted to naive UTC and sorted."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

REQUIRED = ("open", "high", "low", "close", "volume")
TIME_CANDIDATES = ("time", "datetime", "date", "timestamp")


def load_ohlcv(path: str | Path) -> pd.DataFrame:
    """Load a CSV with a time column and open, high, low, close, volume columns.

    Time may be an ISO string or a Unix timestamp (seconds or milliseconds).
    Volume may be tick volume for FX and CFD symbols; this is a known limitation.
    """
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]

    time_col = next((c for c in TIME_CANDIDATES if c in df.columns), None)
    if time_col is None:
        raise ValueError(f"No time column found. Expected one of {TIME_CANDIDATES}.")
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    raw_time = df[time_col]
    if pd.api.types.is_numeric_dtype(raw_time):
        unit = "ms" if raw_time.max() > 1e11 else "s"
        ts = pd.to_datetime(raw_time, unit=unit, utc=True)
    else:
        ts = pd.to_datetime(raw_time, utc=True)

    out = df[list(REQUIRED)].astype(float)
    out.index = ts.dt.tz_convert(None)
    out = out.dropna(subset=["open", "high", "low", "close"])
    out = out[~out.index.duplicated(keep="last")].sort_index()
    if out.empty:
        raise ValueError("No valid rows after cleaning.")
    return out
