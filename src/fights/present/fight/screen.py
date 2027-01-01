"""The fight screen on a presenter: FightPresenter (FightLogic with the kit's parts) and FightProgram.

`FightPresenter` is `FightLogic` (fights.present.fight.logic) with the host's side done through the presenter's
context: its parts (fights.present.fight.parts) stand for the widgets, its view holds every pane whatever is shown
(the browser lays them out and answers the keys that switch them, kit.Panes), the AI's pick is the context's worker
`ai`, the delay before an auto turn its timer `auto`, `Y` and ctrl+c copy through it. The dialogs (placement, the
sides, the roster, the add-object screen, the target list, the scene tags, the map picker) are the presenters of
fights.present.fight.screens, pushed through the context.
"""

from __future__ import annotations


from typing import TYPE_CHECKING, ClassVar

from rich.errors import MarkupError
from rich.text import Text

from fights.engine import settings as SET
from fights.engine.fightfiles import DELAY
from fights.present import events as EV
from fights.present import focus as FO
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
from fights.present.map.state import MapState, view_keys
from fights.present.map.draw import elsewhere
from fights.present.map.view import MS, level_fields, map_view
from fights.present.presenter import WARNING, KeysPresenter, Presenter, Program
from fights.present.style import PANE_FOCUS_BORDER

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from pathlib import Path

    from fights.present.fight.setup import FightSetup

SIZE = (160, 45)  # the screen's size until the host says (Resized)
HIT_PARTS = tuple(f"hit{k}" for k in range(2, HIT_ROWS + 2))  # the blows' selectors of a spread action (turn.py)
NOT_HERE = "{} isn't in the web version yet: run `uv run fight` for it"  # a dialog the presenter has no screen for
PANE_IDS = {  # the panes the browser lays out (web/client/src/layout.ts), by what each is
    "side": "bar",
    "turn": "turn",
    "detailbox": "details",
    "mappane": "map",
    "strippane": "strip",
    "stripnote": "note",
    "logpane": "log",
}
CHOICES = ("targets", "pool", "compel", "spot", *HIT_PARTS)  # the turn panel's one-line choices
HOME_FROM = ("side", "detailbox", "log", *CHOICES)  # Esc goes back to the actions from these
FULL = {
    "bar": "side",
    "turn": "actions",
    "details": "detailbox",
    "map": "map",
    "log": "log",
}  # a maximised pane's focus
# the actions the browser answers (web/client/src/screen.ts); `v` is the host's, but on the focused map (FK.VIEW_3D)
SWITCHES = frozenset(("focus_pane", "side_overlay", "grab", "maximise", "hide_panel"))
IN_STORY = frozenset(("maximise", "hide_panel"))  # ... but in the story, which is the host's
ACTS = frozenset(("act", "dry_run", "story"))  # what gives the panes back first
# what opens a dialog: the keys typed after it wait for it, the browser's own too (Panes.opens)
OPENS = frozenset(
    ("more", "keys", "pick_target", "pick_spot", "roster", "sides", "edit_fighter", "spawn_object", "scene_tags")
) | {"narrate"}
TITLE = "Brawl"
ANSWERED = "The narrator has answered: s reads it"
WRITTEN = "The narrator has written: s reads it"  # no room for the panel beside the fight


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


def pane_style(border: str, padding: str) -> dict[str, str]:
    """A bordered pane's style (the TUI FightApp's CSS rules for it), filling the place the browser gives it."""
    return {"width": "1fr", "height": "1fr", "border": f"round {border}", "padding": padding}


