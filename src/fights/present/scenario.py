"""The scenario screens' helpers: a scenario's map with its slots lit, its briefing, the panes' rows.

And the scenario picker's and the slot screen's presenters (ScenarioPick, Slots, their program ScenarioProgram).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import objectives as OB
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine.fightfiles import NBSP, map_file, sheet_card, sheet_name
from fights.present import behave as BH
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import Presenter, Program
from fights.present.map.draw import NO_SIDE_COLOR, Look, fog_of, map_text, palette_of, side_color
from fights.present.map.layers import ground_layers
from fights.present.map.view import map_picture

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from fights.present.map.draw import Viewport

zone_rect = PO.zone_rect


def scenario_stubs(sc: dict, creatures: list[dict] | None = None) -> list[dict]:
    """Stand-ins for the preview's map.

    Stand-ins for the preview's map: a preset (named as it will be) and a slot with a cell, each a minimal
    sheet on its cell with its side.
    """
    by_id = {t["id"]: t for t in (R.common_creatures() if creatures is None else creatures)}
    out, n = [], {}
    for f in sc["fighters"]:
        if f.get("sheet"):
            name = sheet_name(f["sheet"]) or Path(f["sheet"]).stem
        else:
            tpl = by_id.get(f["creature"], {"name": f["creature"]})
            k = n[f["creature"]] = n.get(f["creature"], 0) + 1
            name = f"{tpl['name']} {k}"
        out.append(({"name": name, "side": f.get("side")}, f))
    for s in sc["slots"]:
        out.append(({"name": s["label"], "side": s.get("side")}, s))
    stubs = []
    for i, (c, e) in enumerate(out):
        status = {"hp": 1, "max_hp": 1, "conditions": {}}
        if e.get("at") is not None:
            status["position"] = list(e["at"])
        stubs.append(R.Fighter.stub({"_id": f"stub{i}", **c}, status))
    return stubs


def place_text(e: dict) -> str:
    """Where a slot or preset starts, in words: its cell, its zone, or placed at the start."""
    if e.get("at") is not None:
        return f"at {R.fmt_cell(e['at'])}"
    if e.get("zone") is not None:
        return "zone " + zone_words(e["zone"])
    return "placed at the start"


def zone_words(zone: Sequence[int]) -> str:
    """[x1, y1, x2, y2] in words: "16,1 to 21,3"."""
    return " to ".join(R.fmt_cell(zone[i : i + 2]) for i in (0, 2))


SLOT_TINT = 0.5  # the scenario screens' map: a slot's cell or zone gets its side's colour mixed in this much


BRIEF_MIN = 8  # under a full-size map, the scenario screens' bottom pane (Briefing, Fighter) keeps this many rows


def scenario_colors(sc: dict, tileset: dict | str | None = None) -> dict:
    """Side -> colour on the scenario screens.

    side -> colour on the scenario screens, given out (side_color()) in the order the sides appear: the presets,
    the slots, then the waves' fighters.
    """
    colors: dict = {}
    palette = palette_of(tileset)
    for e in [*sc["fighters"], *sc["slots"], *(f for w in sc["waves"] for f in w["fighters"])]:
        if e.get("side"):
            side_color({"name": "", "side": e["side"]}, None, colors, palette)
    return colors


def place_cells(e: dict, grid: dict) -> set:
    """The cells a slot starts on: its `at`, or every map cell of its zone (none for one placed at the start)."""
    if e.get("at") is not None:
        return {tuple(e["at"])}
    if e.get("zone") is None:
        return set()
    x1, y1, x2, y2 = zone_rect(e["zone"][:2], e["zone"][2:])
    return {(x, y) for y in range(y1, y2 + 1) for x in range(x1, x2 + 1) if (x, y) in grid["cells"]}


def scenario_objects(sc: dict) -> list[dict]:
    """The scenario's objects as pool entries ({name, tags, at}: the common object's tags) for the map."""
    by_name = {o["name"].lower(): o for o in R.common_objects()}
    return [
        {
            **by_name.get(o["name"].lower(), {"name": o["name"], "tags": []}),
            **R.object_overrides(o),
            "at": list(o["at"]),
        }
        for o in sc["objects"]
    ]


def scenario_map(
    sc: dict,
    grid: dict,
    window: Viewport | None = None,
    *,
    stubs: list[dict] | None = None,
    lit: Iterable[dict] = (),
    colors: dict | None = None,
    tileset: dict | str | None = None,
    floor_flag: bool = False,
) -> Text:
    """The scenario screens' map: map_text() of `window` (None: the whole map) as the fight draws it.

    With the scenario's objects, `stubs` (default scenario_stubs()) drawn as the fight's markers (the AI's presets
    underlined) and the cells of the slots in `lit` (place_cells()) and the zones of the presets in one tinted with
    their side's colour (a Look, SLOT_TINT). `floor_flag`: map_text()'s, for a host that draws the ground layers.
    """
    stubs = scenario_stubs(sc) if stubs is None else stubs
    colors = scenario_colors(sc, tileset) if colors is None else colors
    tint = {}
    for s in [*lit, *(f for f in sc["fighters"] if f.get("zone") is not None)]:
        col = colors.get(s["side"], NO_SIDE_COLOR) if s.get("side") else NO_SIDE_COLOR
        for cell in place_cells(s, grid):
            tint[cell] = Look(tint=col, share=SLOT_TINT)
    auto = {R.fid(stub) for stub, f in zip(stubs, sc["fighters"], strict=False) if f.get("auto", True)}
    return map_text(
        grid,
        stubs,
        colors=colors,
        auto=auto,
        objects=scenario_objects(sc),
        window=window,
        tileset=tileset,
        overlay=tint.get,
        floor_flag=floor_flag,
    )


EVERYONE = "everyone"  # who a sideless objective (a race's `finish`) is for


def goal_text(o: dict, names: dict) -> str:
    """What an objective asks of its side, in words.

    What an objective asks of its side, in words ("survive 8 rounds", "defeat Wolf Alpha"); `names` maps preset
    ids to their names.
    """
    who = ", ".join(names.get(i, i) for i in o.get("who") or [])
    kind = o["type"]
    if kind == "defeat":
        return f"defeat {who}" if who else "defeat every foe"
    if kind == "survive":
        return f"survive {o['rounds']} round{'s' if o['rounds'] != 1 else ''}"
    if kind == "escape":
        return f"get {o['count']} out" if o.get("count") else "get everyone out"
    return _goal_rest_text(o, who, kind)


def _goal_rest_text(o: dict, who: str, kind: str) -> str:
    """goal_text(): a reach, take or protect objective in words (else the last side standing)."""
    if kind == "reach":
        return f"reach {zone_words(o['zone'])}"
    if kind == "take":
        return f"take the {o['object']}"
    if kind == "finish":
        first = f"first {o['count']} " if o.get("count") else ""
        return f"{first}finish at {zone_words(o['zone'])}"
    if kind == "protect":
        return f"protect {who}"
    return "be the last side standing"


def wave_when(when: dict) -> str:
    """A wave's trigger in words: "round 5", "when players enter 2,14 to 15,22", "when 2 of dogs are down"."""
    if when.get("round") is not None:
        return f"round {when['round']}"
    if when.get("entered") is not None:
        return f"when {when['side']} enter {zone_words(when['entered'])}"
    return f"when {when['count']} of {when['down']} {'is' if when['count'] == 1 else 'are'} down"


