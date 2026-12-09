"""The icon preview (`fights-web --icons`): one fighter's icon drawn as a fight draws it, redrawn on every save.

`IconLabProgram` is what the web host runs for a tab; its one presenter, `IconLab`, holds the controls' values and
builds a real `FightState` from them on every change: the chosen map, one fighter (a sheet or a creature template)
placed so their footprint sits at the free floor nearest the map's middle, their side colour, their states (the
actor reversed, AI-played underlined, bleeding, lying, dead) as the fight's own inputs. The maps are drawn by
`map_text(floor_flag=True)` and `ground_layers()`, the fight's path, so the preview is exactly the fight's look.

The icon is the sheet's (`icons.find()` along the setting's chain) or any SVG path (`--icon PATH` or the field). A
WATCH timer `stat()`s it every WATCH_S seconds; a changed (mtime_ns, size) reads it again (`icons.parse_icon()`).
The last good read is lent to the drawing (`icons.lent()`), so a broken save keeps the last good figure, marked stale,
with the loader's message in the problems pane; a file missing for a moment (an editor saving by rename) is retried
on the next tick. Nothing is ever written: the fight is in memory only.

Under the main map, the zoom strip: the footprint and one cell round it at each of STRIP_ZOOMS, each a `kit.Map` of
its own with a fixed zoom. The Guides tick box sets `guides` on every map (the client draws the cell grid and each
figure's baseline). The engine has no 4-cell size: the size override lends the footprint table a reserved size,
BIG, while the state is built and drawn (`footprints()`).
"""

from __future__ import annotations

import copy
import math
import re
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import balance as BA
from fights.engine import filenames as FN
from fights.engine import icons as IC
from fights.engine import resolve as R
from fights.engine import vocab as VO
from fights.engine.events import Outcome
from fights.engine.state import copy_status
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.editor import forms as FM
from fights.present.map import MapState, Viewport, build_animation, map_text, palette_of
from fights.present.map.state import ZOOMS
from fights.present.map.layers import ground_layers
from fights.present.map.view import map_component
from fights.present.presenter import Presenter, Program

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable, Iterator

    from fights.engine.state import FightState

TITLE = "Icon preview"
TILESET = "dark"  # the web's one theme, as the replay viewer's
DEFAULT_SIZE = (160, 45)
WATCH = "watch"  # the timer that looks at the icon file
WATCH_S = 0.25  # seconds between two looks
MAP_ID = "preview"  # the main map's id
STRIP_ID = "zoom"  # the zoom strip's maps: zoom0 .. zoom4
STRIP_ZOOMS = (0.75, 1.0, 1.5, 2.0, 3.0)
TITLE_ROOM = 5  # a strip map's cells beyond its title: the title's 2 spaces + titleCss()'s 5, less the 2 borders
CONTROLS_W = 34  # the controls column's width in cells
PROBLEMS_H = 7  # the problems pane's height in lines (its border included)
LABEL_W = 9  # a control's label width
SIDE = "preview"  # the fighter's side in the preview's fight (its colour is the side colour picked)
BIG = "preview-4"  # the reserved size of a 4-cell footprint (footprints())
BIG_SIDE = 4
SIZE_NAMES = {1: "medium", 2: "large", 3: "huge", 4: BIG}  # the size override: cells per side -> a size
SHEET, CREATURE = "sheet:", "creature:"  # the fighter choice's values: a sheet's path, a creature template's id
HEX = re.compile(r"#[0-9a-fA-F]{6}")
BLEED_TURNS = 3  # the bleeding the Bleeding tick box gives
STATES = ("active", "ai", "bleeding", "lying", "dead", "guides")  # the tick boxes, each an attribute of IconLab
EXCLUSIVE = {"lying": "dead", "dead": "lying"}  # ticking one unticks the other
FLASHES = {"hit": "hit", "crit": "crit"}  # the buttons: the result whose flash they play
CONTROL = {"width": "1fr"}
LINE = {"height": "1", "margin": "0 0 1 0"}
LABEL = {"width": str(LABEL_W), "color": "$text-muted"}


