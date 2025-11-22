# run_live_snapshot.py

import asyncio
# Python 3.14 + ib_insync fix
asyncio.set_event_loop(asyncio.new_event_loop())

from ib_insync import IB
from ibkr_marketdata import fetch_snapshot_rows
from notion_sync import upsert_rows
from config import DEFAULT_TICKERS, IB_HOST, IB_PORT, IB_CLIENT_ID


def main():
    ib = IB()
    ib.RequestTimeout = 10

    print(f"Connecting to {IB_HOST}:{IB_PORT} clientId={IB_CLIENT_ID}...")
    ib.connect(IB_HOST, IB_PORT, clientId=IB_CLIENT_ID, readonly=True)
    print("Connected?", ib.isConnected())

    if not ib.isConnected():
        print("Failed to connect to IBKR, aborting.")
        return

    # 1) Pull live snapshots from IBKR
    rows = ib.run(fetch_snapshot_rows(ib, DEFAULT_TICKERS))
    print("Snapshot rows from IBKR:")
    for r in rows:
        print("  ", r)

    # 2) Push them into Notion
    result = upsert_rows(rows)
    print("Notion upsert result:", result)

    ib.disconnect()
    print("Disconnected.")


if __name__ == "__main__":
    main()
