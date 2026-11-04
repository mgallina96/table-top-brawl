"""A world in Textual: the world screen, the DM app, a place's fight and the loop between them.

The world screen, the DM app, their dialogs and text are presenters and plain Python in `fights.present.world`
(`screen.py`: `WorldScreen`, `DMWorld`; `text.py`: `world_map_text()`, `info_text()` ...; `screens.py`, `trade.py`,
`dm.py`), re-exported here. `WorldApp` and `DMApp` are `PresenterApp`s drawing them (their constructors, `run()`,
`ready` and the attributes the other modules read kept: `app.chron`, `app.message`, `app.entering` ...).

`fight.py --world NAME|PATH` (and the start menu's New world) calls `run_world()`: the party is picked (the campaign's
`PartyApp`), a chronicle starts in a new folder, then `play()` runs the world screen, then the place it hands over (a
`PlaceApp`: the campaign's `StepApp` reporting to the chronicle through `PlaceStep`; a peaceful place a `PeaceApp`),
then the world screen again, one app at a time. `--resume` on a chronicle's folder calls `resume_world()`, `--dm` on
one `dm_world()` (the DM app).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from textual.actions import SkipAction
from textual.binding import Binding, BindingType

from fights import fight as F
from fights.engine import arcs as AR
from fights.engine import dm as DM
from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import saves as SV
from fights.engine import tournament as T
from fights.engine import world as W
from fights.present.scenario import Slots
from fights.present.world import screen as _screen
from fights.present.world import screens as _screens
from fights.present.world import text as _text
from fights.present.world.place import PlaceStep
from fights.present.world.screen import DMWorld, WorldProgram, WorldScreen
from fights.present.world.screens import Journal, Tend
from fights.ui import presenter_host as PH
from fights.ui.fight import campaign as FC
from fights.ui.fight import dm as FD
from fights.ui.fight import peace as FP
from fights.ui.fight import saves as FSV
from fights.ui.fight import trade as FTR

globals().update({k: v for k, v in vars(_text).items() if not k.startswith("__")})

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable

    from textual.app import App
    from textual.dom import DOMNode
    from textual.screen import Screen

    from fights.present.presenter import Presenter

__all__ = ["FD", "FTR", "PlaceStep"]

REFRESH = _screen.REFRESH  # seconds between two looks for entries another process appended
WORLD_CSS = FC.CAMPAIGN_CSS  # the world screen's app CSS (each screen's own rules come from its view)
launch_editor = PH.launch_editor


class WorldMapScreen(F.ViewScreen):
    """The world screen (WorldScreen) as Textual draws it; the app's title and sub-title follow its header."""

    PRESENTER = WorldScreen
    HELP_GROUP = WorldScreen.HELP_GROUP
    PANELS = WorldScreen.PANELS
    BINDINGS: ClassVar[list[BindingType]] = PH.screen_bindings(WorldScreen)

    def sync_header(self, root: object) -> None:
        """The screen's sub-title, and the app's title and sub-title, from the presenter."""
        super().sync_header(root)  # type: ignore[arg-type]
        presenter = self.presenter
        app = self.app
        if app.title != presenter.title_now():  # type: ignore[attr-defined]
            app.title = presenter.title_now()  # type: ignore[attr-defined]
        if app.sub_title != presenter.sub_title:  # type: ignore[attr-defined]
            app.sub_title = presenter.sub_title  # type: ignore[attr-defined]


class DMMapScreen(WorldMapScreen):
    """The DM app's screen (DMWorld) as Textual draws it."""

    PRESENTER = DMWorld
    HELP_GROUP = DMWorld.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = PH.screen_bindings(DMWorld)


class JournalScreen(F.ViewModal):
    """The journal (Journal) as Textual draws it."""

    PRESENTER = Journal
    HELP_GROUP = Journal.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = PH.screen_bindings(Journal)


class TendScreen(F.ViewModal):
    """The tend screen (Tend) as Textual draws it."""

    PRESENTER = Tend
    HELP_GROUP = Tend.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = PH.screen_bindings(Tend)


F.DRAWN.update({Journal: JournalScreen, Tend: TendScreen})


