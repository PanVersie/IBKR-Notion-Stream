# run_live_snapshot.py
#
# One-off run: pull a snapshot for DEFAULT_TICKERS and push to Notion.

import asyncio

from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr
from ibkr_marketdata import fetch_snapshot_rows
from notion_sync import upsert_rows
from config import IB_HOST, IB_PORT, IB_CLIENT_ID, DEFAULT_TICKERS


async def main():
    ib = await async_connect_ibkr(IB_HOST, IB_PORT, IB_CLIENT_ID, readonly=True)
    try:
        print(f"Connected? {ib.isConnected()}")
        rows = await fetch_snapshot_rows(ib, DEFAULT_TICKERS)
        print("Snapshot rows from IBKR:")
        for r in rows:
            print("  ", r)

        result = upsert_rows(rows)
        print("Notion upsert result:", result)
    finally:
        await async_disconnect_ibkr(ib)
        print("Disconnected.")


if __name__ == "__main__":
    asyncio.run(main())
