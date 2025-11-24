# ibkr_connect.py
#
# Single, correct async connection helper for IBKR using ib_insync.
# - No manual event loop creation
# - Uses connectAsync (async mode)
# - Provides a small async-friendly disconnect wrapper

import asyncio
from ib_insync import IB


async def async_connect_ibkr(
    host: str = "127.0.0.1",
    port: int = 7496,
    client_id: int = 19,
    readonly: bool = True,
) -> IB:
    """
    Async, loop-safe IBKR connection helper.

    Must be called from inside an asyncio event loop
    (e.g. via asyncio.run(main())).
    """
    ib = IB()
    ib.RequestTimeout = 30

    print(f"[ibkr_connect] connecting to {host}:{port} clientId={client_id} readonly={readonly}")

    try:
        await ib.connectAsync(host, port, clientId=client_id, readonly=readonly)
    except asyncio.TimeoutError:
        # If it timed out and is not connected, fail hard
        if not ib.isConnected():
            raise RuntimeError("Timed out connecting to IBKR API")

    if not ib.isConnected():
        raise RuntimeError("Failed to connect to IBKR API")

    if readonly:
        # 4 = delayed-frozen; good for ASX delayed data
        ib.reqMarketDataType(4)

    return ib


async def async_disconnect_ibkr(ib: IB) -> None:
    """
    Async-friendly disconnect wrapper.
    """
    if ib is None:
        return
    if ib.isConnected():
        ib.disconnect()
        # give ib_insync/eventkit a moment to flush callbacks
        await asyncio.sleep(0.05)
