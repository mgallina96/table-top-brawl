"""pytest-timeout's stack dump, made visible under xdist (a pytest plugin; conftest.py registers its hook).

On a timeout, pytest-timeout's thread method writes "Timeout" and every thread's stack to pytest's terminal writer,
then ends the process. In an xdist worker that writer is the worker's stdout, which execnet owns, so the dump is
lost and only "worker 'gwN' crashed while running <test>" reaches the report. In a worker, the dump goes to the
stderr the worker had when pytest configured it (as pytest's faulthandler does: the main process's stderr, so it shows
in the run's console and CI log, just before the crash report).
"""

from __future__ import annotations

import os
import sys

import pytest_timeout
from _pytest._io import TerminalWriter

_timeout_timer = pytest_timeout.timeout_timer
_stderr = None  # the worker's stderr, set when pytest configures a worker


def _timeout_timer_to_stderr(item, settings) -> None:
    """pytest-timeout's timer, with its terminal writer on the worker's stderr."""
    writer = TerminalWriter(_stderr)
    item.config.get_terminal_writer = lambda: writer
    _timeout_timer(item, settings)


def pytest_configure(config) -> None:
    global _stderr
    if hasattr(config, "workerinput"):  # an xdist worker
        _stderr = open(os.dup(sys.stderr.fileno()), "w", encoding="utf-8", errors="replace")  # noqa: SIM115
        pytest_timeout.timeout_timer = _timeout_timer_to_stderr
