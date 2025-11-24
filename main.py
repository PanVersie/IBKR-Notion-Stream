# main.py
#
# Primary IBKR → Notion snapshot runner.

import asyncio
import logging

from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr
from ibkr_marketdata import fetch_snapshot_rows
from notion_sync import upsert_rows
from config import IB_HOST, IB_PORT, IB_CLIENT_ID, DEFAULT_TICKERS
from utils.logging_setup import setup_logging


async def run_once():
    setup_logging("INFO")
    log = logging.getLogger("main")

    log.info("🚀 IBKR → Notion run starting (host=%s port=%s)", IB_HOST, IB_PORT)

    ib = await async_connect_ibkr(IB_HOST, IB_PORT, IB_CLIENT_ID, readonly=True)
    try:
        rows = await fetch_snapshot_rows(ib, DEFAULT_TICKERS)
        log.info("📦 fetched %s rows from IBKR: %s", len(rows), rows)

        snap_result = upsert_rows(rows)
        log.info("📝 Notion snapshot sync complete: %s", snap_result)
    finally:
        await async_disconnect_ibkr(ib)
        log.info("🔌 disconnected from IBKR")


if __name__ == "__main__":
    asyncio.run(run_once())
