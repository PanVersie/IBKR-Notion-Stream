# discover_optionables.py
#
# Check which ASX tickers have option chains, using an existing async IB instance.

from typing import List

from ib_insync import IB, Stock
import asyncio


async def _is_optionable(ib: IB, symbol: str) -> bool:
    """
    Check if an ASX ticker has an options chain.
    """
    stk = Stock(symbol=symbol, exchange="ASX", primaryExchange="ASX", currency="AUD")

    qualified = await ib.qualifyContractsAsync(stk)
    if not qualified:
        return False
    stk_q = qualified[0]

    try:
        params = await ib.reqSecDefOptParamsAsync(
            stk_q.symbol,
            "",
            stk_q.secType,
            stk_q.conId,
        )
        return bool(params)
    except Exception:
        return False


async def discover_optionables(ib: IB, tickers: List[str]) -> List[str]:
    """
    Given a list of ASX tickers, return only those that truly have an options chain.
    Sequential with light pacing to avoid IBKR throttling.
    """
    optionables: List[str] = []

    for sym in tickers:
        ok = await _is_optionable(ib, sym)
        if ok:
            optionables.append(sym)
        # polite pacing against IBKR rate limits
        await asyncio.sleep(0.05)

    return optionables
