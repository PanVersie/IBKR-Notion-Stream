# smoke_opt.py (top few lines)
import os
import asyncio
from datetime import datetime, timezone
from typing import List, Tuple, Optional

from dotenv import load_dotenv
load_dotenv()

# ... rest of your existing constants + functions unchanged ...

# bottom of file:
if __name__ == "__main__":
    asyncio.run(main_async())
