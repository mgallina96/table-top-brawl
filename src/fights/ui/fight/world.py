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

from typing import TYPE_CHECKING, ClassVar

from textual.actions import SkipAction
from textual.binding import Binding, BindingType

from fights import fight as F
from fights.engine import dm as DM
from fights.engine import world as W
from fights.present.scenario import Slots
from fights.present.world import screen as _screen
from fights.present.world import text as _text
from fights.present.campaign import Party
from fights.present.world import loop as WL
from fights.present.world.loop import (
    chronicle_folder,
    enter_command,
    load_save,
    set_auto,
    unfinished,
)
from fights.present.world.peace import PeaceFight
from fights.present.world.place import PlaceFight, PlaceStep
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

    from fights.present.presenter import Presenter, Program

__all__ = ["FD", "FTR", "PlaceStep", "chronicle_folder", "enter_command", "load_save", "unfinished"]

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
        chron: W.Chronicle | None = None,
        *,
        tiles: str | None = None,
        launcher: Callable[..., bool | None] | None = None,
        rater: Callable[..., dict | None] | None = None,
        notice: str = "",
        presenter: WorldScreen | None = None,
    ) -> None:
        """The world screen of `chron` (WorldScreen's options), or of the presenter a flow built (`presenter`)."""
        world = presenter or self.PRESENTER(chron, tiles=tiles, launcher=launcher, rater=rater, notice=notice)  # type: ignore[arg-type]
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
    """The fight screen for a place of a world (PlaceFight drawn by the adapter): Enter after the outcome goes back
    to the map; the save keys (FSV.SAVE_BINDINGS) save the chronicle with the fight as it stands, or end the screen to
    load one.
    """  # noqa: D205  the summary is one sentence over two lines

    PRESENTER = PlaceFight
    BINDINGS: ClassVar[list[BindingType]] = [
        *F.FightApp.BINDINGS,
        Binding("enter", "campaign", "Back to the map", show=False, priority=True),
        *FSV.SAVE_BINDINGS,
    ]


def dm_world(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --dm on a chronicle's folder: the DM app on it until quit."""
    try:
        chron = W.Chronicle.load(args.dm)
    except SystemExit as e:
        p.error(f"--dm: {e}")
    DMApp(chron, tiles=args.tiles).run()
    return 0


# ---------------------------------------------------------------------------- the loop (fights.present.world.loop)


def app_for(presenter: Presenter, flow: Program) -> App:
    """The Textual app of a world flow's screen: the party picker, the world screen, a place's fight."""
    if isinstance(presenter, PeaceFight):
        return FP.PeaceApp(presenter=presenter)
    if isinstance(presenter, PlaceFight):
        return PlaceApp(presenter=presenter)
    if isinstance(presenter, Party):
        return FC.PartyApp(party=presenter)
    del flow
    return (DMApp if isinstance(presenter, DMWorld) else WorldApp)(presenter=presenter)  # type: ignore[arg-type]


def place_app(chron: W.Chronicle, args: argparse.Namespace) -> FC.StepApp:
    """The place in progress set up as a scenario fight in its own folder, as its Textual app (PlaceApp, PeaceApp)."""
    fight = WL.place_fight(chron, args)
    return (FP.PeaceApp if isinstance(fight, PeaceFight) else PlaceApp)(presenter=fight)


def resumed_place_app(chron: W.Chronicle, args: argparse.Namespace) -> FC.StepApp:
    """The place in progress going on from its fight folder, as its Textual app."""
    fight = WL.resumed_place_fight(chron, args)
    return (FP.PeaceApp if isinstance(fight, PeaceFight) else PlaceApp)(presenter=fight)


def encounter_app(chron: W.Chronicle, args: argparse.Namespace) -> PlaceApp:
    """The encounter in progress as a scenario fight in its own folder, as a PlaceApp."""
    return PlaceApp(presenter=WL.encounter_fight(chron, args))


def play(chron: W.Chronicle, args: argparse.Namespace) -> int:
    """The loop: the world screen, then the place it hands over, then the world screen again, until quit (WorldFlow)."""
    PH.run_flow(WL.WorldFlow(chron, args), app_for)
    return 0


def run_world(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --world: the file found and loaded, the party picked, the chronicle started, then the loop."""
    PH.run_flow(WL.WorldFlow(None, args, p=p, world=world_record(p, args)), app_for)
    return 0


def world_record(p: argparse.ArgumentParser, args: argparse.Namespace) -> dict:
    """--world: the file found and loaded (the errors are `p.error()`'s)."""
    path = W.find_world(args.world, args.worlds)
    if path is None:
        p.error(f"--world {args.world!r}: no such file, nor a world of that name in {args.worlds}")
    try:
        return W.load_world(path, maps=args.maps, scenarios=args.scenarios)
    except SystemExit as e:
        p.error(f"--world: {e}")
    raise AssertionError  # p.error() never returns


def resume_world(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --resume on a chronicle's folder: its world screen, or its place in progress."""
    try:
        chron = W.Chronicle.load(args.resume)
    except SystemExit as e:
        p.error(f"--resume: {e}")
    set_auto(p, chron, args.auto)
    return play(chron, args)
