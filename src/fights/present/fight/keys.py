"""The fight screen's keys: its panel keys (fights.present.keys.Panel) and its bindings by group (KEY_GROUPS).

Kept apart from the panes so the area modules (actions, roster, map, log) can read it without importing each other.
`N` serves `log` or `strip`: the log is shown, or the strip under the big map, never both.
"""

from __future__ import annotations

from fights.present import keys as KY
from fights.present.keys import Panel

ACTIONS = Panel("actions", "Action", "a")
MAP = Panel("map", "Map", "m")
SIDE = Panel("side", "Fighters", "F")
DETAILS = Panel("detailbox", "Details", "D")
LOG = Panel("log|strip", "Log", "N")

FIGHT_PANELS = (ACTIONS, MAP, SIDE, DETAILS, LOG)
MAP_SUBLINE = "on the focused map"  # the Map group's rows after it are MapView's own keys


# The fight screen's keys, by what they are for (the keys screen, ?, lists them in this order). FightPresenter.BINDINGS
# is this table flattened: a new key goes in a group here (tests/test_fight.py checks it). Only the keys of every turn
# are shown in the footer; the map and the modal screens name their own group with HELP_GROUP.
KEY_GROUPS: list[tuple[str, list[KY.Binding]]] = [
    (
        "General",
        [
            KY.Binding("question_mark", "keys", "Keys", priority=True),  # priority: works over the modal screens too
            KY.Binding("ctrl+c", "copy_log", "Copy the selected log text", show=False, priority=True),
            KY.Binding("ctrl+q", "quit", "Quit", priority=True),
        ],
    ),
    (
        "Turn",
        [
            KY.Binding("x", "act", "Act"),
            KY.Binding("d", "dry_run", "Dry run"),
            KY.Binding("w", "where_away", "Slip away to", show=False),
            KY.Binding("W", "where_then", "Then move to", show=False),
            KY.Binding("r", "cycle_range", "Range", show=False),
            KY.Binding("h", "toggle_blocked", "Show or hide blocked actions", show=False),
            KY.Binding("u", "undo", "Undo", tooltip="Take the last turn back", show=False),
            KY.Binding("ctrl+z", "undo", "Undo", tooltip="Take the last turn back", show=False),
            KY.Binding(
                "l",
                "narrate",
                "Narrate",
                tooltip="The narrator (Claude) tells the turns since its last line, in prose",
                show=False,
            ),
            KY.Binding(
                "L",
                "narrate_choosing",
                "Narrate, choosing what is told",
                tooltip="Pick the turns (or none), each kill's finisher, an aftermath on a body, an autopsy, the model",
                show=False,
            ),
        ],
    ),
    (
        "Panes",
        [
            KY.Binding("t", "cycle('targets')", "Next target (nearest first)", show=False),
            KY.Binding("T", "pick_target", "Choose the target from a list", show=False),
            KY.Binding("a", "focus_pane('actions')", "Actions", show=False),
            KY.Binding("o", "cycle('pool')", "Next object on the ground", show=False),
            KY.Binding("c", "cycle('compel')", "Next compel target", show=False),
            KY.Binding(
                "C",
                "pick_spot",
                "Choose where it hits",
                tooltip="For a punch or a kick: the jaw, the ribs, or your own words; the narrator follows it",
                show=False,
            ),
            KY.Binding("y", "cycle('hit2')", "Next target of the second blow (a spread action)", show=False),
            KY.Binding("F", "focus_pane('side')", "Fighters", show=False),
            KY.Binding("D", "focus_pane('detailbox')", "Details", show=False),
            KY.Binding(
                "N",
                "focus_pane('log|strip')",
                "Log",
                tooltip="The log; N again: on the whole screen; N again: back",
                show=False,
            ),
            KY.Binding(
                "G",
                "toggle_log",
                "Show or hide the log",
                tooltip="Its rows go to the map; remembered for the next fights",
                show=False,
            ),
            KY.Binding("V", "narration", "Narration", tooltip="The narrator's passages; V again: closed", show=False),
            KY.Binding(
                "X",
                "narration_all",
                "Hidden passages",
                tooltip="In the narration: show or hide the hidden passages (rewritten, taken back, hidden by you)",
                show=False,
            ),
            KY.Binding("escape", "home_pane", "Back to the actions", show=False),
        ],
    ),
    (
        "AI",
        [
            KY.Binding("i", "ai_suggest", "AI suggest"),
            KY.Binding("A", "toggle_auto", "AI plays them", show=False),
            KY.Binding("p", "pause_auto", "Pause AI", show=False),
            KY.Binding("full_stop", "step_auto", "Step AI", show=False),
            KY.Binding("plus", "faster", "AI faster", show=False),
            KY.Binding("equals_sign", "faster", "AI faster", show=False),
            KY.Binding("minus", "slower", "AI slower", show=False),
        ],
    ),
    (
        "Map",
        [
            KY.Binding("m", "map", "Map"),
            KY.Binding("M", "expand", "Big map", show=False),
            KY.Binding(
                "0",
                "zoom_fit",
                "Zoom to fit",
                tooltip="The whole map in the pane (the browser only); 0 again: 100%",
                show=False,
            ),
            KY.Binding(
                "ctrl+plus", "zoom(1)", "Zoom in", tooltip="The map's cells bigger (the browser only)", show=False
            ),
            KY.Binding(
                "ctrl+minus", "zoom(-1)", "Zoom out", tooltip="The map's cells smaller (the browser only)", show=False
            ),
            KY.Binding("v", "status_order", "Order fighters", show=False),
            KY.Binding("O", "overlay_cycle", "Overlays: threat, sight", show=False),
            KY.Binding("S", "side_overlay", "Sides", tooltip="Every fighter's side, above everything", show=False),
            KY.Binding(
                "3",
                "view_3d",
                "3D / tactical view",
                tooltip="The map in 3D or seen from above (the tactical view; the browser only; remembered)",
                show=False,
            ),
            KY.Binding("R", "rulers", "Rulers", show=False),
            KY.Binding("b", "strip_size", "Big map's log strip: 4, 8 lines, hidden", show=False),
            KY.Binding("B", "strip_mode", "Big map's log strip: narrator's lines or the whole log", show=False),
            KY.Binding(
                "Z", "toggle_motion", "Motion", tooltip="Animate turns on the map (any key finishes one)", show=False
            ),
            KY.Binding("right_curly_bracket", "motion_faster", "Motion faster", show=False),
            KY.Binding("left_curly_bracket", "motion_slower", "Motion slower", show=False),
        ],
    ),
    (
        "Fight",
        [
            KY.Binding("f", "roster", "Fighters", tooltip="Add or remove fighters"),
            KY.Binding("g", "sides", "Sides", show=False),
            KY.Binding("e", "scene_tags", "Scene tags", show=False),
            KY.Binding(
                "E",
                "edit_fighter",
                "Edit a fighter",
                tooltip="Set anyone's HP, conditions, grip, object or cell by hand (to test a situation)",
                show=False,
            ),
            KY.Binding("n", "spawn_object", "Add object", show=False),
            KY.Binding("s", "copy_summary", "Copy summary", show=False),
            KY.Binding(
                "P",
                "toggle_positions",
                "With positions",
                tooltip="s also copies where everyone is, in words, before the summaries",
                show=False,
            ),
            KY.Binding(
                "K",
                "keep_going",
                "Keep going",
                tooltip="After a scenario's outcome: play on, with no more objectives",
                show=False,
            ),
        ],
    ),
]
