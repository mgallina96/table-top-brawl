"""The old editor's views on the editor presenter, for the tests (v3-cutover: they lived in `fights/editor.py`).

`EditorApp` was the Textual editor; its tests read the presenter through views it kept: `app.rows`, `app.char_rows`,
`app.step_lists`, `app.records`, `app.object_form`, `app.map_form`, `app.tileset_form`, `app.scenario_form`,
`app.tournament_form`, `app.campaign_form`, `app.world_form`, the tree's group nodes. Textual is gone; the views stay
here, over what `tests/editor_harness.py`'s `HarnessEditor` gives them: `ed` (the presenter), `model`, `main` (what
answers `query_one()`), `redraw()` and `tree_node()`. `EditorViews` holds EditorApp's own calls, which the
harness's editor inherits.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from widget_kinds import NoMatches, Select

from fights.present import kit as K
from fights.present.editor import campaigns as CM
from fights.present.editor import forms as FM
from fights.present.editor import mapform as MF
from fights.present.editor import maps as MP
from fights.present.editor import objects as PO
from fights.present.editor import presenter as PE
from fights.present.editor import records as PRC
from fights.present.editor import scenarios as SC
from fights.present.editor import scnform as SF
from fights.present.editor import steps as PS
from fights.present.editor import tournaments as TN
from fights.present.editor import tree as TR
from fights.present.editor import wdform as WF
from fights.present.editor.model import EditorModel
from fights.present.editor.moves import FolderModel
from fights.present.editor.scenarios import Layers

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from fights.present.editor.area import FormArea
    from fights.present.editor.docs import (
        CampaignDoc,
        MapDoc,
        ObjectDoc,
        Owner,
        ScenarioDoc,
        Source,
        TilesetDoc,
        TournamentDoc,
    )
    from fights.present.map import state as PM

    TreeNode = object
    Widget = object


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


class TreeFolders(FolderModel):
    """The model's folders (FolderModel) that also find a folder's node in the tree (`app.folders`)."""

    def __init__(self, model: EditorModel, app: EditorViews) -> None:
        """The folders of `model`, drawn in `app`'s tree."""
        super().__init__(model)
        self.app = app

    def node(self, kind: str, rel: str) -> TreeNode | None:
        """The tree node of folder `rel` of `kind` (its group's for "")."""
        return self.app.tree_node(TR.folder_id(kind, rel))

    def group(self, kind: str) -> TreeNode | None:
        """The tree node of `kind`'s group."""
        return self.app.tree_node(TR.group_id(TR.GROUP_OF_KIND.get(kind, kind)))


class RowsView:
    """The shown form's rows by field path (`app.rows`, `app.char_rows[scope]`): each row's widget, `#row-<path>`."""

    def __init__(self, app: EditorViews, base: str = "") -> None:
        """The rows of `app`'s form; `base`: a step block's ids' stem (`on_hit-0-`)."""
        self.app, self.base = app, base

    def __getitem__(self, path: str) -> Widget:
        """The row of field `path`."""
        try:
            return self.app.main.query_one(f"#row-{self.base}{FM.slug(path)}")
        except NoMatches as e:
            raise KeyError(path) from e

    def get(self, path: str, default: object = None) -> object:
        """The row of field `path`, else `default`."""
        try:
            return self[path]
        except KeyError:
            return default

    def __contains__(self, path: object) -> bool:
        """Whether the shown form has a row for `path`."""
        return self.get(str(path)) is not None

    def items(self) -> list[tuple[str, Widget]]:
        """(path, row) for each field of the shown form."""
        out = []
        for path in self.app.ed.fields if not self.base else ():
            row = self.get(path)
            if row is not None:
                out.append((path, row))
        return out


class StepBlockView:
    """One step block of a step list as the form shows it: its widget's queries and its rows by path."""

    def __init__(self, app: EditorViews, name: str, i: int) -> None:
        """Block `i` of list `name`."""
        self.app, self.name, self.i = app, name, i
        self.rows = RowsView(app, f"{name}-{i}-")

    def widget(self) -> Widget:
        """The block's widget."""
        return self.app.main.query_one(f"#step-{self.name}-{self.i}")

    def query_one(self, *args: object) -> Widget:
        """A widget in the block."""
        return self.widget().query_one(*args)  # type: ignore[arg-type]

    def query(self, *args: object) -> object:
        """Widgets in the block."""
        return self.widget().query(*args)  # type: ignore[arg-type]


class StepListView:
    """A step list of the open action (`app.step_lists[name]`): its blocks, add() a step as "+ step" does."""

    def __init__(self, app: EditorViews, name: str) -> None:
        """The list `name` of `app`'s open action."""
        self.app, self.name = app, name

    @property
    def blocks(self) -> list[StepBlockView]:
        """The list's blocks, in order."""
        n = len(self.app.ed.steps.get(self.name, []))
        return [StepBlockView(self.app, self.name, i) for i in range(n)]

    def add(self, kind: str) -> None:
        """A step of `kind` added where the engine plays it."""
        self.app.ed.add_step(self.name, kind)
        self.app.redraw()

    def kinds(self) -> list[str]:
        """The kinds "+ step" offers."""
        return list(PS.allowed_kinds(self.name, self.app.action or {}))


