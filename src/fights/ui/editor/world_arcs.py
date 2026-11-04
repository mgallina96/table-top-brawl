"""The world form's stories (arcs): their words are `fights.present.editor.arcs`' (re-exported here).

The arc section is the presenter's world area's (`fights.present.editor.wdform.WorldArea`).
"""

from __future__ import annotations

from fights.present.editor.arcs import (  # re-exported
    BEGIN,
    ENTER,
    FLAG,
    NO_PLACE,
    STARTS,
    TALK,
    drop,
    set_place,
    start_arg,
    start_kind,
)

__all__ = ["BEGIN", "ENTER", "FLAG", "NO_PLACE", "STARTS", "TALK", "drop", "set_place", "start_arg", "start_kind"]