class FightPresenter(FightLogic, Presenter):
    """The fight screen as a presenter (see the module's docstring): FightLogic, drawn by any presenter host."""

    # the app's own ctrl+q first, as the TUI ordered an App's bindings (its default, then the class's)
    BINDINGS: ClassVar[list[KY.Binding]] = [
        KY.Binding("ctrl+q", "close_fight", "Quit", priority=True),  # the hosts' `quit` ends with no closing
        *(b for _, group in FK.KEY_GROUPS for b in group if b.action != "quit"),
    ]
    PANELS = FK.FIGHT_PANELS
    MORE_STEPS = FK.MORE_STEPS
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
        self.started = False
        self.is_running = True
        self.pending_timers: dict[str, Callable[[], None]] = {}
        self.pending_jobs: dict[str, Callable[[object], None]] = {}
        self.stream_sinks: tuple[Callable[[object], None], Callable[[object], None]] | None = None
        self.tooltip: str | None = None
        state = self.add_map("map", MapState("map"))
        state.keys = FK.FIGHT_MAP_BINDINGS
        self.parts = {
            "targets": SelectorPart(self, "targets", "Target", "t"),
            "pool": SelectorPart(self, "pool", "Object", "o"),
            "compel": SelectorPart(self, "compel", "Compel", "c"),
            "spot": SelectorPart(self, "spot", "Hits", "h"),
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

    def narration_beside(self) -> int:
        """The columns the open narration panel takes beside the fight (0: closed, or no room for both)."""
        return NN.narration_width((self.size or SIZE)[0]) if self.narration_on else 0

    def in_story(self) -> bool:
        """The narration panel has the focus."""
        return self.narration_on and NN.inside(self.focused)

    def reading(self) -> bool:
        """The narration panel has the whole screen: focused, and maximised or with no room beside the fight."""
        return self.in_story() and (self.narration_full or not self.narration_beside())

    def covered(self) -> bool:
        """A panel other than the map has the whole screen."""
        return super().covered() or self.reading()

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
        """The narration panel open (the browser lays the fight out beside it)."""
        self.narration_on = True

    def action_story(self) -> None:
        """`s`: the narration panel opened and focused, at its last passage; focused already, nothing."""
        if self.in_story():
            return
        fresh = not self.narration_beside()  # it wasn't on the screen
        self.open_narration()
        self.focused = NN.NARRATION.id
        if fresh and (told := NN.shown(self)[0]):
            self.scroll_to(NN.passage_id(told[-1].entry), top=True)

    def keeps_switch(self, key: str) -> bool:
        """`z` and `q` in the story: it is beside the panes the browser lays out, so they are the host's there."""
        b = KY.binding_for(self.BINDINGS, key)
        return b is not None and b.action in IN_STORY and self.in_story()

    def action_maximise(self) -> None:
        """`z` in the story: the whole screen, and back (on the other panels it is the browser's)."""
        if self.in_story():
            self.narration_full = not self.narration_full

    def action_hide_panel(self) -> None:
        """`q` in the story: closed (on the other panels it is the browser's)."""
        if self.in_story():
            self.leave_narration()
            self.narration_on = False

    def action_switch_view(self) -> None:
        """`v`: the focused panel's other view (the map's, 3D or tactical, is the browser's)."""
        if self.in_story():
            self.narration_all = not self.narration_all
            self.focused = NN.NARRATION.id  # a passage's button may be gone
        elif self.focused == "side":
            self.action_status_order()
        elif self.focused not in {"map", "log", "detailbox"}:
            self.action_toggle_blocked()

    def action_act(self) -> None:
        """`x`: act, the panes given back first (the story here, the browser's own there)."""
        self.leave_reading()
        super().action_act()

    def action_dry_run(self) -> None:
        """`X`: a dry run, the panes given back first."""
        self.leave_reading()
        super().action_dry_run()

    def leave_reading(self) -> None:
        """The story gives the screen back, if it has it."""
        if self.reading():
            self.leave_narration()

    def leave_narration(self) -> None:
        """The focus from the narration panel back to the maximised panel or the actions."""
        self.focused = self.whole or "actions"

    def screen_told(self, whole: str, hidden: Iterable[str]) -> None:
        """The browser says what it shows: the role of the maximised pane (`whole`), the panes hidden."""
        super().screen_told(FULL.get(whole, ""), hidden)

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
            self.focused = "actions" if SET.hide_log() else "log"  # the first focus, behind a map picker or placement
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

    def key_rows(self) -> list[tuple[str, list[KY.KeyRow]]]:
        """The keys screen's groups: the fight's KEY_GROUPS, the focused map's keys under Map."""
        out = []
        for name, bindings in FK.KEY_GROUPS:
            group = KY.binding_rows(bindings)
            if name == "Map":
                own = KY.binding_rows(FK.FIGHT_MAP_BINDINGS, before=(FK.MAP.key,))
                group += [KY.KeyRow("", FK.MAP_SUBLINE), *own]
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

    def action_home_pane(self) -> None:
        """Esc: back to the action list from the fighters, the details, the log and the one-line choices.

        The browser does it first when it knows the focus (Panes.home); here for a key pressed before it did, and for
        the story.
        """
        if NN.inside(self.focused):
            self.leave_narration()
        elif self.focused in HOME_FROM:
            self.focused = "actions"

    # ------------------------------------------------------------------ events

    def move_focus(self, direction: int) -> None:
        """Tab, shift+Tab: the next focusable component of a pane the browser shows."""
        view = self.view()
        hidden = {c.id for pid in self.unseen if (pane := K.find(view, pid)) is not None for c in K.walk(pane)}
        for _ in range(len(FO.focusables(view))):
            self.focused = FO.step(view, self.focused, direction)
            if self.focused not in hidden:
                return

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

    @property
    def focused(self) -> str | None:
        """The id of the focused component."""
        return Presenter.focused.fget(self)  # type: ignore[union-attr]

    @focused.setter
    def focused(self, target: str | None) -> None:
        """The focus moved; leaving the map ends picking the away cell (Board.map_blurred()) and redraws it.

        Whatever takes the focus from a maximised panel but the map (the map for `w`, a suggestion's Act) gives the
        panes back, there too; leaving the story gives its room back.
        """
        old = Presenter.focused.fget(self)  # type: ignore[union-attr]
        Presenter.focused.fset(self, target)  # type: ignore[union-attr]
        parts = getattr(self, "parts", None)
        if not NN.inside(target):
            self.narration_full = False
            whole = self.__dict__.get("whole") or "map"
            at = "actions" if target in {"act", "dry", *CHOICES} else target
            if target is not None and whole not in {"map", at}:
                self.whole = ""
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
            return K.Map(id="map", view_keys=self.map_keys())
        if f == "log":
            return K.Log(buffer=p[f].buffer, wrap=True, selectable=True, id=f)
        return super().focused_component()

    def map_keys(self) -> dict[str, str]:
        """{key: action}: the keys the browser answers on the focused map: the view's own and `v`, 3D or tactical."""
        return view_keys((), FK.FIGHT_MAP_BINDINGS) | {
            k: FK.VIEW_3D for b in self.BINDINGS if b.action == "switch_view" for k in b.keys
        }

    def keys_of(self, actions: Iterable[str]) -> list[str]:
        """The keys bound to one of `actions` (their names)."""
        return [k for b in self.BINDINGS if KY.parse_action(b.action)[0] in actions for k in b.keys]

    def switches(self) -> dict[str, str]:
        """{key: action}: the keys that change what shows (SWITCHES), the browser's to answer (kit.Panes)."""
        return {
            k: b.action
            for b in self.BINDINGS
            if KY.parse_action(b.action)[0] in SWITCHES
            for k in b.keys
            if KY.binding_for(self.BINDINGS, k) is b
        }

    def view(self) -> K.Root:
        """The fight screen: the header, all the fight's panes (laid out by the browser), the narration, the footer."""
        p = self.parts
        side = K.Pane(
            title=self.title_of(p["side"].border_title),
            keys=FK.panel_keys(FK.SIDE),
            body=(
                K.FighterBar(cards=p["status"].cards, faces=p["status"].faces, id="status", style={"height": "1fr"}),
            ),
            id="side",
            scroll=True,
            style=pane_style("$secondary", "0"),
        )
        note = K.Static(
            p["stripnote"].text, id="stripnote", style={"height": "1fr", "color": "$warning", "padding": "0 1"}
        )
        # the log holds its place while it is scrolled up on the whole screen, to be read while the AI plays
        lines = K.Log(
            buffer=p["log"].buffer, wrap=True, follow=K.FOLLOW_END, selectable=True, id="log", style={"height": "1fr"}
        )
        log = K.Pane(
            title=FK.LOG.title,
            key=FK.LOG.key,
            keys=FK.panel_keys(FK.LOG),
            body=(lines,),
            id="logpane",
            focus_style={"background-tint": "$foreground 5%"},  # `#logpane:focus-within` (FIGHT_CSS)
            style={
                **pane_style("$secondary", "0"),
                "background": "$surface",  # RichLog's
                "scrollbar-size-vertical": "1",
            },
        )
        beside, reading = self.narration_beside(), self.reading()
        strip = p["strip"]
        return K.Root(
            K.Header(title=TITLE, sub_title=self.sub_title),
            K.Row(
                K.Panes(
                    side,
                    *self.work(),
                    self.map_pane(),
                    self.strip(),
                    note,
                    log,
                    id="fight",
                    roles=PANE_IDS,
                    switches=self.switches(),
                    acts=self.keys_of(ACTS),
                    opens=self.keys_of(OPENS),
                    home=HOME_FROM,
                    names={role: p.title.lower() for role, cid in FULL.items() for p in self.PANELS if p.id == cid},
                    beside=beside,
                    strip=(strip.rows or 0) if strip.display else 0,
                    fight=str(self.session.folder or id(self.session)),
                    back=self.given_back,
                    style={"width": "1fr", "height": "1fr", **({"display": "none"} if reading else {})},
                ),
                NN.pane(self, "1fr" if reading else str(beside), on=bool(reading or beside)),
                id="screen",
                style={"height": "1fr"},
            ),
            K.Footer(),
        )

    def map_pane(self) -> K.Pane:
        """The map pane: every level (a kit Map over the MapState)."""
        m = self.parts["map"]
        m.actor, m.fighters = m.actor_cell(), m.fighter_cells()  # what ctrl+home and `[` / `]` go to
        frames, roster = self.motion_frames()
        actor = self.board.turn_fighter(self.chars)

        def drawn(z: int) -> dict:
            """What level `z` draws: its cells, its layers, the motion's frames there."""
            text, floor = m.draws.get(z, (Text(), None))
            mine = frames.get(z, ())
            layers = self.board.map_layers(m, self.chars)
            return {
                "text": text,
                "frames": tuple((t, ms) for t, _, ms in mine),
                "motion": m.motion if mine else 0,
                "elsewhere": elsewhere(m.shown, self.chars, self.sides, self.side_colors),
                **(layers or {}),
                **({"floor": floor, "floor_frames": tuple(f for _, f, _ in mine)} if layers else {}),
            }

        shown = map_view(
            m,
            focused=self.focused == "map",
            tooltip=self.tooltip,
            free=self.BINDINGS,
            foot=self.board.foot(actor),
            name="" if actor is None else actor["name"],
        )
        return K.Pane(
            title=self.title_of(m.border_title),
            keys=FK.panel_keys(FK.MAP),
            subtitle=self.title_of(m.border_subtitle),
            body=(
                K.Map(
                    beside=(("status", roster),) if frames else (),
                    id="map",
                    style={"height": "1fr"},
                    rulers=self.rulers,
                    offscreen=True,
                    opens="grow",
                    picking=self.board.picking(),
                    **shown | ({"view_keys": self.map_keys()} if shown else {}),
                    **level_fields(m, drawn),
                ),
            ),
            id="mappane",
            style=pane_style("$primary", "0 1"),
        )

    def motion_frames(self) -> tuple[dict[int, tuple], tuple[tuple, ...]]:
        """The playing turn's frames, each as the map draws it: {level: ((its text, its floor, milliseconds), ...)}.

        And the roster at each. Only for a host that plays the frames itself (`whole_motion`: the web's client); drawn
        once per motion and kept on the state (none while nothing plays). The fighters' cards per frame carry the
        target's flash of that frame (roster_flash()), so the client paints the two together. The floors
        (map-3d-motion: the 3D view's) carry the frame's flashes.
        """
        m = self.parts["map"]
        if not (m.whole_motion and m.playing and m.anim):
            return {}, ()
        kept = m.drawn_frames
        if kept is None or kept[0] != m.motion:
            was, roster = m.frame_now, []
            drawn: dict[int, list] = {z: [] for z in m.levels}
            try:
                for f in m.anim:
                    m.frame_now = f
                    self.board.refresh_map()  # the roster too (Board), with this frame's flash
                    for z, (text, floor) in m.draws.items():
                        drawn[z].append((text, floor, round(f.duration * MS)))
                    roster.append(self.parts["status"].cards)
            finally:
                m.frame_now = was
                self.board.refresh_map()  # the real state again (its title, shading and cursor too; the roster)
            kept = (m.motion, {z: tuple(got) for z, got in drawn.items()}, tuple(roster))
            m.drawn_frames = kept
            m.clock_from_now()  # the motion's end waits for the client, who starts once these are sent
        return kept[1], kept[2]

    def strip(self) -> K.Pane:
        """The big map's log strip (the browser shows it under the big map), read with the mouse, never focused."""
        s = self.parts["strip"]
        return K.Pane(
            title=FK.LOG.title,
            body=(
                K.Log(
                    buffer=s.buffer,
                    wrap=True,
                    follow=K.FOLLOW_BOTTOM,
                    can_focus=False,
                    id="strip",
                    style={"height": "1fr"},
                ),
            ),
            id="strippane",
            style={**pane_style("$secondary", "0 1"), "background": "$surface"},  # boxed as the log it stands for
            classes="",
        )

    def work(self) -> tuple[K.Component, K.Component]:
        """The turn panel and the details."""
        p = self.parts
        acts = p["actions"]
        turn = K.Column(
            p["targets"].component(),
            K.Pane(
                title=self.title_of(acts.border_title),
                keys=FK.panel_keys(FK.ACTIONS),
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
                        focus_style={"border": PANE_FOCUS_BORDER},
                    ),
                ),
                classes="",
            ),
            p["pool"].component(),
            p["compel"].component(),
            p["spot"].component(),
            *(p[h].component() for h in HIT_PARTS),
            K.Row(
                K.Button(label="Act x", variant="success", id="act"),
                K.Button(label="Dry run X", variant="primary", id="dry"),
                id="controls",
                style={"display": "none"},
            ),
            id="turn",
            style={"width": "1fr", "height": "1fr"},
        )
        box = K.Pane(
            title=self.title_of(p["detailbox"].border_title),
            keys=FK.panel_keys(FK.DETAILS),
            body=(K.Static(p["detail"].text, id="detail"),),
            id="detailbox",
            scroll=True,
            style={**pane_style("$secondary", "0 1"), "scrollbar-size-vertical": "1"},
        )
        return turn, box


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
