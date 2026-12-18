"""Typed configuration loaded from YAML. Unknown keys raise an error."""

from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass, replace
from typing import Optional

import yaml


@dataclass
class StructureConfig:
    structure_tf: str = "4h"
    struct_pivot_len: int = 3
    leg_pivot_len: int = 5
    min_atr_pct: float = 0.55


@dataclass
class FibConfig:
    zone_near: float = 0.382
    zone_far: float = 0.786
    entry1: float = 0.580
    entry2: float = 0.680
    layer1_pct: float = 50.0


@dataclass
class TimingConfig:
    rsi_len: int = 8
    rsi_lookback: int = 7
    rsi_os: float = 35.0
    rsi_ob: float = 65.0
    wick_min: float = 0.3


@dataclass
class RiskConfig:
    initial_capital: float = 10_000.0
    atr_len: int = 14
    sl_buffer: float = 0.6
    rr_min: float = 1.1
    tp2_ext: float = 1.272
    use_breakeven: bool = True
    pending_max_bars: int = 24
    cooldown_bars: int = 8
    cancel_unfilled_on_break: bool = True
    risk_pct: float = 2.0
    max_position_pct: float = 80.0


@dataclass
class RegimeConfig:
    enabled: bool = True
    ema_len: int = 21
    adx_len: int = 14
    adx_enter: float = 25.0
    adx_exit: float = 20.0
    use_adx_gate: bool = False
    chop_len: int = 20
    chop_max_cross: int = 5
    use_flat_gate: bool = False
    slope_len: int = 10
    slope_min: float = 0.0


@dataclass
class VolumeProfileConfig:
    filter_by_vp: bool = False
    length: int = 180
    rows: int = 40
    value_area_pct: float = 70.0
    update_every: int = 4
    near_atr: float = 0.6


@dataclass
class CostConfig:
    commission_pct: float = 0.02
    slippage_px: float = 0.0


@dataclass
class Config:
    enable_long: bool = True
    enable_short: bool = True
    structure: StructureConfig = field(default_factory=StructureConfig)
    fib: FibConfig = field(default_factory=FibConfig)
    timing: TimingConfig = field(default_factory=TimingConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    regime: RegimeConfig = field(default_factory=RegimeConfig)
    volume_profile: VolumeProfileConfig = field(default_factory=VolumeProfileConfig)
    costs: CostConfig = field(default_factory=CostConfig)


def load_config(path: Optional[str] = None) -> Config:
    """Load config from YAML, overriding defaults. Unknown keys raise KeyError."""
    cfg = Config()
    if path is None:
        return cfg
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    for key, value in raw.items():
        if not hasattr(cfg, key):
            raise KeyError(f"Unknown top-level config key: {key!r}")
        current = getattr(cfg, key)
        if is_dataclass(current):
            if not isinstance(value, dict):
                raise TypeError(f"Config section {key!r} must be a mapping")
            known = {f.name for f in fields(current)}
            unknown = set(value) - known
            if unknown:
                raise KeyError(f"Unknown keys in {key!r}: {sorted(unknown)}")
            setattr(cfg, key, replace(current, **value))
        else:
            setattr(cfg, key, value)
    return cfg
