# smoke_opt.py  — Options “.E” smoke + filtering (ASX)
#
# NOTE: This is a smoke script only. It uses async_connect_ibkr
# and a single event loop (no asyncio.run, no extra loops).

import asyncio

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

import os  # noqa: E402
from typing import List, Tuple, Optional  # noqa: E402

from dotenv import load_dotenv  # noqa: E402
from ib_insync import IB, Stock, Option  # noqa: E402
from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr  # noqa: E402

load_dotenv()

# ---- Filters (tune here) ----------------------------------------------------
MIN_OI = int(os.getenv("FILTER_MIN_OI", "50"))                  # contracts
MIN_VOL = int(os.getenv("FILTER_MIN_VOL", "10"))                # contracts (daily)
MAX_SPREAD_PCT = float(os.getenv("FILTER_MAX_SPREAD_PCT", "3")) # %
DELTA_MIN = float(os.getenv("FILTER_DELTA_MIN", "0.25"))
DELTA_MAX = float(os.getenv("FILTER_DELTA_MAX", "0.45"))
MAX_EXPIRIES = int(os.getenv("FILTER_MAX_EXPIRIES", "3"))       # nearest N expiries to inspect
ATM_STRIKE_WINDOW = int(os.getenv("FILTER_ATM_STRIKE_WINDOW", "3"))  # strikes each side of ATM

# --- Tickers config (from .env) ---
DEFAULT_TICKERS = os.getenv("DEFAULT_TICKERS", "BHP,CSL,CBA")
TICKERS = [t.strip().upper() for t in DEFAULT_TICKERS.split(",") if t.strip()]
print(f"[cfg] TICKERS={TICKERS}")  # debug visibility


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
    under = Stock(sym, "ASX", "AUD", primaryExchange="ASX")
    cd = await ib.reqContractDetailsAsync(under)
    if not cd:
        print(f"❌ {sym}: no contract details on ASX")
        return out
    under = cd[0].contract

    # Underlying price from ticker snapshot
    ut = await ib.reqTickersAsync(under)
    u_last = ut[0].marketPrice() if ut else None
    if not u_last or u_last <= 0:
        u_last = 50.0  # crude fallback for smoke tests

    # 2) Get sec-def option params (expiries/strikes/exchanges)
    p = await ib.reqSecDefOptParamsAsync(under.symbol, "", "STK", under.conId)
    if not p:
        print(f"❌ {sym}: no option params")
        return out
    params = next((x for x in p if "ASX" in str(getattr(x, "exchange", "") or getattr(x, "exchanges", ""))), p[0])

    expiries = sorted(params.expirations)[:MAX_EXPIRIES]
    atm_strikes = pick_atm_strikes([float(s) for s in params.strikes], u_last, ATM_STRIKE_WINDOW)

    candidates: List[Tuple[Option, str]] = []
    for exp in expiries:
        for k in atm_strikes:
            for right in ("C", "P"):
                opt = Option(
                    symbol=sym,
                    lastTradeDateOrContractMonth=exp,
                    strike=k,
                    right=right,
                    exchange="ASX",
                    currency="AUD",
                    multiplier=cd[0].contract.multiplier or "100",
                )
                candidates.append((opt, exp))

    CHUNK = 20
    for i in range(0, len(candidates), CHUNK):
        chunk = candidates[i : i + CHUNK]
        tickers = await ib.reqTickersAsync(*[c[0] for c in chunk])

        for (opt, exp), tk in zip(chunk, tickers):
            bid = getattr(tk, "bid", None)
            ask = getattr(tk, "ask", None)
            oi = getattr(tk, "optionOpenInterest", None)
            vol = getattr(tk, "optionVolume", None)
            greeks = getattr(tk, "modelGreeks", None)
            delta = getattr(greeks, "delta", None) if greeks else None

            spread_pct = pct_spread(bid, ask)

            if spread_pct is None or spread_pct > MAX_SPREAD_PCT:
                continue
            if (oi is None) or (oi < MIN_OI):
                continue
            if (vol is None) or (vol < MIN_VOL):
                continue
            if not within(delta, DELTA_MIN, DELTA_MAX):
                continue

            out.append(
                {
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
                }
            )

        await asyncio.sleep(0.3)

    out.sort(
        key=lambda r: (
            r["Spread %"],
            -r["OI"],
            -r["Vol"],
            abs(r["Strike"] - r["Underlying"]),
        )
    )
    return out


async def main_async() -> None:
    symbols = TICKERS
    ib = await async_connect_ibkr(readonly=True)
    try:
        print(f"[cfg] Symbols from .env: {symbols}")
        print("🧪 Starting Options (.E) filtered smoke…")

        all_rows: List[dict] = []
        for sym in symbols:
            rows = await fetch_eligible_for_symbol(ib, sym)
            if rows:
                print(f"✅ {sym}: {len(rows)} eligible")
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

        print(f"\n📦 Total eligible rows: {len(all_rows)}")
    finally:
        await async_disconnect_ibkr(ib)


if __name__ == "__main__":
    loop.run_until_complete(main_async())
