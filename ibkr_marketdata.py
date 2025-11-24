# ibkr_marketdata.py
#
# Snapshot market data pull for equities using reqTickersAsync.
# No streaming subscriptions, no manual sleeps, no cancelMktData.

from datetime import timezone, datetime
from typing import Iterable, List, Dict

from ib_insync import IB, Stock


def _nn(x):
    # convert NaN to None for Notion
    return None if isinstance(x, float) and x != x else x


async def fetch_snapshot_rows(ib: IB, symbols: Iterable[str]) -> List[Dict]:
    """
    Async snapshot pull for a small list of symbols using reqTickersAsync.
    """
    symbols = list(symbols)
    now_utc = datetime.now(timezone.utc).isoformat()

    # Build ASX stock contracts
    contracts = [
        Stock(sym, exchange="ASX", primaryExchange="ASX", currency="AUD")
        for sym in symbols
    ]

    # Qualify contracts to get valid conIds
    qualified_list = await ib.qualifyContractsAsync(*contracts)

    # qualifyContractsAsync returns a list of lists; flatten & keep order
    qualified_flat = []
    for q in qualified_list:
        if isinstance(q, list):
            qualified_flat.extend(q)
        else:
            qualified_flat.append(q)

    by_symbol = {c.symbol: c for c in qualified_flat}
    ordered_contracts = [by_symbol.get(sym) for sym in symbols if by_symbol.get(sym) is not None]

    if not ordered_contracts:
        return []

    # Request snapshot tickers
    tickers = await ib.reqTickersAsync(*ordered_contracts)

    rows: List[Dict] = []
    for tk in tickers:
        sym = tk.contract.symbol
        rows.append(
            {
                "Symbol": sym,
                "Last": _nn(tk.last),
                "Bid": _nn(tk.bid),
                "Ask": _nn(tk.ask),
                "Time UTC": now_utc,
            }
        )

    return rows
