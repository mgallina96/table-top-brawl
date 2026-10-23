"""The AI's reference: suggestions and duels on the shipped roster, frozen in syrupy snapshots (tests/__snapshots__/).

Exact speed-ups of ai.py/resolve.py must leave the snapshots untouched; a change that moves the AI's choices on purpose
(a new move, a new score) rewrites them with `uv run pytest tests/test_frozen_ai.py --snapshot-update` (this file only,
never under -n) and says so.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from syrupy.extensions.json import JSONSnapshotExtension

sys.path.insert(0, str(Path(__file__).parent))

import bench_grid  # noqa: E402


@pytest.fixture
def snapshot_json(snapshot):
    return snapshot.use_extension(JSONSnapshotExtension)


def test_suggestions_and_duels_match_the_frozen_reference(snapshot_json):
    now = json.loads(json.dumps(bench_grid.frozen_cases()))
    assert now["suggest"] == snapshot_json(name="suggest")
    assert now["duels"] == snapshot_json(name="duels")
