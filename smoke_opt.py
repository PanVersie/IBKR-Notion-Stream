# smoke_opt.py  — Options “.E” smoke + filtering (ASX)
# Ensure an event loop exists before ib_insync/eventkit import chain
import asyncio
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())


import os
import asyncio
from datetime import datetime, timezone
from typing import List, Tuple, Optional

from dotenv import load_dotenv
load_dotenv()

# ---- Filters (tune here) ----------------------------------------------------
MIN_OI = int(os.getenv("FILTER_MIN_OI", "50"))                  # contracts
MIN_VOL = int(os.getenv("FILTER_MIN_VOL", "10"))                # contracts (daily)
MAX_SPREAD_PCT = float(os.getenv("FILTER_MAX_SPREAD_PCT", "3")) # %
DELTA_MIN = float(os.getenv("FILTER_DELTA_MIN", "0.25"))
DELTA_MAX = float(os.getenv("FILTER_DELTA_MAX", "0.45"))
MAX_EXPIRIES = int(os.getenv("FILTER_MAX_EXPIRIES", "3"))       # nearest N expiries to inspect
ATM_STRIKE_WINDOW = int(os.getenv("FILTER_ATM_STRIKE_WINDOW", "3"))  # strikes each side of ATM

# ---- Imports from local project ---------------------------------------------
# We use your existing async IBKR connect helpers to avoid event-loop clashes.
from ibkr_connect import async_connect_ibkr
from ib_insync import IB, Stock, Option, util

# --- Tickers config (from .env) ---
import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass  # ok if python-dotenv isn't installed; OS env still works

DEFAULT_TICKERS = os.getenv("DEFAULT_TICKERS", "BHP,CSL,CBA")
TICKERS = [t.strip() for t in DEFAULT_TICKERS.split(",") if t.strip()]
print(f"[cfg] TICKERS={TICKERS}")  # debug visibility


# ---- Helpers ----------------------------------------------------------------
def pct_spread(bid: Optional[float], ask: Optional[float]) -> Optional[float]:
    if bid is None or ask is None:
        return None
    if bid <= 0 or ask <= 0 or ask < bid:
        return None
    mid = (bid + ask) / 2
    if mid <= 0:
        return None
    return round((ask - bid) / mid * 100, 2)

def pick_atm_strikes(strikes: List[float], underlying_price: float, window: int) -> List[float]:
    # Sort strikes by proximity to underlying_price and take window each side
    strikes_sorted = sorted(strikes, key=lambda s: abs(s - underlying_price))
    core = sorted(strikes_sorted[: max(1, window * 2 + 1)])
    return core

def within(v: Optional[float], lo: float, hi: float) -> bool:
    return (v is not None) and (lo <= v <= hi)

def fmt_money(v: Optional[float]) -> str:
    return "—" if v is None else f"{v:.2f}"

def fmt_pct(v: Optional[float]) -> str:
    return "—" if v is None else f"{v:.2f}%"

