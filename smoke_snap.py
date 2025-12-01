# smoke_snap.py
#
# Simple snapshot smoke: pull DEFAULT_TICKERS and print the rows.

import asyncio

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr  # noqa: E402
from ibkr_marketdata import fetch_snapshot_rows  # noqa: E402
from config import DEFAULT_TICKERS  # noqa: E402


async def main() -> None:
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
    loop.run_until_complete(main())
