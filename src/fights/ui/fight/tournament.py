"""A tournament in Textual: the bracket (TournamentApp) and a match (MatchApp), run one app per screen of the flow.

The bracket, the match, their text, the set-up and the flow between them are presenters and plain Python in
`fights.present.tournament` (re-exported here, so `FT.bracket_text`, `FT.Match`, `FT.screen_options` ... still work).
`fight.py --tournament NAME|PATH` (and `--resume` on a tournament's folder) calls `run_tournament()`: the state started
(`start_tournament()`), then `play()` runs `TournamentFlow` through `presenter_host.run_flow()`: the bracket in a
`TournamentApp`, the match it hands over in a `MatchApp` (the fight screen's app over the `MatchFight`), the bracket
again.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from textual.actions import SkipAction
from textual.binding import Binding, BindingType

from fights import fight as F
from fights.present import tournament as _moved
from fights.ui import presenter_host as PH

globals().update({k: v for k, v in vars(_moved).items() if not k.startswith("__")})

PT = _moved

if TYPE_CHECKING:
    import argparse

    from fights.engine import tournament as _T

    from textual.app import App
    from textual.screen import Screen

    from fights.present.presenter import Presenter, Program


class MatchApp(F.FightApp):
    """The fight screen's app for one tournament match: a `MatchFight` (fights.present.tournament) drawn in Textual.

    `MatchApp(*FightApp's arguments, match=, paused=)` builds the match's presenter; `MatchApp(presenter=...)` draws
    one the flow built. Enter after the outcome goes back to the bracket; before it, Enter is the fight's.
    """

    PRESENTER = _moved.MatchFight
    BINDINGS: ClassVar[list[BindingType]] = [
        *F.FightApp.BINDINGS,
        Binding("enter", "bracket", "Back to the bracket", show=False, priority=True),
    ]

    def __init__(
        self,
        *args: object,
        match: _moved.Match | None = None,
        paused: bool = False,
        presenter: _moved.MatchFight | None = None,
        **kw: object,
    ) -> None:
        """The fight of FightApp(*args, **kw) as the tournament match `match`, auto-play paused when `paused`."""
        if presenter is not None:
            super().__init__(presenter=presenter)
        else:
            super().__init__(*args, presenter_args={"match": match, "paused": paused}, **kw)  # type: ignore[arg-type]

    def action_bracket(self) -> None:
        """Enter: back to the bracket after the outcome (before it, or with a dialog up, the key goes on)."""
        if self.dialog_open() or not self.fight.ended():
            raise SkipAction
        self.fight.back()


class BracketScreen(F.ViewScreen):
    """The bracket (fights.present.tournament.Bracket) as Textual draws it: a class per tournament's shape of columns.

    Its stylesheet is made from the bracket's first view (a column per stage: `#stage0` ...); its keys are the
    bracket's, `left` and `right` hidden and off on a knockout (the adapter's check_action()).
    """

    PRESENTER = _moved.Bracket
    HELP_GROUP = _moved.Bracket.HELP_GROUP
    PANELS = _moved.Bracket.PANELS
    BINDINGS: ClassVar[list[BindingType]] = PH.screen_bindings(_moved.Bracket)


class TournamentApp(PH.PresenterApp):
    """The bracket in Textual: the `Bracket` presenter (fights.present.tournament) drawn by the adapter.

    `TournamentApp(state, countdown=, paused=)` as before (or `bracket=` one the flow built); run() returns "play",
    or None when quit. `state`, `paused`, `countdown`, `timer` and `day` are the bracket's.
    """

    CSS = "* { scrollbar-size-vertical: 1; }"

    def __init__(
        self,
        state: _T.TournamentState | None = None,
        *,
        countdown: float = _moved.COUNTDOWN,
        paused: bool = True,
        bracket: _moved.Bracket | None = None,
        flow: Program | None = None,
    ) -> None:
        """The bracket of `state`; an all-AI next match starts after `countdown` seconds unless auto-play `paused`."""
        self.bracket = bracket if bracket is not None else _moved.Bracket(state, countdown=countdown, paused=paused)  # type: ignore[arg-type]
        super().__init__(PH.OneScreen(self.bracket, flow, title=_moved.TITLE))

    @property
    def state(self) -> _T.TournamentState:
        """The tournament's state."""
        return self.bracket.state

    @property
    def paused(self) -> bool:
        """Auto-play is paused (the switch the next match gets)."""
        return self.bracket.paused

    @property
    def countdown(self) -> float:
        """The seconds before an all-AI next match starts by itself."""
        return self.bracket.countdown

    @property
    def timer(self) -> str | None:
        """The automatic start's timer while it is pending, else None."""
        return self.bracket.timer

    @property
    def day(self) -> int | None:
        """The round robin's matchday shown (None: the current one)."""
        return self.bracket.day

    def screen_of(self, presenter: Presenter) -> Screen:
        """The bracket's own screen class (BracketScreen)."""
        if isinstance(presenter, _moved.Bracket):
            return BracketScreen(presenter)
        return super().screen_of(presenter)

    def keys_screen(self, groups: list[tuple[str, list[tuple[str, str]]]]) -> Screen:
        """The fight screen's keys screen."""
        return F.KeysScreen(groups)

    def action_keys(self) -> None:
        """`?`: the keys screen (the keys screen's own `?` closes it)."""
        if isinstance(self.screen, F.KeysScreen):
            raise SkipAction
        super().action_keys()


# ---------------------------------------------------------------------------- the loop


def app_for(presenter: Presenter, flow: Program) -> App:
    """The Textual app of a tournament flow's screen: a match in a MatchApp, the bracket in a TournamentApp."""
    if isinstance(presenter, _moved.MatchFight):
        return MatchApp(presenter=presenter)
    return TournamentApp(bracket=presenter, flow=flow)  # type: ignore[arg-type]


def match_app(
    state: _T.TournamentState, si: int, mi: int, args: argparse.Namespace, *, paused: bool = False
) -> MatchApp:
    """Match (si, mi) set up as a scenario fight in its own folder (begun in the state), auto-play `paused`."""
    return MatchApp(presenter=_moved.match_fight(state, si, mi, args, paused=paused))


def resumed_match_app(
    state: _T.TournamentState, si: int, mi: int, args: argparse.Namespace, *, paused: bool = False
) -> MatchApp:
    """The unfinished match (si, mi) going on from its fight folder (fight.settings and fight.state), `paused`."""
    return MatchApp(presenter=_moved.resumed_match_fight(state, si, mi, args, paused=paused))


def play(state: _T.TournamentState, args: argparse.Namespace) -> int:
    """The loop: the bracket, then the match it hands over, then the bracket again, until quit (TournamentFlow)."""
    PH.run_flow(_moved.TournamentFlow(state, args), app_for)
    return 0


def run_tournament(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --tournament: the file found and loaded, its state started in a new folder, then play()."""
    return play(_moved.start_tournament(p, args), args)


def resume_tournament(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --resume on a tournament's folder: its bracket, or its unfinished match."""
    return play(_moved.resume_tournament(p, args), args)
