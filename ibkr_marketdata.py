# ibkr_marketdata.py
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Dict, Any

from ib_insync import IB, Stock


async def fetch_snapshot_rows(ib: IB, symbols: List[str]) -> List[Dict[str, Any]]:
    """
    Fetch last/bid/ask for each ASX stock symbol.
    Returns rows ready for Notion.
    Fully async-friendly.
    """
    rows: List[Dict[str, Any]] = []
    for sym in symbols:
        contract = Stock(sym, "ASX", "AUD")
        # request market data
        ticker = ib.reqMktData(contract, "", False, False)
        # let IBKR send ticks
        await ib.sleep(1.2)

        # build the row
        now_utc = datetime.now(timezone.utc).isoformat()
        last = float(ticker.last) if ticker.last is not None else float("nan")
        bid = float(ticker.bid) if ticker.bid is not None else float("nan")
        ask = float(ticker.ask) if ticker.ask is not None else float("nan")

        rows.append(
            {
                "Symbol": sym,
                "Last": last,
                "Bid": bid,
                "Ask": ask,
                "Time UTC": now_utc,
            }
        )

        # cancel to be polite
        ib.cancelMktData(contract)

    return rows
