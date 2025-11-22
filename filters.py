# filters.py

from datetime import datetime
from typing import Dict, Any


def allow_contract(
    *,
    underlying_price: float,
    bid: float,
    ask: float,
    open_interest: int,
    volume: int,
    expiry: str,
    contract_type: str,   # "C" or "P"
) -> bool:
    """
    Returns True if an option contract should be allowed into the DB.
    Applies Pan's strict ASX filter rules.
    """

    # ---- 1. Underlying price filter ----
    if underlying_price < 20:
        return False

    # ---- 2. Maturity window: 21–45 days ----
    try:
        expiry_dt = datetime.fromisoformat(expiry)
    except Exception:
        return False

    dte = (expiry_dt - datetime.utcnow()).days
    if not (21 <= dte <= 45):
        return False

    # ---- 3. Contract type: standard calls/puts including weeklies ----
    if contract_type not in ("C", "P"):
        return False

    # ---- 4. Spread filter: <=10% ----
    if bid is None or ask is None or bid <= 0 or ask <= 0:
        return False

    mid = (bid + ask) / 2
    if mid <= 0:
        return False

    spread_pct = abs(ask - bid) / mid * 100
    if spread_pct > 10:
        return False

    # ---- 5. Liquidity filter ----
    if open_interest < 50 and volume < 5:
        return False

    return True
