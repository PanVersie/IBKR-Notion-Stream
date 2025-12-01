# run_option_live.py
#
# Fetch a single ATM option for the first DEFAULT_TICKER
# and push it into the Notion options DB.

import asyncio

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr  # noqa: E402
from option_chain import fetch_atm_option_row  # noqa: E402
from notion_options_sync import upsert_option_rows  # noqa: E402
from config import IB_HOST, IB_PORT, IB_CLIENT_ID, DEFAULT_TICKERS  # noqa: E402


async def main() -> None:
    ib = await async_connect_ibkr(IB_HOST, IB_PORT, IB_CLIENT_ID, readonly=True)
    try:
        symbol = DEFAULT_TICKERS[0]
        print(f"Fetching ATM option for {symbol}...")

        row = await fetch_atm_option_row(ib, symbol)

        if not row:
            print("No option data returned.")
            return

        print("Option row:", row)
        result = upsert_option_rows([row])
        print("Notion options upsert result:", result)
    finally:
        await async_disconnect_ibkr(ib)
        print("Disconnected.")


if __name__ == "__main__":
    loop.run_until_complete(main())
