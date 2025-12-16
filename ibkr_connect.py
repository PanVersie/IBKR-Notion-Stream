# ibkr_connect.py
"""
IBKR connection helper for IBKR → Notion Stream.

Goals:
- Python 3.14 asyncio compatibility (create a loop before importing ib_insync).
- Singleton-style get_ibkr_client() (reuse one IB instance per process).
- Deduplicate noisy IBKR error spam so your terminal stays readable.

Notes on deduped errors:
- First occurrence logs normally.
- Repeats of the *same* error are suppressed for a short window.
- You still get a periodic "suppressed N repeats" summary line.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Optional, Any, Tuple, Dict

# --- Python 3.14 asyncio compatibility ---------------------------------------
# ib_insync / eventkit may call asyncio.get_event_loop() at import time.
# In Python 3.14 there is no default loop unless you create one explicitly.
try:
    asyncio.get_event_loop()
except RuntimeError:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

from ib_insync import IB  # must be imported AFTER the loop is set


log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Connection settings
# ---------------------------------------------------------------------------
IB_HOST: str = "127.0.0.1"
IB_PORT: int = 7496          # LIVE TWS
IB_CLIENT_ID: int = 121      # your chosen client id
IB_READ_ONLY: bool = True    # safety


# ---------------------------------------------------------------------------
# Error deduplication
# ---------------------------------------------------------------------------

@dataclass
class _ErrState:
    last_emit_ts: float
    suppressed: int
    last_summary_ts: float


def _error_key(req_id: int, code: int, msg: str, contract: Any) -> Tuple:
    """
    Build a stable key for an IB error event so we can suppress repeats.

    We include a tiny "contract fingerprint" if present, because
    a lot of spam is "No security definition ..." per contract.
    """
    conid = getattr(contract, "conId", None)
    sym = getattr(contract, "symbol", None)
    sec_type = getattr(contract, "secType", None)
    last_trade = getattr(contract, "lastTradeDateOrContractMonth", None)
    strike = getattr(contract, "strike", None)
    right = getattr(contract, "right", None)
    exch = getattr(contract, "exchange", None)

    contract_fp = (conid, sym, sec_type, last_trade, strike, right, exch)

    # Normalise msg to avoid whitespace differences making "new" keys
    msg_norm = " ".join(str(msg).split())
    return (code, msg_norm, contract_fp)


def _attach_error_handler(
    ib: IB,
    *,
    suppress_window_s: float = 30.0,
    summary_every_s: float = 15.0,
) -> None:
    """
    Attach a deduplicating handler to ib.errorEvent (only once per IB instance).
    """
    # Don't attach twice
    if getattr(ib, "_dedup_err_handler_attached", False):
        return

    # Store state on the IB instance so it survives across calls
    ib._dedup_err_state = {}  # type: ignore[attr-defined]

    def _on_error(req_id: int, code: int, msg: str, contract: Any) -> None:
        # Ignore very common "informational warnings" if you want:
        # 2104/2106/2158 are "farm connection ok" noise you already print.
        # If you want to silence them completely, uncomment:
        # if code in (2104, 2106, 2158):
        #     return

        now = time.time()
        state: Dict[Tuple, _ErrState] = ib._dedup_err_state  # type: ignore[attr-defined]
        k = _error_key(req_id, code, msg, contract)

        st = state.get(k)
        if st is None:
            # First time: emit immediately
            state[k] = _ErrState(last_emit_ts=now, suppressed=0, last_summary_ts=now)
            log.error("IBKR Error %s (reqId=%s): %s", code, req_id, msg)
            return

        # If within suppress window, suppress
        if (now - st.last_emit_ts) < suppress_window_s:
            st.suppressed += 1

            # Print a compact summary line occasionally so you know it's happening
            if (now - st.last_summary_ts) >= summary_every_s:
                st.last_summary_ts = now
                log.warning(
                    "IBKR Error %s repeating (%d suppressed in last %.0fs): %s",
                    code,
                    st.suppressed,
                    (now - st.last_emit_ts),
                    msg,
                )
            return

        # Window expired: emit again (and reset counters)
        if st.suppressed:
            log.warning(
                "IBKR Error %s had %d suppressed repeats; emitting again: %s",
                code,
                st.suppressed,
                msg,
            )
        st.last_emit_ts = now
        st.last_summary_ts = now
        st.suppressed = 0
        log.error("IBKR Error %s (reqId=%s): %s", code, req_id, msg)

    ib.errorEvent += _on_error
    setattr(ib, "_dedup_err_handler_attached", True)


# ---------------------------------------------------------------------------
# Singleton IB instance
# ---------------------------------------------------------------------------
_ib_instance: Optional[IB] = None


def _create_ib_instance() -> IB:
    """
    Create a new IB instance and connect to TWS/Gateway.
    """
    ib = IB()

    log.info(
        "Connecting to IBKR: host=%s port=%s clientId=%s readonly=%s",
        IB_HOST,
        IB_PORT,
        IB_CLIENT_ID,
        IB_READ_ONLY,
    )

    ib.connect(
        IB_HOST,
        IB_PORT,
        clientId=IB_CLIENT_ID,
        readonly=IB_READ_ONLY,
    )

    if not ib.isConnected():
        raise RuntimeError("Failed to connect to IBKR (ib.isConnected() is False).")

    # Attach deduplicated error handler ASAP after connect is confirmed
    # (so spam from contract qualification / market data requests is suppressed).
    try:
        _attach_error_handler(ib)
    except Exception as e:
        log.warning("Could not attach custom IBKR error handler: %s", e)

    log.info("IBKR connection established.")
    return ib


def get_ibkr_client() -> IB:
    """
    Get a connected IB client.

    - Reuses a single global IB instance per process.
    - Reconnects if the existing instance is disconnected.
    """
    global _ib_instance

    if _ib_instance is None:
        _ib_instance = _create_ib_instance()
        return _ib_instance

    if not _ib_instance.isConnected():
        log.warning("Existing IB instance is disconnected; reconnecting...")
        try:
            _ib_instance.disconnect()
        except Exception:
            pass
        _ib_instance = _create_ib_instance()

    return _ib_instance
