"""What an area of the editor presenter answers (`web-editor-scenarios`): the base the map side's forms share.

An area is one record kind's form (the map's `MapArea`, the scenario's `ScenarioArea`, the tournament's, the
campaign's, the world's) as a part of `EditorPresenter`: it builds the Form tab's subtree under `form-<kind>` with
the widget ids the Textual form had, and answers the events of the components it `owns()`. `FormArea` gives every
hook a default that does nothing, so an area writes only the ones it uses. Its keys' actions are `<PREFIX><name>`
(the tournament's `tn_`, the campaign's `cp_`, the world's `wd_`): the presenter runs `action_<name>` on the area.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from rich.text import Text

    from fights.present import events as EV
    from fights.present import kit as K
    from fights.present.editor.model import EditorModel
    from fights.present.editor.presenter import EditorPresenter


class FormArea:
    """A record kind's form on the editor presenter: the defaults of every hook (see the module's docstring)."""

    KIND = ""  # the model's mode while the form is up (and the kind New, Copy and Delete name)
    PREFIX = ""  # its actions' prefix (`tn_`): the presenter runs `action_<rest>` here
    IDS: ClassVar[frozenset[str]] = frozenset()  # the components it answers (beside those under ID_PREFIXES)
    ID_PREFIXES: ClassVar[tuple[str, ...]] = ()  # ... and every component whose id starts with one of these

    def __init__(self, ed: EditorPresenter) -> None:
        """The area of `ed`."""
        self.ed = ed

    @property
    def model(self) -> EditorModel:
        """The editor's model."""
        return self.ed.model

    @property
    def doc(self) -> object | None:
        """The open record of the area's kind (None unless its form is up)."""
        m = self.model
        return getattr(m, self.KIND, None) if m.mode == self.KIND else None

    def owns(self, cid: str) -> bool:
        """Whether component `cid` is the form's."""
        return cid in self.IDS or (bool(self.ID_PREFIXES) and cid.startswith(self.ID_PREFIXES))

    # ------------------------------------------------------------------ the hooks (nothing by default)

    def open(self, doc: object) -> None:
        """Edit `doc` in the form."""
        raise NotImplementedError

    def view(self) -> K.Component:
        """The form, from the open record."""
        raise NotImplementedError

    def changed(self) -> None:
        """The open record's checks and summary in the right column."""

    def apply_json(self) -> None:
        """Apply the JSON tab to the open record."""

    def help_of(self, cid: str) -> Text | None:
        """The help line for component `cid`, else None (the presenter's own)."""
        del cid
        return None

    def on_changed(self, cid: str, value: object) -> None:
        """A field typed or picked."""

    def on_toggled(self, cid: str, on: bool) -> None:  # noqa: FBT001  the tick's state
        """A tick box."""

    def on_highlighted(self, cid: str, option: str | None) -> None:
        """A list's highlight moved."""

    def on_submitted(self, cid: str) -> bool:
        """Enter in a field: whether the form took it (else the presenter's Enter binding answers it)."""
        del cid
        return False

    def on_pressed(self, cid: str) -> None:
        """A button."""

    def on_map(self, event: EV.MapEvent) -> None:
        """A map's Enter, Esc, click or drag."""

    def on_timer(self, name: str) -> bool:
        """A timer fell due; whether it was the area's."""
        del name
        return False

    def on_worker_progress(self, name: str, value: object) -> bool:
        """A worker's progress; whether it was the area's."""
        del name, value
        return False

    def on_worker_done(self, name: str, result: object) -> bool:
        """A worker's result; whether it was the area's."""
        del name, result
        return False

    def saved(self) -> None:
        """After a save: the form linted again."""
        if self.doc is not None:
            self.changed()
