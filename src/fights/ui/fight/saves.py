"""Save games in Textual: the save keys of a chronicle's fight apps and the save dialogs drawn by the adapter.

The save keys' logic, the Load screen, the save-as name and the question are presenters (`fights.present.saves`:
`SaveKeys`, `LoadSaves`, `NameSave`, `Sure`); here they are drawn: `LoadScreen(folder, refusal)`, `NameScreen()` and
`SureScreen(question)` are their screens (`F.ViewModal`, registered in `F.DRAWN`), `SAVE_BINDINGS` the save keys as
Textual's bindings. `FightSaves` is the save keys of a chronicle's place on the fight screen (a place's fight, a
peaceful place), its `save_say()` writing to the fight's log.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from textual.actions import SkipAction
from textual.screen import ModalScreen

from fights import fight as F
from fights.present import saves as PS
from fights.present.saves import LOAD, LOADED, SAVES_GROUP, LoadSaves, NameSave, Sure, load_command, save_row
from fights.ui import presenter_host as PH

if TYPE_CHECKING:
    from textual.app import App
    from textual.binding import BindingType

__all__ = ["LOAD", "LOADED", "SAVES_GROUP", "load_command", "save_row"]

SAVE_BINDINGS: list[BindingType] = [PH.textual_binding(b) for b in PS.SAVE_BINDINGS]


class SureScreen(F.ViewModal):
    """A yes-or-no question (Sure) as Textual draws it: `y` answers yes, `n` or Esc no."""

    PRESENTER = Sure
    HELP_GROUP = Sure.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = PH.screen_bindings(Sure)


class NameScreen(F.ViewModal):
    """A named save's name (NameSave) as Textual draws it: Enter saves under it, Esc saves nothing."""

    PRESENTER = NameSave
    HELP_GROUP = NameSave.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = PH.screen_bindings(NameSave)


class LoadScreen(F.ViewModal):
    """A chronicle's saves (LoadSaves) as Textual draws it: `LoadScreen(folder, refusal)`."""

    PRESENTER = LoadSaves
    HELP_GROUP = LoadSaves.HELP_GROUP
    BINDINGS: ClassVar[list[BindingType]] = PH.screen_bindings(LoadSaves)


F.DRAWN.update({Sure: SureScreen, NameSave: NameScreen, LoadSaves: LoadScreen})


def with_saves(app: App, groups: list[tuple[str, list[tuple[str, str]]]]) -> list[tuple[str, list[tuple[str, str]]]]:
    """The keys screen's groups with the save keys' group after General."""
    at = next((i + 1 for i, (name, _) in enumerate(groups) if name == "General"), 0)
    return [*groups[:at], (SAVES_GROUP, F.binding_rows(app, SAVE_BINDINGS)), *groups[at:]]


class FightSaves:
    """The save keys of a chronicle's place in Textual (a place's fight, a peaceful place): the presenter's actions
    (`PlaceFight`'s SaveKeys), stepping aside while a dialog is up (its own keys: a save's name takes F5 as text).
    """  # noqa: D205  the summary is one sentence over two lines

    def saves_action(self, name: str) -> None:
        """The presenter's save action `name`, unless a dialog is up (SkipAction)."""
        if self.dialog_open():  # type: ignore[attr-defined]
            raise SkipAction
        getattr(type(self.fight), f"action_{name}")(self.fight)  # type: ignore[attr-defined]
        self.redrawn()  # type: ignore[attr-defined]

    def action_quick_save(self) -> None:
        """F5: the quick-save slot overwritten."""
        self.saves_action("quick_save")

    def action_save_as(self) -> None:
        """ctrl+s: a name asked, then a named save."""
        self.saves_action("save_as")

    def action_quick_load(self) -> None:
        """F9: the quick-save loaded."""
        self.saves_action("quick_load")

    def action_load_screen(self) -> None:
        """ctrl+l: the Load screen; the save picked there loaded."""
        self.saves_action("load_screen")

    def action_keys(self) -> None:
        """`?`: the fight screen's keys screen, with the save keys after General."""
        if isinstance(self.screen, F.KeysScreen):  # type: ignore[attr-defined]
            raise SkipAction
        screen = self.screen  # type: ignore[attr-defined]
        own = screen if isinstance(screen, ModalScreen) and getattr(screen, "HELP_GROUP", None) else None
        self.push_screen(F.KeysScreen(with_saves(self, F.key_rows(self, own))))  # type: ignore[attr-defined]
