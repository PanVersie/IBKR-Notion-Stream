# run_option_live.py
"""
Live ASX option scan → Notion

Flow (per symbol):
  1. Connect to IBKR via ibkr_connect.get_ibkr_client().
  2. Build an ASX stock contract for the underlying.
  3. Fetch a live-ish underlying price.
  4. Request option chain definitions via reqSecDefOptParams.
  5. Build a meta DataFrame of all (expiry, right, strike, dte).
  6. Use option_chain.select_window_around_atm to pick ATM ±10 strikes
     for expiries in a 14–60 DTE window.
  7. Qualify those option contracts and request market data.
  8. Build a DataFrame with bid/ask/volume/openInterest.
  9. Apply filters (DTE, quotes, OI, volume, spread).
 10. Push survivors to Notion.

This file is self-contained on top of ibkr_connect, option_chain, filters,
and notion_sync.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import date, datetime, UTC
from typing import List, Tuple, Dict, Any

import pandas as pd

# --- Python 3.14 asyncio compatibility ---------------------------------------
# Ensure there is a current event loop before importing ib_insync.
try:
    asyncio.get_event_loop()
except RuntimeError:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

from ib_insync import IB, Stock, Option  # import AFTER loop is set

from ibkr_connect import get_ibkr_client
from option_chain import select_window_around_atm
from filters import apply_filters, DEFAULT_CONFIG
from notion_sync import push_options_to_notion

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Symbols to scan this run (your ASX universe, including ETFs)
# ---------------------------------------------------------------------------

SYMBOLS: List[str] = [
    "A2M", "AGL", "ALD", "ALL", "AMC", "AMP", "ANN", "ANZ", "AP", "APA", "ASX",
    "AZJ", "BEN", "BGL", "BHP", "BOQ", "BPT", "BSL", "BXB", "CAR", "CBA", "CHN",
    "COL", "CPU", "CSL", "CTD", "CWY", "DMP", "DNL", "DRO", "DXS", "EDV", "EVN",
    "FLT", "FMG", "FPH", "GMG", "GPT", "GYG", "HUB", "HVN", "IAG", "IEL", "IFL",
    "IGO", "ILU", "IVV", "JBH", "JHX", "LLC", "LOV", "LYC", "MGR", "MIN", "MPL",
    "MQG", "MSB", "MTS", "NAB", "NDQ", "NEC", "NHC", "NST", "NWL", "NXT", "ORG",
    "ORI", "PDN", "PLS", "PNI", "PRU", "QAN", "QBE", "QUB", "REH", "RHC", "RIO",
    "RRL", "S32", "SCG", "SDF", "SEK", "SFR", "SGH", "SGM", "SGP", "SGR", "SHL",
    "SIG", "SOL", "STO", "STW", "SUN", "TAH", "TCL", "TLC", "TLS", "TLX", "TNE",
    "TPG", "TWE", "VAU", "VGS", "WBC", "WDS", "WES", "WHC", "WOR", "WOW", "WTC",
    "XRO", "YAL", "ZIP",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_asx_stock(symbol: str) -> Stock:
    """
    Build an ASX stock contract for the given symbol.

    Uses exchange='ASX', primaryExchange='ASX', currency='AUD'.
    """
    return Stock(
        symbol=symbol,
        exchange="ASX",
        primaryExchange="ASX",
        currency="AUD",
    )


def get_underlying_price(ib: IB, stock: Stock, retries: int = 3, delay: float = 1.0) -> float:
    """
    Get a usable underlying price for the stock via real-time market data.

    Tries up to `retries` times, waiting `delay` seconds between attempts.

    We accept the first > 0 price from:
        - ticker.last
        - ticker.close
        - ticker.marketPrice()

    If no positive price is found after all retries, raises RuntimeError.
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
                "%s: underlying price = %.4f (attempt %d, from %s)",
                stock.symbol,
                price,
                attempt,
                "last/close/marketPrice",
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
    """
    Convert IBKR expiry string to a date:
      - 'YYYYMMDD' → date
      - 'YYYY-MM-DD' → date
    """
    expiry = expiry.strip()
    if "-" in expiry:
        return datetime.strptime(expiry, "%Y-%m-%d").date()
    return datetime.strptime(expiry, "%Y%m%d").date()


def _compute_dte(expiry_str: str, today: date | None = None) -> int:
    if today is None:
        today = date.today()
    d = _parse_expiry_to_date(expiry_str)
    return (d - today).days