class ObjectArea:
    """The object form's old calls (select_object(), its lint, New, Copy, Delete) on the presenter and the model."""

    def __init__(self, app: EditorViews) -> None:
        """The object area of `app`."""
        self.app = app

    def select_object(self, doc: ObjectDoc) -> None:
        """Open object `doc`, the tree's cursor on it."""
        ed = self.app.ed
        ed.open_object(doc)
        ed.expanded.setdefault("tree", set()).update({TR.group_id("object"), f"file:object:{doc.source.path}"})
        ed.cursors["tree"] = f"object:{doc.source.path}:{doc.name}"
        self.app.redraw()

    def object_problems(self, doc: ObjectDoc) -> tuple[list, list]:
        """The object's lint."""
        return PO.object_problems(self.app.model, doc)

    def scenarios_naming_object(self, name: str) -> list[str]:
        """The scenarios naming an object."""
        return PO.scenarios_naming_object(self.app.model, name)

    def object_summary(self, doc: ObjectDoc) -> Text:
        """The object's summary."""
        return PO.object_summary(self.app.model, doc)

    def new_object(self) -> None:
        """New object (the presenter's dialog)."""
        self.app.ed.new_object()
        self.app.redraw()


class SelectView:
    """A legend panel's choice as the old form's Select was read: its value an int (cover, soft), Select.NULL blank."""

    def __init__(self, widget: object) -> None:
        """The choice drawn as `widget` (Textual's Select, or the harness's view of it)."""
        object.__setattr__(self, "widget", widget)

    def __getattr__(self, name: str) -> object:
        """The widget's own attribute."""
        return getattr(self.widget, name)

    @property
    def value(self) -> object:
        """The picked value: Select.NULL when blank, an int for a number."""
        v = self.widget.value  # type: ignore[attr-defined]
        if v in (K.BLANK, Select.NULL, None):
            return Select.NULL
        return int(v) if isinstance(v, str) and v.isdigit() else v

    @value.setter
    def value(self, value: object) -> None:
        """Pick `value` (Select.NULL or None: blank)."""
        self.widget.value = K.BLANK if value is Select.NULL or value is None else str(value)  # type: ignore[attr-defined]

    def __setattr__(self, name: str, value: object) -> None:
        """`value` is the choice's; anything else the widget's."""
        if name == "value":
            SelectView.value.fset(self, value)  # type: ignore[attr-defined]
        else:
            setattr(self.widget, name, value)

    def is_blank(self) -> bool:
        """Whether nothing is picked."""
        return self.value is Select.NULL

    def clear(self) -> None:
        """Nothing picked."""
        self.value = Select.NULL


LEGEND_WIDGETS = {
    "g": "lg-glyph",
    "name_in": "lg-name",
    "tags_in": "lg-tags",
    "cost_in": "lg-cost",
    "opaque": "lg-opaque",
    "cover": "lg-cover",
    "blocks": "lg-blocks",
    "hidden": "lg-hidden",
    "slide": "lg-slide",
    "soft": "lg-soft",
    "tile": "lg-tile",
    "more": "lg-more",
    "remove": "lg-remove",
    "between": "lg-between",
}  # the old LegendPanel's widgets -> the legend panel's ids


LEGEND_CHOICES = ("opaque", "cover", "soft", "tile", "between")


class LegendPanelView:
    """The legend panel (`app.map_form.panel()`) as the old LegendPanel was read: its glyph and its widgets."""

    def __init__(self, app: EditorViews) -> None:
        """The legend panel of `app`'s map form."""
        self.app = app

    @property
    def glyph(self) -> str | None:
        """The glyph whose entry the panel edits (the glyph painted; None for the plain floor's note)."""
        area = self.app.ed.map_area
        return area.glyph if area.entry() is not None else None

    @property
    def region(self) -> object:
        """Where the panel is laid out (#legend-entry's region)."""
        return self.app.main.query_one("#legend-entry").region

    @property
    def note(self) -> Widget:
        """The plain floor's note."""
        return self.app.main.query_one("#legend-note")

    def entry(self) -> dict | None:
        """The entry the panel edits."""
        return self.app.ed.map_area.entry()

    def __getattr__(self, name: str) -> object:
        """A field of the panel (`g`, `name_in`, `cost_in`, `opaque`, ...), by its id."""
        cid = LEGEND_WIDGETS.get(name)
        if cid is None:
            raise AttributeError(name)
        w = self.app.main.query_one(f"#{cid}")
        if name not in LEGEND_CHOICES:
            return w
        views = self.app.__dict__.setdefault("_selects", {})  # one per choice: `app.focused is panel.cover` holds
        if cid not in views or views[cid].widget is not w:
            views[cid] = SelectView(w)
        return views[cid]

    def query_one(self, selector: str, kind: object = None) -> object:
        """A widget of the panel."""
        return self.app.main.query_one("#legend-entry").query_one(selector, kind)  # type: ignore[call-arg]


