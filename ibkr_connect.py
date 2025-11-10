# ibkr_connect.py
"""
Unified IBKR connection helpers.

Use `async_connect_ibkr` inside async code (e.g., run.py → main.run_once()).
Use `connect_ibkr` only from quick, standalone/synchronous scripts.

Why both?
- Async: avoids "event loop is already running" errors on Python 3.14 + ib_insync.
- Sync: convenient for one-liners / smoke tests from the shell.
"""

from __future__ import annotations

import asyncio
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())




import logging
from typing import Optional

from ib_insync import IB

# Pull defaults from config; fall back to typical TWS paper settings if missing.
try:
    from config import IB_HOST, IB_PORT, IB_CLIENT_ID  # type: ignore
except Exception:
    IB_HOST = "127.0.0.1"      # TWS/Gateway host
    IB_PORT = 7496             # TWS paper trading socket
    IB_CLIENT_ID = 18          # Any integer; keep stable for session re-use

log = logging.getLogger("ibkr_connect")


# ---------------------------
# ASYNC (preferred in pipeline)
# ---------------------------
async def async_connect_ibkr(
    host: Optional[str] = None,
    port: Optional[int] = None,
    client_id: Optional[int] = None,
    readonly: bool = True,
) -> IB:
    """
    Async connect that plays nicely with Python 3.14+ and ib_insync/eventkit.

    Use this inside your async run loop (e.g., main.run_once()).
    """
    h = host or IB_HOST
    p = port or int(IB_PORT)
    cid = client_id or int(IB_CLIENT_ID)

    ib = IB()
    log.info("Connecting to IBKR (host=%s, port=%s, clientId=%s, readonly=%s)", h, p, cid, readonly)
    await ib.connectAsync(h, p, clientId=cid, readonly=readonly)
    log.info("Connected to IBKR%s", " (read-only)" if readonly else "")
    return ib


async def async_disconnect_ibkr(ib: IB) -> None:
    """Async disconnect (safe in an async flow)."""
    if ib and ib.isConnected():
        log.info("Disconnecting from IBKR")
        ib.disconnect()
        log.info("Disconnected from IBKR")


# --------------------------------
# SYNC (for quick shell smoke tests)
# --------------------------------
def connect_ibkr(
    host: Optional[str] = None,
    port: Optional[int] = None,
    client_id: Optional[int] = None,
    readonly: bool = True,
) -> IB:
    """
    Synchronous connect helper.
    ONLY use this from standalone scripts/REPL.

    If you call this inside an already-running event loop, ib_insync will throw:
      RuntimeError: This event loop is already running
    """
    h = host or IB_HOST
    p = port or int(IB_PORT)
    cid = client_id or int(IB_CLIENT_ID)

    ib = IB()
    log.info("Connecting to IBKR (host=%s, port=%s, clientId=%s, readonly=%s)", h, p, cid, readonly)
    ib.connect(h, p, clientId=cid, readonly=readonly)  # uses ib_insync's internal runner
    log.info("Connected to IBKR%s", " (read-only)" if readonly else "")
    return ib


def disconnect_ibkr(ib: IB) -> None:
    """Synchronous disconnect (for standalone scripts)."""
    if ib and ib.isConnected():
        log.info("Disconnecting from IBKR")
        ib.disconnect()
        log.info("Disconnected from IBKR")
