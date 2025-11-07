# smoke_snap.py — async-safe IBKR → Notion snapshot smoke test
import asyncio

# Create & set event loop before importing ib_insync
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr
from ibkr_marketdata import fetch_snapshot_rows
from notion_sync import upsert_rows
from config import DEFAULT_TICKERS

async def main_async():
    print("🌡️  Starting Market Snapshots smoke test…")
    ib = await async_connect_ibkr()
    try:
        rows = await fetch_snapshot_rows(ib, symbols=DEFAULT_TICKERS)
        print(f"📦 fetched {len(rows)} rows:", rows)
    finally:
        await async_disconnect_ibkr(ib)

    result = upsert_rows(rows)
    print("📝 Notion snapshot sync:", result)

if __name__ == "__main__":
    asyncio.run(main_async())
