#!/usr/bin/env python3
"""Reset every sheet in fighters/ (or DIR) to its starting_status and clear the object pool."""
import sys
from pathlib import Path

import resolve as R

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "fighters"
files = sorted(folder.glob("*.json"))
for p in files:
    c = R.load(str(p))
    c["current_status"] = R.copy.deepcopy(c["starting_status"])
    R.save(c)
    print(f"reset {c['name']}")
R.POOL.clear()
R.save_pool()
print(f"{len(files)} fighters reset, object pool cleared")
