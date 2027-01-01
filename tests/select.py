"""Which tests a change needs, from the paths it changes, and how a CI run splits them into parallel jobs.

    uv run python tests/select.py                      # what this branch needs (its diff against origin/main)
    uv run python tests/select.py --paths src/fights/present/editor/maps.py data/maps/bar.json
    uv run python tests/select.py --touched [FILES] --run   # the touched test files: what to run before a push
    uv run python tests/select.py --job core:2/4 --run      # one job of a CI run, as CI runs it
    uv run python tests/select.py --run                # the whole selection here: pytest -n auto --dist worksteal
    uv run python tests/select.py --jobs [--full]      # the jobs of a CI run, as JSON (the workflow's `plan`)

An argument it doesn't know goes to pytest (`--run -x`). `--full` means the full suite, every marker and every item.

The core is every test that is neither `web` nor `slow` (the markers are in pyproject.toml): the engine, the CLI, the
presenters on the harness, the layout, the data and the manual. `web` drives a program in Playwright's Chromium; a
path under the presenters, the web package or the client (or the shared test machinery, the dependencies) adds it.
`client` is the web client's own Vitest tests, which pytest doesn't run (`npm test` in web/client/). A selection never
includes `slow`: only the full runs do (nightly, on dispatch, and on a PR labelled `full-tests`). The rules are one
table, RULES, checked by tests/test_select.py.

The jobs: TIERS says into how many jobs each tier is split and with how many workers each runs. pytest-split shares the
tests out by their recorded durations (`--durations-path`), by count without them. Every job of a run must be given
the same record: jobs that split differently would leave a test out. `--store-durations` rewrites the file with the
times of that job's tests, and `--merge-durations LAST PART...` puts the parts back together.

The budget: a job of a selection, or a local run, has BUDGET_S (five minutes) of wall clock, and one that doesn't fit
fails like a failing test. `--run` gives pytest `--session-timeout` (it stops between tests at the budget and still
prints the slowest, `--durations`), kills the whole process tree GRACE_S later if a test is still running, and exits
OVER_BUDGET for any run past the budget. Then, in this order: one more job for the tier (TIERS, up to MAX_JOBS), a
better selection (RULES), faster tests; never a larger budget. A full run has none.

This file uses the standard library alone, and no syntax newer than the runners' own Python: `plan` runs it bare.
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
import json
import signal
import shlex
import subprocess
import time
from collections.abc import Iterable
from fnmatch import fnmatchcase
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
WEB = "web"
CLIENT = "client"  # the web client's Vitest tests: a CI job of their own, never part of a pytest expression
GROUPS = (WEB, CLIENT)
CORE = "not web and not slow"
RUNNER = ["-n", "auto", "--dist", "worksteal"]
BUDGET_S = 300  # each CI job of a selection and each local run, wall clock (the project rule: five minutes, whatever the project's size)
OVER_BUDGET = 3  # the exit status of a run stopped by, or finished past, BUDGET_S
GRACE_S = 30  # after pytest's own stop at the budget, how long a test still running gets before the tree is killed
DURATIONS = "--durations=15"  # the slowest tests, printed by every --run

NO_TESTS = 5  # pytest's exit status when it collected no test


class Tier(NamedTuple):
    """How CI runs one part of the suite: its `-m` expression, how many parallel jobs, how many workers in each."""

    marks: str
    jobs: int
    workers: str


# The jobs of a CI run. Every test is in exactly one tier. A tier over the budget gets another job here first.
# `web` has two workers: the browser tests that wait on the client's paints fail when the machine is loaded.
TIERS = {
    "core": Tier(CORE, 4, "auto"),
    WEB: Tier("web and not slow", 5, "2"),
    "slow": Tier("slow", 2, "auto"),  # full runs only
}
MAX_JOBS = 14  # the pytest jobs of a full run: GitHub runs 20 at once, and the other jobs and the pipeline need some

ONLY_WEB = frozenset({WEB})
NOTHING: frozenset[str] = frozenset()

# (glob, groups): every rule a path matches adds its groups. Globs are fnmatch on POSIX paths from the project root
# (`*` crosses folders). A path under src/ that no rule matches adds `web` (the safe default); any other unmatched
# path (data/, docs/, openspec/, .claude/, .github/, the other tests) adds nothing beyond the core.
RULES: list[tuple[str, frozenset[str]]] = [
    # what the browser shows: the presenters, the web host and the client
    ("src/fights/present/*", ONLY_WEB),
    ("src/fights/web/*", ONLY_WEB),
    ("web/client/*", frozenset({WEB, CLIENT})),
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
    ("tests/fixtures/data/portraits/*", frozenset({CLIENT})),  # the Vitest tests read them too
    ("pyproject.toml", ONLY_WEB),
    ("uv.lock", ONLY_WEB),
    # the engine: its tests are core, whatever screen reads it
    ("src/fights/engine/*", NOTHING),
    ("src/fights/__init__.py", NOTHING),
    ("src/fights/portraiter.py", NOTHING),  # fights-portrait and its picture work: tests/test_portraits.py, core
    ("src/fights/portraitmaker.py", NOTHING),
    ("src/fights/portraitface.py", NOTHING),
    ("src/fights/portraitparts.py", NOTHING),
    ("src/fights/portraitlayers.py", NOTHING),
    ("src/fights/portraitlooks.py", NOTHING),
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
    """The groups (`web`, `client` or none) the changed `paths` need on top of the core."""
    out: set[str] = set()
    for path in paths:
        if path.strip():
            out |= groups_of(path)
    return out


def expression(groups: Iterable[str]) -> str:
    """The `-m` expression for `groups`: the core, or the core plus `web`; never `slow`, nor the client's tests."""
    if WEB not in set(groups):
        return CORE
    return f"({CORE}) or (({WEB}) and not slow)"


