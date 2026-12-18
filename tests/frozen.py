"""Textual's behaviours, frozen (v3-cutover): the behaviour tests compare the kit with syrupy snapshots.

Until v3 a behaviour test drove a Textual widget and the kit's behaviour (`fights.present.behave`) with the same
inputs and compared the state after each one. The snapshots in `tests/__snapshots__/<test file>.ambr` hold Textual's
side, recorded before Textual was removed (the tag `v2-last` has the code that recorded them); a test now compares the
kit's states with them.

A trace is one line per input, `"<input>: <state>"` (the state's repr: a highlight, a selection, a value, a cursor and
the open nodes, ...), so a difference names the input and both states. After an intended change to a behaviour,
refreeze that file's snapshots with `uv run pytest <that file> --snapshot-update` (that file only, never under `-n`).
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

ANSI = re.compile(r"\x1b\[[0-9;]*m")  # syrupy colours its diff


def trace(inputs: Sequence[object], states: Sequence[object]) -> list[str]:
    """One line per input: the input, then the state after it."""
    assert len(inputs) == len(states), f"{len(inputs)} inputs but {len(states)} states"
    return [f"{i}: {s!r}" for i, s in zip(inputs, states, strict=True)]


def check(snapshot: object, inputs: Sequence[object], kit: Sequence[object]) -> None:
    """The kit's states after `inputs` are the frozen ones: a difference names the input and both states."""
    if not snapshot == trace(inputs, kit):  # syrupy records it under --snapshot-update
        diff = ANSI.sub("", "\n".join(snapshot.get_assert_diff()))  # type: ignore[attr-defined]
        msg = f"the behaviour differs from the frozen trace (- frozen, + now):\n{diff}"
        raise AssertionError(msg)
