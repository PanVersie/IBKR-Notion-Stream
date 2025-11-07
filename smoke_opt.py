# smoke_opt.py — prove ASX .E options resolve + ATM call/put snapshot
# Replace entire file with this.

# 1) Create & set the event loop BEFORE any ib_insync import
import asyncio
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

from datetime import datetime, timezone
import math
from ib_insync import Stock, Option
from ibkr_connect import async_connect_ibkr, async_disconnect_ibkr  # your async helpers


def _closest(items, target):
    return min(items, key=lambda x: abs(float(x) - target))


def _yyyymmdd(s):
    # ib_insync accepts either yyyymmdd or yyyymm
    return s if len(s) == 8 else (s + "01")


async def _get_underlying_last(ib, sym: str):
    # qualify underlying asynchronously
    stk = Stock(sym, 'ASX', 'AUD', primaryExchange='ASX')
    (stk_q,) = await ib.qualifyContractsAsync(stk)
    # request a one-shot tick; ib.reqMktData is fine to call; then sleep briefly
    t = ib.reqMktData(stk_q, '', False, False)
    await asyncio.sleep(1.2)
    return t.last if t.last is not None else t.close


async def _get_opt_params(ib, sym: str):
    # IMPORTANT: use Async variant to avoid nested run_until_complete
    params_list = await ib.reqSecDefOptParamsAsync(sym, '', 'STK', 0)
    if not params_list:
        params_list = await ib.reqSecDefOptParamsAsync(f'{sym}.E', '', 'OPT', 0)
    return params_list[0] if params_list else None


async def _qualify_and_snap(ib, sym, expiry, strike, right):
    opt = Option(symbol=sym,
                 lastTradeDateOrContractMonth=expiry,
                 strike=round(float(strike), 2),
                 right=right, exchange='ASX', currency='AUD')
    (opt_q,) = await ib.qualifyContractsAsync(opt)
    tick = ib.reqMktData(opt_q, '106', False, False)  # option model (Greeks)
    await asyncio.sleep(1.5)
    return opt_q, tick


def _snap(t):
    g = getattr(t, 'modelGreeks', None)
    return dict(
        last=t.last, bid=t.bid, ask=t.ask,
        delta=getattr(g, 'delta', None),
        gamma=getattr(g, 'gamma', None),
        theta=getattr(g, 'theta', None),
        vega=getattr(g, 'vega', None),
    )


async def main():
    print("🧪 Starting Options (.E) smoke…")
    symbols = ['BHP', 'CSL', 'CBA']

    ib = await async_connect_ibkr()
    try:
        for sym in symbols:
            p = await _get_opt_params(ib, sym)
            if not p:
                print(f"❌ {sym}: no option params")
                continue

            expiries = sorted(p.expirations)
            expiry = _yyyymmdd(expiries[0])

            last = await _get_underlying_last(ib, sym) or 0.0
            strikes = sorted(float(s) for s in p.strikes)
            strike = _closest(strikes, last) if strikes else math.nan

            call_opt, call_tick = await _qualify_and_snap(ib, sym, expiry, strike, 'C')
            put_opt,  put_tick  = await _qualify_and_snap(ib, sym, expiry, strike, 'P')

            now = datetime.now(timezone.utc).isoformat()
            print(f"\n🔎 {sym} (.E)  expiry={expiry}  ATM≈{strike:.2f}  @ {now}")
            print("  CALL:", _snap(call_tick), " | conId:", call_opt.conId)
            print("  PUT :", _snap(put_tick),  " | conId:", put_opt.conId)
    finally:
        await async_disconnect_ibkr(ib)


if __name__ == "__main__":
    # Do NOT use asyncio.run() or nest_asyncio here.
    loop.run_until_complete(main())