def _git(*args: str) -> list[str]:
    """The lines `git *args` prints."""
    out = subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line.strip()]


def known(commit: str) -> bool:
    """Whether HEAD can be compared with `commit`: it is in the repository, with a common ancestor."""
    cmd = ["git", "merge-base", commit, "HEAD"]
    return subprocess.run(cmd, capture_output=True, check=False).returncode == 0  # noqa: S603  our own git


def changed(base: str = "origin/main") -> list[str] | None:
    """The paths the current branch changes against `base`, plus the uncommitted and untracked ones.

    The branch's are `git diff base...HEAD`'s, a rename as its old and new paths, deletions included. None when the
    base can't be found (a first or a forced push): what changed isn't known.
    """
    if not known(base):
        return None
    paths = _git("diff", "--name-only", "--no-renames", f"{base}...HEAD")
    paths += _git("diff", "--name-only", "--no-renames", "HEAD")
    paths += _git("ls-files", "--others", "--exclude-standard")
    return sorted(set(paths))


def pytest_args(groups: Iterable[str], *, full: bool = False) -> list[str]:
    """The arguments after `pytest` that run the selection for `groups`, or the full suite."""
    return [*RUNNER, "--full"] if full else [*RUNNER, "-m", expression(groups)]


def touched(paths: Iterable[str], named: Iterable[str] = ()) -> list[str]:
    """The test files to run before a push, `slow` tests aside.

    The changed `tests/test_*.py`, `tests/test_<module>.py` of every changed module that has one, and those `named`.
    """
    found = set()
    for path in map(posix, paths):
        if path.endswith(".py"):
            stem = path.rsplit("/", 1)[-1][: -len(".py")]
            file = path if fnmatchcase(path, "tests/test_*.py") else f"tests/test_{stem}.py"
            if (ROOT / file).is_file():
                found.add(file)
    return sorted(found | {posix(path) for path in named})


def jobs(groups: Iterable[str], *, full: bool = False) -> dict[str, object]:
    """The jobs of a CI run: the matrix of its pytest jobs (`tests`), and whether the client's tests run (`client`)."""
    groups = set(groups)
    tiers = list(TIERS) if full else ["core"] + [WEB] * (WEB in groups)
    matrix = [
        {"name": f"{tier} {k}/{TIERS[tier].jobs}", "job": f"{tier}:{k}/{TIERS[tier].jobs}", "web": tier == WEB}
        for tier in tiers
        for k in range(1, TIERS[tier].jobs + 1)
    ]
    return {"tests": matrix, "client": full or CLIENT in groups}


def job_args(job: str) -> list[str]:
    """The arguments after `pytest` that run one `job`, written `TIER:K/N`: part K of the tier split into N."""
    name, _, part = job.partition(":")
    k, _, n = part.partition("/")
    if name not in TIERS or not (k.isdecimal() and n.isdecimal() and 1 <= int(k) <= int(n)):
        msg = f"{job!r}: a job is TIER:K/N, a tier of {', '.join(TIERS)} and part K of N"
        raise argparse.ArgumentTypeError(msg)
    tier = TIERS[name]
    split = ["--splits", n, "--group", k, "--splitting-algorithm", "least_duration"]
    return ["-n", tier.workers, "--dist", "worksteal", "-m", tier.marks, *split]


def merge_durations(last: dict[str, float], parts: Iterable[dict[str, float]]) -> dict[str, float]:
    """The record `last` with the times each job's part changed.

    A job stopped before its end leaves its part as it was given: a copy of `last`, which must not undo another job's
    new times. Hence only what differs from `last` counts.
    """
    merged = dict(last)
    for part in parts:
        merged.update({test: seconds for test, seconds in part.items() if last.get(test) != seconds})
    return merged


