"""Which tests a change needs, from the paths it changes: the core always, plus the UI groups those paths can affect.

    uv run python tests/select.py                      # what this branch needs (its diff against origin/main)
    uv run python tests/select.py --paths src/fights/ui/editor/maps.py data/maps/bar.json
    uv run python tests/select.py --base origin/main --print   # the pytest arguments, for CI
    uv run python tests/select.py --run [--full ...]   # run them: pytest -n auto --dist worksteal, plus the extras

The core is every test that is neither `tui_editor`, `tui_fight` nor `slow` (the markers are in pyproject.toml). A
selection never includes `slow`: only the full runs do (`pytest --full`, no `-m`: nightly, on dispatch, and on a PR
labelled `full-tests`). The rules are one table, RULES, checked by tests/test_select.py.

The budget: a change's selection runs in BUDGET_S (five minutes) of wall clock on this machine, and a run that
doesn't fit fails like a failing test. `--run` gives pytest `--session-timeout` (it stops between tests at the budget
and still prints the slowest, `--durations`), kills the whole process tree GRACE_S later if a test is still running,
and exits OVER_BUDGET for any run past the budget: select better (RULES) or make the tests faster, don't raise it.
"""

import os
import sys

# tests/ is first on sys.path when a script there runs, and under pytest, so this file shadows the standard library's
# `select` (asyncio and subprocess need it). Imported under that name, it hands the real module over: the importer
# gets what sys.modules holds once this file has run.
if __name__ == "select":
    import importlib.machinery
    import importlib.util

    _here = os.path.dirname(os.path.abspath(__file__))
    _spec = importlib.machinery.PathFinder.find_spec(
        "select", [p for p in sys.path if os.path.abspath(p or os.curdir) != _here]
    )
    _real = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_real)
    sys.modules["select"] = _real
elif __name__ == "__main__":  # a script: keep tests/ off the path before anything imports select
    _here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _here]

import argparse
import signal
import shlex
import subprocess
import time
from collections.abc import Iterable
from fnmatch import fnmatchcase

EDITOR, FIGHT = "tui_editor", "tui_fight"
GROUPS = (EDITOR, FIGHT)
BOTH = frozenset(GROUPS)
CORE = "not tui_editor and not tui_fight and not slow"
RUNNER = ["-n", "auto", "--dist", "worksteal"]
BUDGET_S = 300  # a change's selection, wall clock (the project rule: five minutes, whatever the project's size)
OVER_BUDGET = 3  # the exit status of a run stopped by, or finished past, BUDGET_S
GRACE_S = 30  # after pytest's own stop at the budget, how long a test still running gets before the tree is killed
DURATIONS = "--durations=15"  # the slowest tests, printed by every --run

