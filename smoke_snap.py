# smoke_snap.py

import asyncio
# Python 3.14 + ib_insync fix
asyncio.set_event_loop(asyncio.new_event_loop())

from ib_insync import IB
from ibkr_marketdata import fetch_snapshot_rows
from config import DEFAULT_TICKERS


if __name__ == "__main__":
    ib = IB()
    ib.RequestTimeout = 10

    print("Connecting...")
    ib.connect("127.0.0.1", 4002, clientId=77, readonly=True)
    print("Connected?", ib.isConnected())

    if ib.isConnected():
        rows = ib.run(fetch_snapshot_rows(ib, DEFAULT_TICKERS))
        print(rows)

    ib.disconnect()
    print("Disconnected.")