class PainterView:
    """The painter (`app.map_form.painter()`) as the old MapPainter was read: the map's state and the form's."""

    AREA: ClassVar[dict[str, str]] = {
        "glyph": "glyph",
        "tool": "tool",
        "paint_layer": "layer",
        "risk": "risk",
        "area": "area",
        "rows": "rows",
    }

    def __init__(self, app: EditorViews) -> None:
        """The painter of `app`'s map form."""
        object.__setattr__(self, "app", app)

    @property
    def state(self) -> object:
        """The painter's MapState."""
        return self.app.ed.map_area.painter

    @property
    def area(self) -> object:
        """The map form."""
        return self.app.ed.map_area

    def __getattr__(self, name: str) -> object:
        """The form's glyph, tool and layer, else the map's state (cursor, anchor, grid, level, ...)."""
        if name in self.AREA:
            return getattr(self.area, self.AREA[name])
        return getattr(self.state, name)

    def __setattr__(self, name: str, value: object) -> None:
        """Set the form's glyph (the panel follows) or the map's state, drawn again."""
        if name == "update":  # a test watching what draw() shows
            object.__setattr__(self, name, value)
            return
        if name == "glyph":
            self.area.drop_entry_values()
            self.area.glyph = value
        elif name in self.AREA:
            setattr(self.area, self.AREA[name], value)
        else:
            setattr(self.state, name, value)
        self.app.redraw()

    @property
    def data(self) -> dict | None:
        """The open map's data."""
        doc = self.area.doc
        return doc.data if doc is not None else None

    def focus(self) -> None:
        """The focus on the painter."""
        self.app.ed.focused = MF.PAINTER
        self.app.redraw()

    @property
    def has_focus(self) -> bool:
        """Whether the painter has the focus."""
        return self.app.ed.focused == MF.PAINTER

    def render(self) -> Text:
        """What the painter shows (the map with its overlays, or the broken map's line)."""
        comp = K.find(self.app.ed.view(), MF.PAINTER)
        shown = next((lv for lv in getattr(comp, "levels", ()) if lv.z == self.state.level), comp)
        text = getattr(shown, "text", "")
        return text if isinstance(text, Text) else Text(str(text))

    def draw(self) -> None:
        """Drawn again (what it shows given to `update()`, as a Static's update() is given it: a test may watch it)."""
        self.app.redraw()
        self.update(self.render())

    def update(self, text: Text) -> None:
        """What draw() shows (nothing more here: the view draws it)."""

    def preview(self) -> list:
        """The cells the pending shape would paint (from the anchor to the cursor)."""
        return MP.shape_preview(self.area.tool, self.state.anchor, self.state.cursor)

    def show(self, data: dict | None) -> None:
        """The painter on `data` again."""
        self.area.show(data)
        self.app.redraw()

    def _act(self, name: str, *args: object) -> None:
        getattr(self.area, name)(*args)
        self.app.redraw()

    def action_paint(self) -> None:
        """Space."""
        self._act("action_paint")

    def action_tool(self, kind: str) -> None:
        """r, o, -."""
        self._act("action_tool", kind)

    def action_eyedrop(self) -> None:
        """The eyedropper (e)."""
        self._act("action_eyedrop")

    def action_digit(self, d: int) -> None:
        """A digit on the risk layer."""
        self._act("action_digit", d)

    def cancel(self) -> None:
        """Esc: the anchor dropped."""
        self.state.anchor = None
        self.area.tool = None
        self.app.redraw()


class LevelBarView:
    """The level bar (`app.map_form.level_bar()`) as the old LevelBar was read: the names, the level, its actions."""

    def __init__(self, app: EditorViews) -> None:
        """The level bar of `app`'s map form."""
        self.app = app

    @property
    def names(self) -> list[str]:
        """The levels' names, the ground first ([] without a map)."""
        doc = self.app.ed.map_area.doc
        return MP.level_names(doc.data) if doc is not None else []

    @property
    def level(self) -> int:
        """The level painted."""
        return self.app.ed.map_area.painter.level or 0

    @property
    def picks(self) -> list:
        """The levels' buttons, as the bar shows them left to right (the one painted has the class `-shown`)."""
        return list(self.app.main.query(".lvpick"))

    def _act(self, name: str, *args: object) -> None:
        getattr(self.app.ed.map_area, name)(*args)
        self.app.redraw()

    def select_level(self, z: int) -> None:
        """Paint level `z`."""
        self._act("select_level", z)

    def add_level(self) -> None:
        """`+`."""
        self._act("add_level")

    def edit_level(self) -> None:
        """`level…`."""
        self._act("edit_level")


class MapFormView:
    """The map form's old calls (`app.map_form`) on the presenter's map area (fights.present.editor.mapform)."""

    def __init__(self, app: EditorViews) -> None:
        """The map form of `app`."""
        self.app = app

    @property
    def area(self) -> MF.MapArea:
        """The presenter's map area."""
        return self.app.ed.map_area

    def _act(self, name: str, *args: object, **kw: object) -> object:
        out = getattr(self.area, name)(*args, **kw)
        self.app.redraw()
        return out

    def select_map(self, doc: MapDoc) -> None:
        """Open map `doc`, the tree's cursor on it."""
        self.area.open(doc)
        self.app.ed.cursor_on("map", doc)
        self.app.redraw()

    def painter(self) -> PainterView:
        """The painter."""
        return PainterView(self.app)

    def panel(self) -> LegendPanelView:
        """The legend panel."""
        return LegendPanelView(self.app)

    def level_bar(self) -> LevelBarView:
        """The level bar."""
        return LevelBarView(self.app)

    def map_problems(self, doc: MapDoc) -> tuple[list, list]:
        """A map's lint (the model's)."""
        return self.app.model.map_problems(doc)

    def show_legend_entry(self, glyph: str | None = None) -> None:
        """The legend panel on `glyph` (None: the glyph painted), as a highlight of the palette does."""
        if glyph is not None and glyph != self.area.glyph:
            self.area.drop_entry_values()
            self.area.glyph = glyph
        self.app.redraw()

    def map_changed(self, *, now: bool = False) -> None:
        """The map's checks and summary again."""
        del now
        self._act("changed")

    def show_map_status(self) -> None:
        """The status line again."""
        self.app.redraw()

    def map_stroke(self, cells: list) -> None:
        """A paint stroke on `cells`."""
        self._act("stroke", cells)

    def map_picked(self, glyph: str) -> None:
        """The glyph painted."""
        self.show_legend_entry(glyph)

    def add_legend(self) -> None:
        """`+ add feature`."""
        self._act("add_legend")

    def remove_legend(self, panel: object = None) -> None:
        """The panel's `remove`."""
        del panel
        self._act("remove_legend")

    def action_map_undo(self) -> None:
        """ctrl+z."""
        self._act("action_undo")

    def action_map_redo(self) -> None:
        """ctrl+y."""
        self._act("action_redo")

    def apply_size(self) -> None:
        """The width and height applied (Enter)."""
        self._act("apply_size")

    def add_map(self, data: dict, path: Path, like: Source | None = None) -> None:
        """A new map in the tree, unsaved, opened."""
        self._act("add_map", data, path, like)

    def new_map(self) -> None:
        """New map."""
        self._act("new_map")

    def copy_map(self) -> None:
        """Copy the open map."""
        self._act("copy_map")

    def delete_map(self) -> None:
        """Delete the open map."""
        self._act("delete_map")

    def forget_map_file(self, path: Path) -> None:
        """A map file read anew next time."""
        self.area.forget(path)


