"""A chronicle's Load screen and the yes-or-no question, as presenters (the start menu's `l` opens them).

`LoadSaves` lists a chronicle's saves (SV.list_saves()): Enter asks and pops with the save's id (the caller loads
it), `d` asks and deletes a named save, Esc pops with None; `refusal` says why loading is refused now (the DM is at
the table). `Sure` asks a question: `y` pops with True, `n` or Esc with False. `NameSave` asks a named save's name; `SaveKeys` is the save
keys' mixin of the world screen and a chronicle's places (F5, F9, ctrl+s, ctrl+l: `SAVE_BINDINGS`).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import saves as SV
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.presenter import Presenter

if TYPE_CHECKING:
    from collections.abc import Callable

    from fights.present.presenter import Context

DIALOG = {"align": "center middle"}  # a dialog's screen: its box in the middle
LOAD_BOX = {
    "width": "100",
    "height": "auto",
    "max-height": "90%",
    "border": "round $warning",
    "background": "$surface",
    "padding": "0 1",
}
SURE_BOX = {"width": "70", "height": "auto", "border": "round $warning", "background": "$surface", "padding": "0 1"}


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


class Sure(Presenter):
    """A yes-or-no question: `y` answers yes, `n` or Esc no."""

    HELP_GROUP = "Question"
    MODAL = True
    BINDINGS = (
        KY.Binding("y", "answer(True)", "Yes"),
        KY.Binding("n", "answer(False)", "No"),
        KY.Binding("escape", "answer(False)", "No"),
    )

    def __init__(self, question: str) -> None:
        """The question asked."""
        super().__init__()
        self.question = question

    def view(self) -> K.Root:
        """The question and its keys in a box."""
        box = K.Column(
            K.Static(Text(self.question, style="bold"), id="surequestion"),
            K.Static(Text("y: yes   n: no", style="dim"), id="surekeys"),
            id="surebox",
            style=SURE_BOX,
        )
        return K.Root(box, style=DIALOG)

    def action_answer(self, yes: bool) -> None:  # noqa: FBT001  a binding's argument
        """The answer."""
        if self.ctx is not None:
            self.ctx.pop(yes)


class LoadSaves(Presenter):
    """A chronicle's saves; see the module's docstring."""

    HELP_GROUP = "Load"
    MODAL = True
    BINDINGS = (
        KY.Binding("enter", "load", "Load it"),
        KY.Binding("d", "delete", "Delete a named save"),
        KY.Binding("escape", "back", "Back"),
    )
    LIST = "loadlist"

    def __init__(self, folder: str | Path, refusal: Callable[[], str | None] | None = None) -> None:
        """The Load screen of the chronicle in `folder`."""
        super().__init__()
        self.folder = Path(folder)
        self.refusal = refusal or (lambda: None)
        self.saves: list[dict] = []
        self.focused = self.LIST
        self.show()

    def show(self) -> None:
        """The list from the saves folder ("no saves yet" when there is none), the highlight kept where it can be."""
        self.saves = SV.list_saves(self.folder)
        keep = self.highlighted.get(self.LIST) or 0
        self.highlighted[self.LIST] = min(keep, len(self.saves) - 1) if self.saves else None
        if not self.saves:
            self.say(SV.NO_SAVES)

    def view(self) -> K.Root:
        """The list and the message line in a box titled Load."""
        options = tuple(K.Option(m["id"], save_row(m)) for m in self.saves)
        box = K.Pane(
            title="Load",
            body=(
                K.OptionList(
                    id=self.LIST,
                    options=options,
                    highlighted=self.highlighted.get(self.LIST),
                    style={"height": "auto", "max-height": "24"},
                ),
                K.Static(self.message, id="loadmsg", style={"height": "1", "color": "$warning"}),
            ),
            id="loadbox",
            classes="",
            style=LOAD_BOX,
        )
        return K.Root(box, style=DIALOG)

    def current(self) -> dict | None:
        """The highlighted save."""
        h = self.highlighted.get(self.LIST)
        return self.saves[h] if h is not None and 0 <= h < len(self.saves) else None

    def on_selected(self, event: EV.Selected) -> None:
        """A click (or Enter through the list): load it."""
        if event.target == self.LIST:
            self.action_load()

    def action_load(self) -> None:
        """Enter: "Load <row>?", then pop with the save's id."""
        meta = self.current()
        if meta is None or self.ctx is None:
            return
        if (why := self.refusal()) is not None:
            self.say(why)
            return
        question = f"Load {SV.label(meta)} ({SV.half_words(meta)})? Progress since will be in the backup."

        def answered(yes: object) -> None:
            if yes and self.ctx is not None:
                self.ctx.pop(meta["id"])

        self.ctx.push(Sure(question), answered)

    def action_delete(self) -> None:
        """`d`: a named save deleted, once asked (the others can't be: nothing happens)."""
        meta = self.current()
        if meta is None or meta.get("kind") != SV.NAMED or self.ctx is None:
            return

        def answered(yes: object) -> None:
            if yes and SV.delete(self.folder, meta["id"]):
                self.say(f"Deleted: {SV.label(meta)}.")
                self.show()

        self.ctx.push(Sure(f"Delete {SV.label(meta)}?"), answered)

    def action_back(self) -> None:
        """Esc: nothing loaded."""
        if self.ctx is not None:
            self.ctx.pop(None)


