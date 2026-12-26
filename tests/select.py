"""Which tests a change needs, from the paths it changes: the core always, plus the `web` tests those paths can affect.

    uv run python tests/select.py                      # what this branch needs (its diff against origin/main)
    uv run python tests/select.py --paths src/fights/present/editor/maps.py data/maps/bar.json
    uv run python tests/select.py --base origin/main --print   # the pytest arguments, for CI
    uv run python tests/select.py --run [--full ...]   # run them: pytest -n auto --dist worksteal, plus the extras

The core is every test that is neither `web` nor `slow` (the markers are in pyproject.toml): the engine, the CLI, the
presenters on the harness, the layout, the data and the manual. `web` drives a program in Playwright's Chromium; a
path under the presenters, the web package or the client (or the shared test machinery, the dependencies) adds it. A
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

WEB = "web"
GROUPS = (WEB,)
CORE = "not web and not slow"
RUNNER = ["-n", "auto", "--dist", "worksteal"]
BUDGET_S = 300  # a change's selection, wall clock (the project rule: five minutes, whatever the project's size)
OVER_BUDGET = 3  # the exit status of a run stopped by, or finished past, BUDGET_S
GRACE_S = 30  # after pytest's own stop at the budget, how long a test still running gets before the tree is killed
DURATIONS = "--durations=15"  # the slowest tests, printed by every --run

ONLY_WEB = frozenset({WEB})
NOTHING: frozenset[str] = frozenset()

# (glob, groups): every rule a path matches adds its groups. Globs are fnmatch on POSIX paths from the project root
# (`*` crosses folders). A path under src/ that no rule matches adds `web` (the safe default); any other unmatched
# path (data/, docs/, openspec/, .claude/, .github/, the other tests) adds nothing beyond the core.
RULES: list[tuple[str, frozenset[str]]] = [
    # what the browser shows: the presenters, the web host and the client
    ("src/fights/present/*", ONLY_WEB),
    ("src/fights/web/*", ONLY_WEB),
    ("web/client/*", ONLY_WEB),
    ("src/fights/fight.py", ONLY_WEB),  # the command line that serves the programs
    ("src/fights/editor.py", ONLY_WEB),
    ("docs/manual/screenshots.py", ONLY_WEB),  # the manual's shots, taken in Chromium
    # the browser tests themselves and the machinery they share
    ("tests/test_web_*", ONLY_WEB),
    ("tests/web_*", ONLY_WEB),  # web_browser.py (Chromium, the server), web_fight.py
    ("tests/test_editor_scenarios_web.py", ONLY_WEB),  # the files with a browser test outside test_web_*
    ("tests/test_editor_step_fold.py", ONLY_WEB),
    ("tests/test_kit_scenarios.py", ONLY_WEB),
    ("tests/test_manual.py", ONLY_WEB),  # a screenshot recipe run in Chromium
    ("tests/conftest.py", ONLY_WEB),
    ("tests/present.py", ONLY_WEB),
    ("tests/fixtures/*", ONLY_WEB),
    ("pyproject.toml", ONLY_WEB),
    ("uv.lock", ONLY_WEB),
    # the engine: its tests are core, whatever screen reads it
    ("src/fights/engine/*", NOTHING),
    ("src/fights/__init__.py", NOTHING),
    ("src/fights/portraiter.py", NOTHING),  # fights-portrait and its picture work: tests/test_portraits.py, core
    ("src/fights/portraitmaker.py", NOTHING),
    ("src/fights/portraitparts.py", NOTHING),
    ("src/fights/*cli.py", NOTHING),  # fights-resolve, fights-world, ...: the command lines without a screen
]


def posix(path: str) -> str:
    """`path` as the rules see it: forward slashes, no leading `./`."""
    path = path.strip().replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def groups_of(path: str) -> set[str]:
    """The groups one changed path adds: those of every rule it matches, `web` for an unmatched src/ path."""
    path = posix(path)
    hits = [groups for glob, groups in RULES if fnmatchcase(path, glob)]
    if not hits:
        return {WEB} if path.startswith("src/") else set()
    return set().union(*hits)


def select(paths: Iterable[str]) -> set[str]:
    """The groups (`web` or none) the changed `paths` need on top of the core."""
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
