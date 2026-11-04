"""The world form's roaming groups: their tables are `fights.present.editor.groups`' (re-exported here).

The group's fields are the presenter's world area's (`fights.present.editor.wdform.WorldArea`).
"""

from __future__ import annotations

from fights.present.editor.groups import (  # re-exported
    ALWAYS,
    GROUP_BUTTONS,
    GROUP_CELLS,
    GROUP_NUMBERS,
    GROUP_TEXT,
    WHEN_OPTIONS,
    set_or_drop,
)

__all__ = ["ALWAYS", "GROUP_BUTTONS", "GROUP_CELLS", "GROUP_NUMBERS", "GROUP_TEXT", "WHEN_OPTIONS", "set_or_drop"]
