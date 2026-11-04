"""The world form's roaming groups without Textual (`web-editor-scenarios`): the group fields' tables and writes.

A group is made with `g` on the world placer and selected there (`("group", id)`); its details hold its id, name,
scenario, home, `at`, `count`, `pace`, `sight` and `respawn` (blank: the default, unwritten), `when` and `chase`. The
fields are `fights.present.editor.wdform.WorldArea`'s; re-exported by `fights.ui.editor.world_groups`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

GROUP_TEXT = {"wd-gid": "id", "wd-gname": "name"}  # a group's text fields (always written)
GROUP_NUMBERS = {"wd-gcount": "count", "wd-gpace": "pace", "wd-gsight": "sight", "wd-grespawn": "respawn"}
GROUP_CELLS = {"wd-ghome": "home", "wd-gat": "at"}  # a group's cells and zones, typed (a blank `at` removed)
ALWAYS = "always"  # the `when` select's value for no `when`
WHEN_OPTIONS = (("always", ALWAYS), ("by day", "day"), ("by night", "night"))
GROUP_BUTTONS = {  # a button's id -> the form's method
    "wd-gscenario": "pick_group_scenario",
    "wd-pickhome": "pick_group_home",
    "wd-pickgat": "pick_group_at",
}


def set_or_drop(key: str, value: object, *, keep: bool = False) -> Callable[[dict], None]:
    """A change writing `key`, or removing it for a blank value (unless `keep`: written as typed)."""

    def change(g: dict) -> None:
        if value not in ("", None) or keep:
            g[key] = value
        else:
            g.pop(key, None)

    return change
