# run_live_snapshot.py
#
# One-off run: pull a snapshot for DEFAULT_TICKERS and push to Notion.

import asyncio

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr  # noqa: E402
from ibkr_marketdata import fetch_snapshot_rows  # noqa: E402
from notion_sync import upsert_rows  # noqa: E402
from config import IB_HOST, IB_PORT, IB_CLIENT_ID, DEFAULT_TICKERS  # noqa: E402


async def main() -> None:
    ib = await async_connect_ibkr(IB_HOST, IB_PORT, IB_CLIENT_ID, readonly=True)
    try:
        print(f"Connected? {ib.isConnected()} (host={IB_HOST} port={IB_PORT} clientId={IB_CLIENT_ID})")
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
    loop.run_until_complete(main())
