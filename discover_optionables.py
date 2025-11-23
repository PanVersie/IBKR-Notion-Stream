# discover_optionables.py
#
# Dynamic validation of ASX optionable universe.
# Validates your static seed list via IBKR secDefOptParams
# and writes out a clean cache file.
#
# Usage:
#   from discover_optionables import update_optionable_universe
#   universe = await update_optionable_universe(ib)
#

import json
import os
from datetime import datetime
from typing import List, Dict, Any

CACHE_PATH = "./asx_optionable_cache.json"

# Your 113-ticker seed universe (hardcoded)
SEED_UNIVERSE = [
    "A2M","AGL","ALD","ALL","AMC","AMP","ANN","ANZ","AP","APA",
    "ASX","AZJ","BEN","BGL","BHP","BOQ","BPT","BSL","BXB","CAR",
    "CBA","CHN","COL","CPU","CSL","CTD","CWY","DMP","DNL","DRO",
    "DXS","EDV","EVN","FLT","FMG","FPH","GMG","GPT","GYG","HUB",
    "HVN","IAG","IEL","IFL","IGO","ILU","IVV","JBH","JHX","LLC",
    "LOV","LYC","MGR","MIN","MPL","MQG","MSB","MTS","NAB","NDQ",
    "NEC","NHC","NST","NWL","NXT","ORG","ORI","PDN","PLS","PNI",
    "PRU","QAN","QBE","QUB","REH","RHC","RIO","RRL","S32","SCG",
    "SDF","SEK","SFR","SGH","SGM","SGP","SGR","SHL","SIG","SOL",
    "STO","STW","SUN","TAH","TCL","TLC","TLS","TLX","TNE","TPG",
    "TWE","VAU","VGS","WBC","WDS","WES","WHC","WOR","WOW","WTC",
    "XRO","YAL","ZIP"
]


# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------

def _load_cache() -> Dict[str, Any]:
    if not os.path.exists(CACHE_PATH):
        return {
            "last_updated": None,
            "optionable": [],
        }
    with open(CACHE_PATH, "r") as f:
        return json.load(f)


def _save_cache(data: Dict[str, Any]):
    with open(CACHE_PATH, "w") as f:
        json.dump(data, f, indent=2)


async def _is_optionable(ib, symbol: str) -> bool:
    """
    A ticker is optionable if IBKR returns non-empty SecDef Params.
    """
    try:
        params = await ib.reqSecDefOptParamsAsync(symbol, "", "STK", 0)
        return len(params) > 0
    except Exception:
        return False


# ------------------------------------------------------------
# Main Logic
# ------------------------------------------------------------

async def update_optionable_universe(ib) -> List[str]:
    """
    Validate the static seed universe using IBKR.
    Detect:
      - new optionable tickers
      - removed optionable tickers
    Write to cache.
    Return cleaned universe list.
    """
    cache = _load_cache()
    old_list = cache.get("optionable", [])

    validated: List[str] = []
    added: List[str] = []
    removed: List[str] = []

    print(f"[Discovery] Validating {len(SEED_UNIVERSE)} ASX tickers…")

    for sym in SEED_UNIVERSE:
        opt = await _is_optionable(ib, sym)
        if opt:
            validated.append(sym)
            if sym not in old_list:
                added.append(sym)
        else:
            if sym in old_list:
                removed.append(sym)

    # Log summary
    print(f"[Discovery] Valid optionable tickers: {len(validated)}")
    if added:
        print(f"[Discovery] Newly optionable: {added}")
    if removed:
        print(f"[Discovery] No longer optionable: {removed}")

    # Save new cache
    cache = {
        "last_updated": datetime.utcnow().isoformat(),
        "optionable": validated,
    }
    _save_cache(cache)

    return validated
