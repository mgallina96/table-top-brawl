"""The web's play loop: the start menu, what it chose, the menu again, in one tab (one program).

In the terminal `fights.ui.fight.start.menu()` runs one app after another. A browser tab runs one program, so
`PlayLoop` is that loop as a program: it opens on the start menu (StartMenu's home); when the menu exits with a
`Choice`, the host asks `next(choice)` for what follows: a new fight (its setup, then its map picker and placement,
which the fight presenter opens itself), the scenario picker (then, once its slots are filled, the scenario's fight)
or a fight folder's resume. When that ends (the fight's ctrl+q, or a setup error) the menu comes back with its
resume list read again and the error, if any, on its message line, as `menu()` shows it. What the web can't play
yet (a tournament, a campaign, a world, a chronicle, a tournament's or campaign's folder) the menu refuses as it
did ("<what> isn't in the web version yet").
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import sys
from typing import TYPE_CHECKING, NoReturn

from fights.engine import settings as SET
from fights.engine.fightfiles import FOLDER_OPTIONS, sheet_options
from fights.present.fight import setup as FS
from fights.present.fight.screen import FightPresenter
from fights.present.map.draw import load_tileset
from fights.present.presenter import Presenter, Program
from fights.present.scenario import ScenarioProgram
from fights.present.start import runs as RN
from fights.present.start import screens as PS

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

MENU, SCENARIOS, FIGHT = "menu", "scenarios", "fight"  # where the loop is


def choice_args(args: argparse.Namespace, choice: RN.Choice) -> argparse.Namespace:
    """The command line's arguments for `choice`.

    A copy of `args` with --resume, the sheets and --creature, --tournament or --campaign set (the paths change what
    they get, so the menu's own are never touched).
    """
    run = argparse.Namespace(**{k: copy.copy(v) for k, v in vars(args).items()})
    if choice.kind == RN.RESUME:
        run.resume = choice.path
    elif choice.kind == RN.FIGHT:
        run.files = list(choice.sheets)
        run.creature = [*run.creature, *choice.creatures]
    elif choice.kind == RN.TOURNAMENT:
        run.tournament = choice.path
    elif choice.kind == RN.CAMPAIGN:
        run.campaign = choice.path
    elif choice.kind == RN.WORLD:
        run.world = choice.path
    return run


def apply_folders(args: argparse.Namespace, setting: SET.Setting) -> None:
    """`setting` active, and each per-folder option the command line didn't give its layers (fight.apply_setting())."""
    SET.activate(setting)
    for k, (module, attr) in FOLDER_OPTIONS.items():
        if k not in getattr(args, "given_folders", set()) and module in sys.modules:
            setattr(args, k, getattr(sys.modules[module], attr))


@contextlib.contextmanager
def errors_raised(p: argparse.ArgumentParser) -> Iterator[None]:
    """While it lasts, `p.error()` raises SystemExit with its message (no usage printed, no exit status 2)."""

    def error(message: str) -> NoReturn:
        raise SystemExit(message)

    p.error = error  # type: ignore[method-assign]
    try:
        yield
    finally:
        del p.error


class PlayLoop(Program):
    """The start menu and what it opens, in one program (see the module's docstring).

    `p` and `args`: `fight --web`'s parser and arguments (the folders, the fight's flags), as menu() reads them.
    """

    TITLE = PS.StartMenu.TITLE
    SUB_TITLE = PS.StartMenu.SUB_TITLE
    HELP_GROUP = PS.StartMenu.HELP_GROUP
    MENU_BINDINGS = Program.BINDINGS  # the menu's and the scenario screens' ctrl+q and ?; a fight has its own

    def __init__(self, p: argparse.ArgumentParser, args: argparse.Namespace) -> None:
        """The loop over `args`' folders, on the menu."""
        self.p, self.args = p, args
        self.BINDINGS = self.MENU_BINDINGS  # where the loop is: a fight has none (its ctrl+q closes it)
        self.stage = MENU
        self.note = ""
        self.menu: PS.StartMenu | None = None
        self.setting: SET.Setting | None = None  # the menu's setting while a resume runs in its own
        self.run = args  # the arguments of what is played now (choice_args())

    # ------------------------------------------------------------------ the menu
    def playable(self, choice: RN.Choice) -> str | None:
        """What `choice` opens that the web can't play yet (its name in NOT_HERE), else None."""
        if choice.kind in {RN.FIGHT, RN.SCENARIO}:
            return None
        if choice.kind == RN.RESUME and FS.web_elsewhere(choice_args(self.args, choice)) is None:
            return None
        return PS.LEAVING.get(choice.kind, choice.kind)

    def first(self) -> Presenter:
        """The start menu's home (its resume list read now, the last note on its message line)."""
        args = self.args
        self.stage = MENU
        self.BINDINGS = self.MENU_BINDINGS
        self.menu = PS.StartMenu(
            logs=args.logs,
            fighters=args.fighters,
            scenarios=args.scenarios,
            tournaments=args.tournaments,
            campaigns=args.campaigns,
            worlds=getattr(args, "worlds", None),
            note=self.note,
            given=getattr(args, "given_folders", set()),
            refuse=self.playable,
        )
        self.note = ""
        return self.menu.first()

    # ------------------------------------------------------------------ what follows
    def next(self, value: object) -> Presenter | None:
        """What follows the screen that ended with `value`: the menu's choice, the scenario's fight, the menu again.

        None (the program ends): the menu quit.
        """
        if self.stage == MENU:
            if not isinstance(value, RN.Choice):
                return None
            return self.play(value) or self.first()
        if self.stage == SCENARIOS and isinstance(value, tuple):
            path, files = value

            def scenario(run: argparse.Namespace) -> FS.FightSetup:
                return FS.scenario_fight_setup(self.p, run, FS.scenario_given(self.p, path, files), list(files))

            return self.setup_of(scenario) or self.first()
        self.back_to_the_menu()
        return self.first()

    def play(self, choice: RN.Choice) -> Presenter | None:
        """The first screen of what the menu chose (None: it went wrong, the note says why)."""
        current = SET.active()  # the menu's setting (picked with `s`): the paths run in it, a resume in its own
        if current is not None and hasattr(self.args, "given_folders"):
            apply_folders(self.args, current)
        self.setting = current
        run = choice_args(self.args, choice)
        if choice.kind == RN.SCENARIO:
            if FS.picker_entries(run) is None:
                self.note = f"no usable scenario in {run.scenarios}"
                return None
            self.stage = SCENARIOS
            self.run = run
            tileset = load_tileset(getattr(run, "tiles", None) or "dark")
            picker = ScenarioProgram(run.entries, sheet_options(run.fighters), folder=run.scenarios, tileset=tileset)
            return picker.first()
        self.run = run
        if choice.kind == RN.RESUME:
            with contextlib.suppress(SystemExit):
                SET.activate(SET.for_run(choice.path))  # in the run's own setting
        return self.setup_of(lambda run: FS.fight_setup(self.p, run))

    def setup_of(self, build: Callable[[argparse.Namespace], FS.FightSetup]) -> FightPresenter | None:
        """The fight `build(args)` sets up (None: a setup error, kept as the menu's note)."""
        try:
            with errors_raised(self.p):
                setup = build(self.run)
        except SystemExit as e:
            self.note = e.code if isinstance(e.code, str) else ""
            self.back_to_the_menu()
            return None
        self.stage = FIGHT
        self.BINDINGS = ()
        return FightPresenter(setup)

    def back_to_the_menu(self) -> None:
        """The menu's setting again (a resume ran in its own)."""
        if self.setting is not None and SET.active() != self.setting:
            with contextlib.suppress(SystemExit):
                apply_folders(self.args, self.setting)
        self.stage = MENU
        self.BINDINGS = self.MENU_BINDINGS


class ScenarioFight(Program):
    """`fight --web --scenario` with slots to fill: the slot screen, then the scenario's fight; it ends with that fight.

    Esc or ctrl+q on the slot screen end the program (nothing written), as `fight --scenario` does in the terminal.
    """

    TITLE = "Brawl"

    def __init__(self, slots: FS.SlotsToFill) -> None:
        """The slot screen of `slots`' scenario, the sheets given in its first slots."""
        self.slots = slots
        self.BINDINGS = Program.BINDINGS
        self.fight: FightPresenter | None = None

    def first(self) -> Presenter:
        """The slot screen."""
        s = self.slots
        tileset = load_tileset(getattr(s.args, "tiles", None) or "dark")
        return ScenarioProgram(
            fighters=sheet_options(s.args.fighters), scenario=s.sc, given=s.files, tileset=tileset
        ).first()

    def next(self, value: object) -> Presenter | None:
        """The slots filled: the fight (a setup error ends the program); the fight quit: the end."""
        if self.fight is not None or not isinstance(value, tuple):
            return None
        s = self.slots
        _, files = value
        with errors_raised(s.p):
            try:
                setup = FS.scenario_fight_setup(
                    s.p, s.args, FS.scenario_given(s.p, s.sc["path"], list(files)), list(files)
                )
            except SystemExit:
                return None
        self.BINDINGS = ()  # the fight's own ctrl+q closes it
        self.fight = FightPresenter(setup)
        return self.fight