class TileListView:
    """The tile list's old calls (`app.tileset_form.tile_list`) on the presenter's tileset area."""

    def __init__(self, app: EditorViews) -> None:
        """The tile list of `app`'s tileset form."""
        self.app = app

    def tile_focus(self) -> bool:
        """Whether the focus is in the tile list."""
        return self.app.ed.tileset_area.tile_focus()

    def __getattr__(self, name: str) -> object:
        """new_tile(), copy_tile(), rename_tile(), delete_tile(), maps_naming_tile(), check_tile_name()."""
        fn = getattr(self.app.ed.tileset_area, name)

        def call(*args: object, **kw: object) -> object:
            out = fn(*args, **kw)
            self.app.redraw()
            return out

        return call


class TilesetFormView:
    """The tileset form's old calls (`app.tileset_form`) on the presenter's tileset area (tileform)."""

    def __init__(self, app: EditorViews) -> None:
        """The tileset form of `app`."""
        self.app = app

    @property
    def tile_list(self) -> TileListView:
        """The tile list and its buttons."""
        return TileListView(self.app)

    def select_tileset(self, doc: TilesetDoc) -> None:
        """Open tileset `doc`, the tree's cursor on it."""
        self.app.ed.tileset_area.open(doc)
        self.app.ed.cursor_on("tileset", doc)
        self.app.redraw()

    def tileset_problems(self, doc: TilesetDoc) -> tuple[list, list]:
        """A tileset's lint (the model's)."""
        return self.app.model.tileset_problems(doc)

    def __getattr__(self, name: str) -> object:
        """The area's own calls (new_tileset(), copy_tileset(), delete_tileset(), action_undo(), ...), drawn after."""
        aliases = {"action_tileset_undo": "action_undo", "action_tileset_redo": "action_redo",
                   "apply_tileset_json": "apply_json", "tileset_summary": "summary"}  # fmt: skip
        fn = getattr(self.app.ed.tileset_area, aliases.get(name, name))

        def call(*args: object, **kw: object) -> object:
            out = fn(*args, **kw)
            self.app.redraw()
            return out

        return call


class TreeArea:
    """The tree's old calls: the presenter's tree is the model's, so they draw it again."""

    def __init__(self, app: EditorViews) -> None:
        """The tree of `app`."""
        self.app = app

    def fill_owner(self, o: Owner, show: dict | None = None) -> None:
        """An owner's subtree again (`show`: the cursor on that action)."""
        if show is not None:
            self.app.select(o, show)
        self.app.redraw()

    def fill_objects(self) -> None:
        """The objects again."""
        self.app.redraw()


class SideBox:
    """The right column's checks (`problems`) or figures (`stats`) as the tests read and write them: the presenter's."""

    def __init__(self, app: EditorViews, which: str) -> None:
        """The box `which` of `app`'s editor presenter."""
        self.app, self.which = app, which

    def update(self, text: object = "") -> None:
        """Show `text` in the box, as a Static shows a new text."""
        setattr(self.app.ed, self.which, text if isinstance(text, Text) else Text(str(text)))
        self.app.redraw()

    def render(self) -> Text:
        """What the box shows."""
        return getattr(self.app.ed, self.which)


class RecordsShim:
    """What the tests ask of the record half: the presenter's and the model's.

    The matchup off (the presenter hides it), the duels' lock, the checks, the figures, New fighter.
    """

    lock = PE.LOCK

    def __init__(self, app: EditorViews) -> None:
        """The record half of `app`."""
        self.app = app

    def problems(self, o: Owner, a: dict) -> tuple[list, list]:
        """An action's lint (EditorModel.problems())."""
        return self.app.model.problems(o, a)

    def char_problems(self, o: Owner) -> tuple[list, list]:
        """A character's lint (EditorModel.char_problems())."""
        return self.app.model.char_problems(o)

    def matchup_options(self, *, attacker: bool) -> list:
        """The matchup's choices (EditorModel.matchup_options())."""
        return self.app.model.matchup_options(attacker=attacker)

    def compute_stats(self) -> None:
        """The figures again (the presenter's worker)."""
        self.app.ed.compute_stats()

    def fighter_for(self, key: str) -> dict:
        """The fighter a matchup key stands for."""
        return PRC.fighter_for(self.app.model, key)

    def new_fighter(self) -> None:
        """New fighter: the presenter's dialog."""
        ed, m = self.app.ed, self.app.model
        ed.ask(
            PRC.new_fighter_asks(),
            "New fighter (written on ctrl+s)",
            lambda v: PRC.check_new_fighter(m, v),
            ed.new_fighter,
        )

    @staticmethod
    def show_matchup(*, on: bool) -> None:
        """The presenter shows the matchup for an action only: nothing to do."""
        del on


MODEL_ATTRS = (
    *("objects_root", "tilesets_root", "logs_root", "maps_root", "scenarios_root", "tournaments_root"),
    *("campaigns_root", "worlds_root", "common_root", "creatures_root", "fighters_root", "mirror", "objects_mirror"),
    *("owners", "objects", "object_sources", "skipped_objects", "tilesets", "skipped_tilesets", "maps"),
    *("skipped_maps", "scenarios", "skipped_scenarios", "tournaments", "skipped_tournaments", "campaigns"),
    *("skipped_campaigns", "worlds", "skipped_worlds"),
    *("mode", "owner", "action", "char", "object", "map", "scenario", "tournament", "campaign", "world"),
    *("tileset_doc", "tile_sel", "entry", "new_owner", "new_category", "new_kind", "stash"),
    *("trash", "extra_creature_sources", "matchup_keys", "rating_cache", "last_rating", "peer_cache", "last_stats"),
    *("gen", "open_at", "tiles"),
)  # what EditorViews reads and sets on its EditorModel


