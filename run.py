# run.py
"""
Entry point for the IBKR → Notion pipeline.

Important: with Python 3.14 + ib_insync/eventkit we MUST create and set
an event loop *before* importing anything that pulls in ib_insync.
"""

import asyncio
import logging
import sys

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

log = logging.getLogger("run")


def main_entry() -> None:
    # 1) create + set loop FIRST so eventkit/ib_insync see it
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    log.info("[run] created new event loop ✅")

    # 2) now it's safe to import things that use ib_insync
    import main as main_module  # noqa

    log.info("[run] about to execute main_module.run_once() directly...")

    try:
        loop.run_until_complete(main_module.run_once())
    finally:
        # clean shutdown
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.close()
        log.info("[run] done.")


if __name__ == "__main__":
    try:
        main_entry()
    except KeyboardInterrupt:
        sys.exit(1)
