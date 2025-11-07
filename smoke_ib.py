# smoke_ib.py — fixed for Python 3.14 + ib_insync/eventkit
import asyncio

# ✅ 1) Create and set event loop *before* ib_insync is imported anywhere
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

# ✅ 2) Now safe to import ibkr_connect
from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr

async def main():
    ib = await async_connect_ibkr()
    print("✅ IBKR connected:", ib.isConnected())
    await async_disconnect_ibkr(ib)

if __name__ == "__main__":
    asyncio.run(main())
