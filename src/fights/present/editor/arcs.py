"""The world form's stories (arcs) without Textual (`web-editor-scenarios`): an arc's start in words and back.

An arc places a campaign's steps at the world's places, with a start (talk, begin, a flag or a place). The section
is `fights.present.editor.wdform.WorldArea`'s; re-exported by `fights.ui.editor.world_arcs`.
"""

from __future__ import annotations

from fights.engine import schema as S

TALK, BEGIN = S.ARC_STARTS
FLAG, ENTER = "flag", "enter"  # an arc's start as a dict: {"flag": name} or {"enter": place id}
STARTS = [("talk (start_arc)", TALK), ("begin", BEGIN), ("a flag", FLAG), ("entering a place", ENTER)]
NO_PLACE = "(no place)"


def start_kind(start: object) -> str:
    """An arc's `start` as its choice's value: talk, begin, flag or enter."""
    if isinstance(start, dict) and len(start) == 1:
        return next(iter(start))
    return start if start in S.ARC_STARTS else TALK


def start_arg(start: object) -> str:
    """The flag's name or the place's id of a `start` that is a dict ("" otherwise)."""
    if isinstance(start, dict) and len(start) == 1:
        return str(next(iter(start.values())))
    return ""


def set_place(a: dict, sid: str, pid: str) -> None:
    """Step `sid`'s place (blank: taken off `places`)."""
    if not isinstance(a.get("places"), dict):
        a["places"] = {}
    if pid:
        a["places"][sid] = pid
    else:
        a["places"].pop(sid, None)


def drop(d: dict, at: int, key: str = "arcs") -> None:
    """Item `at` of list `key` off the world (an emptied list removed)."""
    d[key].pop(at)
    if not d[key]:
        d.pop(key)
