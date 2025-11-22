# run_snapshot_to_notion.py
from datetime import datetime, timezone

from notion_sync import upsert_rows


def main():
    now_utc = datetime.now(timezone.utc).isoformat()

    # Dummy snapshot rows in the exact format notion_sync expects
    rows = [
        {
            "Symbol": "BHP",
            "Last": 44.25,
            "Bid": 44.20,
            "Ask": 44.30,
            "Time UTC": now_utc,
        },
        {
            "Symbol": "CSL",
            "Last": 290.10,
            "Bid": 289.90,
            "Ask": 290.20,
            "Time UTC": now_utc,
        },
        {
            "Symbol": "CBA",
            "Last": 128.50,
            "Bid": 128.40,
            "Ask": 128.60,
            "Time UTC": now_utc,
        },
    ]

    result = upsert_rows(rows)
    print("Notion upsert result:", result)


if __name__ == "__main__":
    main()
