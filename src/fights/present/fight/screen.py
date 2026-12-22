"""The fight screen on a presenter: FightPresenter (FightLogic with the kit's parts) and FightProgram.

`FightPresenter` is `FightLogic` (fights.present.fight.logic) with the host's side done through the presenter's
context: its parts (fights.present.fight.parts) stand for the widgets, its view lays them out as the TUI's FightApp
did, with fight_layout()'s sizes, the AI's pick is the context's worker
`ai`, the delay before an auto turn its timer `auto`, `s` and ctrl+c copy through it. The dialogs (placement, the
sides, the roster, the add-object screen, the target list, the scene tags, the map picker) are the presenters of
fights.present.fight.screens, pushed through the context.
"""

from __future__ import annotations

import math

from typing import TYPE_CHECKING, ClassVar

from rich.errors import MarkupError
from rich.text import Text

from fights.engine.fightfiles import DELAY
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.fight import keys as FK
from fights.present.fight import fighteredit as FE
from fights.present.fight import askpanel as AP
from fights.present.fight import keypanel as KP
from fights.present.fight import narratepanel as NP
from fights.present.fight import narrationpane as NN
from fights.present.fight import screens as FD
from fights.present.fight.log import STRIP_KEEP
from fights.present.fight.logic import FightLogic
from fights.present.fight.parts import ButtonPart, CardsPart, ListPart, LogPart, MapPart, SelectorPart, StaticPart
from fights.present.fight.stream import STREAM_WORKER
from fights.present.fight.turn import HIT_ROWS
from fights.present.map.state import MAP_BINDINGS, MapState
from fights.present.map.view import MS
from fights.present.presenter import WARNING, KeysPresenter, Presenter, Program

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from fights.present.fight.setup import FightSetup

SIZE = (160, 45)  # the screen's size until the host says (Resized)
HIT_PARTS = tuple(f"hit{k}" for k in range(2, HIT_ROWS + 2))  # the blows' selectors of a spread action (turn.py)
NOT_HERE = "{} isn't in the web version yet: run `uv run fight` for it"  # a dialog the presenter has no screen for
HOME_FROM = (
    "side",
    "detailbox",
    "log",
    "targets",
    "pool",
    "compel",
    "spot",
    *HIT_PARTS,
    "strip",
    NN.NARRATION.id,
)  # Esc goes back to the actions from these
TITLE = "Brawl"
TURN_FR, DETAIL_FR = "3fr", "2fr"  # the turn panel's and the details' shares of the column beside the map
ANSWERED = "The narrator has answered: V reads it"
WRITTEN = "The narrator has written: V reads it"  # no room for the panel beside the fight


class _Timer:
    """A pending `later()` call: stop() cancels its timer on the context."""

    def __init__(self, fight: FightPresenter, name: str) -> None:
        """The timer `name` of `fight`."""
        self.fight, self.name = fight, name

    def stop(self) -> None:
        """It won't be called."""
        if self.fight.pending_timers.pop(self.name, None) is not None and self.fight.ctx is not None:
            self.fight.ctx.cancel(self.name)


def markup_plain(title: object) -> str:
    """A border title read as markup (a `[cost]` is a tag, and goes), as the TUI showed it."""
    if not title:
        return ""
    try:
        return Text.from_markup(str(title)).plain
    except MarkupError:
        return str(title)


def pane_style(width: str, height: str, border: str, padding: str) -> dict[str, str]:
    """A bordered pane's style (the TUI FightApp's CSS rules for it)."""
    return {"width": width, "height": height, "border": f"round {border}", "padding": padding}


