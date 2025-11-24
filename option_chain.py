# option_chain.py
#
# IBKR ASX option snapshot: fetch one ATM-ish option row with filters.

from datetime import datetime, timezone
import logging
from typing import Optional, Dict, Any

from ib_insync import Stock, Option, IB
from filters import allow_contract

logger = logging.getLogger(__name__)

ASX_EXCHANGE = "ASX"
ASX_CURRENCY = "AUD"


def _make_asx_stock(symbol: str) -> Stock:
    return Stock(
        symbol=symbol,
        exchange=ASX_EXCHANGE,
        primaryExchange=ASX_EXCHANGE,
        currency=ASX_CURRENCY,
    )


async def _get_opt_params_with_fallback(ib: IB, symbol: str):
    """
    Fallback logic:
    1. Try STK + raw symbol
    2. Try OPT + "<symbol>.E"
    Returns (resolved_symbol, secDefParamsList)
    """
    params = await ib.reqSecDefOptParamsAsync(symbol, "", "STK", 0)
    if params:
        return symbol, params

    opt_symbol = f"{symbol}.E"
    params = await ib.reqSecDefOptParamsAsync(opt_symbol, "", "OPT", 0)
    if params:
        return opt_symbol, params

    return None, []


async def fetch_atm_option_row(ib: IB, symbol: str) -> Optional[Dict[str, Any]]:
    """
    Fetch ONE ATM-ish option row for the given ASX symbol.

    Pure async ib_insync usage:
    - qualifyContractsAsync
    - reqTickersAsync
    - no ib.run, no manual loops, no streaming subscriptions.
    """

    # ---- Qualify underlying -------------------------------------------------
    stk = _make_asx_stock(symbol)
    qualified = await ib.qualifyContractsAsync(stk)
    if not qualified:
        logger.warning("[option_chain] Could not qualify %s", symbol)
        return None
    stk = qualified[0]

    # Underlying price from a ticker snapshot
    ut_list = await ib.reqTickersAsync(stk)
    tk_under = ut_list[0] if ut_list else None
    underlying_price = tk_under.marketPrice() if tk_under else None

    if not underlying_price or underlying_price <= 0:
        logger.warning("[option_chain] No underlying price for %s", symbol)
        return None

    # ---- Get option family --------------------------------------------------
    resolved_sym, params_list = await _get_opt_params_with_fallback(ib, symbol)
    if not params_list:
        logger.warning(
            "[option_chain] No option params for %s (tried %s and %s.E)",
            symbol, symbol, symbol,
        )
        return None

    p = params_list[0]
    expiries = sorted(list(p.expirations))
    strikes = sorted(float(s) for s in p.strikes if s is not None)

    if not expiries or not strikes:
        logger.warning("[option_chain] No expiries/strikes for %s", resolved_sym)
        return None

    # Earliest expiry + "mid" strike as crude ATM-ish selection for now
    expiry = expiries[0]
    mid_idx = len(strikes) // 2
    strike = float(strikes[mid_idx])

    expiry_ib = expiry.replace("-", "")

    opt = Option(
        symbol=symbol,
        lastTradeDateOrContractMonth=expiry_ib,
        strike=strike,
        right="C",
        exchange=ASX_EXCHANGE,
        currency=ASX_CURRENCY,
        tradingClass=p.tradingClass,
    )

    opt_q_list = await ib.qualifyContractsAsync(opt)
    if not opt_q_list:
        logger.warning("[option_chain] Could not qualify option for %s", symbol)
        return None
    opt = opt_q_list[0]

    # ---- Get option ticker snapshot -----------------------------------------
    ot_list = await ib.reqTickersAsync(opt)
    if not ot_list:
        logger.warning("[option_chain] No ticker for %s option", symbol)
        return None
    tk_opt = ot_list[0]

    bid = float(tk_opt.bid) if tk_opt.bid is not None else None
    ask = float(tk_opt.ask) if tk_opt.ask is not None else None
    last = float(tk_opt.last) if tk_opt.last is not None else None

    # Greeks and liquidity (if available)
    greeks = getattr(tk_opt, "modelGreeks", None)
    delta = float(greeks.delta) if greeks and greeks.delta is not None else None
    gamma = float(greeks.gamma) if greeks and greeks.gamma is not None else None
    vega = float(greeks.vega) if greeks and greeks.vega is not None else None
    theta = float(greeks.theta) if greeks and greeks.theta is not None else None
    iv = float(greeks.impliedVol) if greeks and greeks.impliedVol is not None else None

    oi_raw = getattr(tk_opt, "optionOpenInterest", None)
    vol_raw = getattr(tk_opt, "optionVolume", None)
    oi = int(oi_raw) if oi_raw is not None else 0
    vol = int(vol_raw) if vol_raw is not None else 0

    # ---- Apply your strict filters ------------------------------------------
    if not allow_contract(
        underlying_price=underlying_price,
        bid=bid,
        ask=ask,
        open_interest=oi,
        volume=vol,
        expiry=expiry,
        contract_type="C",
    ):
        logger.info("[option_chain] Filter rejected %s %s %sC", symbol, expiry, strike)
        return None

    now_iso = datetime.now(timezone.utc).isoformat()

    row = {
        "Name": f"{symbol} {expiry} {strike}C",
        "Underlying": symbol,
        "Right": "C",              # for notion_options_sync
        "Type": "Call",           # human-readable
        "Strike": strike,
        "Expiry": expiry,
        "Bid": bid,
        "Ask": ask,
        "Delta": delta,
        "Gamma": gamma,
        "Vega": vega,
        "Theta": theta,
        "Implied Volatility": iv,
        "Last Price": last,
        "Last Updated": now_iso,
        "Open Interest": oi,
        "Daily Volume": vol,
        "Underlying Price": underlying_price,
        "Source": "IBKR",
        "ConId": opt.conId,
    }

    logger.info("[option_chain] Built option row for %s → %s", symbol, row["Name"])
    return row
