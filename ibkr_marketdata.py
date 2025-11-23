# ibkr_marketdata.py
from datetime import timezone, datetime
from typing import Iterable, List, Dict

from ib_insync import IB, Stock


def _nn(x):
    # convert NaN to None for Notion
    return None if isinstance(x, float) and x != x else x


async def fetch_snapshot_rows(ib: IB, symbols: Iterable[str]) -> List[Dict]:
    """
    Async snapshot pull for a small list of symbols using reqTickersAsync.
    No manual sleeps, no streaming subscriptions, no cancelMktData churn.
    """
    symbols = list(symbols)
    now_utc = datetime.now(timezone.utc).isoformat()

    # Build ASX stock contracts
    contracts = [
        Stock(sym, exchange="ASX", primaryExchange="ASX", currency="AUD")
        for sym in symbols
    ]

    # Qualify contracts so IB knows their conIds
    qualified_list = await ib.qualifyContractsAsync(*contracts)
    # qualifyContractsAsync returns a list of lists; flatten and keep order
    qualified = []
    for q in qualified_list:
        if isinstance(q, list):
            qualified.extend(q)
        else:
            qualified.append(q)

    # Guard: keep mapping symbol -> qualified contract
    by_symbol = {c.symbol: c for c in qualified}
    ordered_contracts = [by_symbol.get(sym) for sym in symbols]

    # Request snapshot tickers in one async call
    tickers = await ib.reqTickersAsync(*[c for c in ordered_contracts if c is not None])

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
