# filters.py
"""
Option tradeability filters for IBKR → Notion Stream.

Updates (per user instruction):
- Quotes: bid > 0 OR ask > 0 (previously AND)
- Open Interest minimum: 10 (previously 50)
- Volume minimum: 10 (unchanged)
- Max spread percent: 10% (previously 5%)
- DTE band remains 14–60
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np
import pandas as pd


@dataclass
class FilterConfig:
    """
    Configuration for option filters.
    """
    min_dte: int = 14
    max_dte: int = 60

    # UPDATED: use OR instead of AND
    require_quotes: bool = True  

    # UPDATED
    min_oi: int = 10

    # SAME
    min_volume: int = 10

    # UPDATED
    max_spread_pct: float = 10.0  # percent


DEFAULT_CONFIG = FilterConfig()


def apply_filters(df: pd.DataFrame, cfg: FilterConfig = DEFAULT_CONFIG) -> pd.DataFrame:
    """
    Apply filters to the option-chain DataFrame.
    """
    if df is None or df.empty:
        return df.copy()

    out = df.copy()

    # ------------------------------------------------------------
    # 1) DTE window (unchanged except 14–60 band)
    # ------------------------------------------------------------
    out = out[out["dte"].between(cfg.min_dte, cfg.max_dte)]
    if out.empty:
        return out

    # ------------------------------------------------------------
    # 2) Quotes — UPDATED: OR logic instead of AND
    # ------------------------------------------------------------
    # (bid > 0 OR ask > 0)
    out["has_quotes"] = (out["bid"] > 0) | (out["ask"] > 0)

    if cfg.require_quotes:
        out = out[out["has_quotes"]]
    if out.empty:
        return out

    # ------------------------------------------------------------
    # 3) Open Interest — UPDATED to min_oi = 10
    # ------------------------------------------------------------
    if "openInterest" in out.columns:
        out = out[out["openInterest"] >= cfg.min_oi]
    if out.empty:
        return out

    # ------------------------------------------------------------
    # 4) Volume — STILL min_volume = 10
    # ------------------------------------------------------------
    if "volume" in out.columns:
        out = out[out["volume"] >= cfg.min_volume]
    if out.empty:
        return out

    # ------------------------------------------------------------
    # 5) Spread % — UPDATED max 10%
    # ------------------------------------------------------------
    mid = (out["bid"] + out["ask"]) / 2.0
    mid = mid.replace(0, np.nan)

    out["spread_pct"] = (out["ask"] - out["bid"]) / mid * 100.0

    out = out[out["spread_pct"] <= cfg.max_spread_pct]

    return out.reset_index(drop=True)

