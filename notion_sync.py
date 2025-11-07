# === REPLACE FILE: notion_sync.py (entire file) ===
import os
from datetime import datetime, timezone
from notion_client import Client
from dotenv import load_dotenv

load_dotenv()

NOTION_API_KEY = os.getenv("NOTION_API_KEY")
SNAP_DB_ID     = os.getenv("NOTION_DATABASE_ID")

notion = Client(auth=NOTION_API_KEY)


def _get_title_prop_name(db: dict) -> str:
    """Return the name of the database's title property."""
    for name, meta in db["properties"].items():
        if meta.get("type") == "title":
            return name
    # Fallback (should never happen if DB is valid)
    return "Name"


def _ensure_snapshot_schema(db_id: str, title_prop: str) -> None:
    """
    Make sure critical properties have correct types.
    - Keep whatever the current title prop is (don't try to rename it)
    - Time UTC -> date
    - Last/Bid/Ask -> number
    """
    desired = {
        "Time UTC": {"type": "date"},
        "Last":     {"type": "number", "number": {"format": "number"}},
        "Bid":      {"type": "number", "number": {"format": "number"}},
        "Ask":      {"type": "number", "number": {"format": "number"}},
    }
    # Only send properties that either don't exist or are the wrong type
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
    # Title
    props = {
        title_prop: {
            "title": [{"type": "text", "text": {"content": row["Symbol"]}}],
        }
    }
    # Numbers: guard None -> no property set
    for key in ("Last", "Bid", "Ask"):
        val = row.get(key)
        if val is not None:
            props[key] = {"number": float(val)}

    # Date
    # Expect ISO 8601 string; Notion wants { "start": iso_string }
    dt_str = row.get("Time UTC")
    if dt_str:
        props["Time UTC"] = {"date": {"start": dt_str}}

    return props


def upsert_rows(rows: list[dict]) -> dict:
    """
    Upsert snapshot rows into the Market Snapshots database.
    Uses (title) as the unique key.
    """
    if not SNAP_DB_ID:
        raise RuntimeError("NOTION_DATABASE_ID missing")

    db = notion.databases.retrieve(SNAP_DB_ID)
    title_prop = _get_title_prop_name(db)

    # Make sure schema is correct for the properties we use
    _ensure_snapshot_schema(SNAP_DB_ID, title_prop)

    # Cache existing pages {symbol_title_value: page_id}
    existing = {}
    cursor = None
    while True:
        payload = {"database_id": SNAP_DB_ID, "page_size": 100}
        if cursor:
            payload["start_cursor"] = cursor
        page = notion.databases.query(**payload)
        for p in page["results"]:
            title_rich = p["properties"][title_prop].get("title", [])
            title_text = "".join([t["plain_text"] for t in title_rich]) if title_rich else ""
            if title_text:
                existing[title_text] = p["id"]
        cursor = page.get("next_cursor")
        if not page.get("has_more"):
            break

    created = updated = 0
    for r in rows:
        symbol = r["Symbol"]
        props  = _row_to_props(r, title_prop)
        if symbol in existing:
            notion.pages.update(page_id=existing[symbol], properties=props)
            updated += 1
        else:
            notion.pages.create(parent={"database_id": SNAP_DB_ID}, properties=props)
            created += 1

    return {"updated": updated, "created": created, "skipped": 0}
# === END FILE ===
