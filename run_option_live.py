# run_option_live.py
"""
Live ASX option scan → Notion

Flow (per symbol):
  1. Connect to IBKR via ibkr_connect.get_ibkr_client().
  2. Build an ASX stock contract for the underlying.
  3. Fetch a live-ish underlying price.
  4. Request option chain definitions via reqSecDefOptParams.
  5. Build a meta DataFrame of all (expiry, right, strike, dte).
  6. Select ATM ±10 strikes across ALL expiries in 14–60 DTE.
  7. Qualify those option contracts and request market data.
  8. Apply tradeability filters.
  9. Push survivors to Notion Option Chains DB.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, UTC
from typing import List, Tuple, Dict, Any

import pandas as pd

# --- Python 3.14 asyncio compatibility ---------------------------------------
try:
    asyncio.get_event_loop()
except RuntimeError:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

from ib_insync import IB, Stock, Option

from ibkr_connect import get_ibkr_client
from option_chain import select_window_around_atm
from filters import apply_filters, DEFAULT_CONFIG
from notion_sync import push_options_to_notion


logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)


# Symbols to scan this run
SYMBOLS: List[str] = [
    "BHP",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_asx_stock(symbol: str) -> Stock:
    """Build an ASX stock contract."""
    return Stock(
        symbol=symbol,
        exchange="ASX",
        primaryExchange="ASX",
        currency="AUD",
    )


def get_underlying_price(ib: IB, stock: Stock, retries: int = 3, delay: float = 1.0) -> float:
    """
    Return the first usable live price (last/close/marketPrice),
    otherwise raise RuntimeError after retries.
    """
    for attempt in range(1, retries + 1):
        ticker = ib.reqMktData(stock, "", False, False)
        ib.sleep(delay)

        last = ticker.last
        close = ticker.close
        mkt = ticker.marketPrice()

        candidates = [p for p in (last, close, mkt) if p is not None and p > 0]

        if candidates:
            price = float(candidates[0])
            log.info(
                "%s: underlying price = %.4f (attempt %d, from last/close/marketPrice)",
                stock.symbol,
                price,
                attempt,
            )
            ib.cancelMktData(stock)
            return price

        log.warning(
            "%s: no valid price on attempt %d (last=%s, close=%s, mkt=%s)",
            stock.symbol,
            attempt,
            last,
            close,
            mkt,
        )
        ib.cancelMktData(stock)

    raise RuntimeError(f"Could not get a valid price for {stock.symbol}")


def _parse_expiry_to_date(expiry: str) -> date:
    expiry = expiry.strip()
    if "-" in expiry:
        return datetime.strptime(expiry, "%Y-%m-%d").date()
    return datetime.strptime(expiry, "%Y%m%d").date()


def build_option_chain_meta(ib: IB, stock: Stock) -> tuple[pd.DataFrame, Any]:
    """
    Hit reqSecDefOptParams → produce full meta chain for ETOs.
    """
    # Ensure valid conId
    if not getattr(stock, "conId", 0):
        qualified = ib.qualifyContracts(stock)
        if not qualified:
            raise RuntimeError(f"Could not qualify underlying {stock.symbol}")
        stock = qualified[0]
        log.info("%s: qualified stock conId=%s", stock.symbol, stock.conId)

    # Request ASX option parameters
    chains = ib.reqSecDefOptParams(
        stock.symbol,
        "",
        stock.secType,
        stock.conId,
    )

    if not chains:
        log.warning("%s: no option params returned.", stock.symbol)
        raise RuntimeError(f"No option params for {stock.symbol}")

    # Prefer ASX chain
    params = None
    for c in chains:
        if c.exchange == "ASX":
            params = c
            break
    if params is None:
        params = chains[0]

    # Log chain summary
    log.info(
        "%s: optionability — exchange=%s tradingClass=%s multiplier=%s expiries=%d strikes=%d",
        stock.symbol,
        params.exchange,
        getattr(params, "tradingClass", "?"),
        params.multiplier,
        len(params.expirations),
        len(params.strikes),
    )

    # Build meta chain
    rows: list[dict] = []
    today = datetime.now(UTC).date()  # FIXED

    for expiry_str in sorted(params.expirations):
        expiry_date = datetime.strptime(expiry_str, "%Y%m%d").date()
        dte = (expiry_date - today).days

        for strike in params.strikes:
            for right in ("C", "P"):
                rows.append(
                    {
                        "symbol": stock.symbol,
                        "expiry": expiry_date,
                        "lastTradeDateOrContractMonth": expiry_str,
                        "right": right,
                        "strike": float(strike),
                        "dte": dte,
                    }
                )

    meta_df = pd.DataFrame(rows)

    log.info(
        "%s: built meta chain: %d contracts (%d expiries, %d strikes)",
        stock.symbol,
        len(meta_df),
        len(params.expirations),
        len(params.strikes),
    )

    return meta_df, params


def qualify_option_window(
    ib: IB,
    window_df: pd.DataFrame,
    exchange: str = "ASX",
) -> Tuple[pd.DataFrame, List[Option]]:
    """Qualify all contracts in the ATM window."""
    if window_df.empty:
        return window_df, []

    contracts: List[Option] = []
    for _, row in window_df.iterrows():
        opt = Option(
            symbol=row["symbol"],
            lastTradeDateOrContractMonth=row["lastTradeDateOrContractMonth"],
            strike=float(row["strike"]),
            right=row["right"],
            exchange=exchange,
            currency="AUD",
        )
        contracts.append(opt)

    qualified = ib.qualifyContracts(*contracts)

    conid_map: Dict[Tuple[str, str, float], int] = {}
    for qc in qualified:
        key = (
            qc.lastTradeDateOrContractMonth,
            qc.right,
            float(qc.strike),
        )
        conid_map[key] = qc.conId

    window_df = window_df.copy()
    con_ids = []
    for _, row in window_df.iterrows():
        key = (
            row["lastTradeDateOrContractMonth"],
            row["right"],
            float(row["strike"]),
        )
        con_ids.append(conid_map.get(key))

    window_df["conId"] = con_ids

    before = len(window_df)
    window_df = window_df[window_df["conId"].notna()].reset_index(drop=True)
    after = len(window_df)

    log.info(f"{window_df['symbol'].iloc[0]}: qualified {after}/{before} contracts in window")

    return window_df, qualified


def request_market_data_for_window(
    ib: IB,
    window_df: pd.DataFrame,
    contracts: List[Option],
) -> pd.DataFrame:
    """Pull bid/ask/vol/OI for the qualified window."""
    if window_df.empty or not contracts:
        return pd.DataFrame(
            list(window_df.columns) + ["bid", "ask", "volume", "openInterest"]
        )

    tickers = [ib.reqMktData(c, "", False, False) for c in contracts]
    ib.sleep(2.0)

    rows = []
    for row, ticker in zip(window_df.itertuples(index=False), tickers):
        bid = ticker.bid if ticker.bid not in (None, float("nan")) else -1.0
        ask = ticker.ask if ticker.ask not in (None, float("nan")) else -1.0
        vol = ticker.volume if ticker.volume not in (None, float("nan")) else 0
        oi = getattr(ticker, "openInterest", 0)
        oi = oi if oi not in (None, float("nan")) else 0

        rows.append(
            {
                "symbol": row.symbol,
                "expiry": row.expiry,
                "right": row.right,
                "strike": row.strike,
                "dte": row.dte,
                "conId": row.conId,
                "lastTradeDateOrContractMonth": row.lastTradeDateOrContractMonth,
                "bid": bid,
                "ask": ask,
                "volume": vol,
                "openInterest": oi,
            }
        )

    for c in contracts:
        ib.cancelMktData(c)

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main Symbol Pipeline
# ---------------------------------------------------------------------------

def process_symbol(symbol: str) -> pd.DataFrame:
    ib = get_ibkr_client()
    stock = make_asx_stock(symbol)

    log.info("Processing symbol: %s", symbol)

    # Build meta chain
    meta_df, params = build_option_chain_meta(ib, stock)
    if meta_df.empty:
        log.warning("%s: empty meta chain.", symbol)
        return meta_df

    log.info("%s: raw chain count = %d", symbol, len(meta_df))

    # Underlying price or fallback median strike
    try:
        underlying_price = get_underlying_price(ib, stock)
    except RuntimeError as e:
        eligible = meta_df[(meta_df["dte"] >= 14) & (meta_df["dte"] <= 60)]
        if eligible.empty:
            log.error("%s: %s and no valid DTE contracts.", symbol, e)
            raise

        fallback = float(eligible["strike"].median())
        underlying_price = fallback
        log.warning(
            "%s: %s – using median strike %.4f as fallback underlying",
            symbol,
            e,
            fallback,
        )

    # Select ATM ±10 strikes across **ALL** expiries in range
    window_meta = select_window_around_atm(
        meta_df,
        underlying_price=underlying_price,
        strikes_each_side=10,
        max_expiries=2,
        min_dte=14,
        max_dte=60,
    )

    if window_meta.empty:
        log.warning("%s: ATM window empty.", symbol)
        return window_meta

    log.info("%s: window count (meta) = %d", symbol, len(window_meta))

    # Qualify contracts
    window_q, qualified = qualify_option_window(ib, window_meta)
    if window_q.empty:
        log.warning("%s: no qualified contracts.", symbol)
        return window_q

    log.info("%s: window after qualification = %d", symbol, len(window_q))

    # Market data
    md_df = request_market_data_for_window(ib, window_q, qualified)
    if md_df.empty:
        log.warning("%s: no market data received.", symbol)
        return md_df

    log.info("%s: window with market data = %d", symbol, len(md_df))

    # Any quotes at all?
    if md_df[(md_df["bid"] > 0) | (md_df["ask"] > 0)].empty:
        log.warning(
            "%s: all contracts have zero quotes. Likely TWS/ASX data issue.",
            symbol,
        )
        return md_df.iloc[0:0]

    # Apply filters
    filtered = apply_filters(md_df, cfg=DEFAULT_CONFIG)

    log.info(
        "%s: survived filters = %d (from %d window, %d total)",
        symbol,
        len(filtered),
        len(md_df),
        len(meta_df),
    )

    if filtered.empty:
        log.warning("%s: no contracts survived filters.", symbol)
        return filtered

    push_options_to_notion(filtered)
    log.info("%s: pushed %d contracts to Notion.", symbol, len(filtered))

    return filtered


def main() -> None:
    for symbol in SYMBOLS:
        try:
            process_symbol(symbol)
        except Exception as exc:
            log.exception(f"Error processing {symbol}: {exc}")


if __name__ == "__main__":
    main()
