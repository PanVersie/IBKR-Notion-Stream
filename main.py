# main.py
#
# Primary IBKR → Notion snapshot runner.
# Single event loop, async end-to-end.

import asyncio

# Create one loop and make it the default BEFORE importing ib_insync via ibkr_connect
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

import logging
from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr
from ibkr_marketdata import fetch_snapshot_rows
from notion_sync import upsert_rows
from config import IB_HOST, IB_PORT, IB_CLIENT_ID, DEFAULT_TICKERS
from utils.logging_setup import setup_logging

# ---------------------------------------------------------------------------
# Symbols to scan
# ---------------------------------------------------------------------------

SYMBOLS: list[str] = [
    # Your ASX universe list ↓
    "AGL", "ALD", "ALL", "AMC", "AMP", "ANZ", "APA", "APX", "ARB", "ASX",
    "AZJ", "BHP", "BPT", "BRN", "BSL", "CBA", "CCL", "CHC", "CIM", "COL",
    "CPU", "CSR", "CSL", "CTX", "CWY", "DMP", "DOW", "EVN", "FMG", "FPH",
    "GMG", "GOZ", "GPT", "HVN", "IAG", "IPL", "JHX", "LLC", "LYC", "MGR",
    "MIN", "MPL", "MQG", "NAB", "NCM", "NST", "ORG", "ORI", "OSH", "OZL",
    "PME", "PMV", "QAN", "QBE", "REA", "REH", "RHC", "RIO", "RMD", "SBM",
    "SCG", "SEK", "SGP", "SHL", "S32", "SOL", "STO", "SUN", "SYD", "TCL",
    "TLS", "TNE", "TPM", "URW", "VAS", "WBC", "WES", "WHC", "WOR", "WOW",
    "WPL", "XRO"
]


async def run_once() -> None:
    setup_logging("INFO")
    log = logging.getLogger("main")

    log.info(
        "🚀 IBKR → Notion run starting (host=%s port=%s clientId=%s)",
        IB_HOST,
        IB_PORT,
        IB_CLIENT_ID,
    )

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
    loop.run_until_complete(run_once())
