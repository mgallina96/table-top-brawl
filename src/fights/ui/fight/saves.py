"""Save games in Textual: the save keys of a chronicle's fight apps and the save dialogs drawn by the adapter.

The save keys' logic, the Load screen, the save-as name and the question are presenters (`fights.present.saves`:
`SaveKeys`, `LoadSaves`, `NameSave`, `Sure`); here they are drawn: `LoadScreen(folder, refusal)`, `NameScreen()` and
`SureScreen(question)` are their screens (`F.ViewModal`, registered in `F.DRAWN`), `SAVE_BINDINGS` the save keys as
Textual's bindings. `FightSaves` is the save keys of a chronicle's place on the fight screen (a place's fight, a
peaceful place), its `save_say()` writing to the fight's log.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual.actions import SkipAction
from textual.screen import ModalScreen

from fights import fight as F
from fights.engine import saves as SV
from fights.present import saves as PS
from fights.present.saves import LOAD, LOADED, SAVES_GROUP, LoadSaves, NameSave, Sure, load_command, save_row
from fights.ui import presenter_host as PH

if TYPE_CHECKING:
    from pathlib import Path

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
    """The save keys of a chronicle's place (a place's fight, a peaceful place): the hooks of a StepApp of the world."""

    def save_folder(self) -> Path:
        """The chronicle's folder (the place's step reports to it)."""
        return self.step.chron.folder  # type: ignore[attr-defined]  # the host is a StepApp with a PlaceStep

    def save_world(self) -> dict | None:
        """The chronicle's world."""
        return self.step.chron.world  # type: ignore[attr-defined]

    def save_say(self, text: str) -> None:
        """A line in the fight's log pane (not its log file: saving writes nothing to the story)."""
        self.part("log").write(Text(text, style="bold yellow"))  # type: ignore[attr-defined]  # the presenter's log

    def before_save(self) -> None:
        """The fight's settings (its round, its turn) written first, so the save holds the fight as it is."""
        self.save_settings()  # type: ignore[attr-defined]

    def load_refusal(self) -> str | None:
        """Why the players can't load now (the DM is at the table), or None."""
        return SV.load_refusal(self.save_folder())

    def load_save(self, sid: str) -> None:
        """Load the save `sid`: the screen ends with (LOAD, sid) and the play loop loads it."""
        self.exit((LOAD, sid))  # type: ignore[attr-defined]  # the host is an App

    def save_now(self, kind: str, name: str | None = None) -> dict:
        """Save the chronicle as a save of `kind` (`name`: a named save's) and say so; the save's meta."""
        self.before_save()
        meta = SV.save(self.save_folder(), kind, name, world=self.save_world())
        self.save_say(SV.saved_words(meta))
        return meta

    def dialog_up(self) -> None:
        """A screen over the fight (a dialog, the Load screen) has the keys: SkipAction."""
        if self.dialog_open():  # type: ignore[attr-defined]
            raise SkipAction

    def action_quick_save(self) -> None:
        """F5: the quick-save slot overwritten."""
        self.dialog_up()
        self.save_now(SV.QUICK)

    def action_save_as(self) -> None:
        """ctrl+s: a name asked, then a named save."""
        self.dialog_up()
        self.push_screen(NameScreen(), lambda name: self.save_now(SV.NAMED, name) if name else None)  # type: ignore[attr-defined]

    def action_quick_load(self) -> None:
        """F9: the quick-save loaded ("no quick-save yet" without one; refused while a DM is at the table)."""
        self.dialog_up()
        if (why := self.load_refusal()) is not None:
            self.save_say(why)
            return
        if SV.find(self.save_folder(), SV.QUICK_ID) is None:
            self.save_say(SV.NO_QUICK)
            return
        self.load_save(SV.QUICK_ID)

    def action_load_screen(self) -> None:
        """ctrl+l: the Load screen; the save picked there loaded."""
        self.dialog_up()
        screen = LoadScreen(self.save_folder(), self.load_refusal)
        self.push_screen(screen, lambda sid: self.load_save(sid) if sid else None)  # type: ignore[attr-defined]

    def action_keys(self) -> None:
        """`?`: the fight screen's keys screen, with the save keys after General."""
        if isinstance(self.screen, F.KeysScreen):  # type: ignore[attr-defined]
            raise SkipAction
        screen = self.screen  # type: ignore[attr-defined]
        own = screen if isinstance(screen, ModalScreen) and getattr(screen, "HELP_GROUP", None) else None
        self.push_screen(F.KeysScreen(with_saves(self, F.key_rows(self, own))))  # type: ignore[attr-defined]
