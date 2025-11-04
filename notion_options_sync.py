import os
from typing import Any, Dict, List
from datetime import datetime

from notion_client import Client
from dotenv import load_dotenv

load_dotenv()


def _get_client() -> Client:
    token = os.getenv("NOTION_API_KEY")
    if not token:
        raise RuntimeError("NOTION_API_KEY not set in .env")
    return Client(auth=token)


def upsert_option_rows(option_rows: List[Dict[str, Any]]) -> Dict[str, int]:
    """
    Create properly mapped option rows for Pan's Notion DB.
    """
    notion = _get_client()

    options_db_id = os.getenv("NOTION_OPTIONS_DB_ID")
    snapshot_db_id = os.getenv("NOTION_DATABASE_ID")

    if not options_db_id or not snapshot_db_id:
        raise RuntimeError("Missing NOTION_OPTIONS_DB_ID or NOTION_DATABASE_ID in .env")

    created = 0
    skipped = 0

    for opt in option_rows:
        try:
            symbol = opt.get("Underlying")
            expiry = opt.get("Expiry")
            strike = opt.get("Strike")
            right = opt.get("Right", "C")
            price = opt.get("Underlying Price")
            conid = opt.get("ConId")

            if not symbol:
                skipped += 1
                continue

            # 🧩 build Notion row mapping using your actual schema
            title_text = f"{symbol} {right} {strike or ''} {expiry or ''}".strip()

            properties = {
                "Name": {"title": [{"text": {"content": title_text}}]},
                "Underlying": {"relation": [{"id": snapshot_db_id}]},
                "Strike": {"number": strike or 0},
                "Type": {"select": {"name": right}},
                "Expiry": {"date": {"start": expiry}} if expiry else {},
                "Underlying Price": {"number": price or 0},
                "Last Updated": {
                    "date": {"start": datetime.utcnow().isoformat()}
                },
            }

            # only include numeric fields that exist in your schema
            if conid:
                properties["Source"] = {"select": {"name": str(conid)}}

            # now create the page
            notion.pages.create(
                parent={"database_id": options_db_id},
                properties=properties,
            )

            created += 1

        except Exception as e:
            print(f"[⚠️] Skipped {opt.get('Underlying')}: {e}")
            skipped += 1

    return {"created": created, "skipped": skipped}
