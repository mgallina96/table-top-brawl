"""The old forms' calls on the editor presenter's areas (`web-editor-scenarios`), for the tests and the recipes.

`app.scenario_form`, `app.tournament_form`, `app.campaign_form` and `app.world_form` were Textual widgets; they are
views now (`AreaView` and its kinds, beside `MapFormView` in editor.py), over the presenter's area of that kind:
`select_<kind>(doc)` opens a record with the tree's cursor on it, any other name is the area's own (a method run,
then the screen drawn again; an attribute read as it is). The same views serve `EditorApp` and the harness's editor
(`tests/editor_harness.py`), which share `ed`, `model` and `redraw()`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from fights.present.editor.area import FormArea


class AreaView:
    """An area's old form calls (see the module's docstring)."""

    KIND = ""  # the area's kind
    ALIASES: ClassVar[dict[str, str]] = {}  # an old call's name -> the area's

    def __init__(self, app: object) -> None:
        """The view of `app`'s area of KIND."""
        object.__setattr__(self, "app", app)

    @property
    def area(self) -> FormArea:
        """The presenter's area."""
        return self.app.ed.areas[self.KIND]  # type: ignore[attr-defined]

    @property
    def editor(self) -> object:
        """The app (what the old form called `editor`)."""
        return self.app

    def redraw(self) -> None:
        """The screen drawn again."""
        self.app.redraw()  # type: ignore[attr-defined]

    def select(self, doc: object) -> None:
        """Open `doc`, the tree's cursor on it."""
        self.area.open(doc)
        self.app.ed.cursor_on(self.KIND, doc)  # type: ignore[attr-defined]
        self.redraw()

    def __getattr__(self, name: str) -> object:
        """`select_<kind>`, else the area's attribute (a method: run, then the screen drawn again)."""
        if name == f"select_{self.KIND}":
            return self.select
        got = getattr(self.area, self.ALIASES.get(name, name))
        if not callable(got):
            return got

        def call(*args: object, **kw: object) -> object:
            out = got(*args, **kw)
            self.redraw()
            return out

        return call

    def __setattr__(self, name: str, value: object) -> None:
        """An attribute of the area set, the screen drawn again."""
        setattr(self.area, self.ALIASES.get(name, name), value)
        self.redraw()


class MapStateView:
    """A map of a presenter (its MapState `cid`) as the old MapView subclass was read: its state, focus(), draw().

    Any attribute is the state's (set: drawn again); `owner` is the presenter holding the map (a dialog's, the
    editor's), `app` what draws it again (`redraw()`).
    """

    def __init__(self, app: object, owner: object, cid: str) -> None:
        """The map `cid` of `owner`, drawn by `app`."""
        object.__setattr__(self, "app", app)
        object.__setattr__(self, "owner", owner)
        object.__setattr__(self, "id", cid)

    @property
    def state(self) -> object:
        """The map's MapState."""
        return self.owner.maps[self.id]  # type: ignore[attr-defined]

    def __getattr__(self, name: str) -> object:
        """The state's attribute."""
        return getattr(self.state, name)

    def __setattr__(self, name: str, value: object) -> None:
        """The state's attribute set, drawn again (`update`: a test watching what draw() shows)."""
        if name == "update":
            object.__setattr__(self, name, value)
            return
        setattr(self.state, name, value)
        self.app.redraw()  # type: ignore[attr-defined]

    def focus(self) -> None:
        """The focus on the map."""
        self.owner.focused = self.id  # type: ignore[attr-defined]
        self.app.redraw()  # type: ignore[attr-defined]

    @property
    def has_focus(self) -> bool:
        """Whether the map has the focus."""
        return self.owner.focused == self.id  # type: ignore[attr-defined]

    def render(self) -> object:
        """What the map shows."""
        from rich.text import Text  # noqa: PLC0415
        from fights.present import kit as K  # noqa: PLC0415

        comp = K.find(self.owner.view(), self.id)  # type: ignore[attr-defined]
        text = getattr(comp, "text", "")
        return text if isinstance(text, Text) else Text(str(text))

    def draw(self) -> None:
        """Drawn again."""
        self.app.redraw()  # type: ignore[attr-defined]
        self.update(self.render())

    def update(self, text: object) -> None:
        """What draw() shows (nothing more here: the view draws it)."""