@contextmanager
def footprints() -> Iterator[None]:
    """While open, the footprint table knows BIG, BIG_SIDE cells a side (the override of 4; the engine stops at 3)."""
    had = BIG in VO.FOOTPRINT
    VO.FOOTPRINT[BIG] = BIG_SIDE
    try:
        yield
    finally:
        if not had:
            VO.FOOTPRINT.pop(BIG, None)


def now_text() -> str:
    """The time of day as the problems pane and the subtitle say it (HH:MM:SS)."""
    return datetime.now().astimezone().strftime("%H:%M:%S")


# ---------------------------------------------------------------------------- what can be picked


def map_choices() -> list[tuple[str, str]]:
    """(name, path) of every usable map of the setting, by name."""
    try:
        found = R.map_catalog(R.MAPS_PATH)
    except SystemExit:
        return []
    return sorted(((m["grid"]["name"], m["path"]) for m in found if m["grid"] is not None), key=lambda x: x[0].lower())


def fighter_choices() -> list[tuple[str, str]]:
    """(label, value) of every creature template (CREATURE + id) and every sheet (SHEET + path), each by name."""
    out = sorted(
        ((f"{t['name']} (creature)", CREATURE + t["id"]) for t in R.common_creatures()), key=lambda x: x[0].lower()
    )
    try:
        files = FN.data_files(R.FIGHTERS_PATH)
    except SystemExit:
        files = []
    sheets = [(FN.name_of(f) or f.stem, SHEET + str(f)) for f in files]
    return out + sorted(sheets, key=lambda x: x[0].lower())


@dataclass
class Setup:
    """What the command line asked for: the map's path, the fighter (SHEET or CREATURE value), an icon path ("")."""

    map_path: str
    who: str
    icon: str = ""


def setup_from(args: argparse.Namespace, error: Callable[[str], object]) -> Setup:
    """The preview's start from `--map`, `--fighter`, `--creature` and `--icon` (`error`: a bad one, it exits).

    No `--map`: the setting's first map by name. No fighter: the first creature with an icon by name, else the first
    creature, else the first sheet.
    """
    if args.map:
        found = _found(lambda: FN.find_by_name(args.map, R.MAPS_PATH), error)
        if found is None:
            error(f"--map {args.map!r}: not the name of a map")
        map_path = str(found)
    else:
        maps = map_choices()
        if not maps:
            error(f"no usable map in {R.MAPS_PATH}")
        map_path = maps[0][1] if maps else ""
    if args.fighter:
        sheet = _found(lambda: FN.find_by_name(args.fighter, R.FIGHTERS_PATH), error)
        if sheet is None:
            error(f"--fighter {args.fighter!r}: not the name of a fighter")
        who = SHEET + str(sheet)
    elif args.creature:
        tpl = _found(lambda: R.creature_template(args.creature), error)
        who = CREATURE + (tpl or {}).get("id", "")
    else:
        who = default_fighter(error)
    icon = args.icon or ""
    if icon and not Path(icon).is_file():
        error(f"--icon {icon}: no such file")
    return Setup(map_path, who, icon)


def _found[T](find: Callable[[], T], error: Callable[[str], object]) -> T | None:
    """`find()`, its SystemExit (two files of one name, an unknown creature) given to `error` (None then)."""
    try:
        return find()
    except SystemExit as e:
        error(str(e))
        return None


def default_fighter(error: Callable[[str], object]) -> str:
    """The fighter shown when the command line names none (see setup_from())."""
    creatures = sorted(R.common_creatures(), key=lambda t: t["name"].lower())
    with_icon = [t for t in creatures if t.get("icon")]
    if with_icon or creatures:
        return CREATURE + (with_icon or creatures)[0]["id"]
    sheets = [v for _, v in fighter_choices() if v.startswith(SHEET)]
    if not sheets:
        error("no fighter and no creature in the setting")
    return sheets[0]


def sheet_of(who: str) -> dict:
    """The sheet a fighter choice names (a copy: the preview changes it), SystemExit when it can't be read."""
    if who.startswith(CREATURE):
        tpl = R.creature_template(who.removeprefix(CREATURE))
        return R.creature_sheet(tpl, tpl["name"])
    path = who.removeprefix(SHEET)
    try:
        return copy.deepcopy(R.load(path))
    except (OSError, ValueError) as e:
        msg = f"{path}: {e}"
        raise SystemExit(msg) from e


