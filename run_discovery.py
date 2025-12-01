# run_discovery.py
#
# Executes the discovery process to identify which ASX tickers
# actually have option chains on IBKR.

import asyncio

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

from asx_universe import ASX_UNIVERSE  # noqa: E402
from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr  # noqa: E402
from discover_optionables import discover_optionables  # noqa: E402


async def main() -> None:
    ib = await async_connect_ibkr()
    try:
        print(f"[Discovery] Validating {len(ASX_UNIVERSE)} ASX tickers…")
        optionables = await discover_optionables(ib, ASX_UNIVERSE)
        print(f"[Discovery] Valid optionable tickers: {len(optionables)}")
        print(optionables)
    finally:
        await async_disconnect_ibkr(ib)
        print("Disconnected from IBKR.")


if __name__ == "__main__":
    loop.run_until_complete(main())