def wave_repeat(w: dict) -> str:
    """How often a repeating wave comes, after its trigger ("then every 2 rounds, 10 times in all"), or ""."""
    times = w.get("times") or 1
    if times <= 1:
        return ""
    every = w["every"]
    return f"then every {'round' if every == 1 else f'{every} rounds'}, {times} times in all"


def wave_arrivals(fighters: list[dict], creatures: list[dict] | None = None) -> str:
    """What a wave brings, counted by name in order of appearance ("Wolf ×2"), with the side(s) they join."""
    by_id = {t["id"]: t for t in (R.common_creatures() if creatures is None else creatures)}
    counts: dict = {}
    for f in fighters:
        if f.get("sheet"):
            name = sheet_name(f["sheet"]) or Path(f["sheet"]).stem
        else:
            name = by_id.get(f["creature"], {"name": f["creature"]})["name"]
        counts[name] = counts.get(name, 0) + 1
    out = ", ".join(n if k == 1 else f"{n} ×{k}" for n, k in counts.items())
    sides = list(dict.fromkeys(f["side"] for f in fighters if f.get("side")))
    return out + (f" ({', '.join(sides)})" if sides else "")


def scenario_briefing(sc: dict, colors: dict | None = None, creatures: list[dict] | None = None) -> Text:
    """The picker's Briefing pane.

    The picker's Briefing pane: the briefing, then Goals (each objective (OB.defaults()): its side, in the side's
    colour, what it asks (goal_text()) and its `text`), Waves (when (wave_when()), what arrives (wave_arrivals())
    and how often (wave_repeat())), In the scene (the presets by side: names, AI or player) and Slots (label, side,
    place).
    """
    colors = scenario_colors(sc) if colors is None else colors
    stubs = scenario_stubs(sc, creatures)
    names = {f["id"]: s["name"] for s, f in zip(stubs, sc["fighters"], strict=False) if f.get("id")}
    out = Text(end="")

    def side(s: str | None, width: int = 0) -> Text:
        word = s or "no side"
        return Text(word.ljust(width), style=f"bold {colors.get(s, NO_SIDE_COLOR)}" if s else "dim")

    def head(title: str) -> None:
        if out.plain:
            out.append("\n")
        out.append(title, style="bold")

    if sc.get("briefing"):
        out.append(sc["briefing"] + "\n")
    goals = OB.defaults(sc)
    if goals:
        head("Goals")
        width = max(len(o.get("side") or EVERYONE) for o in goals)
        for o in goals:
            out.append("\n  ")
            who = side(o["side"], width) if o.get("side") else Text(EVERYONE.ljust(width), style="bold")
            out.append_text(who)
            out.append(f"  {goal_text(o, names)}")
            if o.get("text"):
                out.append(f" · {o['text']}", style="italic dim")
    if sc["waves"]:
        head("Waves")
        for w in sc["waves"]:
            out.append(f"\n  {wave_when(w['when'])}: ", style="bold")
            out.append(wave_arrivals(w["fighters"], creatures))
            if again := wave_repeat(w):
                out.append(f" · {again}", style="dim")
    if sc["fighters"]:
        head("In the scene")
        groups: dict = {}
        for stub, f in zip(stubs, sc["fighters"], strict=False):
            groups.setdefault((f.get("side"), f.get("auto", True)), []).append(stub["name"])
        width = max(len(s or "no side") for s, _ in groups)
        for (s, auto), who in groups.items():
            out.append("\n  ")
            out.append_text(side(s, width))
            out.append(f"  {', '.join(who)}  ")
            out.append("AI" if auto else "player", style="dim")
    head("Slots")
    if not sc["slots"]:
        out.append("\n  none", style="dim")
    width = max((len(s["label"]) for s in sc["slots"]), default=0)
    sides = max((len(s.get("side") or "no side") for s in sc["slots"]), default=0)
    for s in sc["slots"]:
        out.append(f"\n  {s['label']:<{width}}  ", style="bold")
        out.append_text(side(s.get("side"), sides))
        out.append(f"  {place_text(s)}", style="dim")
    return out


