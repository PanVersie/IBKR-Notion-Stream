# run_discovery.py
#
# Executes the discovery process to identify which ASX tickers
# actually have option chains on IBKR.

import asyncio

from asx_universe import ASX_UNIVERSE
from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr
from discover_optionables import discover_optionables


async def main():
    ib = await async_connect_ibkr()
    try:
        print(f"Connecting to IBKR for discovery over {len(ASX_UNIVERSE)} tickers...")
        optionables = await discover_optionables(ib, ASX_UNIVERSE)
        print(f"[Discovery] Valid optionable tickers: {len(optionables)}")
        print(optionables)
    finally:
        await async_disconnect_ibkr(ib)


if __name__ == "__main__":
    asyncio.run(main())
