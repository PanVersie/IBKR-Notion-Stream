# notion_sync.py
#
# Clean, structured Notion writer module for:
#   1) Market Snapshots DB (existing)
#   2) Option Chains DB (existing, via OPTIONS_DB_ID)

from __future__ import annotations

import os
from datetime import datetime
from typing import List, Dict

import pandas as pd
from notion_client import Client
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# ENV + CLIENT
# ---------------------------------------------------------------------------
NOTION_API_KEY = os.getenv("NOTION_API_KEY")
# Market Snapshots DB
SNAP_DB_ID = os.getenv("NOTION_SNAPSHOT_DB_ID") or os.getenv("NOTION_DATABASE_ID")
# Option Chains DB (this should point to your EXISTING "Option Chains" database)
OPTIONS_DB_ID = os.getenv("NOTION_OPTIONS_DB_ID")

if NOTION_API_KEY is None:
    raise RuntimeError("NOTION_API_KEY is missing from environment variables.")

notion = Client(auth=NOTION_API_KEY)


# ---------------------------------------------------------------------------
# INTERNAL HELPERS (SNAPSHOTS)
# ---------------------------------------------------------------------------

def _get_title_prop_name(db: dict) -> str:
    for name, meta in db["properties"].items():
        if meta.get("type") == "title":
            return name
    return "Name"


def _ensure_snapshot_schema(db_id: str, title_prop: str) -> None:
    """
    Ensure minimum schema for the Market Snapshot DB.
    (Safe to auto-adjust because this DB is already designed for this pipeline.)
    """
    desired = {
        "Time UTC": {"type": "date"},
        "Last": {"type": "number", "number": {"format": "number"}},
        "Bid": {"type": "number", "number": {"format": "number"}},
        "Ask": {"type": "number", "number": {"format": "number"}},
    }

    current = notion.databases.retrieve(db_id)["properties"]
    patch: dict = {}
    for key, want in desired.items():
        cur = current.get(key)
        if not cur or cur.get("type") != want["type"]:
            patch[key] = want

    if patch:
        notion.databases.update(database_id=db_id, properties=patch)


def _row_to_props(row: dict, title_prop: str) -> dict:
    """
    Build Notion page properties from a snapshot row.
    Expected row keys: Symbol, Last, Bid, Ask, Time UTC
    """
    props = {
        title_prop: {
            "title": [{"type": "text", "text": {"content": row["Symbol"]}}],
        }
    }

    for key in ("Last", "Bid", "Ask"):
        val = row.get(key)
        if val is not None:
            props[key] = {"number": float(val)}

    dt_str = row.get("Time UTC")
    if dt_str:
        props["Time UTC"] = {"date": {"start": dt_str}}

    return props


def upsert_rows(rows: List[Dict]) -> dict:
    """
    Upsert snapshot rows into the Market Snapshots database.
    Uses (title) as the unique key.
    """
    if not SNAP_DB_ID:
        raise RuntimeError("NOTION_SNAPSHOT_DB_ID or NOTION_DATABASE_ID missing")

    db = notion.databases.retrieve(SNAP_DB_ID)
    title_prop = _get_title_prop_name(db)
    _ensure_snapshot_schema(SNAP_DB_ID, title_prop)

    # Cache existing pages
    existing: Dict[str, str] = {}
    cursor = None
    while True:
        payload = {"database_id": SNAP_DB_ID, "page_size": 100}
        if cursor:
            payload["start_cursor"] = cursor
        res = notion.databases.query(**payload)

        for p in res["results"]:
            t = p["properties"][title_prop].get("title", [])
            text = "".join([x["plain_text"] for x in t]) if t else ""
            if text:
                existing[text] = p["id"]

        cursor = res.get("next_cursor")
        if not res.get("has_more"):
            break

    created = updated = 0
    for r in rows:
        sym = r["Symbol"]
        props = _row_to_props(r, title_prop)
        if sym in existing:
            notion.pages.update(page_id=existing[sym], properties=props)
            updated += 1
        else:
            notion.pages.create(
                parent={"database_id": SNAP_DB_ID}, properties=props
            )
            created += 1

    return {"updated": updated, "created": created, "skipped": 0}


# ---------------------------------------------------------------------------
# OPTION CHAINS WRITER (EXISTING "Option Chains" DB)
# ---------------------------------------------------------------------------

def _opt_row_to_props(row: dict) -> dict:
    """
    Map a row from filters → Notion option properties.

    Expects df columns:
      symbol, expiry, right, strike, dte, conId, bid, ask, volume, openInterest

    And a Notion DB with properties (you already have this in "Option Chains"):
      - Symbol (rich_text)
      - Expiry (date)
      - Right (select: C / P)
      - Strike (number)
      - DTE (number)
      - Bid (number)
      - Ask (number)
      - Volume (number)
      - Open Interest (number)
      - ConId (number)
    """
    expiry = row["expiry"]

    # Format expiry for Notion date
    if isinstance(expiry, str):
        expiry_date = expiry
    else:
        # assume datetime/date-like
        expiry_date = expiry.strftime("%Y-%m-%d")

    return {
        "Symbol": {"rich_text": [{"text": {"content": str(row["symbol"])}}]},
        "Expiry": {"date": {"start": expiry_date}},
        "Right": {"select": {"name": str(row["right"])}},
        "Strike": {"number": float(row["strike"])},
        "DTE": {"number": int(row["dte"])},
        "Bid": {"number": float(row["bid"])},
        "Ask": {"number": float(row["ask"])},
        "Volume": {"number": int(row["volume"])},
        "Open Interest": {"number": int(row["openInterest"])},
        "ConId": {"number": int(row["conId"])},
    }


def push_options_to_notion(df: pd.DataFrame) -> None:
    """
    Writes filtered option contracts into your EXISTING "Option Chains" database.

    df MUST contain columns:
      symbol, expiry, right, strike, dte, conId, bid, ask, volume, openInterest

    This function:
      - DOES NOT create any new databases.
      - DOES NOT auto-mutate your Option Chains schema.
      - Simply creates new pages in the DB referenced by NOTION_OPTIONS_DB_ID.
    """

    if OPTIONS_DB_ID is None:
        raise RuntimeError("NOTION_OPTIONS_DB_ID is missing. Point it at your existing 'Option Chains' DB.")

    if df is None or df.empty:
        return

    records = df.to_dict("records")

    for row in records:
        props = _opt_row_to_props(row)
        notion.pages.create(parent={"database_id": OPTIONS_DB_ID}, properties=props)
