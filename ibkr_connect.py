# ibkr_connect.py
"""
IBKR connection helper for IBKR → Notion Stream.

- Ensures an asyncio event loop exists (Python 3.14 fix) before importing ib_insync.
- Provides a singleton-style `get_ibkr_client()` that reuses the same IB instance.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

# --- Python 3.14 asyncio compatibility ---------------------------------------
# eventkit (used by ib_insync) calls asyncio.get_event_loop() at import time.
# In Python 3.14 there is no default event loop unless we create one explicitly.
try:
    asyncio.get_event_loop()
except RuntimeError:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

from ib_insync import IB  # must be imported AFTER the loop is set


log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Connection settings (adjust if you change TWS/Gateway config)
# ---------------------------------------------------------------------------
IB_HOST: str = "127.0.0.1"
IB_PORT: int = 7496          # LIVE TWS
IB_CLIENT_ID: int = 121      # As per your notes
IB_READ_ONLY: bool = True    # important for safety


# Singleton IB instance (module-level cache)
_ib_instance: Optional[IB] = None


def _create_ib_instance() -> IB:
    """
    Create a new IB instance and connect to TWS/Gateway.
    Called internally by get_ibkr_client() when needed.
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

    # If we already have an instance but it's disconnected, reconnect.
    if not _ib_instance.isConnected():
        log.warning("Existing IB instance is disconnected; reconnecting...")
        _ib_instance.disconnect()
        _ib_instance = _create_ib_instance()

    return _ib_instance
