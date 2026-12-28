"""The fight screen's keys: its panel keys (fights.present.keys.Panel) and its bindings by group (KEY_GROUPS).

Kept apart from the panes so the area modules (actions, roster, map, log) can read it without importing each other.
The layers (openspec `keyboard`): a lowercase letter acts or goes to a panel, a capital edits, opens a dialog or a
rarer feature, ctrl changes the view, and what has no key of its own is on the ctrl+k list (keys.MORE).
"""

from __future__ import annotations

from fights.present import keys as KY
from fights.present.keys import MORE, Panel
from fights.present.map.draw import PAN

ACTIONS = Panel("actions", "Action", "a")
MAP = Panel("map", "Map", "m")
LOG = Panel("log", "Log", "l")
SIDE = Panel("side", "Fighters", "f")
DETAILS = Panel("detailbox", "Details", "d")
STORY = Panel("narration", "Story", "s")

FIGHT_PANELS = (ACTIONS, MAP, LOG, SIDE, DETAILS, STORY)
PANEL_KEYS = {  # which of z, q and v each panel answers while it has the focus: its title says so then
    ACTIONS: "z v",
    MAP: "z q v",
    LOG: "z q",
    SIDE: "z q v",
    DETAILS: "z q",
    STORY: "z q v",
}
MAP_SUBLINE = "on the focused map"  # the Map group's rows after it are the focused map's own keys

VIEW_3D = "view_3d"  # `v` on the focused map: the browser's (web/client/src/screen.ts)
# a fight's focused map has no letter but `v` (MapState.keys): its pan, zoom, fit and levels are the screen's ctrl keys
FIGHT_MAP_BINDINGS: tuple[KY.Binding, ...] = (
    KY.Binding("left", "step(-1,0)", "Move the cursor", show=False),
    KY.Binding("right", "step(1,0)", "Move the cursor", show=False),
    KY.Binding("up", "step(0,-1)", "Move the cursor", show=False),
    KY.Binding("down", "step(0,1)", "Move the cursor", show=False),
    KY.Binding("pageup", "page(-1)", "Page up", show=False),
    KY.Binding("pagedown", "page(1)", "Page down", show=False),
    KY.Binding("enter", "pick", "Go there"),
    KY.Binding("escape", "clear", "Stay"),
    KY.Binding("left_square_bracket", "jump(-1)", "Previous fighter", show=False),
    KY.Binding("right_square_bracket", "jump(1)", "Next fighter", show=False),
)


