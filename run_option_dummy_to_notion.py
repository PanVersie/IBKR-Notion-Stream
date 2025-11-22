# run_option_dummy_to_notion.py

from datetime import datetime, timezone
from notion_options_sync import upsert_option_rows


def main():
    now_utc = datetime.now(timezone.utc).isoformat()

    # Dummy option rows in the shape notion_options_sync expects
    option_rows = [
        {
            "Underlying": "BHP",
            "Expiry": "2025-12-18",
            "Strike": 40.0,
            "Right": "C",               # Call
            "Underlying Price": 44.25,
            "ConId": 123456,           # fake, just to exercise the field
        },
        {
            "Underlying": "CSL",
            "Expiry": "2025-12-18",
            "Strike": 280.0,
            "Right": "P",               # Put
            "Underlying Price": 290.10,
            "ConId": 789012,
        },
    ]

    result = upsert_option_rows(option_rows)
    print("Notion options upsert result:", result)


if __name__ == "__main__":
    main()
