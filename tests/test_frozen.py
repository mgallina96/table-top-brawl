"""Textual's behaviours, frozen (web-app, "Textual's behaviours frozen"): a drift fails naming the input and both
states, and one file's snapshots are refrozen with one command (tests/frozen.py)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"

NO_WRAP = '''
"""A pytest plugin: the kit's option list stops wrapping on up and down (a behaviour drifted)."""
from fights.present import behave as BH

_wrapping = BH.next_enabled


def _no_wrap(options, anchor, direction):
    got = _wrapping(options, anchor, direction)
    if anchor is not None and got is not None and (got - anchor) * direction < 0:
        return anchor
    return got


BH.next_enabled = _no_wrap
'''

MINI = """
import frozen as FZ


def test_a_trace(snapshot):
    FZ.check(snapshot, ["down", "up"], [STATES])
"""


def pytest_run(*args: str, cwd: Path, extra_path: Path | None = None) -> subprocess.CompletedProcess:
    """`pytest args` in a fresh interpreter (xdist, the cache and bytecode off), tests/ (and `extra_path`) importable.

    No bytecode: a test file rewritten to the same size within the same second would otherwise run from its stale
    cached (assertion-rewritten) module.
    """
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(str(p) for p in (TESTS, extra_path) if p is not None),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "-p",
            "no:randomly",
            "--snapshot-no-colors",
            *args,
        ],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


# two pytest runs in fresh interpreters
@pytest.mark.timeout(240)
def test_a_behaviour_drifts(tmp_path):
    """Scenario "A behaviour drifts": the option list stops wrapping on up; the thirty options' test fails at the up
    from the first option, naming the frozen highlight (the last option) and the kit's."""
    (tmp_path / "no_wrap.py").write_text(NO_WRAP, encoding="utf-8")
    done = pytest_run(
        "tests/test_presenters.py::test_thirty_options_one_disabled", "-p", "no_wrap", cwd=ROOT, extra_path=tmp_path
    )
    assert done.returncode == 1, done.stdout + done.stderr
    out = done.stdout
    assert "'up: 29'" in out and "'up: 0'" in out, out  # the frozen highlight and the kit's, at that input


# three pytest runs in fresh interpreters
@pytest.mark.timeout(240)
def test_refrozen_on_purpose(tmp_path):
    """Scenario "Refrozen on purpose": --snapshot-update on one file after an intended change, then a plain run
    passes, and only that file's snapshot changed."""
    (tmp_path / "test_mini.py").write_text(MINI.replace("[STATES]", "[1, 0]"), encoding="utf-8")
    (tmp_path / "test_other.py").write_text(MINI.replace("[STATES]", "[1, 2]"), encoding="utf-8")
    assert pytest_run("--snapshot-update", cwd=tmp_path).returncode == 0
    snaps = tmp_path / "__snapshots__"
    other = (snaps / "test_other.ambr").read_text(encoding="utf-8")
    (tmp_path / "test_mini.py").write_text(MINI.replace("[STATES]", "[1, 1]"), encoding="utf-8")  # the change
    assert pytest_run(cwd=tmp_path).returncode == 1  # the frozen trace no longer holds
    assert pytest_run("test_mini.py", "--snapshot-update", cwd=tmp_path).returncode == 0
    done = pytest_run(cwd=tmp_path)
    assert done.returncode == 0, done.stdout
    assert "'up: 1'" in (snaps / "test_mini.ambr").read_text(encoding="utf-8")
    assert (snaps / "test_other.ambr").read_text(encoding="utf-8") == other
