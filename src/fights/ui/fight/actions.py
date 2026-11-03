"""The fight screen's turn panel widget (#turn); its logic is `fights.present.fight.turn`, re-exported here.

TurnBox composes the target, object and compel Selectors, the action list and the Act / Dry run buttons, and hands
their events to the fight's TurnPanel (`app.actions`), which judges the actions and draws the lists and details.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.containers import Horizontal, Vertical
from textual.widgets import Button, OptionList
from textual.widgets.option_list import Option

from fights.present.fight import turn as _moved
from fights.ui.widgets import Selector  # re-exported: F.Selector (moved to ui/widgets.py)

globals().update({k: v for k, v in vars(_moved).items() if not k.startswith("__")})  # the old names, privates too

if TYPE_CHECKING:
    from textual.app import ComposeResult

    from fights.fight import FightApp
    from fights.present import kit as K


class ActionList(OptionList):
    """The action list (#actions): its options set from the kit's (TurnPanel.rebuild_actions())."""

    def set_options(self, options: list[K.Option]) -> None:
        """The list's options, replaced by `options`."""
        self.clear_options()
        self.add_options([Option(o.label, id=o.id or None, disabled=o.disabled) for o in options])


class TurnBox(Vertical):
    """The turn panel (#turn): the target, the actions, the object and compel choices, Act and Dry run."""

    def __init__(self, fight: FightApp, **kw: object) -> None:
        """The panel of `fight` (its TurnPanel answers the panel's events)."""
        super().__init__(**kw)
        self.fight = fight

    def compose(self) -> ComposeResult:
        """The target, the actions, the object and compel choices, the buttons."""
        yield Selector("Target", "t", id="targets")
        yield ActionList(id="actions")
        yield Selector("Object", "o", id="pool")
        yield Selector("Compel", "c", id="compel")
        with Horizontal(id="controls"):
            yield Button("Act x", id="act", variant="success")
            yield Button("Dry run d", id="dry", variant="primary")

    def on_option_list_option_highlighted(self, ev: OptionList.OptionHighlighted) -> None:
        """A row highlighted in the action list (a highlight queued before the list was rebuilt is dropped)."""
        if ev.option is None or ev.option is not ev.option_list.highlighted_option:
            return  # queued before the list was rebuilt (a new turn, an AI pick): it would undo the new selection
        if ev.option_list.id == "actions":
            self.fight.actions.highlighted(ev.option.id)

    def on_option_list_option_selected(self, ev: OptionList.OptionSelected) -> None:
        """Enter on an action: on to the object or compel choice when it needs one."""
        if ev.option_list.id == "actions":
            self.fight.actions.selected()

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """The Act or Dry run button: act, or a dry run."""
        self.fight.actions.pressed(ev.button.id or "")
