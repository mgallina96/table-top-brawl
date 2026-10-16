"""The AI's reference: suggestions and duels on the shipped roster, frozen by `tests/bench_grid.py --freeze`.

Exact speed-ups of ai.py/resolve.py must leave this file untouched; a change that moves the AI's choices on purpose
(a new move, a new score) rewrites it with `uv run python tests/bench_grid.py --freeze` and says so.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import bench_grid  # noqa: E402


def test_suggestions_and_duels_match_the_frozen_reference():
    frozen = json.loads(bench_grid.FROZEN.read_text(encoding="utf-8"))
    now = json.loads(json.dumps(bench_grid.frozen_cases()))
    assert now["suggest"] == frozen["suggest"]
    assert now["duels"] == frozen["duels"]
