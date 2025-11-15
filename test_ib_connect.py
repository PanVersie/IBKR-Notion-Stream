import asyncio
# Create an event loop BEFORE importing ib_insync (Python 3.11/3.14 quirk)
asyncio.set_event_loop(asyncio.new_event_loop())

from ib_insync import IB

HOST = "127.0.0.1"
PORT = 4002          # ✅ Gateway live trading API port
CLIENT_ID = 99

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