# (glob, groups): every rule a path matches adds its groups. Globs are fnmatch on POSIX paths from the project root
# (`*` crosses folders). A path under src/ that no rule matches adds both groups (the safe default); any other
# unmatched path (data/, docs/, openspec/, .claude/, .github/, the other tests) adds nothing beyond the core.
RULES: list[tuple[str, frozenset[str]]] = [
    # the editor and what it shows
    ("src/fights/editor.py", frozenset({EDITOR})),
    ("src/fights/ui/editor/*", frozenset({EDITOR})),
    ("src/fights/engine/balance.py", frozenset({EDITOR})),
    ("src/fights/engine/difficulty.py", frozenset({EDITOR})),  # the scenario form's difficulty panel
    ("src/fights/engine/playout.py", BOTH),  # the fight screen's placement and turn order; the editor's panel
    ("tests/test_editor*", frozenset({EDITOR})),
    ("tests/test_panel_keys_editor.py", frozenset({EDITOR})),
    # the fight screen and the engine behind it
    ("src/fights/fight.py", frozenset({FIGHT})),
    ("src/fights/ui/fight/*", frozenset({FIGHT})),
    ("src/fights/ui/mapview.py", frozenset({FIGHT})),
    ("src/fights/engine/resolve.py", frozenset({FIGHT})),
    ("src/fights/engine/light.py", frozenset({FIGHT})),  # the light model behind lit_cells(): the rules, the fight's map
    ("src/fights/engine/events.py", frozenset({FIGHT})),  # the typed events the fight screen's log and animation read
    ("src/fights/engine/narration.py", frozenset({FIGHT})),  # the summary, the beat and the narration line
    ("src/fights/engine/state.py", frozenset({FIGHT})),
    ("src/fights/engine/soil.py", frozenset({FIGHT})),  # fighter-soil: written by the rules, drawn on the fight map
    ("src/fights/engine/session.py", frozenset({FIGHT})),
    ("src/fights/engine/split.py", frozenset({FIGHT})),  # creature-split: where the pieces stand
    ("src/fights/engine/ai.py", frozenset({FIGHT})),
    ("src/fights/engine/expect.py", frozenset({FIGHT})),  # what a move would do: the AI's quick score
    ("src/fights/engine/playpool.py", frozenset({FIGHT})),  # the AI's playout workers (its tests are core)
    ("src/fights/engine/pickproc.py", frozenset({FIGHT})),  # the fight screen's pick process (its tests are core)
    ("src/fights/engine/steps/*", BOTH),  # how an action reads: both screens' action forms and details
    ("src/fights/engine/dice.py", frozenset({FIGHT})),  # the fight screen rolls initiative and every turn
    ("src/fights/engine/objectives.py", frozenset({FIGHT})),
    ("src/fights/engine/marks.py", frozenset({FIGHT})),  # the ground marks the session writes, the map draws
    # the test files whose tests carry tui_fight (tests/test_select.py checks the list against the markers)
    ("tests/test_fight.py", frozenset({FIGHT})),
    ("tests/test_fight_adapter.py", frozenset({FIGHT})),  # the fight's screens under the adapter
    ("tests/test_jumping.py", frozenset({FIGHT})),  # aiming a jump on the fight screen
    ("tests/test_area_precision.py", frozenset({FIGHT})),  # a burst's precision on the aiming line
    ("tests/test_obstacle_courses.py", frozenset({FIGHT})),  # finishing a course on the fight screen
    ("tests/test_manual.py", frozenset({FIGHT})),  # a screenshot recipe runs the fight screen
    ("tests/test_start_menu.py", frozenset({FIGHT})),
    ("tests/test_start_menu_settings.py", frozenset({FIGHT})),
    ("tests/test_summary.py", frozenset({FIGHT})),
    ("tests/test_panel_keys_fight.py", frozenset({FIGHT})),
    ("tests/test_ticks.py", frozenset({FIGHT})),
    ("tests/test_tournament_screens.py", frozenset({FIGHT})),
    ("tests/test_campaign_screens.py", frozenset({FIGHT})),
    ("tests/loop_scripts.py", frozenset({FIGHT})),  # the runs' flows on the harness, the world's Textual loop
    ("tests/test_world_screens.py", frozenset({FIGHT})),
    ("tests/test_trade_screens.py", frozenset({FIGHT})),
    ("tests/test_dm_screens.py", frozenset({FIGHT})),
    ("tests/test_world_adapter.py", frozenset({FIGHT})),  # the world's screens under the adapter
    ("tests/test_tui.py", frozenset({FIGHT})),
    ("tests/test_web_replay.py", frozenset({FIGHT})),  # the roster drawn by both the fight screen and the viewer
    ("tests/test_presenters.py", frozenset({FIGHT})),  # the behaviours' parity with Textual, the adapter
    ("tests/test_kit_components.py", frozenset({FIGHT})),  # the editor's components' parity with Textual
    ("tests/test_kit_maps.py", frozenset({FIGHT})),  # the map side's kit pieces held to Textual (web-editor-maps)
    ("tests/test_kit_scenarios.py", frozenset({FIGHT})),  # a soft-wrapped code editor in Textual (web-editor-scenarios)
    ("tests/test_shipped_data.py", frozenset({FIGHT})),  # the start menu's shots drawn again (test_the_same_pictures)
    # the presenters (the start menu so far), the Textual adapter that draws them, the harness that runs them
    ("src/fights/present/*", frozenset({FIGHT})),
    ("src/fights/present/fight/stream.py", frozenset({FIGHT})),  # the AI turn stream: the web fight's auto-play
    ("tests/test_ai_stream.py", frozenset()),  # the stream on the harness: core tests, no app
    (
        "src/fights/present/editor/*",
        frozenset({EDITOR}),
    ),  # the editor's documents, specs and codec (FieldRow runs on it)
    ("src/fights/present/map/*", BOTH),  # the map's drawing and MapState: the fight's MapView and the editor's maps
    ("tests/test_map_state.py", frozenset({FIGHT})),  # a map in the Textual adapter
    ("tests/map_fixture.py", frozenset({FIGHT})),
    ("src/fights/ui/presenter_host.py", frozenset({FIGHT})),
    ("src/fights/ui/widgets.py", frozenset({FIGHT})),  # the fight's Selector and log widgets, the adapter's too
    ("tests/test_kit_fight.py", frozenset({FIGHT})),  # the fight's components' parity with Textual (web-fight)
    ("tests/test_web_fight.py", frozenset({FIGHT})),  # the fight presenter beside FightApp (web-fight)
    ("tests/present.py", frozenset({FIGHT})),
    # the web replay viewer: its presenter calls the fight screen's drawing functions (roster_text(), map_text())
    ("src/fights/web/*", frozenset({FIGHT})),
    ("src/fights/web/iconlab.py", frozenset()),  # the icon preview: its tests (test_web_iconlab.py) are core
    ("tests/web_fight.py", frozenset({FIGHT})),
    # the browser tests' Chromium and server
    ("tests/web_browser.py", frozenset({FIGHT})),
    ("src/fights/engine/llm.py", frozenset({FIGHT})),  # the model's client, behind the fight screen's `l` (its tests are core)
    ("src/fights/engine/arrange.py", frozenset({FIGHT})),  # a fighter edited by hand: the fight screen's `E`
    ("src/fights/engine/narrator.py", frozenset({FIGHT})),  # the narrator's window, request and providers: `l`
    ("src/fights/engine/fightfiles.py", frozenset({FIGHT})),  # the start menu's and the fight screen's helpers
    # both: the engine modules both screens read, the shared test machinery, the dependencies
    ("src/fights/engine/schema.py", BOTH),
    ("src/fights/engine/vocab.py", BOTH),
    ("src/fights/engine/tilesets.py", BOTH),
    ("src/fights/engine/icons.py", BOTH),  # the fighters' icons: the web fight map draws them, the editor picks one
    ("src/fights/engine/paths.py", BOTH),
    ("src/fights/engine/settings.py", BOTH),  # the active setting: both apps' folders and libraries
    ("src/fights/ui/panels.py", BOTH),  # the panel keys of both apps
    ("src/fights/ui/ticks.py", BOTH),  # the checkboxes and selection lists of both apps
    ("src/fights/engine/tournament.py", BOTH),  # the bracket and the editor's tournament form
    ("src/fights/engine/campaign.py", BOTH),  # the campaign screen and the editor's campaign form
    ("src/fights/engine/world.py", BOTH),
    ("src/fights/engine/roam.py", frozenset({FIGHT})),  # the world screen's roaming groups (pure: no editor form)
    ("src/fights/engine/saves.py", frozenset({FIGHT})),
    ("src/fights/engine/saverepo.py", frozenset({FIGHT})),  # the saves repo: the start menu's note, fight --web  # a chronicle's saves: the world screen, places, the start menu
    (
        "src/fights/engine/rest.py",
        BOTH,
    ),  # the world screen's rest and encounters, the editor's world lint  # the world screen and the editor's world form
    ("src/fights/engine/peace.py", BOTH),  # a peaceful place's rules: the fight screen, the editor's lint
    ("src/fights/engine/trade.py", frozenset({FIGHT})),  # the trade panel's rules: the peaceful place, the world screen
    ("tests/tavern.py", BOTH),  # the peaceful tavern of the peace screens' tests (its people: the editor's too)
    ("src/fights/engine/npcs.py", BOTH),  # the world's people: the peaceful place, the editor's world form and lint
    ("src/fights/engine/dialogue.py", BOTH),  # the talk screen's dialogue, the editor's world lint
    ("src/fights/engine/arcs.py", BOTH),  # a world's stories: the world screen's journal, the editor's world lint
    ("src/fights/engine/dm.py", frozenset({FIGHT})),  # the DM's commands: the world screen's DM menu and DM app
    ("src/fights/dmcli.py", frozenset({FIGHT})),  # fights-world: the DM commands the world screen shows
    ("tests/arcs_world.py", BOTH),  # the arc tests' town (its screens' tests too)
    ("src/fights/engine/filenames.py", BOTH),  # uuid names (the editor's New / Copy), lookups by name (the fight's)
    ("tests/panel_check.py", BOTH),  # the panel-key tests' helper
    ("tests/conftest.py", BOTH),
    ("tests/tui.py", BOTH),
    ("tests/fixtures/*", BOTH),
    ("pyproject.toml", BOTH),
    ("uv.lock", BOTH),
]


