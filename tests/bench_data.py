"""The benches' data: the test fixtures (tests/fixtures/data/, what the AI reference snapshots were frozen on), or the real data/
with --shipped.

Importing this module sets FIGHTS_DATA, so it must come before any `fights` import (paths.DATA reads the variable
once). A FIGHTS_DATA already set (the test suite's conftest) is kept unless --shipped is on the command line.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "data"
SHIPPED_FLAG = "--shipped"
SHIPPED_HELP = "play the real data/ instead of the test fixtures (tests/fixtures/data/)"

if SHIPPED_FLAG in sys.argv[1:]:
    os.environ["FIGHTS_DATA"] = str(ROOT / "data")
else:
    os.environ.setdefault("FIGHTS_DATA", str(FIXTURES))