class PlacerView:
    """The placer (`app.scenario_form.placer()`) as the old ScenarioPlacer was read: the map's state and the form's.

    Its layers (`stubs`, `objects`, `zones`, `selected`, `waves`) are the scenario's on its map as the view draws
    them; `zoning` is the form's; the rest (cursor, anchor, grid, level, ...) the placer's MapState.
    """

    LAYERS: ClassVar[tuple[str, ...]] = ("stubs", "objects", "zones", "selected", "waves")

    def __init__(self, app: object) -> None:
        """The placer of `app`'s scenario form."""
        object.__setattr__(self, "app", app)

    @property
    def area(self) -> SF.ScenarioArea:
        """The scenario form."""
        return self.app.ed.scenario_area  # type: ignore[attr-defined]

    @property
    def state(self) -> PM.MapState:
        """The placer's MapState."""
        return self.area.placer

    @property
    def id(self) -> str:
        """The placer's id."""
        return SF.PLACER

    def layers(self) -> Layers:
        """What the placer draws over the map now."""
        a = self.area
        if a.doc is None:
            return Layers()
        return SC.placer_layers(a.model, a.doc, a.entry, a.grid)

    def __getattr__(self, name: str) -> object:
        """A layer, `zoning`, `rows`, else the map's state."""
        if name in self.LAYERS:
            return getattr(self.layers(), name)
        if name in ("zoning", "party", "trigger", "rows", "empty"):
            return getattr(self.area, name)
        if name == "side_colors":
            return self.area.colors
        return getattr(self.state, name)

    def __setattr__(self, name: str, value: object) -> None:
        """The map's state (or the form's `zoning`) set, drawn again."""
        if name == "update":  # a test watching what draw() shows
            object.__setattr__(self, name, value)
            return
        if name in ("zoning", "party", "trigger"):
            setattr(self.area, name, value)
        else:
            setattr(self.state, name, value)
        self.app.redraw()  # type: ignore[attr-defined]

    def focus(self) -> None:
        """The focus on the placer."""
        self.app.ed.focused = SF.PLACER  # type: ignore[attr-defined]
        self.app.redraw()  # type: ignore[attr-defined]

    @property
    def has_focus(self) -> bool:
        """Whether the placer has the focus."""
        return self.app.ed.focused == SF.PLACER  # type: ignore[attr-defined]

    @property
    def content_size(self) -> object:
        """The placer's content size, as laid out."""
        w = self.app.main.query_one(f"#{SF.PLACER}")  # type: ignore[attr-defined]
        got = getattr(w, "content_size", None)
        return got if got is not None else w.size

    def render(self) -> Text:
        """What the placer shows (the scenario on its map, or why there is no map)."""
        comp = K.find(self.app.ed.view(), SF.PLACER)  # type: ignore[attr-defined]
        text = getattr(comp, "text", "")
        return text if isinstance(text, Text) else Text(str(text))

    def draw(self) -> None:
        """Drawn again (what it shows given to `update()`: a test may watch it)."""
        self.app.redraw()  # type: ignore[attr-defined]
        self.update(self.render())

    def update(self, text: Text) -> None:
        """What draw() shows (nothing more here: the view draws it)."""

    def zone_preview(self) -> list:
        """The cells of the zone being marked (from its first corner to the cursor)."""
        s = self.state
        if not self.area.zoning or s.anchor is None or s.cursor is None:
            return []
        return MP.rect_cells(s.anchor, s.cursor)

    def written(self, cell: tuple[int, int]) -> list:
        """A cell as the scenario file writes it."""
        return SC.written(cell, self.state.grid)  # type: ignore[arg-type]

    def written_zone(self, a: tuple[int, int], b: tuple[int, int]) -> list:
        """A zone as the scenario file writes it."""
        return SC.written_zone(a, b, self.state.grid)  # type: ignore[arg-type]


class RatingView:
    """The difficulty panel (`app.scenario_form.rating`) as the old ScenarioRating was read: `shown`, `gen`, show()."""

    def __init__(self, app: object) -> None:
        """The difficulty panel of `app`'s scenario form."""
        self.app = app

    @property
    def area(self) -> SF.ScenarioArea:
        """The scenario form."""
        return self.app.ed.scenario_area  # type: ignore[attr-defined]

    @property
    def shown(self) -> dict:
        """What the panel shows: {level, level_progress, difficulty, party, error, note}."""
        return self.area.rating

    @property
    def gen(self) -> int:
        """The edit the panel is for."""
        return self.area.gen

    @property
    def cache(self) -> dict:
        """The results by content."""
        return self.area.cache

    def show(self, gen: int, shown: dict) -> None:
        """Show `shown`, unless the edit `gen` is stale."""
        self.area.show(gen, shown)
        self.app.redraw()  # type: ignore[attr-defined]

    def compute(self) -> None:
        """Rate the open scenario now."""
        self.area.compute_rating()
        self.app.redraw()  # type: ignore[attr-defined]