def posix(path: str) -> str:
    """`path` as the rules see it: forward slashes, no leading `./`."""
    path = path.strip().replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def groups_of(path: str) -> set[str]:
    """The UI groups one changed path adds: those of every rule it matches, both for an unmatched src/ path."""
    path = posix(path)
    hits = [groups for glob, groups in RULES if fnmatchcase(path, glob)]
    if not hits:
        return set(BOTH) if path.startswith("src/") else set()
    return set().union(*hits)


def select(paths: Iterable[str]) -> set[str]:
    """The UI groups (out of tui_editor, tui_fight) the changed `paths` need on top of the core."""
    out: set[str] = set()
    for path in paths:
        if path.strip():
            out |= groups_of(path)
    return out


def expression(groups: Iterable[str]) -> str:
    """The `-m` expression for `groups`: the core, or the core plus those groups; never `slow`."""
    groups = [g for g in GROUPS if g in set(groups)]
    if not groups:
        return CORE
    return f"({CORE}) or (({' or '.join(groups)}) and not slow)"


def _git(*args: str) -> list[str]:
    """The lines `git *args` prints."""
    out = subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line.strip()]


def changed(base: str = "origin/main") -> list[str]:
    """The paths the current branch changes against `base`, plus the uncommitted and untracked ones.

    The branch's are `git diff base...HEAD`'s, a rename as its old and new paths, deletions included.
    """
    paths = _git("diff", "--name-only", "--no-renames", f"{base}...HEAD")
    paths += _git("diff", "--name-only", "--no-renames", "HEAD")
    paths += _git("ls-files", "--others", "--exclude-standard")
    return sorted(set(paths))


