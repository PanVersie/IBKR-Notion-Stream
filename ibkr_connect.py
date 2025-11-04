# ibkr_connect.py
from __future__ import annotations

import logging
from typing import Optional

from ib_insync import IB
from config import IB_HOST, IB_PORT, IB_CLIENT_ID

log = logging.getLogger("ibkr_connect")


async def connect_ibkr(
    host: Optional[str] = None,
    port: Optional[int] = None,
    client_id: Optional[int] = None,
) -> IB:
    """
    Async-safe connect to IBKR using ib_insync.
    We explicitly create/connect and then await the first sync.
    """
    host = host or IB_HOST
    port = port or IB_PORT
    client_id = client_id or IB_CLIENT_ID

    ib = IB()
    log.info("Connecting to IBKR (host=%s, port=%s, clientId=%s)", host, port, client_id)
    ib.connect(host, port, clientId=client_id, readonly=True)

    # let ib_insync finish its internal init
    await ib.sleep(0.3)
    log.info("Connected to IBKR (read-only)")
    return ib


async def disconnect_ibkr(ib: IB) -> None:
    if ib.isConnected():
        log.info("Disconnecting from IBKR")
        ib.disconnect()
