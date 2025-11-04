# option_chain.py
#
# Build ONE option-row (ATM-ish) for the first ASX symbol.
# This is deliberately simple – just to prove the Notion options DB path.

from datetime import datetime, timezone
import logging
from ib_insync import Stock, Option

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


async def _get_opt_params_with_fallback(ib, symbol: str):
    """
    What IBKR chat told you:

    - try raw symbol first (STK)
    - if nothing comes back, try "<symbol>.E" as OPT

    This is now baked in.
    """
    # 1) try as equity
    params = await ib.reqSecDefOptParamsAsync(symbol, "", "STK", 0)
    if params:
        return symbol, params

    # 2) try the .E class
    opt_symbol = f"{symbol}.E"
    params = await ib.reqSecDefOptParamsAsync(opt_symbol, "", "OPT", 0)
    if params:
        return opt_symbol, params

    # 3) total failure
    return None, []


async def fetch_atm_option_row(ib, symbol: str) -> dict | None:
    """
    Return a dict ready for notion_options_sync.upsert_option_rows([...])

    If we can't resolve an option family, return None.
    """
    # qualify underlying first (MUST be async)
    stk = _make_asx_stock(symbol)
    await ib.qualifyContractsAsync(stk)

    # get option families, with .E fallback
    resolved_sym, params_list = await _get_opt_params_with_fallback(ib, symbol)
    if not params_list:
        logger.warning(
            "[option_chain] no option params for %s (tried %s and %s.E)",
            symbol,
            symbol,
            symbol,
        )
        return None

    # pick the first params block
    p = params_list[0]

    # choose a near expiry + strike in the middle
    # IBKR gives: expirations (set[str]), strikes (list[float])
    expiries = sorted(list(p.expirations))
    strikes = sorted(list(p.strikes))

    if not expiries or not strikes:
        logger.warning("[option_chain] no expiries/strikes for %s", resolved_sym)
        return None

    expiry = expiries[0]  # earliest
    mid_idx = len(strikes) // 2
    strike = strikes[mid_idx]

    # build the option contract (let's do CALL for now)
    opt = Option(
        symbol=symbol,  # underlying symbol stays clean
        lastTradeDateOrContractMonth=expiry.replace("-", ""),  # 2025-02-20 -> 20250220
        strike=float(strike),
        right="C",
        exchange=ASX_EXCHANGE,
        currency=ASX_CURRENCY,
        tradingClass=p.tradingClass,
    )

    # qualify the option too
    await ib.qualifyContractsAsync(opt)

    # request option market data
    ticker = ib.reqMktData(opt, "", False, False)
    await ib.sleep(1.0)

    # collect fields
    bid = float(ticker.bid) if ticker.bid is not None else float("nan")
    ask = float(ticker.ask) if ticker.ask is not None else float("nan")
    last = float(ticker.last) if ticker.last is not None else float("nan")

    # greeks might be missing on delayed data – guard everything
    delta = float(ticker.modelGreeks.delta) if getattr(ticker, "modelGreeks", None) and ticker.modelGreeks.delta is not None else float("nan")
    gamma = float(ticker.modelGreeks.gamma) if getattr(ticker, "modelGreeks", None) and ticker.modelGreeks.gamma is not None else float("nan")
    vega = float(ticker.modelGreeks.vega) if getattr(ticker, "modelGreeks", None) and ticker.modelGreeks.vega is not None else float("nan")
    theta = float(ticker.modelGreeks.theta) if getattr(ticker, "modelGreeks", None) and ticker.modelGreeks.theta is not None else float("nan")
    iv = float(ticker.modelGreeks.impliedVol) if getattr(ticker, "modelGreeks", None) and ticker.modelGreeks.impliedVol is not None else float("nan")

    ib.cancelMktData(opt)

    # map to your Notion columns (the ones in your screenshot)
    row = {
        "Name": f"{symbol} {expiry} {strike}C",
        "Underlying": symbol,
        "Type": "Call",          # select
        "Strike": float(strike),
        "Expiry": expiry,        # notion_options_sync will convert
        "Bid": bid,
        "Ask": ask,
        "Delta": delta,
        "Gamma": gamma,
        "Vega": vega,
        "Theta": theta,
        "Implied Volatility": iv,
        "Last Updated": datetime.now(timezone.utc).isoformat(),
        # the following are in your DB but we may leave blank / 0 for now:
        "Open Interest": 0,
        "Daily Volume": 0,
        "Source": "IBKR",
    }

    logger.info("[option_chain] built option row for %s → %s", symbol, row["Name"])
    return row
