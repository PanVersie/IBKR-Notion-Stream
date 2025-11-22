# run_option_live.py

import asyncio
# Python 3.14 + ib_insync fix
asyncio.set_event_loop(asyncio.new_event_loop())

from ib_insync import IB
from option_chain import fetch_atm_option_row
from notion_options_sync import upsert_option_rows
from config import IB_HOST, IB_PORT, IB_CLIENT_ID, DEFAULT_TICKERS


def main():
    ib = IB()
    ib.RequestTimeout = 15

    print(f"Connecting to {IB_HOST}:{IB_PORT} clientId={IB_CLIENT_ID}...")
    ib.connect(IB_HOST, IB_PORT, clientId=IB_CLIENT_ID, readonly=True)
    print("Connected?", ib.isConnected())

    if not ib.isConnected():
        print("Failed to connect to IBKR, aborting.")
        return

    # For now, just take the first default ticker (eg BHP)
    symbol = DEFAULT_TICKERS[0]
    print(f"Fetching ATM option for {symbol}...")

    row = ib.run(fetch_atm_option_row(ib, symbol))

    if not row:
        print("No option data returned.")
    else:
        print("Option row:", row)
        result = upsert_option_rows([row])
        print("Notion options upsert result:", result)

    ib.disconnect()
    print("Disconnected.")


if __name__ == "__main__":
    main()
