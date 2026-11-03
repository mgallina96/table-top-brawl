"""Save games on the fight screen: the keys of a chronicle's screens and the Load screen (the `save-games` change).

`SaveKeys` is mixed into the world screen and a chronicle's place screens (a place's fight, a peaceful place): `F5`
quick-saves, `F9` quick-loads, `ctrl+s` asks for a name and saves, `ctrl+l` opens the Load screen (`LoadScreen`, also
opened from the start menu's Resume list). The host says where its lines go (`save_say()`), whether the players may
load now (`load_refusal()`) and what loading does (`load_save()`: a screen of the play loop ends with ("load", id),
and the loop rewinds the chronicle and opens what the save holds). The saves themselves are engine/saves.py's.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual.actions import SkipAction
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, RichLog, Static
from textual.widgets.option_list import Option

from fights import fight as F
from fights.engine import saves as SV

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.app import App, ComposeResult

LOAD = "load"  # what a screen of the play loop ends with to load a save: (LOAD, save id)
LOADED = "loaded"  # what the world screen ends with when a save loaded elsewhere put the party in a place
SAVES_GROUP = "Saves"  # the keys screen's group of the save keys
SAVE_BINDINGS: list[BindingType] = [
    Binding("f5", "quick_save", "Quick-save", show=False),
    Binding("f9", "quick_load", "Quick-load", show=False),
    Binding("ctrl+s", "save_as", "Save as (a name)", show=False),
    Binding("ctrl+l", "load_screen", "Load a save", show=False),
]
SAVES_CSS = """
LoadScreen, SureScreen, NameScreen { align: center middle; }
#loadbox { width: 100; height: auto; max-height: 90%; border: round $warning; background: $surface; padding: 0 1; }
#loadlist { height: auto; max-height: 24; }
#loadmsg { height: 1; color: $warning; }
#surebox, #namebox { width: 70; height: auto; border: round $warning; background: $surface; padding: 0 1; }
"""


def load_command(result: object) -> str | None:
    """The save id when a screen of the play loop ended with (LOAD, id), else None."""
    if isinstance(result, tuple) and len(result) == 2 and result[0] == LOAD:  # noqa: PLR2004  (LOAD, id)
        return str(result[1])
    return None


def save_row(meta: dict) -> Text:
    """One save on the Load screen: its name, its day and half, where, the party, when it was made."""
    out = Text(SV.label(meta), style="bold")
    out.append(f"  ·  {SV.half_words(meta)}", "cyan")
    if where := SV.where_words(meta):
        out.append(f"  ·  {where}")
    out.append(f"\n   {SV.party_words(meta)}", "dim")
    if made := SV.made_words(meta):
        out.append(f"  ·  {made}", "dim")
    return out


class SureScreen(ModalScreen[bool]):
    """A yes-or-no question: `y` answers yes, `n` or Esc no."""

    HELP_GROUP = "Question"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("y", "answer(True)", "Yes"),
        Binding("n", "answer(False)", "No"),
        Binding("escape", "answer(False)", "No"),
    ]
    CSS = SAVES_CSS

    def __init__(self, question: str) -> None:
        """The question asked."""
        super().__init__()
        self.question = question

    def compose(self) -> ComposeResult:
        """The question and its keys."""
        with Vertical(id="surebox"):
            yield Static(Text(self.question, style="bold"))
            yield Static(Text("y: yes   n: no", style="dim"))

    def action_answer(self, yes: bool) -> None:  # noqa: FBT001  a binding's argument
        """The answer."""
        self.dismiss(yes)


class NameScreen(ModalScreen[str | None]):
    """A named save's name: Enter saves under it, Esc saves nothing."""

    HELP_GROUP = "Save as"
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "cancel", "Save nothing")]
    CSS = SAVES_CSS

    def compose(self) -> ComposeResult:
        """The heading and the name field."""
        with Vertical(id="namebox"):
            yield Static(Text("Save as: a name for this save", style="bold"))
            yield Input(placeholder="before the docks", id="savename")

    def on_mount(self) -> None:
        """The field focused."""
        self.query_one("#savename", Input).focus()

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        """Enter: the name (an empty one saves nothing)."""
        self.dismiss(ev.value.strip() or None)

    def action_cancel(self) -> None:
        """Esc: nothing saved."""
        self.dismiss(None)


