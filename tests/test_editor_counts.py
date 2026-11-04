"""The record half's tests counted per file (web-editor-records, "The record half's tests on the harness, counted").

The counts before the move (the `tui_editor` tests and the unmarked ones of 2026-11-04, origin/main at b3d886b) are
docs/dev/testing.md's table; after it, per file, the tests moved to the harness (no marker) plus the ones kept in
Textual are at least as many as the `tui_editor` ones before. The tests are collected in a fresh pytest
(`--collect-only`, with and without the marker).
"""

from __future__ import annotations

import re
import subprocess
import sys

from fights.engine import paths

FILES = ["test_editor.py", "test_editor_records.py", "test_editor_folders.py", "test_panel_keys_editor.py",
         "test_editor_settings.py", "test_editor_area.py", "test_editor_attitudes.py", "test_editor_money.py",
         "test_editor_size.py", "test_editor_trade.py", "test_editor_adapter.py"]  # fmt: skip
UNMARKED = "not tui_editor and not tui_fight"


def collected(marker: str) -> dict[str, int]:
    """How many tests `pytest --collect-only -m marker` finds in each of FILES."""
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:randomly", "-m", marker,
         *(f"tests/{f}" for f in FILES)],
        capture_output=True, text=True, cwd=paths.ROOT, check=False, timeout=300,
    )  # fmt: skip
    counts: dict[str, int] = {}
    for line in out.stdout.splitlines():
        if "::" in line:
            name = line.split("::")[0].removeprefix("tests/")
            counts[name] = counts.get(name, 0) + 1
    return counts


def table() -> dict[str, list[int]]:
    """docs/dev/testing.md's rows: `tui_editor` before, unmarked before, moved to the harness, `tui_editor` after."""
    text = (paths.ROOT / "docs" / "dev" / "testing.md").read_text(encoding="utf-8")
    out = {}
    for name in FILES:
        row = next(line for line in text.splitlines() if line.startswith(f"| `{name}`"))
        out[name] = [int(n) for n in re.findall(r"\| (\d+) ", row + " ")]
    return out


def test_the_record_halfs_counts_hold():
    """Per file: moved + kept >= tui_editor before, and the table says what the collection finds."""
    unmarked, tui = collected(UNMARKED), collected("tui_editor")
    rows = table()
    for name in FILES:
        before, plain_before, moved, kept = rows[name]
        assert unmarked.get(name, 0) - plain_before == moved, (name, unmarked.get(name, 0) - plain_before)
        assert tui.get(name, 0) == kept, (name, tui.get(name, 0))
        assert moved + kept >= before, name
    assert sum(r[2] for r in rows.values()) >= 100  # the record half: about a hundred tests off Textual
