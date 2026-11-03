"""The start menu: what bare `fight` opens (the home: New, a fight, scenario, tournament, campaign or world; Resume).

`fight.main()` with nothing on the command line saying what to play runs `menu()`: the `StartApp` runs and returns
a `Choice` (or None: quit), the choice is turned into the command line's arguments (`--resume`, sheets and
`--creature`, the scenario picker, `--tournament`, `--campaign`, `--world`) and run through `fight.run_target()` (the
same paths the command line takes), then the menu runs again with its lists read again, one app at a time. An error of
the path that ran (a fight already over, a sheet gone) comes back as a line on the menu instead of ending the program.

The screens are presenters (`fights.present.start.screens`, the program `StartMenu`), drawn here by the Textual
adapter (`fights.ui.presenter_host`); what the menu lists and how it shows it is `fights.present.start.runs`, whose
names this module re-exports (`saved_runs()`, `run_label()`, `Choice`, ...).
"""

from __future__ import annotations

import argparse
import contextlib
import copy
from typing import TYPE_CHECKING, ClassVar, NoReturn

from textual.actions import SkipAction

from fights import fight as F
from fights.engine import settings as SET
from fights.present import layout as L
from fights.present.start import screens as PS

# the menu's data, re-exported from where it lived before the presenters (FS.saved_runs(), FS.Choice, ...)
from fights.present.start.runs import (
    CAMPAIGN,
    CHRONICLE,
    CLI_FOLDER,
    FIGHT,
    NEW,
    NEW_MENU,
    RESUME,
    RESUME_MENU,
    SCENARIO,
    STAMP,
    STAMP_LEN,
    TITLE_ART,
    TOURNAMENT,
    WORLD,
    Choice,
    campaign_entries,
    campaign_label,
    campaign_run,
    campaign_summary,
    chain_text,
    chronicle_run,
    fight_run,
    known_settings,
    run_detail,
    run_label,
    saved_runs,
    setting_name,
    started_text,
    tournament_entries,
    tournament_label,
    tournament_run,
    tournament_summary,
    with_setting,
    world_entries,
    world_label,
    world_summary,
)
from fights.ui.presenter_host import PresenterApp, textual_binding

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from textual.binding import BindingType
    from textual.screen import Screen


class StartApp(PresenterApp):
    """The start menu, in the fight screen's frame: the program PS.StartMenu (the home, then its lists) in Textual.

    run() returns the Choice made on one of its screens, or None when quit (ctrl+q). `note`: a line to show on the
    home at the start (what went wrong last time).
    """

    HELP_GROUP = PS.StartMenu.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = [textual_binding(b) for b in PS.StartMenu.BINDINGS]
    CSS = f"""
    .pane {{ border: {L.PANE_STYLE["border"]}; padding: {L.PANE_STYLE["padding"]}; }}
    .pane:focus, .pane:focus-within {{ border: {L.PANE_FOCUS_BORDER}; }}
    * {{ scrollbar-size-vertical: {L.SCROLLBAR_SIZE}; }}
    """  # the layout engine's host CSS (fights.present.layout), so the web host lays out and draws the same

    def __init__(
        self,
        *,
        logs: str | Path,
        fighters: str | Path,
        scenarios: str | Path,
        tournaments: str | Path,
        campaigns: str | Path | None = None,
        worlds: str | Path | None = None,
        note: str = "",
        given: set[str] | frozenset[str] = frozenset(),
    ) -> None:
        """The menu over the folders given (--logs, --fighters, --scenarios, --tournaments, --campaigns); `note`.

        `given`: the folders the command line gave (fight.FOLDER_OPTIONS' keys): another setting picked keeps them.
        """
        super().__init__(
            PS.StartMenu(
                logs=logs,
                fighters=fighters,
                scenarios=scenarios,
                tournaments=tournaments,
                campaigns=campaigns,
                worlds=worlds,
                note=note,
                given=given,
            )
        )

    @property
    def menu(self) -> PS.StartMenu:
        """The program: folders, settings, saved runs."""
        return self.program  # type: ignore[return-value]

    @property
    def runs(self) -> list[dict]:
        """The saved runs listed in Resume."""
        return self.menu.runs

    @property
    def folders(self) -> dict:
        """The folders the menu reads (another setting picked changes those not given)."""
        return self.menu.folders

    @property
    def message(self) -> str:
        """The current screen's message line."""
        presenter = self.presenter
        return presenter.message if presenter is not None else getattr(self.screen, "message", "")

    def keys_screen(self, groups: list[tuple[str, list[tuple[str, str]]]]) -> Screen:
        """The fight screen's keys screen."""
        return F.KeysScreen(groups)

    def action_keys(self) -> None:
        """`?`: the keys screen, the current screen's keys first."""
        if isinstance(self.screen, F.KeysScreen):
            raise SkipAction
        super().action_keys()


# ---------------------------------------------------------------------------- the loop


def choice_args(args: argparse.Namespace, choice: Choice) -> argparse.Namespace:
    """The command line's arguments for `choice`.

    A copy of `args` with --resume, the sheets and --creature, --tournament or --campaign set (the paths change what
    they get, so the menu's own are never touched).
    """
    run = argparse.Namespace(**{k: copy.copy(v) for k, v in vars(args).items()})
    if choice.kind == RESUME:
        run.resume = choice.path
    elif choice.kind == FIGHT:
        run.files = list(choice.sheets)
        run.creature = [*run.creature, *choice.creatures]
    elif choice.kind == TOURNAMENT:
        run.tournament = choice.path
    elif choice.kind == CAMPAIGN:
        run.campaign = choice.path
    elif choice.kind == WORLD:
        run.world = choice.path
    return run


@contextlib.contextmanager
def errors_raised(p: argparse.ArgumentParser) -> Iterator[None]:
    """While it lasts, `p.error()` raises SystemExit with its message (no usage printed, no exit status 2)."""

    def error(message: str) -> NoReturn:
        raise SystemExit(message)

    p.error = error
    try:
        yield
    finally:
        del p.error


def run_choice(p: argparse.ArgumentParser, args: argparse.Namespace, choice: Choice) -> str:
    """Run what the menu chose through the command line's paths; "" or what went wrong, for the menu."""
    run = choice_args(args, choice)
    try:
        with errors_raised(p):
            if choice.kind == RESUME:  # in the run's own setting
                SET.activate(SET.for_run(choice.path))
            if choice.kind == SCENARIO:
                if F.main_picker(p, run) is None:
                    return f"no usable scenario in {run.scenarios}"
            else:
                F.run_target(p, run)
    except SystemExit as e:
        return e.code if isinstance(e.code, str) else ""
    return ""


def menu(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """fight.main() with nothing to play on the command line: the start menu, what it chose, the menu again."""
    note = ""
    while True:
        app = StartApp(
            logs=args.logs,
            fighters=args.fighters,
            scenarios=args.scenarios,
            tournaments=args.tournaments,
            campaigns=args.campaigns,
            worlds=getattr(args, "worlds", None),
            note=note,
            given=getattr(args, "given_folders", set()),
        )
        choice = app.run()
        if choice is None:
            return 0
        current = SET.active()  # the menu's setting (picked with `s`): the paths run in it, a resume in its own
        if current is not None and hasattr(args, "given_folders"):
            F.apply_setting(p, args, current)
        note = run_choice(p, args, choice)
        if current is not None and SET.active() != current:
            F.apply_setting(p, args, current)
