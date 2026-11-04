"""The per-test timeout (pytest-timeout, configured in pyproject.toml): a hung test fails in bounded time."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent

# a test file run in a child pytest with the project's own configuration: a TUI wait that never ends, then a test
# that passes (the run must go on past the hang)
HUNG = """
import asyncio

import pytest

from tui import until


class Pilot:
    async def pause(self):
        await asyncio.sleep(0)


# far shorter than the default: the hang is the point
@pytest.mark.timeout(2)
def test_a_wait_that_never_ends():
    asyncio.run(until(Pilot(), lambda: False, timeout=3600))


def test_after_the_hang():
    assert True
"""


def _run_hung(tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    (tmp_path / "test_hung.py").write_text(HUNG, encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(TESTS), os.environ.get("PYTHONPATH", "")])}
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-c",
            str(ROOT / "pyproject.toml"),
            "--rootdir",
            str(tmp_path),
            "-p",
            "no:cacheprovider",
            "-p",
            "timeout_dump",
            "-q",
            str(tmp_path / "test_hung.py"),
            *args,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=120,
        cwd=tmp_path,
    )


def test_the_suite_has_a_default_timeout_with_the_thread_method(pytestconfig):
    assert float(pytestconfig.getini("timeout")) >= 60
    assert pytestconfig.getini("timeout_method") == "thread"


def test_a_tui_wait_that_never_ends_fails_with_every_thread_stack_and_the_run_goes_on(tmp_path):
    proc = _run_hung(tmp_path, "-n", "1")
    out = proc.stdout + proc.stderr
    assert proc.returncode != 0, out
    assert "Timeout" in out and "Stack of" in out, out  # pytest-timeout's dump: every thread's stack
    assert "test_a_wait_that_never_ends" in out and "crashed" in out, out  # xdist names the test it lost
    assert re.search(r"\b1 passed\b", out), out  # the replacement worker ran the rest


def test_every_timeout_marker_says_why():
    # a test that legitimately runs longer than the default carries its own timeout, with a comment above it
    found = 0
    for path in TESTS.glob("test_*.py"):
        lines = path.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if line.startswith("@pytest.mark.timeout("):
                found += 1
                assert i and lines[i - 1].lstrip().startswith("#"), f"{path.name}:{i + 1}: no reason above it"
    assert found