def nearest_fit(grid: dict, c: dict) -> tuple[int, int] | None:
    """The top-left cell whose footprint for `c` is free floor nearest the map's middle (None: it fits nowhere).

    Nearest by the footprint's centre to the middle of the map's first level, then the row, then the column.
    """
    n = R.foot(c)
    mid = ((grid["w"] - n) / 2, (grid["h"] - n) / 2)
    cells = sorted(
        (x for x in grid["cells"] if x[1] < grid["h"]),
        key=lambda x: ((x[0] - mid[0]) ** 2 + (x[1] - mid[1]) ** 2, x[1], x[0]),
    )
    return next((x for x in cells if R.place_problem(c, x, [c], grid) is None), None)


def _pane(width: int, height: int, border: str = "$primary") -> dict[str, str]:
    """A pane's style: its size in cells and its round border."""
    return {"width": str(max(0, width)), "height": str(max(0, height)), "border": f"round {border}", "padding": "0 1"}


@dataclass
class Built:
    """The preview's fight as the controls last built it."""

    state: FightState | None = None
    fid: str = ""
    name: str = ""  # the fighter's display name
    icon: str = ""  # the icon name their sheet carries in the preview ("": none)
    own: int = 1  # their sheet's own footprint (cells per side)
    lint: tuple[str, ...] = ()  # balance.icon_errors() of their sheet as the setting has it (no icon path given)
    problems: tuple[str, ...] = ()


