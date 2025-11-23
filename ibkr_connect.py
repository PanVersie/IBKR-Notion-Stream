# ibkr_connect.py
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
    Uses connectAsync and never touches the event loop manually.
    """
    ib = IB()
    ib.RequestTimeout = 30

    print(f"[ibkr_connect] connecting to {host}:{port} clientId={client_id} readonly={readonly}")

    try:
        await ib.connectAsync(host, port, clientId=client_id, readonly=readonly)
    except asyncio.TimeoutError:
        if not ib.isConnected():
            raise RuntimeError("Timed out connecting to IBKR API")

    if not ib.isConnected():
        raise RuntimeError("Failed to connect to IBKR API")

    if readonly:
        # 4 = delayed-frozen (safe for ASX delayed market data)
        ib.reqMarketDataType(4)

    return ib


async def async_disconnect_ibkr(ib: IB) -> None:
    """
    Async-friendly disconnect.
    ib.disconnect() is synchronous but fast; we wrap it for consistency.
    """
    if ib is None:
        return
    if ib.isConnected():
        ib.disconnect()
        # give ib_insync a tick to flush callbacks
        await asyncio.sleep(0.05)
