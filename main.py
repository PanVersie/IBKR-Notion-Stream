# main.py
import logging
import asyncio

from ibkr_connect import connect_ibkr, disconnect_ibkr
from ibkr_marketdata import fetch_snapshot_rows
from notion_sync import upsert_rows
from config import (
    IB_HOST,
    IB_PORT,
    IB_CLIENT_ID,
    DEFAULT_TICKERS,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("main")


async def run_once():
    log.info("🚀 IBKR → Notion run starting (host=%s port=%s)", IB_HOST, IB_PORT)

    # 1) connect to IBKR
    ib = await connect_ibkr(IB_HOST, IB_PORT, IB_CLIENT_ID)

    # 2) pull market snapshot for the 3 symbols
    rows = await fetch_snapshot_rows(ib, DEFAULT_TICKERS)
    log.info("📦 fetched %s rows from IBKR: %s", len(rows), rows)

    # 3) write to Notion (snapshot DB)
    snap_result = upsert_rows(rows)
    log.info("📝 Notion snapshot sync complete: %s", snap_result)

    # 4) DISABLE options for now (they are throwing 400 + async loop issues)
    #    When ready, re-enable like this:
    # from option_chain import fetch_atm_option_row
    # from notion_options_sync import upsert_option_rows
    # first_symbol = DEFAULT_TICKERS[0]
    # opt_row = await fetch_atm_option_row(ib, first_symbol)
    # opt_result = upsert_option_rows([opt_row])
    # log.info("📝 Notion options sync: %s", opt_result)

    # 5) disconnect cleanly
    await disconnect_ibkr(ib)
    log.info("🔌 disconnected from IBKR")


if __name__ == "__main__":
    # Python 3.14 / ib_insync: always create our own loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(run_once())
    loop.close()