class WorldApp(PH.PresenterApp):
    """The world screen in Textual: `WorldApp(chron, *, tiles, launcher, rater, notice)` as before.

    `launcher(presenter, argv)` runs the editor (default: the context's, launch_editor()); `rater(job, party,
    statuses, *, stop, progress)` rates one danger job (default dm.rate()). run() returns what the screen ended with:
    the slot screen's (scenario path, sheet paths) with `entering` set, ("peace",), ("encounter",), (LOAD, id),
    (LOADED,), or None when quit. The presenter's state is the app's (`app.chron`, `app.cursor`, `app.dm` ...).
    """

    CSS = WORLD_CSS
    PRESENTER: ClassVar[type[WorldScreen]] = WorldScreen
    HELP_GROUP = WorldScreen.HELP_GROUP

    def __init__(
        self,
        chron: W.Chronicle,
        *,
        tiles: str | None = None,
        launcher: Callable[..., bool | None] | None = None,
        rater: Callable[..., dict | None] | None = None,
        notice: str = "",
    ) -> None:
        """The world screen of `chron` (WorldScreen's options)."""
        world = self.PRESENTER(chron, tiles=tiles, launcher=launcher, rater=rater, notice=notice)
        super().__init__(WorldProgram(world))
        self.world = world

    def __getattr__(self, name: str) -> object:
        """A name the app hasn't: the world screen's (its state: chron, cursor, message, entering ...)."""
        world = self.__dict__.get("world")
        if world is None or name.startswith("_"):
            raise AttributeError(name)
        return getattr(world, name)

    def screen_of(self, presenter: Presenter) -> Screen:
        """The world screen's own classes, the slot screen as the scenario app draws it, the dialogs' (F.DRAWN)."""
        if isinstance(presenter, DMWorld):
            return DMMapScreen(presenter)
        if isinstance(presenter, WorldScreen):
            return WorldMapScreen(presenter)
        if isinstance(presenter, Slots):
            return F.SlotScreen(presenter)
        return F.drawn_screen(presenter) or super().screen_of(presenter)

    def keys_screen(self, groups: list[tuple[str, list[tuple[str, str]]]]) -> Screen:
        """The fight screen's keys screen."""
        return F.KeysScreen(groups)

    def action_keys(self) -> None:
        """`?`: the keys screen (over a dialog: its keys first)."""
        if isinstance(self.screen, F.KeysScreen):
            raise SkipAction
        super().action_keys()

    @property
    def world_screen(self) -> WorldMapScreen | None:
        """The screen drawing the world (None before it is up)."""
        return next((s for s in self.screen_stack if isinstance(s, WorldMapScreen)), None)

    def _get_dom_base(self) -> DOMNode:
        """app.query() looks in the world's screen (WorldApp's widgets were the default screen's before)."""
        return self.world_screen or super()._get_dom_base()

    def draw(self) -> None:
        """The world screen drawn again from its presenter (a test's or a picture's)."""
        if (screen := self.world_screen) is not None:
            screen.redraw()


class DMApp(WorldApp):
    """The DM app (`fight --dm FOLDER`): the DM view locked on, the DM's keys only, the heartbeat (DMWorld)."""

    PRESENTER: ClassVar[type[WorldScreen]] = DMWorld
    HELP_GROUP = DMWorld.HELP_GROUP

    def on_unmount(self) -> None:
        """The heartbeat removed: the players' DM view is theirs again."""
        DM.leave(self.world.chron.folder)


class PlaceApp(FSV.FightSaves, FC.StepApp):
    """The fight screen for a place of a world: a campaign step's screen whose Enter goes back to the map.

    The save keys (FSV.SAVE_BINDINGS) save the chronicle with the fight as it stands, or end the screen to load one.
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        *F.FightApp.BINDINGS,
        Binding("enter", "campaign", "Back to the map", show=False, priority=True),
        *FSV.SAVE_BINDINGS,
    ]
    OUTCOME_HINT = "Enter: back to the map."

    def record_step(self) -> None:
        """The place's outcome in the chronicle (once), with what became of the people of the place (npcs-and-shops)."""
        if self.step.recorded():
            return
        statuses = {n: R.st(self.party_fighter(n)) for n in self.step.names}
        fates = OB.preset_fates(self.sc, dict(self.session.state.fighters))
        chron = self.step.chron
        arc_step = (chron.state["current"] or {}).get("arc")  # an arc's step: the place's people aren't in it
        npcs = None if arc_step else chron.npc_facts(self.session.state, self.sc.refs, self.sc.fled, self.step.names)
        chron.record_place(self.sc.outcome, statuses, fates, npcs=npcs)