def pytest_args(groups: Iterable[str]) -> list[str]:
    """The arguments after `pytest` that run the selection for `groups`."""
    return [*RUNNER, "-m", expression(groups)]


def main(argv: list[str] | None = None) -> int:
    """The command line: print what the changed paths need, or run it."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--paths", nargs="+", metavar="PATH", help="the changed paths (default: the branch's diff)")
    ap.add_argument("--base", default="origin/main", help="what the branch is compared with (default origin/main)")
    ap.add_argument("--print", action="store_true", dest="print_args", help="print the pytest arguments")
    ap.add_argument("--run", action="store_true", help="run pytest on the selection, plus any extra arguments")
    args, extra = ap.parse_known_args(argv)
    paths = args.paths if args.paths is not None else changed(args.base)
    groups = select(paths)
    cmd = pytest_args(groups) + extra
    if args.print_args:
        print(shlex.join(cmd))
        return 0
    print(f"{len(paths)} changed path(s): the core" + "".join(f" + {g}" for g in GROUPS if g in groups))
    print("pytest " + shlex.join(cmd), flush=True)
    if not args.run:
        return 0
    start = time.monotonic()
    status = run_pytest([*cmd, DURATIONS, f"--session-timeout={BUDGET_S}"], BUDGET_S + GRACE_S)
    return budget(status, time.monotonic() - start)


def run_pytest(args: list[str], limit: float) -> int:
    """Run pytest with `args`; past `limit` seconds kill it with its workers. Its status, or OVER_BUDGET if killed."""
    posix = os.name == "posix"
    proc = subprocess.Popen([sys.executable, "-m", "pytest", *args], start_new_session=posix)  # noqa: S603  our own pytest
    try:
        return proc.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        print(f"test budget: killed after {limit:.0f} s (a test was still running past the budget)", flush=True)
        if posix:
            os.killpg(proc.pid, signal.SIGKILL)
        else:  # the xdist workers are the process's children: taskkill takes the tree
            subprocess.call(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL)  # noqa: S603, S607  Windows' own tool
        proc.wait()
        return OVER_BUDGET


def budget(status: int, seconds: float) -> int:
    """Say how the run's wall clock compares with BUDGET_S; any run past it gives OVER_BUDGET, like a failure."""
    minutes = f"{seconds / 60:.1f} min"
    if seconds <= BUDGET_S:
        print(f"test budget: {minutes} of {BUDGET_S // 60} min")
        return status
    print(
        f"test budget EXCEEDED: {minutes}, over the {BUDGET_S // 60} min budget; the run counts as failed. Select"
        " better (RULES in tests/select.py) or make the slowest tests above faster; don't raise the budget."
    )
    return OVER_BUDGET


if __name__ == "__main__":
    sys.exit(main())
