import asyncio
asyncio.set_event_loop(asyncio.new_event_loop())

from ib_insync import IB
from config import IB_HOST, IB_PORT, IB_CLIENT_ID

HOST = IB_HOST
PORT = IB_PORT
CLIENT_ID = IB_CLIENT_ID

ib = IB()
ib.RequestTimeout = 10

print(f"Connecting to {HOST}:{PORT} clientId={CLIENT_ID}...")
try:
    ib.connect(HOST, PORT, clientId=CLIENT_ID, readonly=True)
    print("Connected?", ib.isConnected())

    if ib.isConnected():
        print("Server Version:", ib.client.serverVersion())
        print("TWS Time:", ib.reqCurrentTime())
finally:
    ib.disconnect()
    print("Disconnected.")
