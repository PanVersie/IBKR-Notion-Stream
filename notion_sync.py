# notion_sync.py
from __future__ import annotations

import logging
from typing import Dict, Any, List, Optional

from notion_client import Client
from config import NOTION_API_KEY, NOTION_SNAPSHOT_DB_ID

log = logging.getLogger("notion_sync")


def make_notion() -> Client:
    if not NOTION_API_KEY:
        raise RuntimeError("NOTION_API_KEY missing")
    return Client(auth=NOTION_API_KEY)


def _find_page_by_symbol(notion: Client, db_id: str, symbol: str) -> Optional[str]:
    resp = notion.databases.query(
        **{
            "database_id": db_id,
            "filter": {
                "property": "Symbol",
                "rich_text": {"equals": symbol},
            },
            "page_size": 1,
        }
    )
    results = resp.get("results", [])
    if results:
        return results[0]["id"]
    return None


def _build_properties(row: Dict[str, Any]) -> Dict[str, Any]:
    # row has: Symbol, Last, Bid, Ask, Time UTC
    return {
        "Symbol": {
            "rich_text": [{"text": {"content": str(row["Symbol"])}}],
        },
        "Last": {"number": None if str(row["Last"]) == "nan" else row["Last"]},
        "Bid": {"number": None if str(row["Bid"]) == "nan" else row["Bid"]},
        "Ask": {"number": None if str(row["Ask"]) == "nan" else row["Ask"]},
        "Time UTC": {
            "rich_text": [{"text": {"content": row["Time UTC"]}}],
        },
    }


def upsert_rows(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    notion = make_notion()
    db_id = NOTION_SNAPSHOT_DB_ID
    if not db_id:
        raise RuntimeError("NOTION_SNAPSHOT_DB_ID missing")

    stats = {"updated": 0, "created": 0, "skipped": 0}

    for row in rows:
        symbol = row["Symbol"]
        props = _build_properties(row)
        page_id = _find_page_by_symbol(notion, db_id, symbol)

        if page_id:
            notion.pages.update(page_id=page_id, properties=props)
            log.info("Updated Notion page for %s", symbol)
            stats["updated"] += 1
        else:
            notion.pages.create(
                parent={"database_id": db_id},
                properties=props,
            )
            log.info("Created Notion page for %s", symbol)
            stats["created"] += 1

    return stats
