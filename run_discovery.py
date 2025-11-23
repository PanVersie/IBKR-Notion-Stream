# run_discovery.py

import asyncio
from ib_insync import IB
from discover_optionables import update_optionable_universe

async def main():
    ib = IB()
    ib.connect("127.0.0.1", 4002, clientId=120, readonly=True)

    updated_list = await update_optionable_universe(ib)
    print("Final Universe:", updated_list)

    ib.disconnect()

asyncio.run(main())
