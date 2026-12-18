"""The map: its drawing (`draw`), its state and keys (`state.MapState`), a cell in words (`describe`).

Every public name of the three modules is here too (`fights.present.map.map_text`, `.MapState`, `.describe_cell`). A
test that patches a constant (MOVE_STEP, CALLOUT_HOLD) patches the module that reads it: `fights.present.map.draw`.
"""

from fights.present.map.describe import describe_cell, out_label, risk_text
from fights.present.map.draw import *  # the drawing's names
from fights.present.map.state import MAP_BINDINGS, MapState

__all__ = ["MAP_BINDINGS", "MapState", "describe_cell", "out_label", "risk_text"]  # and the drawing's (above)
