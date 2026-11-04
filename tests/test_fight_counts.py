"""The fight's tests counted per screen (web-fight, "The fight's tests on the presenters, counted").

The counts before the move (the `tui_fight` tests of 2026-11-03) are docs/dev/testing.md's table; after it, per
screen, the tests on the harness plus the ones kept in Textual are at least as many, and the fight screen's harness
tests carry no `tui_*` marker. The tests are collected in a fresh pytest (`--collect-only`, with and without the
marker) and sorted into the screens by their names.
"""

from __future__ import annotations

import re
import subprocess
import sys

from fights.engine import paths

FILES = [
    "test_fight.py",
    "test_fight_undo.py",
    "test_panel_keys_fight.py",
    "test_motion.py",
    "test_callouts.py",
    "test_levels.py",
    "test_summary.py",
    "test_yield.py",
    "test_creatures.py",
    "test_fight_area.py",
    "test_compel.py",
    "test_size_screens.py",
    "test_scramble.py",
    "test_start_menu.py",
    "test_fight_adapter.py",
]
SCREENS = {  # a test's screen by its name (the rest of the files' screen tests: the fight screen and its dialogs)
    "the map picker": ("TestMapPicker", "test_the_map_pickers_preview"),
    "placement": ("TestPlacement::", "TestPlacementOnLevels", "test_placing_the_cyclops", "test_placement_by_cursor"),
    "the scenario picker and the slot screen": (
        "TestScenarioApp",
        "test_the_scenario_picker",
        "test_picking_and_filling_a_scenario",
        "test_the_command_line_skips_it",
        "test_the_slot_screens_open_list",
    ),
    "the free fight from the menu": (
        "test_going_on_with_a_fight",
        "test_two_sheets_and_a_wolf",
        "test_a_fight_then_the_menu",
        "test_two_fights_in_a_row",
        "test_the_cup_still_waits",
    ),
}
FIGHT = "the fight screen and its dialogs"
NOT_THIS_WAVE = ("start_menu_screens", "q_does_not_quit", "test_the_bracket")  # the menu's and the bracket's own


def collected(marker: str) -> list[str]:
    """The node ids `pytest --collect-only -m marker` finds in FILES."""
    out = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-p",
            "no:randomly",
            "-m",
            marker,
            *(f"tests/{f}" for f in FILES),
        ],
        capture_output=True,
        text=True,
        cwd=paths.ROOT,
        check=False,
        timeout=300,
    )
    return [line for line in out.stdout.splitlines() if "::" in line]


def screen_of(nid: str) -> str | None:
    """The screen a test is a test of (None: the start menu's own, outside this wave)."""
    for name, keys in SCREENS.items():
        if any(k in nid for k in keys):
            return name
    if "test_start_menu.py" in nid or any(k in nid for k in NOT_THIS_WAVE):
        return None
    return FIGHT


def before_counts() -> dict[str, int]:
    """docs/dev/testing.md's table: each screen's `tui_fight` tests before the move."""
    text = (paths.ROOT / "docs" / "dev" / "testing.md").read_text(encoding="utf-8")
    out = {}
    for name in [FIGHT, *SCREENS]:
        row = next(line for line in text.splitlines() if line.startswith(f"| {name}"))
        out[name] = int(re.findall(r"\| (\d+) ", row)[0])
    return out


def test_the_counts_hold():
    """web-fight, "The counts hold": per screen, the harness tests plus the tui_fight ones are no fewer than before."""
    harness, tui = collected("not tui_fight and not tui_editor"), collected("tui_fight")
    assert harness and tui
    after: dict[str, int] = {}
    for nid in harness + tui:
        if (s := screen_of(nid)) is not None:
            after[s] = after.get(s, 0) + 1
    for name, before in before_counts().items():
        assert after.get(name, 0) >= before, (name, after.get(name, 0), before)
    fight_files = ("test_fight.py::", "test_fight_undo.py::", "test_motion.py::", "test_levels.py::")
    assert sum(1 for n in harness if n.startswith(tuple(f"tests/{f}" for f in fight_files))) > 300