class FightPresenter(FightLogic, Presenter):
    """The fight screen as a presenter (see the module's docstring): FightLogic, drawn by any presenter host."""

    # the app's own ctrl+q first, as the TUI ordered an App's bindings (its default, then the class's)
    BINDINGS: ClassVar[list[KY.Binding]] = [
        KY.Binding("ctrl+q", "close_fight", "Quit", priority=True),  # the hosts' `quit` ends with no closing
        *(b for _, group in FK.KEY_GROUPS for b in group if b.action != "quit"),
    ]
    PANELS = FK.FIGHT_PANELS
    HELP_GROUP = None
    streams = True  # the AI turn stream runs here (ai-turn-stream)

    def __init__(self, setup: FightSetup, size: tuple[int, int] = SIZE) -> None:
        """The fight of `setup` (FightSetup), laid out for `size` until the host says otherwise."""
        Presenter.__init__(self)
        args = dict(**setup)
        if args["delay"] is None:
            args["delay"] = DELAY
        if args["motion_speed"] is None:
            args["motion_speed"] = 1.0
        self.size = size
        self.sub_title = ""
        self.sizes: dict = {}
        self.started = False
        self.is_running = True
        self.pending_timers: dict[str, Callable[[], None]] = {}
        self.pending_jobs: dict[str, Callable[[object], None]] = {}
        self.stream_sinks: tuple[Callable[[object], None], Callable[[object], None]] | None = None
        self.tooltip: str | None = None
        state = self.add_map("map", MapState("map"))
        state.zoomable = True  # the window is fitted to its zoom (Board.fit_window(), MapZoomed)
        self.parts = {
            "targets": SelectorPart(self, "targets", "Target", "t"),
            "pool": SelectorPart(self, "pool", "Object", "o"),
            "compel": SelectorPart(self, "compel", "Compel", "c"),
            "spot": SelectorPart(self, "spot", "Hits", "C"),
            **{p: SelectorPart(self, p, f"Blow {p[3:]}", "y" if p == "hit2" else "") for p in HIT_PARTS},
            "actions": ListPart(self, "actions"),
            "act": ButtonPart(self, "act"),
            "dry": ButtonPart(self, "dry"),
            "detail": StaticPart(self, "detail"),
            "detailbox": StaticPart(self, "detailbox"),
            "side": StaticPart(self, "side"),
            "status": CardsPart(self, "status"),
            "stripnote": StaticPart(self, "stripnote"),
            "log": LogPart(self, "log"),
            "strip": LogPart(self, "strip", max_lines=2 * STRIP_KEEP),
            "map": MapPart(self, "map", state),
        }
        self.parts["strip"].display = False
        self.parts["stripnote"].display = False
        for p in ("spot", *HIT_PARTS):
            self.parts[p].display = False
        self.setup_fight(**args)

    # ------------------------------------------------------------------ the host's side

    def part(self, pid: str) -> object | None:
        """The part drawn under `pid` (fights.present.fight.parts), None for an id the screen has none of."""
        return self.parts.get(pid)

    def panes_up(self) -> bool:
        """The parts are there once a host has the presenter (and until the fight is quit)."""
        return self.ctx is not None and self.is_running

    def has_focus(self, pid: str) -> bool:
        """The part `pid` has the focus."""
        return self.focused == pid

    def screen_size(self) -> tuple[int, int]:
        """The (columns, rows) the fight's panes have: the screen's, less the narration panel beside them."""
        w, h = self.size or SIZE
        return w - self.narration_beside(), h

    def narration_beside(self) -> int:
        """The columns the open narration panel takes beside the fight (0: closed, or no room for both)."""
        return NN.narration_width((self.size or SIZE)[0]) if self.narration_on else 0

    def reading(self) -> bool:
        """The narration panel has the whole screen: focused, with no room beside the fight."""
        return self.narration_on and NN.inside(self.focused) and not self.narration_beside()

    def covered(self) -> bool:
        """The log or the narration panel has the whole screen."""
        return self.log_tall or self.reading()

    def show_passage(self, entry: int) -> None:
        """A passage written: the narration panel opened on it, the focus left where it is."""
        self.open_narration()
        if self.narration_beside() or self.reading():
            self.scroll_to(NN.passage_id(entry), top=True)
        else:
            self.notify(WRITTEN)

    def show_answer(self, entry: int, who: str) -> None:
        """An answer on an autopsy written: the narration panel opened on it, the focus left where it is."""
        self.open_narration()
        if self.narration_beside() or self.reading():
            self.scroll_to(NN.answer_id(self, entry, who))
        else:
            self.notify(ANSWERED)

    def open_narration(self) -> None:
        """The narration panel open, the fight laid out beside it."""
        if not self.narration_on:
            self.narration_on = True
            self.fit_map()

    def action_narration(self) -> None:
        """`V`: the narration panel opened and focused, at its last passage; focused, closed."""
        if self.narration_on and NN.inside(self.focused):
            self.leave_narration()
            self.narration_on = False
            self.fit_map()
            return
        fresh = not self.narration_beside()  # it wasn't on the screen
        self.open_narration()
        self.focused = NN.NARRATION.id
        if fresh and (told := NN.shown(self)[0]):
            self.scroll_to(NN.passage_id(told[-1].entry), top=True)

    def action_narration_all(self) -> None:
        """`X`: the hidden passages shown in the panel (opened if it wasn't), or hidden again."""
        self.narration_all = not (self.narration_on and self.narration_all)
        self.open_narration()
        if not self.narration_beside() or NN.inside(self.focused):  # a passage's button may be gone
            self.focused = NN.NARRATION.id

    def leave_narration(self) -> None:
        """The focus from the narration panel back to the big log, the big map or the actions."""
        self.focused = "log" if self.log_tall else "map" if self.expanded else "actions"

    def apply_layout(self, sizes: dict) -> None:
        """fight_layout()'s sizes, kept for the view."""
        self.sizes = dict(sizes)

    def set_log_tall(self, *, on: bool) -> None:
        """The log on the whole screen, with the focus, or back in its pane (the actions focused, or the big map)."""
        if not on and self.reading():  # the whole-screen narration gives the panes back too
            self.leave_narration()
        if self.log_tall != on:
            self.focused = "log" if on else "map" if self.expanded else "actions"
            self.log_tall = on

    def show_expanded(self, *, on: bool) -> None:
        """The big map in or out (the view reads `expanded`)."""

    def show_sub_title(self, text: str) -> None:
        """The header's sub-title."""
        self.sub_title = text

    def after_refresh(self, fn: Callable[[], None]) -> None:
        """`fn()` now: the view is built from the state after every event."""
        fn()

    def later(self, seconds: float, name: str, fn: Callable[[], None]) -> _Timer:
        """`fn()` in `seconds`: the context's timer `name` (one per name: a new one replaces it)."""
        self.pending_timers[name] = fn
        if self.ctx is not None:
            self.ctx.set_timer(seconds, name)
        return _Timer(self, name)

    def in_worker(self, name: str, job: Callable[[], object], done: Callable[[object], None]) -> None:
        """`job()` as the context's worker `name`; `done(result)` when its WorkerDone comes."""
        self.pending_jobs[name] = done
        if self.ctx is not None:
            self.ctx.run_worker(job, name)

    def in_stream(
        self,
        job: Callable[[Callable[[object], None], Callable[[], bool]], object],
        post: Callable[[object], None],
        done: Callable[[object], None],
    ) -> None:
        """The AI turn stream's worker: the context's progress worker `stream` (its posts to `post`, then `done`).

        The sinks stay for every stream: a post or an end carries its stream's generation, a stale one is ignored.
        """
        self.stream_sinks = (post, done)
        if self.ctx is not None:
            self.ctx.run_worker(job, STREAM_WORKER, progress=True)

    def copy_text(self, text: str) -> None:
        """`text` to the clipboard, through the context."""
        if self.ctx is not None:
            self.ctx.copy(text)

    def not_here(self, what: str) -> None:
        """Say that a screen of the fight isn't on presenters yet."""
        self.notify(NOT_HERE.format(what), severity=WARNING)

    def open_placement(self, ids: list[str], done: Callable[[], None], *, entry: bool = False) -> None:
        """The placement screen (Placement) for `ids`, then `done()` (whoever is left is auto-placed)."""
        if self.ctx is not None:
            self.ctx.push(FD.Placement(self, ids, entry=entry), lambda _placed: done())
        else:
            done()

    def open_map_pick(self, done: Callable[[str | None], None]) -> None:
        """The map picker (MapPick) over the catalog; `done(the map picked)`."""
        if self.ctx is not None:
            self.ctx.push(FD.MapPick(self, self.map_catalog or [], self.maps_folder), done)
        else:
            done(self.map_path)

    def open_scene_tags(self, done: Callable[[str | None], None]) -> None:
        """The scene tags dialog (SceneTags); `done(the tags typed, None: cancelled)`."""
        if self.ctx is not None:
            self.ctx.push(FD.SceneTags(self.env_text, self.grid.get("tags") or ()), done)

    def open_fighter_edit(self, who: str, done: Callable[[object], None]) -> None:
        """The edit dialog (FighterEdit) on fighter `who`; `done(whether anything was changed)`."""
        if self.ctx is not None:
            self.ctx.push(FE.FighterEdit(self, who), done)

    def open_target_pick(self, done: Callable[[str | None], None]) -> None:
        """The target list (TargetPick); `done(the id picked, None: cancelled)`."""
        if self.ctx is not None:
            self.ctx.push(FD.TargetPick(self.actions.target_items(), self.target_id), done)

    def open_spot_pick(self, done: Callable[[str | None], None]) -> None:
        """The list of where the selected action may hit (SpotPick); `done(the words, None: cancelled)`."""
        if self.ctx is not None:
            self.ctx.push(FD.SpotPick(self.actions.spot_items(), self.spot, self.selected_action()), done)

    def open_sides(self, done: Callable[[], None], sides: FD.Sides | None = None) -> None:
        """The sides screen (`sides`, None: the fight's Sides, nothing locked), then `done()`."""
        if self.ctx is not None:
            self.ctx.push(sides or FD.Sides(self), lambda _: done())

    def open_narrate(self, offers: list, done: Callable[[object], None]) -> None:
        """The narrator's panel (NarratePanel); `done(the offer picked, None: cancelled)`."""
        if self.ctx is not None:
            self.ctx.push(NP.NarratePanel(self, offers), done)

    def open_ask(self, name: str, body: str, asked: list, done: Callable[[str | None], None]) -> None:
        """The panel for a question on an autopsy (AskPanel); `done(the question, None: cancelled)`."""
        if self.ctx is not None:
            self.ctx.push(AP.AskPanel(self, name, body, asked), done)

    def open_key(self, why: str, path: Path, done: Callable[[str | None], None]) -> None:
        """The prompt for the narrator's API key (KeyPanel); `done(the key, None: cancelled)`."""
        if self.ctx is not None:
            self.ctx.push(KP.KeyPanel(why, path), done)

    def open_spawn(self) -> None:
        """The add-object screen (Spawn)."""
        if self.ctx is not None:
            self.ctx.push(FD.Spawn(self))

    def open_roster(self) -> None:
        """The roster screen (RosterDialog): who leaves, who joins, the creatures spawned."""
        if self.ctx is not None:
            self.ctx.push(FD.RosterDialog(self))

    # ------------------------------------------------------------------ the start and the end

    def mounted(self) -> None:
        """The screen is up: laid out, then the map picker (with a catalog of maps) or the fight's start."""
        if self.started:
            return
        self.started = True
        self.fit_map()
        if self.focused is None:
            self.focused = "log" if self.log_shown else "actions"  # the first focus, behind a map picker or placement
        if self.map_catalog is not None:
            self.open_map_pick(self.picked)
        else:
            self.start()

    def close(self) -> None:
        """The fight is left: the round so far to the narration log, the log file closed, its timers dropped."""
        self.server_stopped()
        for name in list(self.pending_timers):
            _Timer(self, name).stop()
        self.autoplay.drop_stream()
        self.is_running = False

    def server_stopped(self) -> None:
        """The server stops: the round so far to the narration log, the log file closed (it is committed next)."""
        self.log_strip.narration.write()
        if self.log_file:
            self.log_file.close()
            self.log_file = None

    def action_close_fight(self) -> None:
        """ctrl+q: the fight closed, the program ends (the start menu comes back on the web's play loop)."""
        self.close()
        if self.ctx is not None:
            self.ctx.exit(None)

    def key_rows(self) -> list[tuple[str, list[tuple[str, str]]]]:
        """The keys screen's groups: the fight's KEY_GROUPS, the map's keys under Map."""
        out = []
        for name, bindings in FK.KEY_GROUPS:
            group = KY.binding_rows(bindings)
            if name == "Map":
                group += [("", FK.MAP_SUBLINE), *KY.binding_rows(MAP_BINDINGS)]
            out.append((name, group))
        return out

    def action_keys(self) -> None:
        """`?`: the keys screen (KeysPresenter), the fight's groups and the map's."""
        if self.ctx is not None:
            self.ctx.push(KeysPresenter(self.key_rows()))

    def action_copy_log(self) -> None:
        """ctrl+c copies the text selected in the log (it never quits: that's ctrl+q)."""
        text = self.text_selected.get("log", "")
        if text:
            self.copy_text(text)
            self.notify("Copied")
        else:
            self.notify("Select some log text to copy (ctrl+q quits)")

    def action_focus_pane(self, wid: str) -> None:
        """A panel key: the pane `wid` focused (`log|strip`: whichever is shown), or a warning it isn't shown.

        The log's key goes round: the log focused, on the whole screen, hidden (over the big map: back to it), and
        shown again. Any other panel's key gives the panes back first.
        """
        if wid == FK.LOG.id and not self.log_shown and not self.expanded:
            self.show_log(on=True)
        if self.log_tall:
            hide = wid == FK.LOG.id and not self.expanded and not self.reading()
            self.set_log_tall(on=False)
            if hide:
                self.show_log(on=False)
            if wid == FK.LOG.id:
                return
        elif wid == FK.LOG.id and self.focused in {"log", "strip"}:
            self.set_log_tall(on=True)
            return
        self.action_focus_panel(wid)

    def action_home_pane(self) -> None:
        """Esc: back to the action list from the fighters, the details, the log and the one-line choices.

        From the big map's log strip it goes back to the map (whose own Esc leaves the big map); the big log goes
        back in its pane.
        """
        if NN.inside(self.focused):
            self.leave_narration()
        elif self.log_tall:
            self.set_log_tall(on=False)
        elif self.focused == "strip":
            if self.parts["map"].display:
                self.focused = "map"
        elif self.focused in HOME_FROM:
            self.focused = "actions"

    # ------------------------------------------------------------------ events

    def handle(self, event: EV.Event) -> bool:
        """The base's handling; a new size lays the screen out again."""
        taken = super().handle(event)
        if isinstance(event, EV.Resized) and self.started:
            self.fit_map()
        return taken

    def press(self, key: str) -> bool:
        """A key (the host has called input_seen() first); Esc is the presenter's only from the panes it leaves."""
        if key == KY.ESCAPE and self.focused not in HOME_FROM and not NN.inside(self.focused):
            return False
        return super().press(key)

    def on_highlighted(self, event: EV.Highlighted) -> None:
        """The action list's highlight moved: the action selected (TurnPanel.highlighted())."""
        if event.target == "actions":
            lst = self.parts["actions"]
            lst.highlighted = event.index
            self.actions.highlighted(event.option)

    def on_selected(self, event: EV.Selected) -> None:
        """Enter on an action: on to the object or compel choice when it needs one; a fighter's card: the target."""
        if event.target == "actions":
            self.actions.selected()
        elif event.target == "status":
            self.roster.roster_click(event.option)

    def on_changed(self, event: EV.Changed) -> None:
        """A selector stepped (left / right, a click on a half)."""
        part = self.parts.get(event.target)
        if isinstance(part, SelectorPart):
            part.pick(event.value)

    def on_pressed(self, event: EV.Pressed) -> None:
        """Act or Dry run pressed, or a passage's Hide or Restore (the focus back to the panel: the button may go) or
        an autopsy's Ask.
        """  # noqa: D205  the summary is one sentence over two lines
        if (asked := NN.ask_target(self, event.target)) is not None:
            self.teller.press_ask(*asked)
            return
        if (entry := NN.button_entry(event.target)) is not None:
            NN.toggle(self, entry)
            self.focused = NN.NARRATION.id
            return
        self.actions.pressed(event.target)

    def on_timer(self, event: EV.Timer) -> None:
        """A `later()` timer fell due: its call."""
        fn = self.pending_timers.pop(event.name, None)
        if fn is not None:
            fn()

    def on_worker_progress(self, event: EV.WorkerProgress) -> None:
        """The AI turn stream posted (a pick, the turn it computes): to its sink."""
        if event.name == STREAM_WORKER and self.stream_sinks is not None:
            self.stream_sinks[0](event.value)

    def on_worker_done(self, event: EV.WorkerDone) -> None:
        """A worker ended: its `done()` with the result (an error as the result: the AI's job reports its own)."""
        if event.name == STREAM_WORKER:
            if self.stream_sinks is not None:
                self.stream_sinks[1](event.error if event.error is not None else event.result)
            return
        done = self.pending_jobs.pop(event.name, None)
        if done is not None:
            done(event.error if event.error is not None else event.result)

    def on_map(self, event: EV.MapEvent) -> None:
        """The map's events as MapView's callbacks (Board's): a pick, Esc, a fighter clicked, the hover."""
        m = self.parts["map"]
        match event:
            case EV.MapPicked(_, cell):
                m.pick(cell)
            case EV.MapCleared():
                m.clear()
            case EV.FighterClicked(_, cell):
                if m.pick_fighter is not None:
                    m.pick_fighter(cell)
            case EV.CellHovered(_, cell):
                self.tooltip = m.describe(cell) if m.describe is not None and cell is not None else None
            case EV.MapZoomed():
                self.board.zoomed()

    @property
    def focused(self) -> str | None:
        """The id of the focused component."""
        return Presenter.focused.fget(self)  # type: ignore[union-attr]

    @focused.setter
    def focused(self, target: str | None) -> None:
        """The focus moved; leaving the map ends picking the away cell (Board.map_blurred()) and redraws it.

        Whatever takes the focus from the big log (the map for `w`, a suggestion's Act) gives the panes back.
        """
        old = Presenter.focused.fget(self)  # type: ignore[union-attr]
        Presenter.focused.fset(self, target)  # type: ignore[union-attr]
        parts = getattr(self, "parts", None)
        if target not in {None, "log"} and not NN.inside(target):
            self.log_tall = False
        if parts is None or old == target or "map" not in (old, target):
            return
        if old == "map":
            parts["map"].blurred()
        parts["map"].redraw()

    # ------------------------------------------------------------------ the view

    def title_of(self, title: object) -> str:
        """A border title for the view: its markup read (`[cost]` goes), as the TUI showed it."""
        return markup_plain(title)

    def focused_component(self) -> K.Component | None:
        """The focused component, built alone for the parts a key is routed to (the whole view otherwise).

        Routing a key asks for it once or twice before the host draws: the list, a selector, the map and the log
        are built from their parts, so a key costs one view, not three.
        """
        f, p = self.focused, self.parts
        if f == "actions":
            acts = p["actions"]
            return K.OptionList(options=tuple(acts.options), highlighted=acts.highlighted, id="actions")
        if f in {"targets", "pool", "compel", "spot", *HIT_PARTS}:
            return p[f].component()
        if f == "map":
            return K.Map(id="map")
        if f in {"log", "strip"}:
            return K.Log(buffer=p[f].buffer, wrap=True, selectable=f == "log", id=f)
        return super().focused_component()

    def view(self) -> K.Root:
        """The fight screen: the header, the fighters' bar, the turn panel over the details, the map, the log."""
        sizes = self.sizes or self.layout()
        big, tall = self.expanded, self.log_tall
        hide = {"display": "none"} if big else {}
        p = self.parts
        side = K.Pane(
            title=self.title_of(p["side"].border_title),
            body=(K.FighterBar(cards=p["status"].cards, id="status", style={"height": "1fr"}),),
            id="side",
            scroll=True,
            style={
                **pane_style("1fr", str(sizes["bar"]), "$secondary", "0"),
                **({"display": "none"} if big or tall else {}),
            },
        )
        right = K.Column(
            self.map_pane(),
            self.strip(),
            K.Static(
                p["stripnote"].text,
                id="stripnote",
                style={"height": "1", "color": "$warning", "padding": "0 1"}
                | ({} if p["stripnote"].display else {"display": "none"}),
            ),
            id="right",
            style={"width": "1fr", "height": "1fr", **({} if big or self.pane_shown() else {"display": "none"})},
        )
        work = self.work(sizes, {"display": "none"} if big or (self.map_tall and self.pane_shown()) else {})
        # the big log holds its place while it is scrolled up, to be read while the AI plays
        lines = K.Log(
            buffer=p["log"].buffer,
            wrap=True,
            follow=K.FOLLOW_BOTTOM if tall else K.FOLLOW_END,
            selectable=True,
            id="log",
            style={"height": "1fr"},
        )
        log = K.Pane(
            title=FK.LOG.title,
            key=FK.LOG.key,
            body=(lines,),
            id="logpane",
            focus_style={"background-tint": "$foreground 5%"},  # `#logpane:focus-within` (FIGHT_CSS)
            style={
                **pane_style("1fr", "1fr" if tall else str(sizes["log"]), "$secondary", "0"),
                "background": "$surface",  # RichLog's
                "scrollbar-size-vertical": "1",
                **({} if tall else hide if self.log_shown else {"display": "none"}),
            },
        )
        beside, reading = self.narration_beside(), self.reading()
        return K.Root(
            K.Header(title=TITLE, sub_title=self.sub_title),
            K.Row(
                K.Column(
                    side,
                    K.Row(work, right, id="main", style={"height": "1fr", **({"display": "none"} if tall else {})}),
                    log,
                    id="fight",
                    style={"width": "1fr", "height": "1fr", **({"display": "none"} if reading else {})},
                ),
                NN.pane(self, "1fr" if reading else str(beside), on=bool(reading or beside)),
                id="screen",
                style={"height": "1fr"},
            ),
            K.Footer(),
        )

    def map_pane(self) -> K.Pane:
        """The map pane: the map's cells (a kit Map over the MapState), its legend and off-screen line under them."""
        m = self.parts["map"]
        m.actor, m.fighters = m.actor_cell(), m.fighter_cells()  # what `c` and `[` / `]` go to
        overview = bool(m.overview and self.focused == "map")
        frames, roster, floors = ((), (), ()) if overview else self.motion_frames()
        grid, foot, n, (px, py) = self.map_cut(overview=overview)
        if m.scene is not None and m.window is not None:  # web-map-3d: the pane as tall as the flat map would be
            n = m.frame[1] if m.frame else m.window.rows + m.ruler[1]
        shown = m.display and (self.expanded or self.pane_shown())
        layers = None if overview else self.board.map_layers(m, self.chars)
        return K.Pane(
            title=self.title_of(m.border_title),
            subtitle=self.title_of(m.border_subtitle),
            body=(
                K.Map(
                    text=grid,
                    cell_width=1 if overview else 2,
                    offset=(px, py),
                    tooltip=self.tooltip,
                    frames=frames,
                    beside=(("status", roster),) if frames else (),
                    motion=m.motion if frames else 0,
                    zoom=1.0 if overview else m.zoom,
                    window=None if overview or m.window is None else (m.window.x0, m.window.y0),
                    id="map",
                    style={"height": str(max(1, math.ceil(n * (1.0 if overview else m.zoom))))},
                    view3d=self.view3d and not overview,  # web-map-3d: `3`; the overview stays flat
                    floor_frames=floors if (layers or {}).get("floor") is not None else (),  # map-3d-motion
                    **(layers or {}),
                ),
                K.Static(foot, id="mapfoot", style={"height": "auto"}),
            ),
            id="mappane",
            style={**pane_style("1fr", "1fr", "$primary", "0 1"), **({} if shown else {"display": "none"})},
        )

    def map_cut(self, *, overview: bool) -> tuple[Text, Text, int, tuple[int, int]]:
        """The map part's text cut up: its cells, the legend under them, the cells' lines and their offset.

        The cells' lines leave the frame's padding out; the offset is that padding (where the cells sit in the pane).
        """
        m = self.parts["map"]
        lines = m.text.split("\n", allow_blank=True) if m.text.plain else []
        n = m.grid_lines or len(lines)
        px, py = (0, 0) if overview or m.frame is None or m.scene is not None else m.pad
        grid = Text("\n").join(line[px:] for line in lines[py:n])
        foot = Text("\n").join(lines[n:]) if len(lines) > n else Text("")
        return grid, foot, n, (px, py)

    def motion_frames(self) -> tuple[tuple[tuple[Text, int], ...], tuple[tuple, ...], tuple[Text, ...]]:
        """The playing turn's frames, each as the map draws it, with its milliseconds, the roster and the floor at each.

        Only for a host that plays the frames itself (`whole_motion`: the web's client); drawn once per motion and
        kept on the state (none while nothing plays). The fighters' cards per frame carry the target's flash of that
        frame (roster_flash()), so the client paints the two together. The floors (map-3d-motion: the 3D view's, with
        the frame's flashes) only while the 3D view shows, else ().
        """
        m = self.parts["map"]
        if not (m.whole_motion and m.playing and m.anim):
            return (), (), ()
        kept = m.drawn_frames
        if kept is None or kept[0] != m.motion:
            was, drawn, roster, floors = m.frame_now, [], [], []
            try:
                for f in m.anim:
                    m.frame_now = f
                    self.board.refresh_map()  # the roster too (Board), with this frame's flash
                    drawn.append((self.map_cut(overview=False)[0], round(f.duration * MS)))
                    roster.append(self.parts["status"].cards)
                    floors.append(m.floor)
            finally:
                m.frame_now = was
                self.board.refresh_map()  # the real state again (its title, shading and cursor too; the roster)
            shown = all(x is not None for x in floors)
            kept = (m.motion, tuple(drawn), tuple(roster), tuple(floors) if shown else ())
            m.drawn_frames = kept
            m.clock_from_now()  # the motion's end waits for the client, who starts once these are sent
        return kept[1], kept[2], kept[3]

    def strip(self) -> K.Pane:
        """The big map's log strip (shown under the expanded map at its size, b)."""
        s = self.parts["strip"]
        shown = s.display and self.expanded
        return K.Pane(
            title=FK.LOG.title,
            key=FK.LOG.key,
            body=(K.Log(buffer=s.buffer, wrap=True, follow=K.FOLLOW_BOTTOM, id="strip", style={"height": "1fr"}),),
            id="strippane",
            style={
                **pane_style("1fr", str(s.rows or 5), "$secondary", "0 1"),  # boxed as the log pane it stands for
                "background": "$surface",
                **({} if shown else {"display": "none"}),
            },
            classes="",
        )

    def work(self, sizes: dict, hide: dict) -> K.Component:
        """The turn panel over the details, beside the map; side by side over the whole width without it."""
        p = self.parts
        stacked = sizes.get("stacked", False)
        acts = p["actions"]
        turn = K.Column(
            p["targets"].component(),
            K.Pane(
                title=self.title_of(acts.border_title),
                subtitle=self.title_of(acts.border_subtitle),
                body=(
                    K.OptionList(
                        options=tuple(acts.options),
                        highlighted=acts.highlighted,
                        id="actions",
                        style={
                            "height": "1fr",
                            "min-height": "5",
                            "border": "round $primary",
                            "text-wrap": "nowrap",
                            "text-overflow": "ellipsis",
                        },
                    ),
                ),
                classes="",  # `#actions { border: round $primary }` outranks `OptionList:focus`: never lit
            ),
            p["pool"].component(),
            p["compel"].component(),
            p["spot"].component(),
            *(p[h].component() for h in HIT_PARTS),
            K.Row(
                K.Button(label="Act x", variant="success", id="act"),
                K.Button(label="Dry run d", variant="primary", id="dry"),
                id="controls",
                style={"display": "none"},
            ),
            id="turn",
            style={"width": "1fr", "height": TURN_FR if stacked else "1fr"},
        )
        box = K.Pane(
            title=self.title_of(p["detailbox"].border_title),
            body=(K.Static(p["detail"].text, id="detail"),),
            id="detailbox",
            scroll=True,
            style={
                **pane_style("1fr", DETAIL_FR if stacked else "1fr", "$secondary", "0 1"),
                "scrollbar-size-vertical": "1",
            },
        )
        style = {"width": str(sizes["side"]) if stacked else "1fr", "height": "1fr", **hide}
        return K.Column(turn, box, id="work", style=style) if stacked else K.Row(turn, box, id="work", style=style)


class FightProgram(Program):
    """A host's program of one fight: the fight screen first; it ends when the fight is quit (ctrl+q)."""

    TITLE = TITLE
    BINDINGS = ()  # the fight's own (FightPresenter.BINDINGS)

    def __init__(self, setup: FightSetup) -> None:
        """The program of the fight `setup` (FightSetup)."""
        self.setup = setup

    def first(self) -> FightPresenter:
        """The fight screen."""
        return FightPresenter(self.setup)
