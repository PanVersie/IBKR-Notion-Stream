# ============================================================
# discover_optionables.py
#
# Discover which ASX tickers are optionable using IBKR secDef params.
# Fully compatible with Python 3.12–3.14 (fixed eventkit loop issue).
# ============================================================

import asyncio
asyncio.set_event_loop(asyncio.new_event_loop())  # Python 3.12+ safety fix

from ib_insync import IB, Stock
from typing import List


# ------------------------------------------------------------
# INTERNAL: Check if a single ASX ticker has an option chain
# ------------------------------------------------------------
async def _is_optionable(ib: IB, symbol: str) -> bool:
    """
    Correct ASX optionability check:
    1) Build ASX Stock contract
    2) Qualify it to obtain conId
    3) Use that conId in reqSecDefOptParamsAsync
    """

    stk = Stock(
        symbol=symbol,
        exchange="ASX",
        primaryExchange="ASX",
        currency="AUD",
    )

    # Qualify → get conId, secType, tradingClass, etc
    qualified = await ib.qualifyContractsAsync(stk)
    if not qualified:
        return False

    stk_q = qualified[0]

    # Query available option chains
    try:
        params = await ib.reqSecDefOptParamsAsync(
            stk_q.symbol,   # usually identical to input symbol
            "",
            stk_q.secType,
            stk_q.conId,
        )
        return len(params) > 0
    except Exception:
        return False


# ------------------------------------------------------------
# PUBLIC: Validate list of tickers
# ------------------------------------------------------------
async def discover_optionables(ib: IB, tickers: List[str]) -> List[str]:
    """
    Given a list of ASX tickers, return only those that truly have an options chain.
    """
    optionables = []

    for sym in tickers:
        ok = await _is_optionable(ib, sym)
        if ok:
            optionables.append(sym)

    return optionables


# ------------------------------------------------------------
# STANDALONE RUNNER
# Called by: run_discovery.py
# ------------------------------------------------------------
async def run_discovery(tickers: List[str]):
    ib = IB()

    print("Connecting to IBKR for discovery...")
    ib.connect("127.0.0.1", 4002, clientId=199, readonly=True)
    print("Connected?", ib.isConnected())

    print(f"[Discovery] Validating {len(tickers)} ASX tickers…")

    optionables = await discover_optionables(ib, tickers)

    print(f"[Discovery] Valid optionable tickers: {len(optionables)}")
    print("Final validated optionable universe:")
    print(optionables)

    ib.disconnect()
