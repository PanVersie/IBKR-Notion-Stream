# test_ib_connect.py
from ib_insync import IB

HOST = "127.0.0.1"
PORT = 4002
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