class ScenarioFormView(AreaView):
    """The scenario form's old calls (`app.scenario_form`) on the presenter's scenario area (scnform)."""

    KIND = "scenario"
    ALIASES: ClassVar[dict[str, str]] = {
        "scenario_add": "add",
        "scenario_zone": "zone",
        "scenario_party_zone": "party_zone",
        "scenario_trigger_zone": "trigger_zone",
        "scenario_remove": "remove",
        "scenario_pick": "pick",
        "scenario_escape": "escape",
        "scenario_clear_slot": "clear_slot",
        "apply_scenario_json": "apply_json",
        "scenario_changed": "changed",
    }

    def placer(self) -> PlacerView:
        """The placer."""
        return PlacerView(self.app)

    @property
    def rating(self) -> RatingView:
        """The difficulty panel."""
        return RatingView(self.app)

    @property
    def m(self) -> object:
        """The editor's model."""
        return self.app.model  # type: ignore[attr-defined]

    def scenario_problems(self, doc: ScenarioDoc) -> tuple[list, list]:
        """A scenario's lint (on the model)."""
        return SC.scenario_problems(self.m, doc)  # type: ignore[arg-type]

    def trashed_paths(self) -> set:
        """The files of the deleted records."""
        return SC.trashed_paths(self.m)  # type: ignore[arg-type]

    def entry_names(self, doc: ScenarioDoc, data: dict | None = None) -> dict:
        """Each entry's name in the list."""
        return SC.entry_names(self.m, doc, data)  # type: ignore[arg-type]

    @staticmethod
    def entry_sels(doc: ScenarioDoc) -> list:
        """The entry list's selections, in order."""
        return SC.entry_sels(doc)

    def creature_templates(self) -> list:
        """The creature templates the editor holds."""
        return SC.creature_templates(self.m)  # type: ignore[arg-type]

    def scenario_map(self, doc: ScenarioDoc) -> MapDoc | None:
        """The editor's map a scenario names."""
        return self.m.scenario_map(doc)  # type: ignore[attr-defined]

    def map_doc_at(self, p: str | Path) -> MapDoc | None:
        """The editor's map at path `p`."""
        return self.m.map_doc_at(p)  # type: ignore[attr-defined]

    def sheet_owner_at(self, p: str | Path) -> Owner | None:
        """The editor's fighter at path `p`."""
        return self.m.sheet_owner_at(p)  # type: ignore[attr-defined]

    def sheet_ref(self, folder: Path, o: Owner) -> str:
        """How a file in `folder` names fighter `o`."""
        return self.m.sheet_ref(folder, o)  # type: ignore[attr-defined]

    def scenario_map_bases(self) -> tuple:
        """Where a scenario's map is looked for."""
        return self.m.scenario_map_bases()  # type: ignore[attr-defined]

    def scenario_sheet_bases(self) -> tuple:
        """Where a scenario's sheets are looked for."""
        return self.m.scenario_sheet_bases()  # type: ignore[attr-defined]

    def show_scenario_status(self) -> None:
        """The status line again."""
        self.redraw()

    def refresh_placer(self, *, refit: bool = False) -> None:
        """The placer from the scenario's map again."""
        self.area.refresh_placer(refit=refit)
        self.redraw()


class TournamentFormView(AreaView):
    """The tournament form's old calls (`app.tournament_form`) on the presenter's tournament area (tnform)."""

    KIND = "tournament"
    ALIASES: ClassVar[dict[str, str]] = {"apply_tournament_json": "apply_json", "tournament_changed": "changed"}

    def tournament_problems(self, doc: TournamentDoc) -> tuple[list, list]:
        """A tournament's lint (on the model)."""
        return TN.tournament_problems(self.app.model, doc)  # type: ignore[attr-defined]

    def rows(self) -> list[tuple[int | None, int | None]]:
        """The entrants list's rows."""
        doc = self.area.doc
        return TN.entrant_rows(doc) if doc is not None else []

    def need_text(self) -> str:
        """The rounds-needed line."""
        doc = self.area.doc
        return TN.need_text(doc) if doc is not None else ""


class CampaignFormView(AreaView):
    """The campaign form's old calls (`app.campaign_form`) on the presenter's campaign area (cpform)."""

    KIND = "campaign"

    def campaign_problems(self, doc: CampaignDoc) -> tuple[list, list]:
        """A campaign's lint (on the model)."""
        return CM.campaign_problems(self.app.model, doc)  # type: ignore[attr-defined]

    def query_one(self, selector: object, kind: object = None) -> object:
        """A widget of the form (the editor's screen's)."""
        return self.app.main.query_one(selector, kind)  # type: ignore[attr-defined]

    def query(self, selector: object = None) -> object:
        """The form's widgets matching `selector` (the editor's screen's)."""
        return self.app.main.query(selector)  # type: ignore[attr-defined]


class WorldPlacerView(MapStateView):
    """The world placer (`app.world_form.placer`) as the old WorldPlacer was read: its MapState and the form's.

    `marks`, `start`, `selected`, `marking`, `rows` and `empty` are the world area's (what it draws); the rest
    (cursor, anchor, grid, ...) the placer's MapState.
    """

    AREA: ClassVar[tuple[str, ...]] = ("marks", "start", "selected", "marking", "rows", "empty")

    def __init__(self, app: object) -> None:
        """The placer of `app`'s world form."""
        super().__init__(app, app.ed, WF.PLACER)  # type: ignore[attr-defined]

    @property
    def area(self) -> WF.WorldArea:
        """The world form."""
        return self.app.ed.world_area  # type: ignore[attr-defined]

    def __getattr__(self, name: str) -> object:
        """The form's layers, else the map's state."""
        if name in self.AREA:
            return getattr(self.area, name)
        return getattr(self.state, name)

    def __setattr__(self, name: str, value: object) -> None:
        """The form's layer or the map's state set, drawn again."""
        if name in self.AREA:
            setattr(self.area, name, value)
            self.app.redraw()  # type: ignore[attr-defined]
            return
        super().__setattr__(name, value)

    def hint(self) -> str:
        """The hint line above the placer."""
        s = self.state
        return WF.WP.placer_hint(s.cursor, s.anchor, self.area.marking)  # type: ignore[attr-defined]


