# option_chain.py
#
# Utilities for working with option chains:
#   - ensure_required_columns
#   - select_window_around_atm: pick ATM ±N strikes for ALL expiries
#     in a given DTE window (e.g. 14–60 days).

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import List, Sequence

import pandas as pd

log = logging.getLogger(__name__)


REQUIRED_COLS = ["symbol", "expiry", "right", "strike", "dte"]


def ensure_required_columns(df: pd.DataFrame, required: Sequence[str] = REQUIRED_COLS) -> pd.DataFrame:
    """
    Ensure that all required columns exist in the DataFrame.

    Raises:
        KeyError if any are missing.
    """
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise KeyError(f"Option chain DataFrame missing columns: {missing}")
    return df


def _parse_expiry_to_date(expiry: str) -> date:
    """
    Convert an expiry string ('YYYYMMDD' or 'YYYY-MM-DD') to a date.
    """
    expiry = str(expiry).strip()
    if "-" in expiry:
        return datetime.strptime(expiry, "%Y-%m-%d").date()
    return datetime.strptime(expiry, "%Y%m%d").date()


def compute_dte_from_expiry(df: pd.DataFrame, today: date | None = None) -> pd.Series:
    """
    Compute DTE (days to expiry) from an 'expiry' column.

    This is provided for completeness; in the current pipeline, DTE is
    already computed in run_option_live.build_option_chain_meta().
    """
    if today is None:
        today = date.today()
    return df["expiry"].map(lambda e: (_parse_expiry_to_date(e) - today).days)


def _slice_strikes_around_atm_for_expiry(
    df_expiry: pd.DataFrame,
    underlying_price: float,
    strikes_each_side: int,
) -> pd.DataFrame:
    """
    Given a DataFrame for a single expiry (both calls and puts),
    select strikes around the ATM strike: ± strikes_each_side.

    Returns:
        Subset of df_expiry with only those strikes.
    """
    if df_expiry.empty:
        return df_expiry

    strikes = sorted(df_expiry["strike"].unique())
    if not strikes:
        return df_expiry.iloc[0:0]

    # Find nearest strike to underlying (ATM)
    abs_diffs = [abs(s - underlying_price) for s in strikes]
    atm_index = int(abs_diffs.index(min(abs_diffs)))

    lo_index = max(0, atm_index - strikes_each_side)
    hi_index = min(len(strikes) - 1, atm_index + strikes_each_side)

    selected_strikes = set(strikes[lo_index : hi_index + 1])
    sliced = df_expiry[df_expiry["strike"].isin(selected_strikes)].copy()

    return sliced


def select_window_around_atm(
    meta_df: pd.DataFrame,
    underlying_price: float,
    strikes_each_side: int = 10,
    max_expiries: int = 2,  # kept for signature compatibility, but ignored
    min_dte: int = 14,
    max_dte: int = 60,
) -> pd.DataFrame:
    """
    Given a 'meta' option chain DataFrame (symbol, expiry, right, strike, dte),
    select an ATM window:

        - Consider ONLY expiries with dte in [min_dte, max_dte] inclusive.
        - For EVERY such expiry:
            - choose strikes in a band of ± `strikes_each_side` around ATM
            - include BOTH calls and puts at those strikes

    NOTE:
        The max_expiries parameter is retained for backward compatibility
        but is not used; ALL expiries in the DTE band are included.

    Returns:
        A DataFrame subset of meta_df with the selected contracts.

    If no expiry satisfies the DTE condition, returns an empty DataFrame.
    """
    ensure_required_columns(meta_df)

    # 1) Restrict to desired DTE band
    df_dte = meta_df[(meta_df["dte"] >= min_dte) & (meta_df["dte"] <= max_dte)].copy()
    if df_dte.empty:
        log.warning(
            "select_window_around_atm: no expiries in DTE range [%s, %s]. "
            "meta_df had DTEs in range [%s, %s].",
            min_dte,
            max_dte,
            meta_df["dte"].min() if not meta_df.empty else None,
            meta_df["dte"].max() if not meta_df.empty else None,
        )
        return df_dte  # empty

    # 2) Determine ALL expiries in this DTE band, sorted by DTE
    expiry_dte = (
        df_dte[["expiry", "dte"]]
        .drop_duplicates()
        .sort_values("dte", ascending=True)
    )
    selected_expiries = list(expiry_dte["expiry"])

    log.info(
        "select_window_around_atm: using ALL expiries in DTE range [%s, %s]: %s",
        min_dte,
        max_dte,
        selected_expiries,
    )

    df_selected_expiries = df_dte[df_dte["expiry"].isin(selected_expiries)].copy()
    if df_selected_expiries.empty:
        return df_selected_expiries

    # 3) For each chosen expiry, slice strikes around ATM
    slices: List[pd.DataFrame] = []
    for exp in selected_expiries:
        df_exp = df_selected_expiries[df_selected_expiries["expiry"] == exp]
        if df_exp.empty:
            continue

        sliced = _slice_strikes_around_atm_for_expiry(
            df_exp,
            underlying_price=underlying_price,
            strikes_each_side=strikes_each_side,
        )
        if not sliced.empty:
            slices.append(sliced)

    if not slices:
        return df_selected_expiries.iloc[0:0]

    window_df = pd.concat(slices, ignore_index=True)
    return window_df