def merge_files(last: str, parts: Iterable[str]) -> None:
    """Merge the files `parts` over the record in the file `last`, in place."""
    old, *new = [json.loads(Path(f).read_text(encoding="utf-8")) for f in (last, *parts)]
    merged = merge_durations(old, new)
    Path(last).write_text(json.dumps(merged, indent=0, sort_keys=True), encoding="utf-8")
    print(f"{len(merged)} durations, from {len(new)} job(s)")


def parser() -> argparse.ArgumentParser:
    """The command line's arguments."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    ap.add_argument("--paths", nargs="+", metavar="PATH", help="the changed paths (default: the branch's diff)")
    ap.add_argument("--base", default="origin/main", help="what the branch is compared with (default origin/main)")
    ap.add_argument("--full", action="store_true", help="the full suite, or a full run's job: no budget")
    what = ap.add_mutually_exclusive_group()
    what.add_argument("--touched", nargs="*", metavar="FILE", help="only the touched test files, plus these")
    what.add_argument("--job", type=job_args, metavar="TIER:K/N", help="one job of a CI run")
    what.add_argument("--jobs", action="store_true", help="print the jobs of a CI run, as JSON")
    what.add_argument("--merge-durations", nargs="+", metavar="FILE", help="merge the later records into the first")
    ap.add_argument("--durations-path", metavar="FILE", help="the recorded durations a job is split by")
    ap.add_argument("--store-durations", action="store_true", help="rewrite that file with this job's durations")
    ap.add_argument("--print", action="store_true", dest="print_args", help="print the pytest arguments")
    ap.add_argument("--run", action="store_true", help="run pytest on the selection, plus any extra arguments")
    return ap


def main(argv: list[str] | None = None) -> int:
    """The command line: print what the changed paths need, or run it."""
    ap = parser()
    args, extra = ap.parse_known_args(argv)
    if args.merge_durations:
        merge_files(args.merge_durations[0], args.merge_durations[1:])
        return 0
    if args.job:
        what, cmd = "one job of a CI run", args.job + ["--full"] * args.full
        if args.durations_path:
            cmd += ["--durations-path", args.durations_path]
        if args.store_durations:
            cmd += ["--store-durations", "--clean-durations"]
    else:
        paths = args.paths if args.paths is not None else changed(args.base)
        if args.touched is not None:
            if paths is None and not args.touched:
                ap.error(f"{args.base} can't be found: name the test files")
            files = touched(paths or [], args.touched)
            if not files:
                print("no test file touched: nothing to run")
                return 0
            what, cmd = f"{len(files)} touched test file(s)", [*RUNNER, "-m", "not slow", *files]
        else:
            groups = set(GROUPS) if paths is None else select(paths)
            if args.jobs:
                print(json.dumps(jobs(groups, full=args.full)))
                return 0
            count = f"{args.base} can't be found" if paths is None else f"{len(paths)} changed path(s)"
            what = count + (": the full suite" if args.full else ": the core")
            what += "".join(f" + {g}" for g in GROUPS if g in groups and not (args.full and g == WEB))
            what += " (npm test in web/client/)" * (CLIENT in groups)
            cmd = pytest_args(groups, full=args.full)
    cmd += extra
    if args.print_args:
        print(shlex.join(cmd))
        return 0
    print(what)
    print("pytest " + shlex.join(cmd), flush=True)
    if not args.run:
        return 0
    status = timed(cmd, full=args.full)
    if status == NO_TESTS and args.touched is not None and not extra:
        print("the touched test files hold only slow tests: nothing to run")
        return 0
    return status


def timed(cmd: list[str], *, full: bool) -> int:
    """Run pytest with `cmd`, within the budget unless the run is a `full` one; the exit status."""
    if full:
        return run_pytest([*cmd, DURATIONS], None)
    start = time.monotonic()
    status = run_pytest([*cmd, DURATIONS, f"--session-timeout={BUDGET_S}"], BUDGET_S + GRACE_S)
    return budget(status, time.monotonic() - start)


def run_pytest(args: list[str], limit: float | None) -> int:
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
        f"test budget EXCEEDED: {minutes}, over the {BUDGET_S // 60} min budget; the run counts as failed. In this"
        f" order: one more CI job for the tier (TIERS in tests/select.py, up to {MAX_JOBS} in all), a better selection"
        " (RULES), or faster tests (the slowest are above); don't raise the budget."
    )
    return OVER_BUDGET


if __name__ == "__main__":
    sys.exit(main())
