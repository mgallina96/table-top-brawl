"""The editor's tests moved off Textual, counted per file (web-editor-records, web-editor-maps).

docs/dev/testing.md has a table per wave: the record half's ("The editor's record half, counted per file") and the
map side's ("The editor's map side, counted per file"), each with the `tui_editor` tests and the unmarked ones before
its move, the tests it moved to the harness and the `tui_editor` ones after. Per file, moved + kept is at least the
`tui_editor` count before. The latest table says what the collection finds now (a fresh pytest, `--collect-only`,
with and without the marker); the record half's rows of a file the map side moved tests from are its own numbers.
"""

from __future__ import annotations

import re
import subprocess
import sys

from fights.engine import paths

RECORDS = "### The editor's record half, counted per file"
MAPS = "### The editor's map side, counted per file"
SCENARIOS = "### The editor's map side, wave 7b, counted per file"
UNMARKED = "not tui_editor and not tui_fight"


def collected(marker: str, files: list[str]) -> dict[str, int]:
    """How many tests `pytest --collect-only -m marker` finds in each of `files` (a file deleted since: none).

    The parity files (`test_editor_parity.py`, `test_editor_maps_parity.py`) went with the renderer (web-dom-client):
    the tables keep their history, the collection skips them.
    """
    files = [f for f in files if (paths.ROOT / "tests" / f).is_file()]
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:randomly", "-m", marker,
         *(f"tests/{f}" for f in files)],
        capture_output=True, text=True, cwd=paths.ROOT, check=False, timeout=300,
    )  # fmt: skip
    counts: dict[str, int] = {}
    for line in out.stdout.splitlines():
        if "::" in line:
            name = line.split("::")[0].removeprefix("tests/")
            counts[name] = counts.get(name, 0) + 1
    return counts


def table(heading: str) -> dict[str, list[int]]:
    """A table of docs/dev/testing.md, by file: `tui_editor` before, unmarked before, moved, `tui_editor` after."""
    text = (paths.ROOT / "docs" / "dev" / "testing.md").read_text(encoding="utf-8")
    section = text[text.index(heading) :]
    section = section[: section.index("\n#", 1)]
    out = {}
    for row in section.splitlines():
        if m := re.match(r"\| `(test_\w+\.py)` ", row):
            out[m.group(1)] = [int(n) for n in re.findall(r"\| (\d+) ", row + " ")]
    return out


def check(rows: dict[str, list[int]], files: list[str]) -> None:
    """Per file: moved + kept >= tui_editor before; for `files`, the table says what the collection finds."""
    unmarked, tui = collected(UNMARKED, files), collected("tui_editor", files)
    for name, (before, plain_before, moved, kept) in rows.items():
        assert moved + kept >= before, name
        if name in files and (paths.ROOT / "tests" / name).is_file():
            assert unmarked.get(name, 0) - plain_before == moved, (name, unmarked.get(name, 0) - plain_before)
            assert tui.get(name, 0) == kept, (name, tui.get(name, 0))


def test_the_record_halfs_counts_hold():
    """The record half's table: about a hundred tests off Textual; its files the map side didn't touch, collected."""
    rows, later = table(RECORDS), table(MAPS) | table(SCENARIOS)
    check(rows, [f for f in rows if f not in later])
    assert sum(r[2] for r in rows.values()) >= 100


def test_the_map_sides_counts_hold():
    """Scenario "No map or tileset test left in Textual": the map side's table, collected; its 76 moved."""
    rows, later = table(MAPS), table(SCENARIOS)
    check(rows, [f for f in rows if f not in later])
    assert sum(r[2] for r in rows.values()) == 76


def test_no_map_side_test_left_in_textual():
    """web-editor, "No map-side test left in Textual": wave 7b's table, collected (at least as many on the harness as
    were in Textual, per file); the `tui_editor` tests left are what only Textual shows."""
    rows = table(SCENARIOS)
    check(rows, list(rows))
    assert sum(r[2] for r in rows.values()) >= 122
    left = collected("tui_editor", ["test_editor_adapter.py", "test_editor_folders.py", "test_editor_tree.py",
                                    "test_editor_parity.py", "test_editor_maps_parity.py", "test_panel_keys_editor.py",
                                    "test_select.py"])  # fmt: skip
    every = collected("tui_editor", [])
    assert every == left
