"""The fight screen's panel keys (fights.present.keys.Panel): the table the titles, the bindings and the tests read.

Kept apart from the panes so the area modules (actions, roster, map, log) can read it without importing each other.
`N` serves `log` or `strip`: the log is shown, or the strip under the big map, never both.
"""

from __future__ import annotations

from fights.present.keys import Panel

ACTIONS = Panel("actions", "Action", "a")
MAP = Panel("map", "Map", "m")
SIDE = Panel("side", "Fighters", "F")
DETAILS = Panel("detailbox", "Details", "D")
LOG = Panel("log|strip", "Log", "N")

FIGHT_PANELS = (ACTIONS, MAP, SIDE, DETAILS, LOG)
