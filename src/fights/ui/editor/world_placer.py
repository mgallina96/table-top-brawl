"""The world form's placer, as the tests read it: its drawing and keys are `fights.present.editor.world_placer`'s.

The placer itself is a `kit.Map` of the presenter's world area (`fights.present.editor.wdform.WorldArea`).
"""

from __future__ import annotations

from fights.present.editor.world_placer import (  # re-exported
    HELP_GROUP,
    PLACER,
    PLACER_BINDINGS,
    SELECT_BG,
    START_MARK,
    placer_hint,
    selected_cells,
    world_placer_text,
)

__all__ = [
    "HELP_GROUP", "PLACER", "PLACER_BINDINGS", "SELECT_BG", "START_MARK", "placer_hint", "selected_cells",
    "world_placer_text",
]  # fmt: skip
