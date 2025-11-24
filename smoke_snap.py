# smoke_snap.py
#
# Simple snapshot smoke: pull DEFAULT_TICKERS and print the rows.

import asyncio

from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr
from ibkr_marketdata import fetch_snapshot_rows
from config import DEFAULT_TICKERS


async def main():
    ib = await async_connect_ibkr()
    try:
        print("Connected?", ib.isConnected())
        rows = await fetch_snapshot_rows(ib, DEFAULT_TICKERS)
        print("Rows:")
        for r in rows:
            print("  ", r)
    finally:
        await async_disconnect_ibkr(ib)
        print("Disconnected.")


if __name__ == "__main__":
    asyncio.run(main())