def build_option_chain_meta(ib: IB, stock: Stock) -> Tuple[pd.DataFrame, Any]:
    """
    Request sec-def option params and build a 'meta' option chain:
    symbol, expiry, right, strike, dte.

    Also logs, per symbol, what IB reports for optionability
    (exchange, trading class, multiplier, expiries, strikes).
    """

    # --- 0) Ensure the underlying is qualified so conId is valid ----------
    if not getattr(stock, "conId", 0):
        qualified = ib.qualifyContracts(stock)
        if not qualified:
            raise RuntimeError(f"Could not qualify underlying {stock.symbol}")
        stock = qualified[0]
        logging.info("%s: qualified stock conId=%s", stock.symbol, stock.conId)

    # --- 1) Ask IB what option chains exist for this underlying -----------
    chains = ib.reqSecDefOptParams(
        stock.symbol,
        "",              # futFopExchange (not used for stocks)
        stock.secType,   # 'STK'
        stock.conId,
    )

    if not chains:
        logging.warning(
            "%s: no option params returned by IB (likely bad args / exchange)",
            stock.symbol,
        )
        raise RuntimeError(f"No sec-def option params for {stock.symbol}")

    # Prefer an ASX chain if available, otherwise fall back to the first entry
    params = None
    for c in chains:
        if c.exchange == "ASX":
            params = c
            break
    if params is None:
        params = chains[0]

    # --- 2) Log optionability summary --------------------------------------
    exchs_str = params.exchange or "?"
    trading_class = getattr(params, "tradingClass", "?")
    multiplier = params.multiplier

    logging.info(
        "%s: optionability — exchange=%s tradingClass=%s multiplier=%s "
        "expiries=%d strikes=%d",
        stock.symbol,
        exchs_str,
        trading_class,
        multiplier,
        len(params.expirations),
        len(params.strikes),
    )

    # --- 3) Build the meta chain -------------------------------------------
    rows: List[dict] = []
    today = datetime.now(UTC).date()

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

    logging.info(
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
    """
    Given the ATM-window meta DataFrame, qualify the corresponding IB option contracts.

    Returns:
        (window_df_with_conIds, qualified_contracts)
    """
    if window_df.empty:
        return window_df, []

    contracts: List[Option] = []
    for _, row in window_df.iterrows():
        opt = Option(
            symbol=row["symbol"],
            # Use the same expiry format we stored from sec-def
            lastTradeDateOrContractMonth=row["lastTradeDateOrContractMonth"],
            strike=float(row["strike"]),
            right=row["right"],
            exchange=exchange,
            currency="AUD",
        )
        contracts.append(opt)

    qualified_contracts = ib.qualifyContracts(*contracts)

    # Map back conIds by (expiry_str, right, strike)
    conid_map: Dict[Tuple[str, str, float], int] = {}
    for qc in qualified_contracts:
        key = (
            qc.lastTradeDateOrContractMonth,
            qc.right,
            float(qc.strike),
        )
        conid_map[key] = qc.conId

    window_df = window_df.copy()
    con_ids: List[int | None] = []
    for _, row in window_df.iterrows():
        key = (row["lastTradeDateOrContractMonth"], row["right"], float(row["strike"]))
        con_ids.append(conid_map.get(key))

    window_df["conId"] = con_ids

    before = len(window_df)
    window_df = window_df[window_df["conId"].notna()].reset_index(drop=True)
    after = len(window_df)

    log.info(
        "%s: qualified %d/%d contracts in window",
        window_df["symbol"].iloc[0] if not window_df.empty else "?",
        after,
        before,
    )

    return window_df, qualified_contracts


def request_market_data_for_window(
    ib: IB,
    window_df: pd.DataFrame,
    contracts: List[Option],
) -> pd.DataFrame:
    """
    Request live market data for each option in the window and
    return a DataFrame with bid/ask/volume/openInterest.

    NOTE:
      - OI / volume from streaming data may be missing or NaN; we default to 0.
    """
    if window_df.empty or not contracts:
        return pd.DataFrame(
            columns=list(window_df.columns) + ["bid", "ask", "volume", "openInterest"]
        )

    tickers = [ib.reqMktData(c, "", False, False) for c in contracts]
    ib.sleep(2.0)  # give IBKR time to deliver ticks

    rows: List[Dict] = []
    for row, ticker in zip(window_df.itertuples(index=False), tickers):
        # Bid / ask: treat None/NaN as -1.0 (meaning "no quote")
        bid = ticker.bid
        ask = ticker.ask

        if bid is None or (isinstance(bid, float) and pd.isna(bid)):
            bid = -1.0
        if ask is None or (isinstance(ask, float) and pd.isna(ask)):
            ask = -1.0

        # Volume: treat None/NaN as 0
        volume = ticker.volume
        if volume is None or (isinstance(volume, float) and pd.isna(volume)):
            volume = 0

        # Open interest: may not exist, None, or NaN → 0
        oi = getattr(ticker, "openInterest", 0)
        if oi is None or (isinstance(oi, float) and pd.isna(oi)):
            oi = 0

        rows.append(
            {
                "symbol": row.symbol,
                "expiry": row.expiry,
                "lastTradeDateOrContractMonth": row.lastTradeDateOrContractMonth,
                "right": row.right,
                "strike": row.strike,
                "dte": row.dte,
                "conId": row.conId,
                "bid": float(bid),
                "ask": float(ask),
                "volume": int(volume),
                "openInterest": int(oi),
            }
        )

    for c in contracts:
        ib.cancelMktData(c)

    df = pd.DataFrame(rows)
    return df


# ---------------------------------------------------------------------------
# Main per-symbol pipeline
# ---------------------------------------------------------------------------

def process_symbol(symbol: str) -> pd.DataFrame:
    ib = get_ibkr_client()
    stock = make_asx_stock(symbol)

    log.info("Processing symbol: %s", symbol)

    # 1) Build full meta chain first (does NOT depend on live price)
    meta_df, option_params = build_option_chain_meta(ib, stock)
    if meta_df.empty:
        log.warning("%s: empty meta chain.", symbol)
        return meta_df

    log.info("%s: raw chain count = %d", symbol, len(meta_df))

    # 2) Try to get a live underlying price; fall back to median strike in 14–60 DTE
    try:
        underlying_price = get_underlying_price(ib, stock)
    except RuntimeError as e:
        eligible = meta_df[(meta_df["dte"] >= 14) & (meta_df["dte"] <= 60)]
        if eligible.empty:
            log.error(
                "%s: %s and no contracts in DTE range [14, 60]; aborting.",
                symbol,
                e,
            )
            raise

        fallback_price = float(eligible["strike"].median())
        underlying_price = fallback_price
        log.warning(
            "%s: %s – using median strike %.4f from DTE [14, 60] as fallback underlying price",
            symbol,
            e,
            underlying_price,
        )

    # 3) Select ATM ±10 strikes for ALL expiries in [14, 60] DTE
    window_meta = select_window_around_atm(
        meta_df,
        underlying_price=underlying_price,
        strikes_each_side=10,
        max_expiries=2,  # ignored by current implementation; we pass all expiries in range
        min_dte=14,
        max_dte=60,
    )

    if window_meta.empty:
        log.warning("%s: ATM window is empty.", symbol)
        return window_meta

    log.info("%s: window count (meta) = %d", symbol, len(window_meta))

    # 4) Qualify option contracts for that window (sec-def check)
    window_with_conid, qualified_contracts = qualify_option_window(ib, window_meta)
    if window_with_conid.empty:
        log.warning("%s: no contracts qualified in ATM window.", symbol)
        return window_with_conid

    log.info("%s: window after qualification = %d", symbol, len(window_with_conid))

    # 5) Request market data for qualified contracts
    md_df = request_market_data_for_window(ib, window_with_conid, qualified_contracts)
    if md_df.empty:
        log.warning("%s: no market data for window contracts.", symbol)
        return md_df

    log.info("%s: window with market data = %d", symbol, len(md_df))

    # 5.5) Quote + liquidity sanity stats (for debugging filters)
    any_quote_mask = (md_df["bid"] > 0) | (md_df["ask"] > 0)
    any_quote = int(any_quote_mask.any())
    bids_pos = int((md_df["bid"] > 0).sum())
    asks_pos = int((md_df["ask"] > 0).sum())

    log.info(
        "%s: quote stats — any_quote=%d, bids>0=%d, asks>0=%d",
        symbol,
        any_quote,
        bids_pos,
        asks_pos,
    )

    oi_ge_5 = int((md_df["openInterest"] >= 5).sum())
    vol_ge_5 = int((md_df["volume"] >= 5).sum())
    log.info(
        "%s: liquidity stats — OI>=5=%d, Vol>=5=%d",
        symbol,
        oi_ge_5,
        vol_ge_5,
    )

    if not any_quote:
        log.warning(
            "%s: all %d contracts in window have no usable quotes "
            "(bid<=0 and ask<=0). Likely TWS / ASX data issue; skipping filters.",
            symbol,
            len(md_df),
        )
        return md_df.iloc[0:0]

    # 6) Apply filters (including DTE 14–60, quotes/OI/volume/spread)
    filtered_df = apply_filters(md_df, cfg=DEFAULT_CONFIG)
    log.info(
        "%s: survived filters = %d (from %d in window, %d total chain)",
        symbol,
        len(filtered_df),
        len(md_df),
        len(meta_df),
    )

    if filtered_df.empty:
        log.warning("%s: no contracts survived filters.", symbol)
        # Log a small sample so we can see what we killed
        sample = md_df.head(10)
        log.info("%s: sample market-data rows:\n%s", symbol, sample.to_string(index=False))
        return filtered_df

    # 7) Push survivors to Notion Option Chains DB
    push_options_to_notion(filtered_df)
    log.info("%s: pushed %d contracts to Notion.", symbol, len(filtered_df))

    return filtered_df


def main() -> None:
    log.info("Starting live option scan for %d symbols.", len(SYMBOLS))
    for idx, symbol in enumerate(SYMBOLS, start=1):
        log.info("=== %d/%d: %s ===", idx, len(SYMBOLS), symbol)
        try:
            process_symbol(symbol)
        except Exception as exc:
            log.exception("Error processing %s: %s", symbol, exc)
        # Small pause between symbols to avoid hammering TWS
        time.sleep(0.5)
    log.info("Live option scan complete.")


if __name__ == "__main__":
    main()
