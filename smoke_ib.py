# smoke_ib.py
#
# Minimal async smoke test: can we connect & disconnect from IBKR?

import asyncio
from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr


async def main():
    ib = await async_connect_ibkr()
    try:
        print("✅ IBKR connected:", ib.isConnected())
    finally:
        await async_disconnect_ibkr(ib)


if __name__ == "__main__":
    asyncio.run(main())
