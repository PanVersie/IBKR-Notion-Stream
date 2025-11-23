# run_discovery.py
#
# Executes the discovery process to identify which ASX tickers
# actually have option chains on IBKR.

import asyncio
from discover_optionables import run_discovery
from asx_universe import ASX_UNIVERSE   # your 113-ticker list


if __name__ == "__main__":
    asyncio.run(run_discovery(ASX_UNIVERSE))
