# smoke_snap.py

import asyncio
# Fix for Python 3.14 + ib_insync
asyncio.set_event_loop(asyncio.new_event_loop())

from ib_insync import IB
from ibkr_marketdata import fetch_snapshot_rows
from config import DEFAULT_TICKERS


async def main():
    ib = IB()
    ib.connect("127.0.0.1", 4002, clientId=77, readonly=True)

    rows = await fetch_snapshot_rows(ib, DEFAULT_TICKERS)
    print(rows)

    ib.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