class LoadScreen(ModalScreen[str | None]):
    """A chronicle's saves (SV.list_saves()): Enter asks and loads, `d` asks and deletes a named save, Esc goes back.

    Dismissed with the id of the save to load (the caller loads it), or None. `refusal`: why loading is refused now
    (the DM is at the table), asked when Enter is pressed.
    """

    HELP_GROUP = "Load"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("enter", "load", "Load it"),
        Binding("d", "delete", "Delete a named save"),
        Binding("escape", "back", "Back"),
    ]
    CSS = SAVES_CSS

    def __init__(self, folder: str | Path, refusal: Callable[[], str | None] | None = None) -> None:
        """The Load screen of the chronicle in `folder`."""
        super().__init__()
        self.folder = Path(folder)
        self.refusal = refusal or (lambda: None)
        self.saves: list[dict] = []
        self.message = ""

    def compose(self) -> ComposeResult:
        """The list and the message line."""
        with Vertical(id="loadbox") as box:
            box.border_title = "Load"
            yield OptionList(id="loadlist")
            yield Static("", id="loadmsg")

    def on_mount(self) -> None:
        """The saves listed, the list focused."""
        self.show()
        self.query_one("#loadlist", OptionList).focus()

    def show(self) -> None:
        """The list from the saves folder ("no saves yet" when there is none)."""
        self.saves = SV.list_saves(self.folder)
        ol = self.query_one("#loadlist", OptionList)
        keep = ol.highlighted or 0
        ol.clear_options()
        ol.add_options([Option(save_row(m), id=m["id"]) for m in self.saves])
        if self.saves:
            ol.highlighted = min(keep, len(self.saves) - 1)
        else:
            self.say(SV.NO_SAVES)

    def say(self, text: str) -> None:
        """The message line."""
        self.message = text
        self.query_one("#loadmsg", Static).update(text)

    def current(self) -> dict | None:
        """The highlighted save."""
        ol = self.query_one("#loadlist", OptionList)
        if ol.highlighted is None or not self.saves:
            return None
        return self.saves[ol.highlighted]

    def on_option_list_option_selected(self, _ev: OptionList.OptionSelected) -> None:
        """A click (or Enter through the list): load it."""
        self.action_load()

    def action_load(self) -> None:
        """Enter: "Load <row>?", then the save's id to the caller."""
        meta = self.current()
        if meta is None:
            return
        if (why := self.refusal()) is not None:
            self.say(why)
            return
        question = f"Load {SV.label(meta)} ({SV.half_words(meta)})? Progress since will be in the backup."

        def answered(yes: bool | None) -> None:  # noqa: FBT001  a screen's result, handed over positionally
            if yes:
                self.dismiss(meta["id"])  # not returned: the callback's caller would await it from SureScreen's handler

        self.app.push_screen(SureScreen(question), answered)

    def action_delete(self) -> None:
        """`d`: a named save deleted, once asked (the others can't be: nothing happens)."""
        meta = self.current()
        if meta is None or meta.get("kind") != SV.NAMED:
            return

        def answered(yes: bool | None) -> None:  # noqa: FBT001  a screen's result, handed over positionally
            if yes and SV.delete(self.folder, meta["id"]):
                self.say(f"Deleted: {SV.label(meta)}.")
                self.show()

        self.app.push_screen(SureScreen(f"Delete {SV.label(meta)}?"), answered)

    def action_back(self) -> None:
        """Esc: nothing loaded."""
        self.dismiss(None)


class SaveKeys:
    """The save keys of a chronicle's screen (SAVE_BINDINGS in the host's BINDINGS): the host gives the hooks below."""

    def save_folder(self) -> Path:
        """The chronicle's folder."""
        raise NotImplementedError

    def save_world(self) -> dict | None:
        """The chronicle's world (the names of its maps in a save's meta)."""
        return None

    def save_say(self, text: str) -> None:
        """A line in the screen's log."""
        raise NotImplementedError

    def before_save(self) -> None:
        """What the screen writes before its chronicle is copied (a fight: its settings)."""

    def load_refusal(self) -> str | None:
        """Why the players can't load now (the DM is at the table), or None."""
        return SV.load_refusal(self.save_folder())

    def load_save(self, sid: str) -> None:
        """Load the save `sid`: by default the screen ends with (LOAD, sid) and the play loop loads it."""
        self.exit((LOAD, sid))  # type: ignore[attr-defined]  # the host is an App

    def save_now(self, kind: str, name: str | None = None) -> dict:
        """Save the chronicle as a save of `kind` (`name`: a named save's) and say so; the save's meta."""
        self.before_save()
        meta = SV.save(self.save_folder(), kind, name, world=self.save_world())
        self.save_say(SV.saved_words(meta))
        return meta

    def dialog_up(self) -> None:
        """A screen over the host (a dialog, the Load screen, the slot screen) has the keys: SkipAction."""
        if len(self.screen_stack) > 1:  # type: ignore[attr-defined]  # the host is an App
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


def with_saves(app: App, groups: list[tuple[str, list[tuple[str, str]]]]) -> list[tuple[str, list[tuple[str, str]]]]:
    """The keys screen's groups with the save keys' group after General."""
    at = next((i + 1 for i, (name, _) in enumerate(groups) if name == "General"), 0)
    return [*groups[:at], (SAVES_GROUP, F.binding_rows(app, SAVE_BINDINGS)), *groups[at:]]


class FightSaves(SaveKeys):
    """The save keys of a chronicle's place (a place's fight, a peaceful place): the hooks of a StepApp of the world."""

    def save_folder(self) -> Path:
        """The chronicle's folder (the place's step reports to it)."""
        return self.step.chron.folder  # type: ignore[attr-defined]  # the host is a StepApp with a PlaceStep

    def save_world(self) -> dict | None:
        """The chronicle's world."""
        return self.step.chron.world  # type: ignore[attr-defined]

    def save_say(self, text: str) -> None:
        """A line in the fight's log pane (not its log file: saving writes nothing to the story)."""
        self.query_one("#log", RichLog).write(Text(text, style="bold yellow"))  # type: ignore[attr-defined]

    def before_save(self) -> None:
        """The fight's settings (its round, its turn) written first, so the save holds the fight as it is."""
        self.save_settings()  # type: ignore[attr-defined]

    def action_keys(self) -> None:
        """`?`: the fight screen's keys screen, with the save keys after General."""
        if isinstance(self.screen, F.KeysScreen):  # type: ignore[attr-defined]
            raise SkipAction
        screen = self.screen  # type: ignore[attr-defined]
        own = screen if isinstance(screen, ModalScreen) and getattr(screen, "HELP_GROUP", None) else None
        self.push_screen(F.KeysScreen(with_saves(self, F.key_rows(self, own))))  # type: ignore[attr-defined]
