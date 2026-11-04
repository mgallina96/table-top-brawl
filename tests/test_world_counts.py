"""The world's tests counted per screen (web-world, "The world's tests on the presenters, counted").

The counts before the move (the `tui_fight` tests of 2026-11-03) are docs/dev/testing.md's table; after it, per
screen, the tests on the harness plus the ones kept in Textual are at least as many, and the world screen's harness
tests carry no `tui_*` marker. The tests are collected in a fresh pytest (`--collect-only`, with and without the
marker) and sorted into the screens by their files (the money file's two till tests: the place).
"""

from __future__ import annotations

import re
import subprocess
import sys

from fights.engine import paths

SCREENS = {
    "the world screen": (
        "test_world_screens.py",
        "test_rest_screens.py",
        "test_roam_screens.py",
        "test_arcs_screens.py",
        "test_road_screens.py",
        "test_money_screens.py::test_the_partys",
        "test_world_adapter.py",
    ),
    "a place, peace, talk and trade": (
        "test_peace_screens.py",
        "test_night_screens.py",
        "test_npcs_screens.py",
        "test_trade_screens.py",
        "test_money_screens.py",
    ),
    "saves and the Load screen": ("test_saves_screens.py",),
    "the DM view and the DM app": ("test_dm_screens.py",),
}
FILES = sorted({k.split("::")[0] for keys in SCREENS.values() for k in keys})


def collected(marker: str | None) -> list[str]:
    """The node ids `pytest --collect-only [-m marker]` finds in FILES."""
    extra = ["-m", marker] if marker else []
    out = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-p",
            "no:randomly",
            *extra,
            *(f"tests/{f}" for f in FILES),
        ],
        capture_output=True,
        text=True,
        cwd=paths.ROOT,
        check=False,
        timeout=300,
    )
    return [line for line in out.stdout.splitlines() if "::" in line]


def screen_of(nid: str) -> str:
    """The screen a test is a test of (the first whose files hold it)."""
    return next(name for name, keys in SCREENS.items() if any(k in nid for k in keys))


def table() -> dict[str, list[int]]:
    """docs/dev/testing.md's rows: each screen's `tui_fight` before, harness after, `tui_fight` after."""
    text = (paths.ROOT / "docs" / "dev" / "testing.md").read_text(encoding="utf-8")
    out = {}
    for name in SCREENS:
        row = next(line for line in text.splitlines() if line.startswith(f"| {name}"))
        out[name] = [int(n) for n in re.findall(r"\| (\d+) ", row + " ")]
    return out


def test_the_worlds_counts_hold():
    """ "The world's counts hold": per screen, harness plus tui_fight after >= before; the table says the counts."""
    every, tui = collected(None), set(collected("tui_fight"))
    rows = table()
    for name in SCREENS:
        mine = [n for n in every if screen_of(n) == name]
        kept = [n for n in mine if n in tui]
        before, harness, after = rows[name]
        assert len(mine) - len(kept) == harness and len(kept) == after, (name, len(mine) - len(kept), len(kept))
        assert harness + after >= before, name
