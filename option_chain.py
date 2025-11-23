# option_chain.py
#
# Full rewritten version with Pan's strict ASX filter rules.
# Built for IBKR option chain snapshots, delayed or live.

from datetime import datetime, timezone
import logging
from typing import Optional, Dict, Any

from ib_insync import Stock, Option
from filters import allow_contract

logger = logging.getLogger(__name__)

ASX_EXCHANGE = "ASX"
ASX_CURRENCY = "AUD"


# ----------------------------------------------------------
# Helpers
# ----------------------------------------------------------

def _make_asx_stock(symbol: str) -> Stock:
    return Stock(
        symbol=symbol,
        exchange=ASX_EXCHANGE,
        primaryExchange=ASX_EXCHANGE,
        currency=ASX_CURRENCY,
    )


async def _get_opt_params_with_fallback(ib, symbol: str):
    """
    Fallback logic:
    1. Try STK + raw symbol
    2. Try OPT + "<symbol>.E"
    3. Return (resolved_symbol, secDefParamsList)
    """
    # 1) Raw equity
    params = await ib.reqSecDefOptParamsAsync(symbol, "", "STK", 0)
    if params:
        return symbol, params

    # 2) .E class
    opt_symbol = f"{symbol}.E"
    params = await ib.reqSecDefOptParamsAsync(opt_symbol, "", "OPT", 0)
    if params:
        return opt_symbol, params

    # 3) Failure
    return None, []


# ----------------------------------------------------------
# Main function
# ----------------------------------------------------------

async def fetch_atm_option_row(ib, symbol: str) -> Optional[Dict[str, Any]]:
    """
    Fetch ONE ATM-ish option row for the given ASX symbol.
    Returns None if:
        - no option family exists
        - no strikes/expiries
        - filter rejects the contract
    """

    # ---- Qualify underlying -------------------------------------------------
    stk = _make_asx_stock(symbol)
    await ib.qualifyContractsAsync(stk)

    # Request the underlying MKT data to infer underlying_price
    tk_under = ib.reqMktData(stk, "", False, False)
    await ib.sleep(0.8)

    underlying_price = tk_under.last if tk_under.last is not None else None
    if underlying_price is None:
        logger.warning("[option_chain] No underlying price for %s", symbol)
        return None

    # ---- Get option family --------------------------------------------------
    resolved_sym, params_list = await _get_opt_params_with_fallback(ib, symbol)
    if not params_list:
        logger.warning(
            "[option_chain] No option params for %s (tried %s and %s.E)",
            symbol, symbol, symbol,
        )
        ib.cancelMktData(stk)
        return None

    p = params_list[0]  # take the first secDef block

    expiries = sorted(list(p.expirations))
    strikes = sorted(list(p.strikes))

    if not expiries or not strikes:
        logger.warning("[option_chain] No expiries/strikes for %s", resolved_sym)
        ib.cancelMktData(stk)
        return None

    # ---- Pick earliest expiry + ATM-ish strike ------------------------------
    expiry = expiries[0]  # earliest
    mid_idx = len(strikes) // 2
    strike = float(strikes[mid_idx])

    # Convert "YYYY-MM-DD" → "YYYYMMDD"
    expiry_ib = expiry.replace("-", "")

    # ---- Build option contract (CALL for now) -------------------------------
    opt = Option(
        symbol=symbol,
        lastTradeDateOrContractMonth=expiry_ib,
        strike=strike,
        right="C",                    # CALL only for now
        exchange=ASX_EXCHANGE,
        currency=ASX_CURRENCY,
        tradingClass=p.tradingClass,
    )

    await ib.qualifyContractsAsync(opt)

    # ---- Get option tick -----------------------------------------------
    tk_opt = ib.reqMktData(opt, "", False, False)
    await ib.sleep(1.0)

    bid = float(tk_opt.bid) if tk_opt.bid is not None else None
    ask = float(tk_opt.ask) if tk_opt.ask is not None else None
    last = float(tk_opt.last) if tk_opt.last is not None else None

    # Greeks may not be available (delayed data)
    greeks = getattr(tk_opt, "modelGreeks", None)
    delta = float(greeks.delta) if greeks and greeks.delta is not None else None
    gamma = float(greeks.gamma) if greeks and greeks.gamma is not None else None
    vega = float(greeks.vega) if greeks and greeks.vega is not None else None
    theta = float(greeks.theta) if greeks and greeks.theta is not None else None
    iv = float(greeks.impliedVol) if greeks and greeks.impliedVol is not None else None

    # ---- Apply your strict filters ------------------------------------------
    # OI/Vol placeholders for now (IBKR doesn't supply them in snapshot)
    oi = 0
    vol = 0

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
        ib.cancelMktData(stk)
        ib.cancelMktData(opt)
        return None

    # ---- Prepare row for Notion --------------------------------------------
    now_iso = datetime.now(timezone.utc).isoformat()

    row = {
        "Name": f"{symbol} {expiry} {strike}C",
        "Underlying": symbol,
        "Type": "Call",
        "Strike": strike,
        "Expiry": expiry,
        "Bid": bid,
        "Ask": ask,
        "Delta": delta,
        "Gamma": gamma,
        "Vega": vga,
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

    # ---- Cleanup ------------------------------------------------------------
    ib.cancelMktData(stk)
    ib.cancelMktData(opt)

    logger.info(
        "[option_chain] Built option row for %s → %s",
        symbol, row["Name"]
    )

    return row