class WorldFormView(AreaView):
    """The world form's old calls (`app.world_form`) on the presenter's world area (wdform)."""

    KIND = "world"
    ALIASES: ClassVar[dict[str, str]] = {
        "on_map": "on_map_",
        "apply_world_json": "apply_json",
        "world_changed": "changed",
        "show_world_problems": "changed",
    }

    def select_world(self, doc: object) -> None:
        """Open world `doc`, the tree's cursor on it."""
        AreaView.select(self, doc)

    def select(self, sel: tuple | None) -> None:  # type: ignore[override]  the old form's select(): on the placer
        """Select `sel` on the placer (None: nothing) and show it."""
        self.area.select(sel)
        self.redraw()

    @property
    def placer(self) -> WorldPlacerView:
        """The world placer."""
        return WorldPlacerView(self.app)

    def query_one(self, selector: object, kind: object = None) -> object:
        """A widget of the form (the editor's screen's)."""
        return self.app.main.query_one(selector, kind)  # type: ignore[attr-defined]

    def query(self, selector: object = None) -> object:
        """The form's widgets matching `selector`."""
        return self.app.main.query(selector)  # type: ignore[attr-defined]

    def scroll_to_widget(self, widget: object, *, animate: bool = False, top: bool = False) -> None:
        """Scroll `widget` (a view, or the placer) into view in the form, as Textual's own method does."""
        del animate
        self.app.ed.scroll_to(getattr(widget, "id", widget), top=top)  # type: ignore[attr-defined]
        self.redraw()

    def call_after_refresh(self, fn: Callable, *args: object, **kw: object) -> None:
        """Run `fn` once the screen is drawn again (on the harness, now)."""
        later = getattr(self.app, "call_after_refresh", None)
        if later is None:
            fn(*args, **kw)
        else:
            later(fn, *args, **kw)