# ---------------------------------------------------------------------------- the save keys (web-world)

LOAD = "load"  # what a screen of the play loop ends with to load a save: (LOAD, save id)
LOADED = "loaded"  # what the world screen ends with when a save loaded elsewhere put the party in a place
SAVES_GROUP = "Saves"  # the keys screen's group of the save keys
SAVE_BINDINGS: tuple[KY.Binding, ...] = (
    KY.Binding("f5", "quick_save", "Quick-save", show=False),
    KY.Binding("f9", "quick_load", "Quick-load", show=False),
    KY.Binding("ctrl+s", "save_as", "Save as (a name)", show=False),
    KY.Binding("ctrl+l", "load_screen", "Load a save", show=False),
)


def load_command(result: object) -> str | None:
    """The save id when a screen of the play loop ended with (LOAD, id), else None."""
    if isinstance(result, tuple) and len(result) == 2 and result[0] == LOAD:  # noqa: PLR2004  (LOAD, id)
        return str(result[1])
    return None


def with_saves(
    groups: list[tuple[str, list[tuple[str, str]]]], display: Callable[[KY.Binding], str] = KY.key_display
) -> list[tuple[str, list[tuple[str, str]]]]:
    """The keys screen's groups with the save keys' group after General (else first)."""
    at = next((i + 1 for i, (name, _) in enumerate(groups) if name == "General"), 0)
    return [*groups[:at], (SAVES_GROUP, KY.binding_rows(SAVE_BINDINGS, display)), *groups[at:]]


class NameSave(Presenter):
    """A named save's name: Enter saves under it (pops with the name), Esc saves nothing (None)."""

    HELP_GROUP = "Save as"
    MODAL = True
    BINDINGS = (KY.Binding("escape", "cancel", "Save nothing"),)
    FIELD = "savename"

    def __init__(self) -> None:
        """The field, empty and focused."""
        super().__init__()
        self.focused = self.FIELD

    def view(self) -> K.Root:
        """The heading and the name field in a box."""
        box = K.Column(
            K.Static(Text("Save as: a name for this save", style="bold"), id="nameheading"),
            K.Input(value=self.values.get(self.FIELD, ""), placeholder="before the docks", id=self.FIELD),
            id="namebox",
            style=SURE_BOX,
        )
        return K.Root(box, style=DIALOG)

    def on_submitted(self, event: EV.Submitted) -> None:
        """Enter: the name (an empty one saves nothing)."""
        if self.ctx is not None:
            self.ctx.pop(event.value.strip() or None)

    def leave_field(self) -> None:
        """Esc in the field: nothing saved (Textual's field doesn't take Esc: the screen's binding does)."""
        self.action_cancel()

    def action_cancel(self) -> None:
        """Esc: nothing saved."""
        if self.ctx is not None:
            self.ctx.pop(None)


class SaveKeys:
    """The save keys of a chronicle's presenter (SAVE_BINDINGS in its BINDINGS); the presenter gives the hooks."""

    ctx: Context | None

    def save_folder(self) -> Path:
        """The chronicle's folder."""
        raise NotImplementedError

    def save_world(self) -> dict | None:
        """The chronicle's world (the names of its maps in a save's meta)."""
        return None

    def save_say(self, text: str) -> None:
        """A line where the screen says things."""
        raise NotImplementedError

    def before_save(self) -> None:
        """What the screen writes before its chronicle is copied (a fight: its settings)."""

    def load_refusal(self) -> str | None:
        """Why the players can't load now (the DM is at the table), or None."""
        return SV.load_refusal(self.save_folder())

    def load_save(self, sid: str) -> None:
        """Load the save `sid`: by default the screen ends with (LOAD, sid) and the play loop loads it."""
        if self.ctx is not None:
            self.ctx.exit((LOAD, sid))

    def save_now(self, kind: str, name: str | None = None) -> dict:
        """Save the chronicle as a save of `kind` (`name`: a named save's) and say so; the save's meta."""
        self.before_save()
        meta = SV.save(self.save_folder(), kind, name, world=self.save_world())
        self.save_say(SV.saved_words(meta))
        return meta

    def action_quick_save(self) -> None:
        """F5: the quick-save slot overwritten."""
        self.save_now(SV.QUICK)

    def action_save_as(self) -> None:
        """ctrl+s: a name asked, then a named save."""
        if self.ctx is not None:
            self.ctx.push(NameSave(), lambda name: self.save_now(SV.NAMED, str(name)) if name else None)

    def action_quick_load(self) -> None:
        """F9: the quick-save loaded ("no quick-save yet" without one; refused while a DM is at the table)."""
        if (why := self.load_refusal()) is not None:
            self.save_say(why)
            return
        if SV.find(self.save_folder(), SV.QUICK_ID) is None:
            self.save_say(SV.NO_QUICK)
            return
        self.load_save(SV.QUICK_ID)

    def action_load_screen(self) -> None:
        """ctrl+l: the Load screen; the save picked there loaded."""
        if self.ctx is not None:
            screen = LoadSaves(self.save_folder(), self.load_refusal)
            self.ctx.push(screen, lambda sid: self.load_save(str(sid)) if sid else None)
