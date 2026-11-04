"""A peaceful place in Textual: `PeaceApp`, the fight screen's app over the `PeaceFight` presenter, and the talk screen.

The peace state, walking, talk, dialogue, trade, haggling, the brawl and the calm, leaving and undo in peace are
`fights.present.world.peace.PeaceFight`'s (every name of that module re-exported here: `PEACE_HINT`, `NO_EXIT` ...).
`PeaceApp(*FightApp's arguments, step=)` draws it as a `StepApp`; its peace keys are live only in peace (the
presenter's `binding_live()`), and like the save keys they step aside while a dialog is up. `TalkScreen` is the
`Talk` presenter's screen.
"""

from __future__ import annotations

from typing import ClassVar

from textual.actions import SkipAction
from textual.binding import Binding, BindingType

from fights import fight as F
from fights.present import keys as KY
from fights.present.world import peace as _moved
from fights.present.world.peace import PEACE_ACTIONS, PEACE_GROUP, PeaceFight, Talk
from fights.ui import presenter_host as PH
from fights.ui.fight import campaign as FC
from fights.ui.fight import saves as FSV

globals().update({k: v for k, v in vars(_moved).items() if not k.startswith("__")})


class TalkScreen(F.ViewModal):
    """The talk screen (Talk) as Textual draws it."""

    PRESENTER = Talk
    HELP_GROUP = Talk.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = PH.screen_bindings(Talk)


F.DRAWN[Talk] = TalkScreen


class PeaceApp(FSV.FightSaves, FC.StepApp):
    """The fight screen for a peaceful place of a world (PeaceFight drawn by the adapter)."""

    PRESENTER = PeaceFight
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding(
            "F", "pick_fight", "Pick a fight", tooltip="In peace: the whole action list; an attack starts the fight"
        ),
        Binding(
            "L",
            "leave_place",
            "Leave",
            tooltip="In peace, a party fighter on an exit: the party leaves the place",
            priority=True,
        ),
        Binding("y", "talk", "Talk", tooltip="In peace: talk to the one next to the fighter with something to say"),
        Binding("T", "trade", "Trade", tooltip="In peace: trade with a companion or a non-hostile someone next to you"),
        Binding("Y", "next_party", "Next party fighter", show=False),
        Binding("F", "focus_pane('side')", "Fighters (in a fight)", show=False),  # F's own key outside peace
        Binding("T", "pick_target", "Choose the target from a list (in a fight)", show=False),  # T outside peace
        Binding("enter", "campaign", "Back to the map", show=False, priority=True),
        *FSV.SAVE_BINDINGS,
    ]
    HELP_GROUP = PEACE_GROUP
    CSS = F.FightApp.CSS

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        """The peace keys only in peace (the presenter's binding_live())."""
        if action in PEACE_ACTIONS:
            return self.fight.binding_live(action)
        return super().check_action(action, parameters)

    def peace_action(self, name: str) -> None:
        """A peace key: stepping aside under a dialog (a save's name takes its L) or where the presenter does."""
        if self.dialog_open():
            raise SkipAction
        try:
            getattr(type(self.fight), f"action_{name}")(self.fight)
        except KY.Skip:
            raise SkipAction from None
        self.redrawn()

    def action_pick_fight(self) -> None:
        """`F` in peace: the whole action list (PeaceFight's)."""
        self.peace_action("pick_fight")

    def action_leave_place(self) -> None:
        """`L` in peace: the party leaves by an exit (PeaceFight's)."""
        self.peace_action("leave_place")

    def action_talk(self) -> None:
        """`y` in peace: talk (PeaceFight's)."""
        self.peace_action("talk")

    def action_trade(self) -> None:
        """`T` in peace: trade (PeaceFight's)."""
        self.peace_action("trade")

    def action_next_party(self) -> None:
        """`Y`: the next party fighter (PeaceFight's)."""
        self.peace_action("next_party")

    def action_keys(self) -> None:
        """`?`: the keys screen, the peaceful place's keys after General, the save keys after them."""
        if isinstance(self.screen, F.KeysScreen):
            raise SkipAction
        own = self.screen if self.dialog_open() and getattr(self.screen, "HELP_GROUP", None) else None
        groups = F.key_rows(self, own)
        at = next((i + 1 for i, (name, _) in enumerate(groups) if name == "General"), 0)
        groups.insert(at, (PEACE_GROUP, F.binding_rows(self, type(self).BINDINGS[: _moved.PEACE_KEYS])))
        self.push_screen(F.KeysScreen(FSV.with_saves(self, groups)))
