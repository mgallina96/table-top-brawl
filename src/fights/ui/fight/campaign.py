"""A campaign in Textual: the party picker (PartyApp), the campaign screen (CampaignApp) and a step (StepApp).

The party picker, the campaign screen, the step, their text, the set-up and the flow between them are presenters and
plain Python in `fights.present.campaign` (re-exported here: `FC.fighter_line`, `FC.StepRun`, `FC.CAMPAIGN_CSS` ...).
`fight.py --campaign NAME|PATH` (and the start menu's New campaign) calls `run_campaign()`, `--resume` on a campaign's
folder `resume_campaign()`: `CampaignFlow` runs through `presenter_host.run_flow()`, one app per screen (the party in
a `PartyApp`, the campaign screen in a `CampaignApp`, a step in a `StepApp` over its `StepFight`). `StepApp` stays the
base of the world's place and peaceful place (`PlaceApp`, `PeaceApp`), whose overrides the step's presenter calls
through FightApp's hooks; `fight_app()` and `resumed_app()` build one of those from a setup.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from textual.actions import SkipAction
from textual.binding import Binding, BindingType

from fights import fight as F
from fights.present import campaign as _moved
from fights.present.scenario import Slots as _Slots
from fights.ui import presenter_host as PH

globals().update({k: v for k, v in vars(_moved).items() if not k.startswith("__")})

PC = _moved

if TYPE_CHECKING:
    import argparse

    from fights.engine import campaign as _C
    from pathlib import Path

    from textual.app import App
    from textual.screen import Screen

    from fights.present.presenter import Presenter, Program


class StepApp(F.FightApp):
    """The fight screen's app for one step of a campaign (or a world's place): a `StepFight` drawn in Textual.

    `StepApp(*FightApp's arguments, step=)` builds the step's presenter (of `PRESENTER`, with the app's overrides as
    hooks: a place's `record_step()`); `StepApp(presenter=...)` draws one the flow built. Enter after the outcome
    goes back to the campaign screen; before it, or with a dialog up, Enter is the fight's.
    """

    PRESENTER = _moved.StepFight
    BINDINGS: ClassVar[list[BindingType]] = [
        *F.FightApp.BINDINGS,
        Binding("enter", "campaign", "Back to the campaign", show=False, priority=True),
    ]

    def __init__(self, *args: object, step: _moved.StepRun | None = None, **kw: object) -> None:
        """The fight of FightApp(*args, **kw) as the campaign step (or the world's place) `step`."""
        if kw.get("presenter") is not None:
            super().__init__(presenter=kw["presenter"])  # type: ignore[arg-type]
        else:
            super().__init__(*args, presenter_args={"step": step}, **kw)  # type: ignore[arg-type]

    def action_campaign(self) -> None:
        """Enter after the step's outcome: back to the campaign screen (before it, Enter does what it does)."""
        if not self.ended() or self.dialog_open():  # a dialog's own Enter
            raise SkipAction
        type(self.fight).action_campaign(self.fight)


F.forward_hooks(StepApp)  # record_step(), party_fighter(), note_control(): a place's override's super() lands


class PartyScreen(PH.PresenterScreen):
    """The party picker (fights.present.campaign.Party) as Textual draws it; its presenter's names read through it."""

    CSS = PH.stylesheet(_moved.Party({"name": "", "party": {"size": 1, "roster": []}}, []).view(), "PartyScreen")
    BINDINGS: ClassVar[list[BindingType]] = PH.screen_bindings(_moved.Party)
    PANELS = _moved.Party.PANELS
    HELP_GROUP = _moved.Party.HELP_GROUP

    def __getattr__(self, name: str) -> object:
        """A name the screen hasn't: its presenter's (`screen.options`, `screen.message`), as the native screen had."""
        presenter = self.__dict__.get("presenter")
        if presenter is None or name.startswith("_"):
            raise AttributeError(name)
        return getattr(presenter, name)


class CampaignScreen(F.ViewScreen):
    """The campaign screen (fights.present.campaign.Campaign) as Textual draws it (its stylesheet from its view)."""

    PRESENTER = _moved.Campaign
    BINDINGS: ClassVar[list[BindingType]] = PH.screen_bindings(_moved.Campaign)
    PANELS = _moved.Campaign.PANELS
    HELP_GROUP = _moved.Campaign.HELP_GROUP


class PartyApp(PH.PresenterApp):
    """The party picker, run before a new campaign's (or a world's) state exists; run() returns the picks, or None."""

    HELP_GROUP = _moved.PartyPicker.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = [PH.textual_binding(b) for b in _moved.PartyPicker.BINDINGS]
    CSS = _moved.CAMPAIGN_CSS

    def __init__(
        self, record: dict | None = None, fighters: str | Path | None = None, *, party: _moved.Party | None = None
    ) -> None:
        """The party of the campaign `record`, from its roster or the sheets of `fighters` and the creatures."""
        program = _moved.PartyPicker(record, fighters) if party is None else _moved.PartyPicker.of(party)  # type: ignore[arg-type]
        super().__init__(program)
        self.party = program.party

    @property
    def record(self) -> dict:
        """The campaign (or world) the party is for."""
        return self.party.record

    @property
    def options(self) -> list[dict]:
        """Who the party can be picked from."""
        return self.party.options

    def screen_of(self, presenter: Presenter) -> Screen:
        """The party picker's own screen class (PartyScreen)."""
        if isinstance(presenter, _moved.Party):
            return PartyScreen(presenter)
        return super().screen_of(presenter)

    def keys_screen(self, groups: list[tuple[str, list[tuple[str, str]]]]) -> Screen:
        """The fight screen's keys screen."""
        return F.KeysScreen(groups)

    def action_keys(self) -> None:
        """`?`: the keys screen, the party screen's keys first."""
        if isinstance(self.screen, F.KeysScreen):
            raise SkipAction
        super().action_keys()


class CampaignApp(PH.PresenterApp):
    """The campaign screen in Textual: the `Campaign` presenter drawn by the adapter, its slot screen `F.SlotScreen`.

    `CampaignApp(state, tiles=)` as before (or `campaign=` one the flow built); run() returns the slot screen's pick
    (scenario path, sheet paths), or None when quit.
    """

    CSS = _moved.CAMPAIGN_CSS

    def __init__(
        self,
        state: _C.CampaignState | None = None,
        *,
        tiles: str | None = None,
        campaign: _moved.Campaign | None = None,
        flow: Program | None = None,
    ) -> None:
        """The campaign screen of `state` (`tiles`: the slot screen's map tileset)."""
        self.campaign = campaign if campaign is not None else _moved.Campaign(state, tiles=tiles)  # type: ignore[arg-type]
        super().__init__(PH.OneScreen(self.campaign, flow, title=_moved.TITLE))

    @property
    def state(self) -> _C.CampaignState:
        """The campaign's state."""
        return self.campaign.state

    @property
    def tileset(self) -> dict:
        """The slot screen's map tileset."""
        return self.campaign.tileset

    @property
    def message(self) -> str:
        """The campaign screen's message line."""
        return self.campaign.message

    def screen_of(self, presenter: Presenter) -> Screen:
        """The campaign screen's own class (CampaignScreen), the slot screen as the scenario app draws it."""
        if isinstance(presenter, _Slots):
            return F.SlotScreen(presenter)
        if isinstance(presenter, _moved.Campaign):
            return CampaignScreen(presenter)
        return super().screen_of(presenter)

    def keys_screen(self, groups: list[tuple[str, list[tuple[str, str]]]]) -> Screen:
        """The fight screen's keys screen."""
        return F.KeysScreen(groups)

    def action_keys(self) -> None:
        """`?`: the keys screen."""
        if isinstance(self.screen, F.KeysScreen):
            raise SkipAction
        super().action_keys()


# ---------------------------------------------------------------------------- the loop


def app_for(presenter: Presenter, flow: Program) -> App:
    """The Textual app of a campaign flow's screen: the party, the campaign screen, a step."""
    if isinstance(presenter, _moved.StepFight):
        return StepApp(presenter=presenter)
    if isinstance(presenter, _moved.Party):
        return PartyApp(party=presenter)
    return CampaignApp(campaign=presenter, flow=flow)  # type: ignore[arg-type]


def step_app(state: _C.CampaignState, picks: list[str], args: argparse.Namespace) -> StepApp:
    """The next step set up as a scenario fight in its own folder (begun in the state), `picks` in its slots."""
    return StepApp(presenter=_moved.step_fight(state, picks, args))


def fight_app(
    m: dict,
    step: _moved.StepRun,
    head: list[str],
    args: argparse.Namespace,
    *,
    cls: type[StepApp] = StepApp,
    scenario_state: dict | None = None,
) -> StepApp:
    """A run's fight set up as a scenario fight, as a `cls` (StepApp or a subclass): fight_setup()'s arguments."""
    return cls(**_moved.fight_setup(m, head, args, scenario_state=scenario_state), step=step)


def resumed_step_app(state: _C.CampaignState, args: argparse.Namespace) -> StepApp:
    """The step in progress going on from its fight folder (fight.settings and fight.state)."""
    return StepApp(presenter=_moved.resumed_step_fight(state, args))


def resumed_app(
    folder: Path,
    step: _moved.StepRun,
    control: dict[str, str],
    args: argparse.Namespace,
    *,
    cls: type[StepApp] = StepApp,
) -> StepApp:
    """A run's fight going on from its folder: `step` what it reports to, `control` who the run's AI plays."""
    return cls(**_moved.resumed_setup(folder, step.names, control, args), step=step)


def play(state: _C.CampaignState, args: argparse.Namespace) -> int:
    """The loop: the campaign screen, then the step it hands over, then the campaign screen again, until quit."""
    PH.run_flow(_moved.CampaignFlow(state, args), app_for)
    return 0


def run_campaign(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --campaign: the file found and loaded, the party picked, the state started, then the campaign."""
    PH.run_flow(_moved.CampaignFlow.new(p, args, _moved.campaign_record(p, args)), app_for)
    return 0


def resume_campaign(p: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """main() with --resume on a campaign's folder: its campaign screen, or its step in progress."""
    return play(_moved.resume_campaign(p, args), args)