# ---- Core snapshot routine ---------------------------------------------------
async def fetch_eligible_for_symbol(ib: IB, sym: str) -> List[dict]:
    """
    For one ASX stock symbol:
    - qualify underlying
    - discover option params
    - choose nearest expiries & ATM-ish strikes
    - snapshot both calls & puts
    - filter by our rules (spread, OI, VOL, delta)
    Returns a list of qualifying contract dicts.
    """
    out: List[dict] = []

    # 1) Qualify the underlying stock on ASX
    under = Stock(sym, 'ASX', 'AUD', primaryExchange='ASX')
    cd = await ib.reqContractDetailsAsync(under)
    if not cd:
        print(f"❌ {sym}: no contract details on ASX")
        return out
    under = cd[0].contract

    # Get a delayed/snapshot tick for underlying to find ATM
    ut = await ib.reqTickersAsync(under)
    u_last = ut[0].marketPrice() if ut else None
    if not u_last or u_last <= 0:
        # fall back to reference price if marketPrice missing
        u_last = cd[0].minTick * round(cd[0].contract.conId % 50) or 50.0

    # 2) Get sec-def option params (expiries/strikes/exchanges)
    p = await ib.reqSecDefOptParamsAsync(under.symbol, '', 'STK', under.conId)
    if not p:
        print(f"❌ {sym}: no option params")
        return out
    # Prefer ASX exchange set. Fallback to first
    params = next((x for x in p if 'ASX' in str(getattr(x, 'exchange', '') or getattr(x, 'exchanges', ''))), p[0])


    # Nearest N expiries
    expiries = sorted(params.expirations)[:MAX_EXPIRIES]
    # ATM-ish strike set
    atm_strikes = pick_atm_strikes([float(s) for s in params.strikes], u_last, ATM_STRIKE_WINDOW)

    # 3) Build a small grid of candidate options and snapshot them
    candidates: List[Tuple[Option, str]] = []
    for exp in expiries:
        for k in atm_strikes:
            for right in ('C', 'P'):
                opt = Option(
                    symbol=sym, lastTradeDateOrContractMonth=exp,
                    strike=k, right=right, exchange='ASX', currency='AUD',
                    multiplier=cd[0].contract.multiplier or '100'  # IB sometimes requires this
                )
                candidates.append((opt, exp))

    # Snapshot tickers (batching: still request per-contract)
    # NOTE: For reliability we do in small waves.
    CHUNK = 20
    for i in range(0, len(candidates), CHUNK):
        chunk = candidates[i:i+CHUNK]
        tickers = await ib.reqTickersAsync(*[c[0] for c in chunk])

        for (opt, exp), tk in zip(chunk, tickers):
            # Some fields may be missing with delayed data
            bid = getattr(tk, "bid", None)
            ask = getattr(tk, "ask", None)
            oi = getattr(tk, "optionOpenInterest", None)
            vol = getattr(tk, "optionVolume", None)
            greeks = getattr(tk, "modelGreeks", None)
            delta = getattr(greeks, "delta", None) if greeks else None

            spread_pct = pct_spread(bid, ask)

            # Apply code-side filters
            if spread_pct is None or spread_pct > MAX_SPREAD_PCT:
                continue
            if (oi is None) or (oi < MIN_OI):
                continue
            if (vol is None) or (vol < MIN_VOL):
                continue
            if not within(delta, DELTA_MIN, DELTA_MAX):
                continue

            out.append({
                "Symbol": sym,
                "Expiry": exp,
                "Right": opt.right,
                "Strike": float(opt.strike),
                "Bid": bid,
                "Ask": ask,
                "Spread %": spread_pct,
                "OI": oi,
                "Vol": vol,
                "Delta": delta,
                "Underlying": u_last,
            })

        # polite pacing
        await asyncio.sleep(0.3)

    # Sort (best first): lowest spread, then higher OI/Vol, then nearest strike to ATM
    out.sort(key=lambda r: (
        r["Spread %"],
        -r["OI"],
        -r["Vol"],
        abs(r["Strike"] - r["Underlying"])
    ))
    return out

# ---- Main driver -------------------------------------------------------------
async def main_async():
    symbols = os.getenv("DEFAULT_TICKERS", "BHP,CSL,CBA").split(",")
    symbols = [s.strip().upper() for s in symbols if s.strip()]
    ib = await async_connect_ibkr(readonly=True)
    print(f"[cfg] Symbols from .env: {symbols}")

    try:
        print("🧪 Starting Options (.E) filtered smoke…")
        all_rows: List[dict] = []
        for sym in symbols:
            rows = await fetch_eligible_for_symbol(ib, sym)
            if rows:
                print(f"✅ {sym}: {len(rows)} eligible")
                # show top 3 per symbol as a quick smoke
                for r in rows[:3]:
                    print(
                        f"  {sym} {r['Right']} {r['Expiry']} "
                        f"K={r['Strike']:.2f}  "
                        f"Bid/Ask {fmt_money(r['Bid'])}/{fmt_money(r['Ask'])}  "
                        f"Spr {fmt_pct(r['Spread %'])}  "
                        f"Δ {fmt_money(r['Delta'])}  "
                        f"OI {r['OI']}  Vol {r['Vol']}"
                    )
            else:
                print(f"❌ {sym}: no contracts passed filters (data may be delayed/missing)")
            all_rows.extend(rows)

        # Summary line for quick scanning
        print(f"\n📦 Total eligible rows: {len(all_rows)}")
    finally:
        ib.disconnect()

# We intentionally avoid asyncio.run() to prevent "loop already running".
if __name__ == "__main__":
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(main_async())