# The fight screen's keys, by what they are for (the keys screen, ?, lists them in this order). FightPresenter.BINDINGS
# is this table flattened: a new key goes in a group here (tests/test_fight.py checks it). Only the keys of every turn
# are shown in the footer; the map and the modal screens name their own group with HELP_GROUP.
KEY_GROUPS: list[tuple[str, list[KY.Binding]]] = [
    (
        "General",
        [
            KY.Binding(MORE, "more", "More", tooltip="A list of the rarer settings, each on one more key"),
            KY.Binding(
                "question_mark",
                "keys",
                "Keys",
                tooltip="This list: type to find a key, Enter does what it does",
                priority=True,  # works over the modal screens too
            ),
            KY.Binding("ctrl+c", "copy_log", "Copy the selected log text", show=False, priority=True),
            KY.Binding("ctrl+q", "quit", "Quit", priority=True),
        ],
    ),
    (
        "Turn",
        [
            KY.Binding("x", "act", "Act"),
            KY.Binding("X", "dry_run", "Dry run"),
            KY.Binding("t", "cycle('targets')", "Next target (nearest first)", show=False),
            KY.Binding("T", "pick_target", "Choose the target from a list", show=False),
            KY.Binding(
                "h",
                "pick_spot",
                "Choose where it hits",
                tooltip="Where it hits, for a punch or a kick: the jaw, the ribs, or your own words",
                show=False,
            ),
            KY.Binding("o", "cycle('pool')", "Next object on the ground", show=False),
            KY.Binding("c", "cycle('compel')", "Next compel target", show=False),
            KY.Binding("y", "cycle('hit2')", "Next target of the second blow (a spread action)", show=False),
            KY.Binding("r", "cycle_range", "Range", show=False),
            KY.Binding("w", "where_away", "Slip away to", show=False),
            KY.Binding("W", "where_then", "Then move to", show=False),
            KY.Binding("u", "undo", "Undo", tooltip="Take the last turn back", show=False),
            KY.Binding("ctrl+z", "undo", "Undo", tooltip="Take the last turn back", show=False),
        ],
    ),
    (
        "Panels",
        [
            KY.Binding("a", "focus_pane('actions')", "Actions", show=False),
            KY.Binding("m", "focus_pane('map')", "Map"),
            KY.Binding("l", "focus_pane('log')", "Log", show=False),
            KY.Binding("f", "focus_pane('side')", "Fighters", show=False),
            KY.Binding("d", "focus_pane('detailbox')", "Details", show=False),
            KY.Binding("s", "story", "Story", tooltip="Story: the narrator's passages", show=False),
            KY.Binding(
                "z",
                "maximise",
                "Maximise",
                tooltip="Maximise the focused panel; z again: back in its place",
                show=False,
            ),
            KY.Binding(
                "q", "hide_panel", "Hide", tooltip="Hide the focused panel (its key shows it again)", show=False
            ),
            KY.Binding(
                "v",
                "switch_view",
                "Switch the view",
                tooltip="Switch its view: blocked actions, fighters' order, hidden passages, 3D map",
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
        ],
    ),
    (
        "Map",
        [
            KY.Binding("ctrl+left", f"map.pan({-PAN},0)", "Pan the map", show=False),
            KY.Binding("ctrl+right", f"map.pan({PAN},0)", "Pan the map", show=False),
            KY.Binding("ctrl+up", f"map.pan(0,{-PAN})", "Pan the map", show=False),
            KY.Binding("ctrl+down", f"map.pan(0,{PAN})", "Pan the map", show=False),
            KY.Binding("ctrl+plus", "map.zoom(1)", "Zoom in", tooltip="Zoom in: the map's cells bigger", show=False),
            KY.Binding("ctrl+minus", "map.zoom(-1)", "Zoom out", tooltip="Zoom out: smaller", show=False),
            KY.Binding(
                "ctrl+0", "map.fit", "Zoom to fit", tooltip="Zoom to fit: the whole map; again: as it was", show=False
            ),
            KY.Binding("ctrl+comma", "map.level(-1)", "Previous level (the tab on the left)", show=False),
            KY.Binding("ctrl+full_stop", "map.level(1)", "Next level (the tab on the right)", show=False),
            KY.Binding("ctrl+home", "map.recentre", "Recentre on whose turn it is", show=False),
            KY.Binding(
                "ctrl+i", "side_overlay", "Names and sides", tooltip="Names and sides above everything", show=False
            ),
            KY.Binding(
                "g",
                "grab",
                "Grab the bodies",
                tooltip="Grab the bodies of the 3D view: drag one, Shift lifts it",
                show=False,
            ),
        ],
    ),
    (
        "Fight",
        [
            KY.Binding("F", "roster", "Fighters", tooltip="Add or remove fighters", show=False),
            KY.Binding("S", "sides", "Sides", show=False),
            KY.Binding(
                "E",
                "edit_fighter",
                "Edit a fighter",
                tooltip="Edit a fighter by hand: HP, conditions, grip, object or cell (to test a situation)",
                show=False,
            ),
            KY.Binding("O", "spawn_object", "Add object", show=False),
            KY.Binding("G", "scene_tags", "Scene tags", show=False),
            KY.Binding(
                "N",
                "narrate",
                "Narrate",
                tooltip="Narrate: the narrator (Claude) tells the turns since its last passage; pick others, a "
                "finisher, an aftermath, an autopsy or the model first",
                show=False,
            ),
            KY.Binding("Y", "copy_summary", "Copy summary", show=False),
            KY.Binding(
                "K",
                "keep_going",
                "Keep going",
                tooltip="Keep going after a scenario's outcome, with no more objectives",
                show=False,
            ),
        ],
    ),
    (
        "More",
        [
            KY.Binding(f"{MORE} o", "overlay_cycle", "Overlays: threat, sight", show=False),
            KY.Binding(f"{MORE} r", "rulers", "Rulers", show=False),
            KY.Binding(f"{MORE} s", "strip_size", "Big map's log strip: its height", show=False),
            KY.Binding(f"{MORE} l", "strip_mode", "Big map's log strip: its lines", show=False),
            KY.Binding(f"{MORE} m", "toggle_motion", "Motion: turns animated on the map", show=False),
            KY.Binding(f"{MORE} p", "toggle_positions", "Positions with the summary copied (Y)", show=False),
            KY.Binding(f"{MORE} plus", "faster", "AI faster", show=False),
            KY.Binding(f"{MORE} minus", "slower", "AI slower", show=False),
            KY.Binding(f"{MORE} right_curly_bracket", "motion_faster", "Motion faster", show=False),
            KY.Binding(f"{MORE} left_curly_bracket", "motion_slower", "Motion slower", show=False),
        ],
    ),
]
MORE_STEPS = frozenset(("faster", "slower", "motion_faster", "motion_slower"))  # these leave the list open


def panel_keys(panel: Panel) -> str:
    """What the title of `panel` shows in place of its key while it has the focus: "l · z q" (kit.Pane's `keys`)."""
    return f"{panel.key} · {PANEL_KEYS[panel]}"
