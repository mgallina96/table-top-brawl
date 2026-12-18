"""Textual's behaviours, frozen (v3-cutover): the behaviour parity tests compare the kit with syrupy snapshots.

Until v3 a behaviour test drove a Textual widget and the kit's behaviour (`fights.present.behave`) with the same
inputs and compared the state after each one. The snapshots in `tests/__snapshots__/<test file>.ambr` hold Textual's
side, recorded before Textual was removed; a test now compares the kit's states with them.

A trace is one line per input, `"<input>: <state>"` (the state's repr: a highlight, a selection, a value, a cursor and
the open nodes, ...), so a difference names the input and both states. After an intended change to a behaviour,
refreeze that file's snapshots with `uv run pytest <that file> --snapshot-update`.

With `FIGHTS_FREEZE_FROM=textual` (the freeze itself, while Textual was installed) the trace was Textual's: the test's
`textual()` reader drove the widget.
"""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

FROM_TEXTUAL = os.environ.get("FIGHTS_FREEZE_FROM") == "textual"
ANSI = re.compile(r"\x1b\[[0-9;]*m")  # syrupy colours its diff


def trace(inputs: Sequence[object], states: Sequence[object]) -> list[str]:
    """One line per input: the input, then the state after it."""
    assert len(inputs) == len(states), f"{len(inputs)} inputs but {len(states)} states"
    return [f"{i}: {s!r}" for i, s in zip(inputs, states, strict=True)]


def check(
    snapshot: object,
    inputs: Sequence[object],
    kit: Sequence[object],
    textual: Callable[[], Sequence[object]] | None = None,
) -> None:
    """The kit's states after `inputs` are the frozen ones (Textual's, recorded under FIGHTS_FREEZE_FROM=textual)."""
    seen = kit
    if FROM_TEXTUAL and textual is not None:
        seen = textual()
        assert trace(inputs, kit) == trace(inputs, seen)  # the parity the freeze keeps
    if not snapshot == trace(inputs, seen):  # syrupy records it under --snapshot-update
        diff = ANSI.sub("", "\n".join(snapshot.get_assert_diff()))  # type: ignore[attr-defined]
        msg = f"the behaviour differs from the frozen trace (- frozen, + now):\n{diff}"
        raise AssertionError(msg)