class IconLab(Presenter):
    """One tab's icon preview: the controls' values, the fight built from them, the icon's last good read."""

    BINDINGS = (
        KY.Binding("ctrl+plus", "zoom(1)", "Zoom in", show=False),
        KY.Binding("ctrl+minus", "zoom(-1)", "Zoom out", show=False),
    )

    def __init__(self, setup: Setup) -> None:
        """The preview of `setup`'s fighter on its map, with its icon file (or the sheet's)."""
        super().__init__()
        self.map_path = setup.map_path
        self.who = setup.who
        self.icon_path = setup.icon
        self.size_override = 0  # cells per side (0: the sheet's own)
        self.map_options = map_choices()
        self.fighter_options = fighter_choices()
        palette = palette_of(TILESET)
        self.colour = palette[0]
        self.colour_field = palette[0]
        self.active = self.ai = self.bleeding = self.lying = self.dead = self.guides = False
        self.source: Path | None = None  # the icon file watched
        self.stamp: tuple[int, int] | None = None  # its (mtime_ns, size) at the last read
        self.good: tuple | None = None  # its last good read: (shapes, baseline)
        self.read_error: str | None = None  # the last read's error (the time first)
        self.reloaded: str | None = None  # when a save was last read well
        self.built = Built()
        self.rev = 0  # raised on every change the maps show
        self.drawn: tuple | None = None  # (key, the preview's components) of the last view
        m = self.add_map(MAP_ID, MapState())
        m.zoomable = True
        m.fitted = True  # the main map opens fitted to its pane; ctrl+plus / minus then step from the fit
        self.rebuild()

    # ------------------------------------------------------------------ the fight built from the controls

    def base_sheet(self) -> dict:
        """The chosen fighter's sheet as the setting has it (a copy)."""
        return sheet_of(self.who)

    def rebuild(self) -> None:
        """The fight built again from the controls (see the module's docstring); the icon file looked at again."""
        self.rev += 1
        problems: list[str] = []
        try:
            grid = R.load_map(self.map_path)
            sheet = self.base_sheet()
        except SystemExit as e:
            self.built = Built(problems=(str(e),))
            self.watch_file(None)
            return
        own_icon = sheet.get("icon") or ""
        lint = () if self.icon_path else tuple(BA.icon_errors(sheet))
        source = None
        if self.icon_path:
            source = Path(self.icon_path)
            sheet["icon"] = source.stem or "icon"
            if not source.is_file():
                problems.append(f"{source}: no such file")
        elif own_icon:
            source = IC.find(own_icon)
        else:
            problems.append(f"{sheet['name']} has no icon: the map shows their label")
        own = R.foot(sheet)
        if self.size_override:
            sheet["size"] = SIZE_NAMES[self.size_override]
        self.watch_file(source)
        with footprints():
            state, place_problem = self.fight(grid, sheet)
        if place_problem:
            problems.append(place_problem)
        self.built = Built(state, sheet["_id"], sheet["name"], sheet.get("icon") or "", own, lint, tuple(problems))

    def fight(self, grid: dict, sheet: dict) -> tuple[FightState | None, str | None]:
        """The preview's fight: `sheet`'s fighter alone on `grid` at the nearest fit, in the ticked states."""
        fid = sheet["_id"]
        state = R.new_state(R.make_defs([sheet], grid), [fid]).replace(sides={fid: SIDE})
        c = state.scene()[0]
        cell = nearest_fit(grid, c)
        if cell is None:
            return None, f"{sheet['name']} ({R.foot(c)} x {R.foot(c)} cells) doesn't fit on {grid['name']}"
        state = R.place(state, fid, cell)
        status = copy_status(state.fighters[fid])
        if self.bleeding:
            status["conditions"]["bleeding"] = [BLEED_TURNS]
        if self.lying:
            status["conditions"]["prone"] = None
        if self.dead:
            status["hp"] = -status["max_hp"]
            status["died_at"] = list(cell)
            status.pop("position", None)
        return state.with_status(fid, status), None

    def fighter(self) -> dict | None:
        """The fighter in the built fight (None: none was built)."""
        state = self.built.state
        return state.scene()[0] if state is not None else None

    # ------------------------------------------------------------------ the icon file

    def watch_file(self, source: Path | None) -> None:
        """Watch `source` (None: nothing); a new file is read at once."""
        if source == self.source and source is not None:
            return
        self.source, self.stamp, self.good, self.read_error, self.reloaded = source, None, None, None, None
        if source is not None and source.is_file():
            self.check()

    def check(self) -> bool:
        """The watch's look at the icon file: read again when its (mtime_ns, size) changed; whether the view changes.

        A missing file changes nothing (saved by rename: it is back at the next look); a bad read keeps the last good
        shapes and says why; a good one clears that.
        """
        src = self.source
        if src is None:
            return False
        try:
            st = src.stat()
        except OSError:
            return False
        stamp = (st.st_mtime_ns, st.st_size)
        if stamp == self.stamp:
            return False
        first = self.stamp is None
        self.stamp = stamp
        self.rev += 1
        try:
            got = IC.parse_icon(src.read_bytes(), str(src))
        except (OSError, IC.IconError) as e:
            self.read_error = f"{now_text()} {e}"
            return True
        self.good, self.read_error = got, None
        if not first:
            self.reloaded = now_text()
        return True

    def lent(self) -> dict:
        """The icons the drawing borrows: the fighter's icon name with the last good read (none before one)."""
        return {self.built.icon: self.good} if self.good is not None and self.built.icon else {}

    def stale(self) -> bool:
        """The figure drawn is the last good read of a file that now reads badly."""
        return self.read_error is not None and self.good is not None

    def problems(self) -> list[str]:
        """What the problems pane lists: the icon file's error, the build's problems, the sheet's icon lint."""
        out = [self.read_error] if self.read_error else []
        out += self.built.problems
        if self.read_error is None and self.good is None:
            out += self.built.lint
        return out

    # ------------------------------------------------------------------ the timer and the controls

    def mounted(self) -> None:
        """The screen is up: the watch starts."""
        self.arm()

    def arm(self) -> None:
        """The next look at the icon file in WATCH_S seconds."""
        if self.ctx is not None:
            self.ctx.set_timer(WATCH_S, WATCH)

    def on_timer(self, event: EV.Timer) -> None:
        """The watch: a look at the file, then the next one."""
        if event.name == WATCH:
            self.check()
            self.arm()

    def on_attached(self, event: EV.Attached) -> None:
        """The last tab went: the watch stops; a tab back: it starts again."""
        if event.on:
            self.arm()
        elif self.ctx is not None:
            self.ctx.cancel(WATCH)

    def on_changed(self, event: EV.Changed) -> None:
        """A choice or a field changed: the fight built again."""
        value = event.value
        match event.target:
            case "map":
                self.map_path = value
            case "fighter":
                self.who = value
            case "icon":
                self.icon_path = value.strip()
            case "size":
                self.size_override = int(value) if value.isdigit() else 0
            case "side":
                if value:
                    self.colour = self.colour_field = value
            case "hex":
                self.colour_field = value
                if HEX.fullmatch(value.strip()):
                    self.colour = value.strip().lower()
            case _:
                return
        self.rebuild()

    def on_toggled(self, event: EV.Toggled) -> None:
        """A tick box: its state (lying and dead exclusive), the fight built again."""
        if event.target not in STATES:
            return
        setattr(self, event.target, event.on)
        if event.on and event.target in EXCLUSIVE:
            setattr(self, EXCLUSIVE[event.target], False)
        self.rebuild()

    def on_pressed(self, event: EV.Pressed) -> None:
        """Hit or Crit: the fight's flash for that result played on the fighter."""
        if event.target in FLASHES:
            self.flash(FLASHES[event.target])

    def flash(self, result: str) -> None:
        """The motion a fight plays for a `result` ("hit", "crit") on the fighter: build_animation()'s flash."""
        c = self.fighter()
        state = self.built.state
        if c is None or state is None or not R.on_grid(c):
            return
        chars = state.scene()
        out = Outcome(actor=self.built.fid, target=self.built.fid, result=result)
        anim = build_animation(out, chars, chars, state.defs.grid, tileset=TILESET)
        self.maps[MAP_ID].play(anim)

    def action_zoom(self, step: int) -> None:
        """ctrl+plus (`step` 1) / ctrl+minus (-1): the main map's zoom a step of ZOOMS in or out."""
        if self.maps[MAP_ID].zoom_step(step):
            self.drain_maps()

    def on_map(self, event: EV.MapEvent) -> None:
        """The main map's zoom stepped (ctrl+plus / minus), a motion ended: drawn again."""
        if isinstance(event, (EV.MapZoomed, EV.MotionDone)):
            self.rev += 1

    # ------------------------------------------------------------------ drawing

    def look(self) -> tuple[dict, dict, tuple]:
        """map_text()'s and ground_layers()'s look: (sides, colours, palette), the side colour picked."""
        return {self.built.fid: SIDE}, {SIDE: self.colour}, palette_of(TILESET)

    def draw(self, window: Viewport, frame: object = None, anim: tuple = ()) -> tuple[Text, dict]:
        """The built fight in `window` (a motion's `frame`, its `anim`): map_text(floor_flag=True), ground_layers()."""
        state = self.built.state
        assert state is not None  # noqa: S101  only called with a fight built
        grid, chars = state.defs.grid, state.scene()
        sides, colours, palette = self.look()
        c = chars[0]
        with footprints(), IC.lent(self.lent()), R.seen_traps({"spent": set(), "revealed": set()}):
            text = map_text(
                grid,
                chars,
                sides=sides,
                colors=colours,
                actor=c if self.active and R.on_grid(c) else None,
                auto={self.built.fid} if self.ai else (),
                objects=state.ground,
                window=window,
                tileset=TILESET,
                frame=frame,  # type: ignore[arg-type]
                ground_marks=(),
                fog=None,
                floor_flag=True,
            )
            layers = ground_layers(
                grid, chars, (), window, fog=None, tileset=TILESET, anim=anim, look=(sides, colours, palette)
            )
        return text, layers

    def anchor(self) -> tuple[int, int] | None:
        """The fighter's footprint's top-left: their cell, or where they died."""
        c = self.fighter()
        if c is None:
            return None
        p = R.position(c) or R.st(c).get("died_at")
        return (int(p[0]), int(p[1])) if p else None

    def side(self) -> int:
        """The fighter's footprint's cells per side (the size override's, else the sheet's)."""
        c = self.fighter()
        with footprints():
            return R.foot(c) if c is not None else 1

    def strip_window(self, grid: dict) -> Viewport:
        """The zoom strip's window: the footprint and one cell round it, inside the map."""
        top = self.anchor() or (0, 0)
        n = self.side() + 2
        cols, rows = min(n, grid["w"]), min(n, grid["h"])
        x0 = max(0, min(top[0] - 1, grid["w"] - cols))
        y0 = max(0, min(top[1] - 1, grid["h"] - rows))
        return Viewport(x0, y0, cols, rows, w=grid["w"], h=grid["h"])

    def sizes(self) -> dict[str, int]:
        """The panes' sizes in cells for the screen's size: the preview column, the main map's, the strip's."""
        cols, rows = self.size or DEFAULT_SIZE
        width = max(20, cols - CONTROLS_W)
        n = self.side() + 2
        strip = max(math.ceil(n * z) for z in STRIP_ZOOMS) + 2
        body = max(8, rows - 2)
        main = max(4, body - strip - PROBLEMS_H)
        return {"width": width, "main": main, "strip": strip, "body": body}

    def main_map(self, sizes: dict[str, int]) -> K.Component:
        """The main map pane: the map round the fighter at the wheel's zoom, its subtitle (reloaded, stale)."""
        state = self.built.state
        m = self.maps[MAP_ID]
        width, height = sizes["width"], sizes["main"]
        subtitle = "stale: the last good save" if self.stale() else f"reloaded {self.reloaded}" if self.reloaded else ""
        title = state.defs.grid["name"] if state is not None else "no map"
        if state is None:
            return K.Pane(title=title, id="mappane", style=_pane(width, height), subtitle=subtitle)
        grid = state.defs.grid
        if m.fitted:  # the whole map in the pane, as big as it fits (at most the biggest step)
            fit = min((width - 4) / (2 * grid["w"]), (height - 2) / grid["h"])
            m.zoom = max(ZOOMS[0], min(ZOOMS[-1], fit))
        zoom = m.zoom or 1.0
        win = Viewport.whole(grid).fit(grid, max(1, int((width - 4) / (2 * zoom))), max(1, int((height - 2) / zoom)))
        if (top := self.anchor()) is not None:
            n = self.side()
            win.centre_on((top[0] + n // 2, top[1] + n // 2))
        m.grid, m.window, m.pad = grid, win, (0, 0)
        layers = self.draw(win, anim=tuple(m.anim) if m.playing else ())[1]

        def detail(frame: object) -> Text:
            return self.draw(win, frame)[0]

        comp = map_component(
            m,
            detail,
            lambda: (Text(""), 1),
            focused=False,
            can_focus=False,
            style={"height": str(max(1, height - 2))},
            layers=layers,
        )
        comp = replace(comp, zoom=zoom, guides=self.guides)
        return K.Pane(title=title, body=(comp,), id="mappane", style=_pane(width, height), subtitle=subtitle)

    def strip(self, sizes: dict[str, int]) -> K.Component:
        """The zoom strip: the footprint and a cell round it at each of STRIP_ZOOMS, a fixed-zoom map each."""
        state = self.built.state
        items: list[K.Component] = []
        if state is not None:
            win = self.strip_window(state.defs.grid)
            text, layers = self.draw(win)
            for i, z in enumerate(STRIP_ZOOMS):
                title = f"x{z:g}"
                # a pane holding one map is that map with a border: the map is as wide as the title needs
                w, h = max(math.ceil(2 * win.cols * z), len(title) + TITLE_ROOM), math.ceil(win.rows * z)
                comp = K.Map(
                    text=text,
                    zoom=z,
                    fixed_zoom=True,
                    guides=self.guides,
                    can_focus=False,
                    id=f"{STRIP_ID}{i}",
                    style={"width": str(w), "height": str(h)},
                    **layers,
                )
                pane = _strip_pane(w, h)
                items.append(K.Pane(title=title, body=(comp,), id=f"{STRIP_ID}{i}pane", style=pane))
        return K.Row(*items, id="strip", style={"width": str(sizes["width"]), "height": str(sizes["strip"])})

    def problems_pane(self, width: int) -> K.Pane:
        """The problems pane: each problem on its line ("No problems." dim when there is none)."""
        lines = self.problems()
        text = Text("\n".join(lines), style="bold #ff7b54") if lines else Text("No problems.", style="dim")
        return K.Pane(
            title="Problems",
            body=(K.Static(text, id="problems"),),
            id="problemspane",
            style=_pane(width, PROBLEMS_H, "$error" if lines else "$secondary"),
        )

    def controls(self) -> K.Column:
        """The controls column (see the module's docstring)."""
        palette = palette_of(TILESET)
        own = self.built.own
        rows: list[K.Component] = [
            self.line("Map", self.choice("map", self.map_options, self.map_path)),
            self.line("Fighter", self.choice("fighter", self.fighter_options, self.who)),
            self.line(
                "Icon",
                K.Input(
                    id="icon",
                    value=self.icon_path,
                    placeholder="an SVG file (the sheet's icon)",
                    compact=True,
                    style=CONTROL,
                ),
            ),
            self.line(
                "Size",
                self.choice(
                    "size",
                    [(f"the sheet's ({own})", "0"), *((f"{k} x {k}", str(k)) for k in SIZE_NAMES)],
                    str(self.size_override),
                ),
            ),
            self.line(
                "Side",
                self.choice("side", [(f"side {i + 1} {c}", c) for i, c in enumerate(palette)], self.colour, blank=True),
            ),
            self.line(
                "Colour",
                K.Input(
                    id="hex",
                    value=self.colour_field,
                    placeholder="#rrggbb",
                    compact=True,
                    max_length=7,
                    invalid=not HEX.fullmatch(self.colour_field.strip()),
                    style=CONTROL,
                ),
            ),
            self.tick("active", "Active (reversed)"),
            self.tick("ai", "AI-played (underlined)"),
            self.tick("bleeding", "Bleeding"),
            self.tick("lying", "Lying"),
            self.tick("dead", "Dead (a body)"),
            K.Row(
                K.Button(id="hit", label="Hit", compact=True, style={"margin": "0 1 0 0"}),
                K.Button(id="crit", label="Crit", compact=True),
                id="flashes",
                style=LINE,
            ),
            self.tick("guides", "Guides (grid, baseline)"),
        ]
        return K.Column(*rows, id="controls", style={"width": str(CONTROLS_W), "padding": "1 1"})

    @staticmethod
    def line(label: str, item: K.Component) -> K.Row:
        """A labelled control on one line."""
        return K.Row(K.Static(label, style=LABEL), item, style=LINE)

    def choice(self, cid: str, options: list[tuple[str, str]], value: str, *, blank: bool = False) -> K.Select:
        """A compact choice (`blank`: none may be picked: its prompt shows, "custom")."""
        return K.Select(
            id=cid,
            expanded=self.opened.get(cid, False),
            options=tuple(options),
            value=value
            if value in {v for _, v in options}
            else K.BLANK
            if blank
            else (options[0][1] if options else ""),
            prompt="custom",
            allow_blank=blank,
            compact=True,
            parts=FM.CHOICE,
            style=CONTROL,
        )

    def tick(self, cid: str, label: str) -> K.Checkbox:
        """A tick box of one of STATES."""
        return K.Checkbox(
            id=cid, label=label, value=bool(getattr(self, cid)), compact=True, parts=FM.TICK, style={"height": "1"}
        )

    def subtitle(self) -> str:
        """The header's sub-title: the fighter and the icon file watched."""
        src = self.source.name if self.source is not None else "no icon file"
        return f"{self.built.name or '?'} · {src}"

    def view(self) -> K.Root:
        """The controls column and the preview column: the main map, the zoom strip, the problems."""
        m = self.maps[MAP_ID]
        key = (self.rev, m.motion, m.playing, m.zoom, self.size)
        if self.drawn is None or self.drawn[0] != key:
            sizes = self.sizes()
            preview = K.Column(
                self.main_map(sizes),
                self.strip(sizes),
                self.problems_pane(sizes["width"]),
                id="previewcol",
                style={"width": str(sizes["width"]), "height": str(sizes["body"])},
            )
            self.drawn = (key, preview)
        return K.Root(
            K.Header(title=TITLE, sub_title=self.subtitle()),
            K.Row(self.controls(), self.drawn[1], id="body"),
            K.Footer(),
        )


def _strip_pane(width: int, height: int) -> dict[str, str]:
    """A zoom strip pane's style: its map's size plus the border."""
    return {"width": str(width + 2), "height": str(height + 2), "border": "round $secondary", "margin": "0 1 0 0"}


class IconLabProgram(Program):
    """The icon preview as a program: one IconLab per tab, from the command line's setup."""

    TITLE = TITLE
    BINDINGS = ()
    PALETTE = False

    def __init__(self, setup: Setup) -> None:
        """The program previewing `setup`."""
        self.setup = setup

    def first(self) -> IconLab:
        """The preview of the command line's fighter."""
        return IconLab(self.setup)