def bottom_rows(height: int, width: int, need: int, grid: dict | None) -> int:
    """The rows of the scenario screens' bottom pane under the map pane.

    The rows of the scenario screens' bottom pane (Briefing, Fighter: `need` rows with its border) under the map
    pane, in a right column of `width` x `height`. When the map fits at full size (border and padding counted): all
    it needs if the map still fits above it, else what the map leaves (at least BRIEF_MIN, or `need` if less). When
    it doesn't, or that leaves no room: at most half the column (the map is drawn smaller).
    """
    need = max(3, need)
    if grid is not None and 2 * grid["w"] + 4 <= width:
        left = height - (R.tall(grid) + 2)
        if left >= min(need, BRIEF_MIN):
            return min(need, left)
    return max(3, min(need, height // 2))


def text_lines(text: str, width: int) -> int:
    """How many rows `text` takes wrapped at `width` columns (one per line at least)."""
    return sum(max(1, math.ceil(len(line) / max(1, width))) for line in text.split("\n"))


def preset_names(sc: dict) -> list[str]:
    """The names of the sheets a scenario's presets bring (creatures get unique names when spawned), NPCs' too."""
    named = [f["name"] for f in sc["fighters"] if f.get("npc")]
    return named + [n for f in sc["fighters"] if f.get("sheet") and not f.get("npc") and (n := sheet_name(f["sheet"]))]


# ---------------------------------------------------------------------------- the picker and the slot screen

TITLE = "Brawl"
SCREEN = (160, 45)  # a screen's size until the host says (Resized)
MAP_PANE = "scnmappane"  # the scenario screens' map pane (its title the map's name and size) and the map in it
MAP = "scnmap"
MAP_PANE_STYLE = {
    "width": "1fr",
    "height": "1fr",
    "border": "round $primary",
    "padding": "0 1",
    "align": "center middle",
}
MSG_STYLE = {"height": "auto", "color": "$warning", "padding": "0 1"}
PICK_PANELS = (KY.Panel("scnlist", "Scenarios", "s"), KY.Panel("scnbrief", "Briefing", "b"))


class ScenarioPanes(Presenter):
    """What the picker and the slot screen share: the map pane over a bottom pane, in the fight screen's frame.

    The left column is 2/7 of the screen's width within `LEFT_W`; the bottom pane (`bottom_text`, with its border)
    is sized by bottom_rows(); the map is drawn in what is left (scenario_map(), the 2D view scaled to fit:
    map_picture()), titled with the map's name and size. The arithmetic is the view's, from the screen's size.
    """

    LEFT_W = (20, 32)  # the left pane's width: 2/7 of the screen's, within these

    def __init__(self, tileset: dict | str | None = None) -> None:
        """No scenario shown yet; `tileset`: the map's look."""
        super().__init__()
        self.tileset = tileset
        self.grid: dict | None = None
        self.bottom_text: Text = Text("")

    def map_args(self) -> dict | None:
        """scenario_map()'s keywords (sc, stubs, lit, colors) for the screen's scenario; None: nothing to draw."""
        raise NotImplementedError

    def say(self, text: str) -> None:
        """Show `text` on the message line (shown only when there is one)."""
        self.message = text

    def sizes(self) -> tuple[int, int, int, int]:
        """(the left column's width, the right column's width and height, the bottom pane's rows)."""
        cols, rows = self.size or SCREEN
        lo, hi = self.LEFT_W
        left = max(lo, min(hi, cols * 2 // 7))
        width, height = max(1, cols - left), max(1, rows - 2 - (1 if self.message else 0))
        need = text_lines(self.bottom_text.plain, max(1, width - 4)) + 2
        return left, width, height, bottom_rows(height, width, need, self.grid)

    def map_pane(self, width: int, rows: int) -> K.Pane:
        """The map pane, `width` x `rows` with its border: the scenario's map drawn in it, titled."""
        args = self.map_args() if self.grid is not None else None
        body: tuple[K.Component, ...] = (K.Static("", id=MAP),)
        title = ""
        if args is not None and self.grid is not None:
            sc, grid, tileset, on = args.pop("sc"), self.grid, self.tileset, self.layers
            picture = map_picture(
                grid,
                (max(1, width - 4), max(1, rows - 2)),
                lambda win: scenario_map(sc, grid, win, tileset=tileset, floor_flag=on, **args),
                cid=MAP,
                layers=(lambda win: ground_layers(grid, [], (), win, fog=fog_of(grid, sc), tileset=tileset))
                if on
                else None,
            )
            body = (picture,)
            title = f"{self.grid['name']}  {self.grid['w']}×{self.grid['h']}"
        return K.Pane(title=title, body=body, id=MAP_PANE, classes="", style=MAP_PANE_STYLE)

    def frame(self, left: K.Component, bottom: K.Component, right_id: str, panes_id: str) -> K.Root:
        """The header, the left pane beside the map over `bottom`, the message line and the footer."""
        _, _, height, rows = self.sizes()
        return K.Root(
            K.Header(title=TITLE, sub_title=self.sub_title()),
            K.Row(
                left,
                K.Column(
                    self.map_pane(self.sizes()[1], height - rows),
                    bottom,
                    id=right_id,
                    style={"width": "1fr", "height": "1fr"},
                ),
                id=panes_id,
                style={"height": "1fr"},
            ),
            K.Static(self.message, id=self.MSG, style=MSG_STYLE | ({} if self.message else {"display": "none"})),
            K.Footer(),
        )

    MSG = "scnmsg"

    def sub_title(self) -> str:
        """The header's sub-title: the screen's purpose."""
        return ""


class ScenarioPick(ScenarioPanes):
    """The scenario picker (the start menu's New scenario), in the fight screen's frame.

    The `Scenarios` pane (two lines a scenario: the name, then the presets' sides and the slot count; broken ones
    dimmed "unusable"), and on the right the highlighted one's map (its slots lit) over the `Briefing` pane
    (scenario_briefing(), scrolling). Enter (or a click) on a usable one opens the slot screen; on a broken one it
    says why and stays. Esc or ctrl+q quit (nothing written).
    """

    HELP_GROUP = "Scenario pick"
    PANELS = PICK_PANELS
    BINDINGS = (
        KY.Binding("enter", "play", "Play", tooltip="Fill the highlighted scenario's slots", priority=True),
        KY.Binding("escape", "leave", "Quit"),  # not the app's `quit` (its own row in the footer)
        *KY.panel_bindings(PICK_PANELS),
    )
    LIST, BRIEF = "scnlist", "scnbrief"

    def __init__(
        self,
        entries: list[dict],
        folder: str | Path | None = None,
        fighters: Iterable[tuple[str, str]] = (),
        *,
        tileset: dict | str | None = None,
    ) -> None:
        """The picker on `entries` (scenario_entries()), files shown relative to `folder`; `fighters` for the slots."""
        super().__init__(tileset)
        self.entries = list(entries)
        self.folder = folder
        self.fighters = list(fighters)
        usable = [i for i, e in enumerate(self.entries) if e.get("scenario") is not None and not e.get("error")]
        self.highlighted[self.LIST] = (usable[0] if usable else 0) if self.entries else None
        self.shown: Text = Text("")  # the Briefing pane's text
        self.focused = self.LIST
        self.show()

    def sub_title(self) -> str:
        """`pick a scenario`."""
        return "pick a scenario"

    def label(self, e: dict) -> Text:
        """A scenario's two lines in the list: the name, then the presets' sides and the slot count."""
        file = map_file(e["path"], self.folder)
        if e.get("scenario") is None or e.get("error"):
            return Text(f"{file}\nunusable", style="dim")
        sc = e["scenario"]
        sides = list(dict.fromkeys(f["side"] for f in sc["fighters"] if f.get("side")))
        n = len(sc["slots"])
        out = Text(sc["name"], style="bold")
        out.append("\n" + " · ".join([*sides, f"{n} slot{'' if n == 1 else 's'}"]), style="dim")
        return out

    @property
    def current(self) -> dict | None:
        """The highlighted catalog entry, or None."""
        i = self.highlighted.get(self.LIST)
        return self.entries[i] if i is not None and 0 <= i < len(self.entries) else None

    def show(self) -> None:
        """The highlighted entry's map and briefing."""
        e = self.current
        sc = e.get("scenario") if e is not None and not e.get("error") else None
        if e is None:
            self.grid, self.shown = None, Text("")
        elif sc is None:
            self.grid = None
            self.shown = Text(f"{map_file(e['path'], self.folder)}: can't use this scenario\n{e['error']}")
        else:
            self.grid = R.load_map(sc["map_path"])
            self.shown = scenario_briefing(sc, scenario_colors(sc, self.tileset))
        self.bottom_text = self.shown

    def map_args(self) -> dict | None:
        """The arguments of the map (scenario_map()) for the highlighted scenario, or None."""
        sc = (self.current or {}).get("scenario")
        if sc is None:
            return None
        return {"sc": sc, "lit": sc["slots"], "colors": scenario_colors(sc, self.tileset)}

    def view(self) -> K.Root:
        """The header, the scenarios list, the map over the briefing, the message line and the footer."""
        left, _, _, rows = self.sizes()
        lst, brief = PICK_PANELS
        return self.frame(
            K.Pane(
                title=lst.title,
                key=lst.key,
                body=(
                    K.OptionList(
                        id=self.LIST,
                        options=tuple(K.Option(f"e{i}", self.label(e)) for i, e in enumerate(self.entries)),
                        highlighted=self.highlighted.get(self.LIST),
                        style={"width": str(left), "height": "1fr"},
                    ),
                ),
            ),
            K.Pane(
                title=brief.title,
                key=brief.key,
                body=(K.Static(self.shown, id="scnbrieftext"),),
                id=self.BRIEF,
                scroll=True,
                style={"height": str(rows)},
            ),
            "scnright",
            "scnpanes",
        )

    def on_highlighted(self, event: EV.Highlighted) -> None:
        """A scenario highlighted: its map and briefing are shown."""
        if event.target == self.LIST:
            self.say("")
            self.show()

    def on_selected(self, event: EV.Selected) -> None:
        """Enter or a click on a scenario: on to its slots."""
        if event.target == self.LIST and event.option:
            self.play(self.entries[int(event.option[1:])])

    def action_play(self) -> None:
        """Enter: on to the highlighted scenario's slots."""
        if (e := self.current) is not None:
            self.play(e)

    def play(self, e: dict) -> None:
        """The slot screen for the scenario `e` (a broken one says why)."""
        if e.get("scenario") is None or e.get("error"):
            self.say(f"can't use {map_file(e['path'], self.folder)}: {e['error']}")
            return
        if self.ctx is not None:
            self.ctx.push(Slots(e["scenario"], self.fighters, back=True, tileset=self.tileset))

    def action_leave(self) -> None:
        """`escape`: quit (nothing written)."""
        if self.ctx is not None:
            self.ctx.exit(None)


class Slots(ScenarioPanes):
    """A sheet per slot of the scenario `sc`, in the fight screen's frame.

    The `Slots` pane (per slot its label, side and place over a choice of the sheets, `options` (name, path); `given`
    (the command line's) fill the first slots), and on the right the map (the focused slot's cell or zone lit, the
    presets and the sheets chosen for slots with a cell) over the `Fighter` pane (sheet_card() of the focused slot's
    sheet). A name a preset brings or another slot holds is refused ("<name> is already in the scene") and the slot
    emptied. Enter starts once every slot is filled (else "fill every slot first: ..."): the program ends with
    (scenario path, sheet paths). Esc goes back to the picker (`back`) or quits; nothing is written.
    """

    HELP_GROUP = "Slots"
    BINDINGS = (
        KY.Binding("enter", "start", "Start", tooltip="Start the fight", priority=True),
        KY.Binding("escape", "back", "Back", tooltip="Back to the scenarios (or quit)"),
    )
    LEFT_W = (28, 44)
    MSG = "slotmsg"

    def __init__(
        self,
        sc: dict,
        options: Iterable[tuple[str, str]],
        given: Iterable[str] = (),
        *,
        back: bool = False,
        tileset: dict | str | None = None,
        quit_keys: bool = False,
    ) -> None:
        """The slots of `sc` with the sheets `options`, the first slots filled from `given`.

        `quit_keys`: the screen has ctrl+q and `?` of its own (a campaign's, whose run has no app-level keys).
        """
        super().__init__(tileset)
        if quit_keys:
            self.BINDINGS = (
                *type(self).BINDINGS,
                KY.Binding("ctrl+q", "quit", "Quit", priority=True),
                KY.Binding("question_mark", "keys", "Keys"),
            )
        self.sc = sc
        self.back_to = back
        self.options = list(options)
        known = {p for _, p in self.options}
        self.given = [str(Path(g).resolve()) for g in given]
        for g in self.given:
            if g not in known:
                self.options.append((sheet_name(g) or Path(g).stem, g))
        self.names = {p: n for n, p in self.options}
        self.presets = set(preset_names(sc))
        self.slot = 0  # the slot the Fighter pane and the map show (the focused one)
        for i in range(len(sc["slots"])):
            self.values[f"slot{i}"] = self.given[i] if i < len(self.given) else K.BLANK
        self.grid = R.load_map(sc["map_path"])
        self.focused = "slotlist" if sc["slots"] else None  # the pane, focused first as the TUI did (Tab: a slot)
        self.show()

    def sub_title(self) -> str:
        """`<scenario>: fill the slots`."""
        return f"{self.sc['name']}: fill the slots"

    @property
    def focused(self) -> str | None:
        """The id of the focused component."""
        return Presenter.focused.fget(self)  # type: ignore[union-attr]

    @focused.setter
    def focused(self, target: str | None) -> None:
        """The focus moved: a slot's choice focused becomes the slot shown."""
        Presenter.focused.fset(self, target)  # type: ignore[union-attr]
        if target and target.startswith("slot") and target[4:].isdigit() and int(target[4:]) != self.slot:
            self.slot = int(target[4:])
            self.show()

    def picks(self) -> list[str]:
        """The sheet path picked in each slot (K.BLANK when empty)."""
        return [self.values.get(f"slot{i}", K.BLANK) for i in range(len(self.sc["slots"]))]

    def show(self) -> None:
        """The focused slot's sheet in the Fighter pane."""
        if not self.sc["slots"]:
            self.bottom_text = sheet_card(None)
        else:
            value = self.picks()[self.slot]
            self.bottom_text = sheet_card(None if value == K.BLANK else value)

    def map_args(self) -> dict:
        """The arguments of the map (scenario_map()): the stubs named by the sheets picked, the focused slot lit."""
        stubs = scenario_stubs(self.sc)
        base = len(self.sc["fighters"])
        for i, v in enumerate(self.picks()):
            if v != K.BLANK and v in self.names:
                stubs[base + i].sheet["name"] = self.names[v]
        lit = [self.sc["slots"][self.slot]] if self.sc["slots"] else []
        return {"sc": self.sc, "stubs": stubs, "lit": lit, "colors": scenario_colors(self.sc, self.tileset)}

    def slot_line(self, s: dict, colors: dict) -> Text:
        """A slot's line: its label, its side in its colour, its place (kept whole when it wraps)."""
        line = Text(s["label"], style="bold")
        if s.get("side"):
            line.append("  ")
            line.append(s["side"], style=f"bold {colors.get(s['side'], NO_SIDE_COLOR)}")
        line.append("  " + place_text(s).replace(" ", NBSP), style="dim")  # wraps whole
        return line

    def view(self) -> K.Root:
        """The header, the slots with their choices, the map over the fighter pane, the message line, the footer."""
        left, _, _, rows = self.sizes()
        colors = scenario_colors(self.sc, self.tileset)
        slots = tuple(
            K.Column(
                K.Static(self.slot_line(s, colors), classes="slotline"),
                K.Select(
                    id=f"slot{i}",
                    options=tuple((n, p) for n, p in self.options),
                    value=self.values.get(f"slot{i}", K.BLANK),
                    prompt="(choose a sheet)",
                    expanded=self.opened.get(f"slot{i}", False),
                    style={"width": "1fr"},
                ),
                id=f"slotbox{i}",
                classes="slot",
                style={"height": "auto", "margin": "0 0 1 0"},
            )
            for i, s in enumerate(self.sc["slots"])
        )
        return self.frame(
            K.Pane(title="Slots", body=slots, id="slotlist", scroll=True, style={"width": str(left), "height": "1fr"}),
            K.Pane(
                title="Fighter",
                body=(K.Static(self.bottom_text, id="slotcardtext"),),
                id="slotcard",
                style={"height": str(rows)},
            ),
            "slotright",
            "slotpanes",
        )

    def on_changed(self, event: EV.Changed) -> None:
        """A sheet picked for a slot: refused when its name is already in the scene."""
        if not event.target.startswith("slot"):
            return
        if event.value != K.BLANK:
            name = self.names.get(event.value)
            others = [self.names.get(v) for i, v in enumerate(self.picks()) if f"slot{i}" != event.target and v]
            if name in self.presets or name in others:
                self.say(f"{name} is already in the scene")
                self.values[event.target] = K.BLANK
            else:
                self.say("")
        self.show()

    def action_start(self) -> None:
        """Enter: an open choice picks its option; else the program ends with the scenario and the sheets."""
        open_one = next((f"slot{i}" for i in range(len(self.sc["slots"])) if self.opened.get(f"slot{i}")), None)
        if open_one is not None:
            comp = K.find(self.view(), open_one)
            if isinstance(comp, K.Select):
                for event in BH.select_key(comp, "enter", self.highlighted.get(open_one)) or ():
                    self.handle(event)
            return
        picks = self.picks()
        empty = [s["label"] for s, v in zip(self.sc["slots"], picks, strict=False) if v == K.BLANK]
        if empty:
            self.say("fill every slot first: " + ", ".join(empty))
            return
        if self.ctx is not None:
            self.ctx.exit((self.sc["path"], [str(v) for v in picks]))

    def action_back(self) -> None:
        """`escape`: back to the picker, or quit."""
        if self.ctx is None:
            return
        if self.back_to:
            self.ctx.pop(None)
        else:
            self.ctx.exit(None)

    def action_quit(self) -> None:
        """ctrl+q (`quit_keys`): the run ends (nothing is written)."""
        if self.ctx is not None:
            self.ctx.exit(None)

    def action_keys(self) -> None:
        """`?` (`quit_keys`): the keys screen."""
        if self.ctx is not None:
            self.ctx.show_keys()


class ScenarioProgram(Program):
    """The scenario picker and the slot screen (ScenarioApp's, and the web's): it ends with (path, sheet paths).

    `entries` for the picker, or `scenario` (a loaded one, with --scenario) to go straight to its slots with `given`.
    ? lists the screen's keys and these (General).
    """

    TITLE = TITLE
    HELP_GROUP = "General"

    def __init__(
        self,
        entries: list[dict] | None = None,
        fighters: Iterable[tuple[str, str]] = (),
        scenario: dict | None = None,
        given: Iterable[str] = (),
        folder: str | Path | None = None,
        *,
        tileset: dict | str | None = None,
    ) -> None:
        """The picker on `entries`, or the slots of `scenario` with `given`."""
        self.entries = list(entries or [])
        self.fighters = list(fighters)
        self.scenario = scenario
        self.given = list(given)
        self.folder = folder
        self.tileset = tileset

    def first(self) -> Presenter:
        """The slot screen for --scenario, else the picker."""
        if self.scenario is not None:
            return Slots(self.scenario, self.fighters, self.given, tileset=self.tileset)
        return ScenarioPick(self.entries, self.folder, self.fighters, tileset=self.tileset)
