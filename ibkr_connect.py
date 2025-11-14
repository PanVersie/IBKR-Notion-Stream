# --- keep your imports above ---
# from __future__ import annotations  # must be at very top of file

import asyncio
from ib_insync import IB

async def async_connect_ibkr(
    host: str = "127.0.0.1",
    port: int = 7496,          # <-- changed from 7497 to 7496
    client_id: int = 19,
    readonly: bool = True,
) -> IB:
    """
    Connect to TWS/IB Gateway with tolerant timeouts.
    - Retries once if connectAsync times out
    - Forces delayed data type when readonly=True
    """
    ib = IB()
    ib.RequestTimeout = 30  # seconds (default is 10)

    # Debug: confirm what we're actually trying
    print(f"[ibkr_connect] connecting to {host}:{port} clientId={client_id} readonly={readonly}")

    async def _try_connect() -> None:
        await ib.connectAsync(host, port, clientId=client_id, readonly=readonly)

    try:
        await _try_connect()
    except asyncio.TimeoutError:
        if ib.isConnected():
            print("▲ connectAsync timed out but connection is up; continuing.")
        else:
            print("▼ connect timed out — retrying once...")
            try:
                await ib.disconnect()
            except Exception:
                pass
            await asyncio.sleep(1)
            await _try_connect()

    if not ib.isConnected():
        raise RuntimeError("Failed to connect to IBKR API.")

    if readonly:
        ib.reqMarketDataType(4)  # 1=real-time, 2=frozen, 3=delayed, 4=delayed-frozen

    return ib