class EditorViews:
    """EditorViews's views and record calls, on `ed`, `model` and `redraw()` (the harness's editor inherits them)."""

    def drawing_doc(self) -> TilesetDoc | None:
        """The editor's record of the tileset it draws with, if it holds it (the model's)."""
        return self.model.drawing_doc()

    @property
    def tileset(self) -> dict:
        """The tileset the map side draws with (the model's: --tiles or the theme's, its unsaved edits shown)."""
        return self.model.drawing_tileset()

    def problems_box(self) -> SideBox:
        """The right column's checks, as the tests read them."""
        return SideBox(self, "problems")

    def stats_box(self) -> SideBox | None:
        """The right column's figures or summary, as the tests read them (None while the app shuts down)."""
        return SideBox(self, "stats") if self.screen_stack else None

    @property
    def rows(self) -> RowsView:
        """The action form's rows by field path (their widgets)."""
        return RowsView(self)

    @property
    def char_rows(self) -> dict[str, RowsView]:
        """The sheet, creature and object forms' rows by field path (the shown form's widgets)."""
        return {scope: RowsView(self) for scope in ("sheet", "creature", "object")}

    @property
    def step_lists(self) -> dict[str, StepListView]:
        """The open action's step lists, by name."""
        return {name: StepListView(self, name) for name in PS.LIST_TITLES}

    @property
    def groups(self) -> dict[str, TreeNode | None]:
        """The tree's group nodes by key (`common`, `creature`, `sheet`, `object`, ..., `tileset`)."""
        return {key: self.tree_node(TR.group_id(key)) for key, _ in TR.GROUPS}

    @property
    def maps_node(self) -> TreeNode | None:
        """The Maps group's node."""
        return self.tree_node(TR.group_id("map"))

    @property
    def scenarios_node(self) -> TreeNode | None:
        """The Scenarios group's node."""
        return self.tree_node(TR.group_id("scenario"))

    @property
    def creature_files(self) -> dict[Path, TreeNode | None]:
        """Each creatures file's node, by its path."""
        paths_ = {o.source.path for o in self.owners if o.scope == "creature"}
        return {p: self.tree_node(f"file:creature:{p}") for p in paths_}

    def select(self, o: Owner, a: dict) -> None:
        """Open action `a` of `o` in the form, with its matchup and figures, the tree's cursor on it."""
        self.ed.open_action(o, a)
        self.ed.expanded.setdefault("tree", set()).update(
            {
                TR.group_id(TR.GROUP_OF_KIND.get(o.scope, o.scope)),
                TR.owner_id(o),
                f"category:{o.key}:{a.get('category') or '?'}",
            }
        )
        self.ed.cursors["tree"] = f"action:{o.key}:{a.get('id') or '?'}"
        self.redraw()

    def select_char(self, o: Owner) -> None:
        """Edit a fighter sheet or a creature template in the middle panel (its actions stay in the tree)."""
        self.ed.open_char(o)
        tree_open = self.ed.expanded.setdefault("tree", set())
        tree_open.add(TR.group_id(o.scope))
        if o.scope == "creature":
            tree_open.add(f"file:creature:{o.source.path}")
        if o.scope == "sheet":
            rel = self.folders.rel_dir("fighter", o)
            self.ed.open_folder("fighter", rel if rel in self.folders.dirs["fighter"] else "")
        self.ed.cursors["tree"] = TR.owner_id(o)
        self.redraw()

    def json_view(self) -> dict:
        """What the JSON tab shows (EditorModel.json_view())."""
        return self.model.json_view()

    def show_json(self) -> None:
        """The JSON tab shows the open record."""
        self.ed.show_json()
        self.redraw()

    def mark_dirty(self, owner: Owner | None = None) -> None:
        """Mark the owner's file (default the open one) unsaved."""
        o = owner or self.owner
        if o:
            o.source.dirty = True
        self.show_dirty()

    def show_dirty(self) -> None:
        """The tree's unsaved marks and the title's count of unsaved files (the presenter draws them)."""
        self.redraw()

    def file_docs(self) -> list:
        """Every live record that is a whole file of its own (EditorModel.file_docs())."""
        return self.model.file_docs()

    def entry_sources(self) -> list:
        """Every file of records kept in a list (EditorModel.entry_sources())."""
        return self.model.entry_sources()

    def pending_deletes(self) -> list:
        """The deleted records whose own file ctrl+s removes (EditorModel.pending_deletes())."""
        return self.model.pending_deletes()

    def unsaved(self) -> set:
        """The relative paths of every file ctrl+s would write or remove (EditorModel.unsaved())."""
        return self.model.unsaved()

    def common_actions(self) -> list:
        """Every common action the editor holds (EditorModel.common_actions())."""
        return self.model.common_actions()

    def changed(self, *, recompute: bool = False) -> None:
        """After an edit: lint the open record (a map-side form's: its area's) and, with `recompute`, its figures."""
        area = self.ed.open_area()
        if area is not None and self.mode in PE.DOC_KINDS:
            area.changed()  # type: ignore[attr-defined]
        else:
            self.ed.changed(recompute=recompute)
        self.redraw()

    @property
    def object_form(self) -> ObjectArea:
        """The object area: the presenter's object form (fights.present.editor.objects), as the old form's calls."""
        return ObjectArea(self)

    @property
    def tree_pane(self) -> TreeArea:
        """The tree's old calls (the presenter computes the tree from the model)."""
        return TreeArea(self)

    def write_field(self, st: FM.FieldState, value: object) -> None:
        """A field shown with `value` (the record unchanged until field_changed(): FieldRow.write())."""
        new = FM.field_state(st.f, value, st.base, self.ed.templates())
        for table in (self.ed.fields, *(blk for b in self.ed.steps.values() for blk in b)):
            for path, x in list(table.items()):
                if x is st:
                    table[path] = new
        self.redraw()

    def field_changed(self, row: Widget) -> None:
        """A field's row changed (its widgets set by hand): the presenter reads it again."""
        st = next((x for x in self.ed.fields.values() if row.id == x.row_id), None)
        if st is None:
            st = next(
                (x for b in self.ed.steps.values() for blk in b for x in blk.values() if row.id == x.row_id), None
            )
        if st is not None:
            self.ed.field_changed(st)
            self.redraw()

    @property
    def tileset_form(self) -> TilesetFormView:
        """The tileset area: the presenter's tileset form (fights.present.editor.tileform), as the old form's calls."""
        return TilesetFormView(self)

    @property
    def scenario_form(self) -> ScenarioFormView:
        """The scenario form's old calls on the presenter's scenario area (ui/editor/scenarios.py)."""
        return ScenarioFormView(self)

    @property
    def tournament_form(self) -> TournamentFormView:
        """The tournament form's old calls on the presenter's tournament area (ui/editor/tournaments.py)."""
        return TournamentFormView(self)

    @property
    def campaign_form(self) -> CampaignFormView:
        """The campaign form's old calls on the presenter's campaign area (ui/editor/campaigns.py)."""
        return CampaignFormView(self)

    @property
    def world_form(self) -> WorldFormView:
        """The world form's old calls on the presenter's world area (ui/editor/worlds.py)."""
        return WorldFormView(self)

    @property
    def map_form(self) -> MapFormView:
        """The map area: the presenter's map form (fights.present.editor.mapform), as the old form's calls."""
        return MapFormView(self)

    def sheet_owners(self) -> list[Owner]:
        """Every fighter sheet the editor holds."""
        return self.model.sheet_owners()

    def creature_owners(self) -> list[Owner]:
        """Every creature template the editor holds, by owner."""
        return self.model.creature_owners()

    def used_by(self, names: list[str], what: str) -> str:
        """The confirmation's words for the scenarios `names` that name `what` (EditorModel.used_by())."""
        return EditorModel.used_by(names, what)

    def clear_panel(self) -> None:
        """The open record was deleted: nothing in the middle panel edits it any more."""
        self.ed.clear_panel()
        self.redraw()

    def object_templates(self) -> list:
        """The common objects as the editor holds them (EditorModel.object_templates())."""
        return self.model.object_templates()

    def target_kind(self) -> str:
        """What New, Copy and Delete act on (EditorModel.target_kind(); a tile while its list has the focus)."""
        return self.ed.target_kind()

    def action_focus_panel(self, pid: str) -> None:
        """A panel key: the presenter's panel (the Form and JSON tabs open first)."""
        self.ed.action_focus_panel(pid)
        self.redraw()

    def action_new(self) -> None:
        """New (ctrl+n): a record of the highlighted kind."""
        self.ed.action_new()
        self.redraw()

    def action_copy(self) -> None:
        """Copy: the highlighted kind of record, else the open action as `<id>_copy`."""
        self.ed.action_copy()
        self.redraw()

    def action_export(self) -> None:
        """Export (ctrl+e): a readable copy of the open fighter, map, scenario, tournament or tileset."""
        self.ed.action_export()
        self.redraw()

    def action_delete(self) -> None:
        """Delete: the highlighted folder (its records move up), else the highlighted kind of record or the action."""
        self.ed.action_delete()
        self.redraw()

    def confirm_delete(self, question: str, go: Callable[[], None]) -> None:
        """Every delete asks first, and says it happens on save (an inherited record: whether to hide it)."""
        self.ed.confirm_delete(question, go)

    def action_save(self) -> None:
        """ctrl+s: write every changed file (removes the deleted ones), unless an error blocks it."""
        self.ed.action_save()
        self.redraw()


def _model_property(name: str) -> property:
    """A property that reads and sets `name` on the app's model."""

    def get(app: EditorViews) -> object:
        return getattr(app.model, name)

    def put(app: EditorViews, value: object) -> None:
        setattr(app.model, name, value)

    return property(get, put, doc=f"EditorModel.{name}")
