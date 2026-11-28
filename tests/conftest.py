import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "tests"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import aiohttp_stub  # noqa: E402

STUBBED = aiohttp_stub.install()   # only when the real aiohttp is missing