def dm_world(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --dm on a chronicle's folder: the DM app on it until quit."""
    try:
        chron = W.Chronicle.load(args.dm)
    except SystemExit as e:
        p.error(f"--dm: {e}")
    DMApp(chron, tiles=args.tiles).run()
    return 0


# ---------------------------------------------------------------------------- the loop


def place_app(chron: W.Chronicle, args: argparse.Namespace) -> FC.StepApp:
    """The place in progress set up as a scenario fight in its own folder (a peaceful place: in peace, or a grudge)."""
    m = chron.open_place()
    place = chron.place()
    cur = chron.state["current"]
    briefing = place.get("briefing")
    if cur.get("arc"):  # an arc's step: its story's name and its own briefing
        arc = AR.arc_of(chron.world, cur["arc"]) or {}
        briefing = (AR.step_of(arc, cur["step"]) or {}).get("briefing")
        place = place | {"name": f"{place['name']} ({arc.get('name', cur['arc'])})"}
    head = [f"{chron.world['name']}: {place['name']}"] + ([briefing] if briefing else [])
    step = PlaceStep(chron, cur["folder"], m["names"])
    if not m.get("peace"):
        return FC.fight_app(m, step, head, args, cls=PlaceApp)
    app = FC.fight_app(
        m, step, head, args, cls=FP.PeaceApp, scenario_state={"peace": True} if m["grudge"] is None else None
    )
    app.grudge = m["grudge"]  # someone remembers the party: the visit starts in a fight (its `brawl` at the start)
    return app


def resumed_place_app(chron: W.Chronicle, args: argparse.Namespace) -> FC.StepApp:
    """The place in progress going on from its fight folder (a peaceful place in whichever state it was)."""
    cur = chron.state["current"]
    step = PlaceStep(chron, cur["folder"], list(cur["fighters"]))
    cls = FP.PeaceApp if cur.get("peace") else PlaceApp
    return FC.resumed_app(chron.place_folder(), step, chron.control, args, cls=cls)


def encounter_app(chron: W.Chronicle, args: argparse.Namespace) -> PlaceApp:
    """The encounter in progress as a scenario fight in its own folder, the party on its rolled cells."""
    m = chron.open_encounter()
    cur = chron.state["current"]
    if cur.get("spawned"):  # the DM's: out of nowhere
        words = DM.WORDS["spawn"]
    elif cur.get("group"):  # a roaming group met: the words of how
        met = next((e["met"] for e in reversed(chron.entries) if e.get("met")), {"name": cur.get("met")})
        words = W.met_words(met)
    elif (chron.state.get("pending") or {}).get("kind") == "sleep":
        words = W.TOLD["ambushed"]
    else:
        words = W.TOLD["encountered"]
    head = [f"{chron.world['name']}: {cur['name']}", words]
    return FC.fight_app(m, PlaceStep(chron, cur["folder"], m["names"]), head, args, cls=PlaceApp)


def unfinished(chron: W.Chronicle) -> bool:
    """A place in progress whose fight folder holds a fight to go on with (one never begun is taken back)."""
    if chron.state["current"] is None:
        return False
    if chron.place_begun():
        return True
    chron.undo()
    return False


def play(chron: W.Chronicle, args: argparse.Namespace) -> int:
    """The loop: the world screen, then the place it hands over, then the world screen again, until quit.

    A screen that ends with (FSV.LOAD, id) rewinds the chronicle to that save (load_save()) and the loop opens what it
    holds: the world screen, the peaceful place or the fight at its turn; (FSV.LOADED,) is a save loaded elsewhere.
    """
    notice = ""
    while True:
        if chron.is_encounter():  # a sleep's or a long turn's fight: never taken back, opened or gone on with
            app = resumed_place_app(chron, args) if chron.place_begun() else encounter_app(chron, args)
        elif unfinished(chron):
            app = resumed_place_app(chron, args)
        elif chron.state["current"] is not None:  # an enter that can't be taken back with no fight: the world screen
            return 0
        else:
            world_app = WorldApp(chron, tiles=args.tiles, notice=notice)
            notice = ""
            picked = world_app.run()
            if (sid := FSV.load_command(picked)) is not None:
                chron, notice = load_save(chron, sid)
                continue
            if world_app.encounter or picked == (FSV.LOADED,):
                continue
            if not picked or world_app.entering is None:
                return 0
            why = chron.do(enter_command(chron, world_app.entering, picked))
            if why is not None:
                continue
            app = place_app(chron, args)
        if notice:
            app.pending_log.append(notice)
            notice = ""
        result = app.run()
        if (sid := FSV.load_command(result)) is not None:
            chron, notice = load_save(chron, sid)
            continue
        if result != "campaign":
            return 0


def load_save(chron: W.Chronicle, sid: str) -> tuple[W.Chronicle, str]:
    """The chronicle rewound to the save `sid` and reopened from disk, with the screen's line ("Loaded: day 5, ...")."""
    try:
        meta = SV.load(chron.folder, sid, world=chron.world)
    except ValueError as e:
        return chron, str(e)
    return W.Chronicle.load(chron.folder, chron.world), SV.loaded_words(meta)


def enter_command(chron: W.Chronicle, entry: str, picked: tuple) -> dict:
    """The `enter` of a place: the slot screen's picks, or for a peaceful place the whole living party."""
    if picked == ("peace",):
        found = chron.sheets_found()
        place = chron.world["places"][chron.world["entries"][entry][1]["to"]["place"]]
        if not chron.fight_at(place["id"])["peace"]:  # an arc's step pending there now: everyone, in a fight
            return {"op": W.ENTER, "entry": entry, "fighters": [n for n in chron.living() if found.get(n)]}
        fighters = [n for n in chron.living() if found.get(n)]
        return {"op": W.ENTER, "entry": entry, "fighters": fighters, "peace": True, "name": place["name"]}
    by_sheet = {str(Path(chron.sheet_for(n)).resolve()): n for n in chron.living()}
    fighters = [by_sheet[str(Path(p).resolve())] for p in picked[1] if p]
    return {"op": W.ENTER, "entry": entry, "fighters": fighters}


def chronicle_folder(logs: str | Path) -> Path:
    """A new chronicle's folder under `logs`: `<date>_<time>_chronicle`."""
    return Path(logs) / f"{dt.datetime.now().astimezone():%Y-%m-%d_%H%M%S}_chronicle"


def set_auto(p: argparse.ArgumentParser, chron: W.Chronicle, names: list[str]) -> None:
    """--auto NAME: each party fighter named goes to the AI (a name that isn't one: an error)."""
    for name in names:
        if (fid := chron.find(name)) is None:
            p.error(f"--auto {name!r}: not the name of a party fighter")
        chron.set_control(fid, T.AI)


def run_world(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --world: the file found and loaded, the party picked, the chronicle started, then play()."""
    path = W.find_world(args.world, args.worlds)
    if path is None:
        p.error(f"--world {args.world!r}: no such file, nor a world of that name in {args.worlds}")
    try:
        world = W.load_world(path, maps=args.maps, scenarios=args.scenarios)
    except SystemExit as e:
        p.error(f"--world: {e}")
    picks = FC.PartyApp(world, args.fighters).run()
    if not picks:
        return 0
    chron = W.Chronicle.start(chronicle_folder(args.logs), world, picks, seed=args.seed)
    set_auto(p, chron, args.auto)
    return play(chron, args)


def resume_world(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --resume on a chronicle's folder: its world screen, or its place in progress."""
    try:
        chron = W.Chronicle.load(args.resume)
    except SystemExit as e:
        p.error(f"--resume: {e}")
    set_auto(p, chron, args.auto)
    return play(chron, args)
