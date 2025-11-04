# config.py
import os
from dotenv import load_dotenv

load_dotenv()

# ---------- IBKR ----------
IB_HOST = os.getenv("IB_HOST", "127.0.0.1")
IB_PORT = int(os.getenv("IB_PORT", "7496"))
IB_CLIENT_ID = int(os.getenv("IB_CLIENT_ID", "18"))

# ---------- NOTION ----------
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_TOKEN = os.getenv("NOTION_TOKEN") or NOTION_API_KEY

NOTION_SNAPSHOT_DB_ID = os.getenv("NOTION_SNAPSHOT_DB_ID")
NOTION_OPTIONS_DB_ID = os.getenv("NOTION_OPTIONS_DB_ID")  # we won't use it yet

# ---------- APP DEFAULTS ----------
DEFAULT_TICKERS = ["BHP", "CSL", "CBA"]
