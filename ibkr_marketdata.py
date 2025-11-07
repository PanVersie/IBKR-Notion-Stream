# ibkr_marketdata.py  — REPLACE ENTIRE FILE
import asyncio
from datetime import timezone, datetime
from typing import Iterable, List, Dict

from ib_insync import IB, Stock, util


def _nn(x):
    # convert NaN to None for Notion
    return None if isinstance(x, float) and x != x else x


async def fetch_snapshot_rows(ib: IB, symbols: Iterable[str]) -> List[Dict]:
    """
    Async-safe snapshot pull for a small list of symbols.
    Uses asyncio.sleep (NOT ib.sleep) to avoid loop collisions.
    """
    symbols = list(symbols)
    now_utc = datetime.now(timezone.utc).isoformat()

    # Build ASX stock contracts
    contracts = [Stock(sym, exchange='ASX', currency='AUD', primaryExchange='ASX') for sym in symbols]

    # Qualify contracts asynchronously
    qualified_lists = await ib.qualifyContractsAsync(*contracts)
    qualified = [c for sub in qualified_lists for c in (sub if isinstance(sub, list) else [sub])]

    # Request streaming mkt data (fast) then wait briefly
    tickers = [ib.reqMktData(c, '', snapshot=False, regulatorySnapshot=False) for c in qualified]

    # IMPORTANT: use asyncio.sleep here (NOT ib.sleep)
    await asyncio.sleep(1.2)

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

    # Cleanup
    for tk in tickers:
        ib.cancelMktData(tk)

    return rows
