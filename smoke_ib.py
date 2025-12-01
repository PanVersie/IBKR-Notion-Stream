# smoke_ib.py
#
# Minimal async smoke test: can we connect & disconnect from IBKR cleanly?

import asyncio

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr  # noqa: E402


async def main() -> None:
    ib = await async_connect_ibkr()
    try:
        print("✅ IBKR connected:", ib.isConnected())
    finally:
        await async_disconnect_ibkr(ib)
        print("Disconnected.")


if __name__ == "__main__":
    loop.run_until_complete(main())
