# filters.py
"""
Option filtering logic for IBKR → Notion Stream.

Design goals:
- Centralised, explicit filter rules
- Conservative but not overly restrictive
- Compatible with run_option_live.py expectations
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


# ---------------------------------------------------------------------------
# Filter configuration
# ---------------------------------------------------------------------------

@dataclass
class FilterConfig:
    # DTE bounds
    min_dte: int = 7
    max_dte: int = 90

    # Liquidity (RELAXED)
    min_open_interest: int = 0      # was too restrictive before
    min_volume: int = 0             # allow 0, we’ll score later

    # Spread control
    max_spread_pct: float = 0.40    # 40% max bid/ask spread

    # Price sanity
    min_bid: float = 0.01
    min_ask: float = 0.01

    # Ignore obviously broken quotes
    reject_zero_bid_ask: bool = True


# Default config used everywhere unless overridden
DEFAULT_CONFIG = FilterConfig()


# ---------------------------------------------------------------------------
# Core filter logic (single source of truth)
# ---------------------------------------------------------------------------

def passes_filters(row: Any, cfg: FilterConfig = DEFAULT_CONFIG) -> bool:
    """
    Return True if an option row passes all filters.

    `row` is expected to behave like a pandas Series.
    """

    try:
        dte = int(row.get("dte", 0))
        bid = float(row.get("bid", 0) or 0)
        ask = float(row.get("ask", 0) or 0)
        oi = int(row.get("openInterest", 0) or 0)
        vol = int(row.get("volume", 0) or 0)
    except Exception:
        return False

    # --- DTE ---------------------------------------------------------------
    if dte < cfg.min_dte or dte > cfg.max_dte:
        return False

    # --- Bid / Ask sanity --------------------------------------------------
    if cfg.reject_zero_bid_ask:
        if bid <= 0 or ask <= 0:
            return False

    if bid < cfg.min_bid or ask < cfg.min_ask:
        return False

    # --- Spread check ------------------------------------------------------
    mid = (bid + ask) / 2
    if mid <= 0:
        return False

    spread_pct = (ask - bid) / mid
    if spread_pct > cfg.max_spread_pct:
        return False

    # --- Liquidity (soft filters for now) ---------------------------------
    if oi < cfg.min_open_interest:
        return False

    if vol < cfg.min_volume:
        return False

    return True


# ---------------------------------------------------------------------------
# Wrapper expected by run_option_live.py
# ---------------------------------------------------------------------------

def apply_filters(df, cfg: FilterConfig = DEFAULT_CONFIG):
    """
    Apply passes_filters() across a DataFrame.

    This function exists to match run_option_live.py imports.
    """
    if df is None or len(df) == 0:
        return df

    try:
        import pandas as pd
        if isinstance(df, pd.DataFrame):
            mask = df.apply(lambda r: passes_filters(r, cfg), axis=1)
            return df[mask].reset_index(drop=True)
    except Exception:
        pass

    return df
