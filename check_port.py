import socket

HOST = "127.0.0.1"
PORT = 4002  # keep this as-is for now

s = socket.socket()
s.settimeout(3)

try:
    s.connect((HOST, PORT))
    print(f"✅ TCP connection succeeded to {HOST}:{PORT}")
except Exception as e:
    print(f"❌ TCP connection failed to {HOST}:{PORT} -> {e!r}")
finally:
    s.close()
