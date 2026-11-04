"""The editor on the presenter harness, for the record half's tests moved off Textual (web-editor-records, section 5).

The tests keep their shape, as `tests/fight_harness.py` keeps the fight's: `editor_app(d)` (or `HarnessEditor` with
`EditorApp`'s arguments) builds the editor presenter on the model `EditorApp` builds, and `drive(app, test, size)`
puts it in a `tests/present.py` Harness at `size` and runs `await test(app, pilot)`, `pilot` a `HarnessPilot` that
`fight_harness`'s `press()`, `settled()`, `until()` and `click()` take as `tests/tui.py`'s take Textual's pilot.

The app the tests read is `HarnessEditor`: the model's attributes (`owners`, `action`, `gen`, ...), the presenter
(`ed`), and the views `EditorApp` keeps for them (`rows`, `char_rows`, `step_lists`, `records`, `object_form`,
`groups`, the records' tree `nodes`). What a test read off a widget it reads off the component drawn under that id
(`EView`): `app.rows["cost"].query_one(Input).value = "3"` is the field's Changed, `.press()` a button's Pressed,
`app.query_one(Tree).cursor_node` the tree's cursor as a node (`NodeView`, one per node id, so `is` holds as it did
for Textual's nodes). `app.screen` is the presenter on top (a dialog's as a `ScreenView`), and `ConfirmScreen`,
`AskScreen`, `NewFighterScreen`, `NewCreatureScreen`, `FolderPickScreen` here answer isinstance() for it.

Every form of the map side is the presenter's area here as in Textual (`app.map_form`, `app.tileset_form`,
`app.scenario_form`, `app.tournament_form`, `app.campaign_form`, `app.world_form`: EditorApp's views), and a picker's
old screen class (`RoundPickScreen`, ...) is its presenter's, which `app.screen` answers isinstance() for.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

from rich.text import Text
from textual.css.query import NoMatches
from textual.geometry import Region

from fights import editor as E
from fights.engine import paths
from fights.engine import resolve as R
from fights.present import events as EV
from fights.present import kit as K
from fights.present.editor import folders as FO
from fights.present.editor import forms as FM
from fights.present.editor import objects as PO
from fights.present.editor import presenter as PE
from fights.present.editor.legend import LegendDetail
from fights.present.editor.mapform import NewMapPresenter
from fights.present.editor.model import EditorModel
from fights.present.presenter import Presenter
from fight_harness import HarnessPilot
from present import Harness, HarnessContext, tree_path

SIZE = (200, 60)  # the old tests' terminal

KINDS = {  # a Textual widget class's name -> the kit's component drawn for it
    "Input": K.Input,
    "Select": K.Select,
    "Checkbox": K.Checkbox,
    "Tick": K.Checkbox,
    "Static": K.Static,
    "Label": K.Static,
    "Button": K.Button,
    "TextArea": K.CodeEditor,
    "Tree": K.Tree,
    "TabbedContent": K.Tabs,
    "ContentSwitcher": K.Switcher,
    "Collapsible": K.Collapsible,
    "OptionList": K.OptionList,
}


# ---------------------------------------------------------------------------- the harness and its context


class EditorContext(HarnessContext):
    """The harness's context, its notifications through the app's `notify()` (which a test may replace)."""

    def notify(self, text, severity="information", timeout=None) -> None:
        app = self.h.app
        if app is None:
            super().notify(text, severity, timeout)
        else:
            app.notify(text, severity=severity, timeout=timeout)


@dataclass
class EditorHarness(Harness):
    """A Harness whose presenters notify through `app`, and whose input keeps the records' tree nodes in step."""

    app: object = None

    def push(self, presenter, on_result, pusher) -> None:
        presenter.attach(EditorContext(self, presenter))
        presenter.handle(EV.Resized(*self.size))
        from present import _Frame  # noqa: PLC0415

        self.stack.append(_Frame(presenter, on_result, pusher))
        presenter.mounted()
        self.synced()

    def synced(self) -> None:
        if self.app is not None:
            self.app.sync()

    def press(self, *keys: str) -> None:
        super().press(*keys)
        self.synced()

    def click(self, target: str, option: str | None = None) -> None:
        super().click(target, option)
        self.synced()

    def run_workers(self) -> int:
        ran = super().run_workers()
        self.synced()
        return ran

    def advance(self, seconds: float) -> None:
        super().advance(seconds)
        self.synced()


# ---------------------------------------------------------------------------- the dialogs, for isinstance()


class _ScreenKind(type):
    """A stand-in for one of the editor's Textual screens: isinstance() asks the presenter on top."""

    def __instancecheck__(cls, obj) -> bool:
        p = obj.presenter if isinstance(obj, ScreenView) else obj
        return isinstance(p, cls.presenter_class) and p.__dict__.get("heading", "").startswith(cls.heading)


class ConfirmScreen(metaclass=_ScreenKind):
    presenter_class, heading = PE.ConfirmPresenter, ""


class AskScreen(metaclass=_ScreenKind):
    presenter_class, heading = PE.AskPresenter, ""


class NewFighterScreen(metaclass=_ScreenKind):
    presenter_class, heading = PE.AskPresenter, "New fighter"


class NewCreatureScreen(metaclass=_ScreenKind):
    presenter_class, heading = PE.AskPresenter, "New creature"


class NewObjectScreen(metaclass=_ScreenKind):
    presenter_class, heading = PE.AskPresenter, "New object"


class LegendDetailScreen(metaclass=_ScreenKind):
    presenter_class, heading = LegendDetail, ""


class NewMapScreen(metaclass=_ScreenKind):
    presenter_class, heading = NewMapPresenter, ""


class RuleRow:
    """A tileset rule row, as query() takes the old widget's class (`.rulerow`)."""


class NewTileScreen(metaclass=_ScreenKind):
    presenter_class, heading = PE.AskPresenter, "New tile"


class NewTilesetScreen(metaclass=_ScreenKind):
    presenter_class, heading = PE.AskPresenter, "New tileset"


class RenameScreen(metaclass=_ScreenKind):
    presenter_class, heading = PE.AskPresenter, "Rename"


class FolderPickScreen(metaclass=_ScreenKind):
    presenter_class, heading = PE.FolderPickPresenter, ""
    PREFIX = PE.FolderPickPresenter.PREFIX

    @classmethod
    def option_id(cls, rel: str) -> str:
        return cls.PREFIX + rel


class ScreenView:
    """A presenter on the harness's stack as the tests read a screen: its attributes, query_one(), dismiss()."""

    def __init__(self, app: HarnessEditor, presenter: Presenter) -> None:
        self.app, self.presenter = app, presenter

    @property
    def __class__(self):  # isinstance(app.screen, RoundPickScreen): the presenter's class (an old screen's name)
        return type(self.presenter)

    def __getattr__(self, name: str):
        if name == "rows" and isinstance(self.presenter, LegendDetail):
            return self.effect_rows
        if name == "maps" and hasattr(self.presenter, "map_rows"):  # New scenario's choices (its maps: map states)
            return self.presenter.map_rows
        if name == "view" and hasattr(self.presenter, "map_view"):  # the map picker's map (the old screen's view)
            from fights.ui.editor.views import MapStateView  # noqa: PLC0415

            return MapStateView(self.app, self.presenter, "mp-map")
        return getattr(self.presenter, name)

    def effect_rows(self) -> list:
        """The legend dialog's effect rows as the old EffectRow widgets were read: `row.damage`, `row.text`, ..."""
        screen = self

        class EffectRowView:
            def __init__(self, i: int) -> None:
                self.i = i

            def __getattr__(self, key: str):
                return screen.query_one(f"#ef-{self.i}-{key}")

        return [EffectRowView(i) for i in range(len(self.presenter.rows))]

    def __eq__(self, other) -> bool:
        return self.presenter is (other.presenter if isinstance(other, ScreenView) else other)

    def __hash__(self) -> int:
        return id(self.presenter)

    def query_one(self, selector, kind=None) -> EView:
        return self.app.query_in(self.presenter, None, selector, kind)

    def query(self, selector=None) -> Query:
        return self.app.query_all(self.presenter, None, selector)

    def dismiss(self, value=None) -> None:
        """Popped with `value` (a folder picker's option id: the folder it names)."""
        p = self.presenter
        if isinstance(p, PE.FolderPickPresenter) and isinstance(value, str):
            value = value.removeprefix(p.PREFIX)
        if p.ctx is not None:
            p.ctx.pop(value)
        self.app.sync()


# ---------------------------------------------------------------------------- the tree's nodes


class NodeView:
    """A node of the editor's tree as Textual's TreeNode was read: `data` (its id), `label`, `children`, `parent`."""

    def __init__(self, app: HarnessEditor, nid: str | None) -> None:
        self.app, self.nid = app, nid  # None: the hidden root

    def _node(self) -> K.TreeNode | None:
        return self.app.kit_node(self.nid) if self.nid is not None else None

    @property
    def data(self) -> str | None:
        return self.nid

    id = data

    @property
    def label(self) -> Text:
        n = self._node()
        label = n.label if n is not None else ""
        return label if isinstance(label, Text) else Text.from_markup(label)

    @property
    def children(self) -> list[NodeView]:
        if self.nid is None:
            tree = self.app.tree_comp()
            return [self.app.node(n.id) for n in (tree.nodes if tree is not None else ())]
        n = self._node()
        return [self.app.node(c.id) for c in (n.children if n is not None else ())]

    @property
    def parent(self) -> NodeView | None:
        if self.nid is None:
            return None
        tree = self.app.tree_comp()
        path = tree_path(tree.nodes, self.nid) if tree is not None else None
        if path is None:
            return None
        return self.app.node(path[-2].id) if len(path) > 1 else self.app.node(None)

    @property
    def tree(self):
        return self.app.query_one("#tree") if self.nid is None or self._node() is not None else None

    @property
    def is_expanded(self) -> bool:
        n = self._node()
        return bool(n is not None and n.expanded)

    def expand(self) -> None:
        if self.nid is not None and not self.is_expanded:
            self.app.ed.handle(EV.NodeToggled("tree", self.nid, expanded=True))
            self.app.sync()

    def collapse(self) -> None:
        if self.nid is not None and self.is_expanded:
            self.app.ed.handle(EV.NodeToggled("tree", self.nid, expanded=False))
            self.app.sync()

    def __repr__(self) -> str:
        return f"NodeView({self.nid!r})"


# ---------------------------------------------------------------------------- a component as its widget


class Query(list):
    """What Textual's query() gave: a list with first() and last()."""

    def first(self):
        if not self:
            raise NoMatches("nothing matches")
        return self[0]

    def last(self):
        if not self:
            raise NoMatches("nothing matches")
        return self[-1]

    def results(self, kind=None):
        want = KINDS.get(getattr(kind, "__name__", ""))
        return [v for v in self if want is None or isinstance(v.comp, want)]


def _matches(comp: K.Component, token: str) -> bool:
    """Whether `comp` is what one selector token names: `#id`, `.class` or a widget class's name."""
    if token.startswith("#"):
        return comp.id == token[1:]
    if token.startswith("."):
        return token[1:] in comp.classes.split()
    want = KINDS.get(token)
    return want is not None and type(comp) is want


CLASS_TOKENS = {"RuleRow": ".rulerow"}  # a stand-in widget class -> the components' class


def _tokens(selector, kind=None) -> list[str]:
    if isinstance(selector, type):
        tokens = [CLASS_TOKENS.get(selector.__name__, selector.__name__)]
    else:
        tokens = str(selector).split()
    if kind is not None:
        tokens[-1:] = [tokens[-1]]  # the kind only checks what the selector found
    return tokens


def option_view(o: K.Option):
    """A list's option as Textual's Option (and a SelectionList's Selection) was read: id, prompt, value, disabled."""
    prompt = o.label if isinstance(o.label, Text) else Text(str(o.label))
    return type(
        "OptionView",
        (),
        {"id": o.id, "prompt": prompt, "value": o.id, "disabled": o.disabled, "tooltip": getattr(o, "tooltip", None)},
    )()


class EView:
    """A component of a presenter's view under the interface of the Textual widget drawn for it."""

    def __init__(self, app: HarnessEditor, owner: Presenter, cid: str) -> None:
        object.__setattr__(self, "app", app)
        object.__setattr__(self, "owner", owner)
        object.__setattr__(self, "cid", cid)

    # ------------------------------------------------------------------ what it is
    @property
    def comp(self) -> K.Component | None:
        return self.app.index_of(self.owner).get(self.cid)

    @property
    def id(self) -> str:
        return self.cid

    def __repr__(self) -> str:
        return f"EView({type(self.comp).__name__}#{self.cid})"

    @property
    def name(self) -> str | None:
        """A field's part (`TEC` of a min_stat row, `clinch` of a range tick), as the form's widgets were named."""
        if self.owner is self.app.ed and (hit := self.app.ed.index.parts.get(self.cid)) is not None:
            return hit[1]
        return None

    def has_class(self, name: str) -> bool:
        comp = self.comp
        if name == "-invalid" and isinstance(comp, K.Input):  # Textual's class of a field its validator refuses
            return not comp.checks_out
        return comp is not None and name in comp.classes.split()

    @property
    def display(self) -> bool:
        comp = self.comp
        return comp is not None and comp.shown

    @property
    def can_focus(self) -> bool:
        comp = self.comp
        return comp is not None and comp.focusable

    @property
    def ancestors_with_self(self) -> list[EView]:
        out, cid = [self], self.cid
        parents = self.app.parents_of(self.owner)
        while (up := parents.get(cid)) is not None:
            out.append(self.app.view_of(self.owner, up))
            cid = up
        return out

    @property
    def parent(self) -> EView | None:
        up = self.app.parents_of(self.owner).get(self.cid)
        return self.app.view_of(self.owner, up) if up is not None else None

    # ------------------------------------------------------------------ a field's value
    @property
    def value(self):
        comp = self.comp
        return getattr(comp, "value", None)

    @value.setter
    def value(self, value) -> None:
        comp = self.comp
        if isinstance(comp, K.Checkbox):
            if comp.value != bool(value):
                self.owner.handle(EV.Toggled(self.cid, self.cid, on=bool(value)))
        elif isinstance(comp, K.Select):
            value = K.BLANK if value is None else str(value)
            if comp.value != value:
                self.owner.handle(EV.Changed(self.cid, value))
        elif isinstance(comp, K.Input):
            if comp.value != value:
                self.owner.handle(EV.Changed(self.cid, str(value)))
        else:
            raise TypeError(f"{self!r} takes no value")
        self.app.sync()

    def is_blank(self) -> bool:
        return self.value == K.BLANK

    def clear(self) -> None:
        self.value = K.BLANK

    @property
    def placeholder(self) -> str:
        return getattr(self.comp, "placeholder", "")

    @property
    def expanded(self) -> bool:
        return bool(getattr(self.comp, "expanded", False))

    @property
    def collapsed(self) -> bool:
        return bool(getattr(self.comp, "collapsed", False))

    @collapsed.setter
    def collapsed(self, value: bool) -> None:
        if self.collapsed != value:
            self.owner.handle(EV.NodeToggled(self.cid, "", expanded=not value))
            self.app.sync()

    @property
    def _options(self) -> list:
        """A choice's (label, value) pairs; a list's options as Textual's Option / Selection were read."""
        return [option_view(o) if isinstance(o, K.Option) else o for o in getattr(self.comp, "options", ())]

    # ------------------------------------------------------------------ a selection list
    @property
    def selected(self) -> list:
        """The ticked options' ids (SelectionList.selected)."""
        return list(getattr(self.comp, "selected", ()))

    def select(self, value) -> None:
        if value not in self.selected:
            self.toggle(value)

    def deselect(self, value) -> None:
        if value in self.selected:
            self.toggle(value)

    def toggle(self, value) -> None:
        self.owner.handle(EV.Toggled(self.cid, str(value), on=value not in self.selected))
        self.app.sync()

    @property
    def label(self):
        comp = self.comp
        return getattr(comp, "label", getattr(comp, "title", ""))

    # ------------------------------------------------------------------ a tileset's rule row
    RULE_PARTS = ("tags", "blocks", "tile", "glyph", "fg")

    def __getattr__(self, name: str):
        """A rule row's `kind` and its fields (`tags`, `blocks`, `tile`, `glyph`, `fg`), as the old RuleRow had them."""
        if name in ("kind", *EView.RULE_PARTS) and self.has_class("rulerow"):
            if name == "kind":
                return "default" if self.cid.startswith("rule-defaults-") else "object"
            return self.query_one(f".r{name}")
        raise AttributeError(name)

    # ------------------------------------------------------------------ an option list
    @property
    def option_count(self) -> int:
        return len(getattr(self.comp, "options", ()))

    def get_option_at_index(self, i: int):
        return option_view(self.comp.options[i])

    @property
    def options(self) -> list:
        return [option_view(o) if isinstance(o, K.Option) else o for o in getattr(self.comp, "options", ())]

    @property
    def highlighted(self):
        return getattr(self.comp, "highlighted", None)

    @highlighted.setter
    def highlighted(self, i) -> None:
        comp = self.comp
        if comp.highlighted != i and i is not None:
            self.owner.handle(EV.Highlighted(self.cid, comp.options[i].id, i))
            self.app.sync()

    @property
    def prompt(self):
        return getattr(self.comp, "prompt", None)

    @property
    def tooltip(self):
        return getattr(self.comp, "tooltip", None)

    # ------------------------------------------------------------------ a text
    def render(self) -> Text:
        comp = self.comp
        text = getattr(comp, "text", None)
        if text is None:
            text = getattr(comp, "label", "")
        return text if isinstance(text, Text) else Text(str(text))

    @property
    def renderable(self) -> Text:
        return self.render()

    content = renderable

    @property
    def text(self) -> str:
        comp = self.comp
        text = getattr(comp, "text", "")
        return text if isinstance(text, str) else text.plain

    @text.setter
    def text(self, text: str) -> None:
        """A code editor's text set, as the TextArea's `text` setter reports it."""
        self.load_text(text)

    def load_text(self, text: str) -> None:
        """A code editor's new text, as its TextArea reports it."""
        self.owner.handle(EV.Changed(self.cid, text))
        self.app.sync()

    # ------------------------------------------------------------------ acting on it
    def press(self) -> None:
        self.owner.handle(EV.Pressed(self.cid))
        self.app.sync()

    def focus(self) -> None:
        """The focus here, as Textual's focus() gives it (a field's text selected, as select_on_focus does)."""
        self.owner.focused = self.cid
        self.app.sync()

    # ------------------------------------------------------------------ inside it
    def query_one(self, selector, kind=None) -> EView:
        return self.app.query_in(self.owner, self.cid, selector, kind)

    def query(self, selector=None) -> Query:
        return self.app.query_all(self.owner, self.cid, selector)

    # ------------------------------------------------------------------ a row of a form: its field
    def _state(self) -> FM.FieldState | None:
        ed = self.app.ed
        for st in (*ed.fields.values(), *(x for b in ed.steps.values() for blk in b for x in blk.values())):
            if st.row_id == self.cid:
                return st
        return None

    @property
    def f(self):
        st = self._state()
        if st is None:
            raise AttributeError(f"{self!r} is not a field's row")
        return st.f

    def read(self):
        st = self._state()
        return st.value(self.app.ed.templates())

    def write(self, value) -> None:
        st = self._state()
        self.app.write_field(st, value)

    # ------------------------------------------------------------------ a switcher, the tabs, the tree
    @property
    def current(self) -> str | None:
        return getattr(self.comp, "current", None)

    @property
    def visible_content(self) -> EView | None:
        comp = self.comp
        shown = comp.shown_children if comp is not None else ()
        return self.app.view_of(self.owner, shown[0].id) if shown and shown[0].id else None

    @property
    def active(self) -> str | None:
        comp = self.comp
        return comp.active_id if isinstance(comp, K.Tabs) else None

    @active.setter
    def active(self, pane: str) -> None:
        comp = self.comp
        ids = [p.id for p in comp.panes]
        if comp.active_id != pane:
            self.owner.handle(EV.Highlighted(self.cid, pane, ids.index(pane)))
            self.app.sync()

    def get_tab(self, pane: str):
        comp = self.comp
        tab = next(p for p in comp.panes if p.id == pane)
        return type("Tab", (), {"label": tab.label, "id": tab.id})()

    @property
    def cursor_node(self) -> NodeView | None:
        cursor = getattr(self.comp, "cursor", None)
        return self.app.node(cursor) if cursor is not None else None

    @property
    def root(self) -> NodeView:
        return self.app.node(None)

    def move_cursor(self, node: NodeView | None) -> None:
        if node is None:
            return
        self.app.harness.tree_to(self.cid, node.data)
        self.app.sync()

    def select_node(self, node: NodeView | None) -> None:
        self.move_cursor(node)

    # ------------------------------------------------------------------ where the layout puts it
    def _laid(self):
        h = self.app.harness
        if h is None:
            return None
        if h.presenter is not self.owner:
            from fights.present import layout as L  # noqa: PLC0415

            return L.lay_out(self.owner.view(), *h.size, modal=self.owner.MODAL).of(self.cid)
        return h.layout().of(self.cid)

    @property
    def region(self):
        lay = self._laid()
        r = lay.region if lay is not None else K_EMPTY
        return Region(r.x, r.y, r.width, r.height)  # Textual's (contains_region(), ...)

    @property
    def size(self):
        lay = self._laid()
        return lay.content if lay is not None else K_EMPTY

    @property
    def border_title(self) -> str:
        comp = self.comp
        if isinstance(comp, K.Pane):
            return comp.border_title
        for c in K.walk(self.owner.view()):
            if isinstance(c, K.Pane) and any(b.id == self.cid for b in c.body):
                return c.border_title
        return ""


class _Empty:
    x = y = width = height = 0


K_EMPTY = _Empty()


# ---------------------------------------------------------------------------- the app


class HarnessEditor:
    """EditorApp's interface on the editor presenter, for the harness (see the module's docstring)."""

    title_of = staticmethod(PE.editor_title)

    def __init__(
        self,
        common: Path = R.COMMON_PATH,
        creatures: Path = R.COMMON_CREATURES_PATH,
        fighters: Path | None = None,
        mirror: Path | None = None,
        maps: Path | None = R.MAPS_PATH,
        *,
        tiles: str | None = None,
        scenarios: Path | None = R.SCENARIOS_PATH,
        objects: Path | None = None,
        tilesets: Path | None = None,
        logs: Path | None = paths.LOGS,
        tournaments: Path | None = R.TOURNAMENTS_PATH,
        campaigns: Path | None = R.CAMPAIGNS_PATH,
        worlds: Path | None = R.WORLDS_PATH,
    ) -> None:
        model = EditorModel(
            common,
            creatures,
            fighters if fighters is not None else E.FIGHTERS_PATH,
            mirror,
            maps,
            scenarios=scenarios,
            objects=objects if objects is not None else R.COMMON_OBJECTS_PATH,
            tilesets=tilesets if tilesets is not None else E.TILESETS_PATH,
            logs=logs,
            tournaments=tournaments,
            campaigns=campaigns,
            worlds=worlds,
        )
        d = self.__dict__
        d["model"] = model
        model.folders = E.TreeFolders(model, self)  # the folders, finding their nodes in the tree (`node()`)
        d["program"] = PE.EditorProgram(model)
        d["ed"] = self.program.first()
        d["folders"] = self.ed.folders
        d["inherit"] = self.ed.inherit
        d["records"] = E.RecordsShim(self)
        model.tiles, model.theme_tiles = tiles, "dark"
        d["harness"] = None
        d["_views"] = {}
        d["_nodes"] = {}
        d["_index"] = (None, {}, {})  # (the view root, components by id, each id's container's id)
        d["_synced"] = None
        d["notify"] = self._notify

    # ------------------------------------------------------------------ the model's attributes
    def __getattr__(self, name: str):
        if name in E.MODEL_ATTRS:
            return getattr(self.model, name)
        raise AttributeError(name)

    def __setattr__(self, name: str, value) -> None:
        if name in E.MODEL_ATTRS:
            setattr(self.model, name, value)
        elif isinstance(getattr(type(self), name, None), property):
            object.__setattr__(self, name, value)
        else:
            self.__dict__[name] = value

    # ------------------------------------------------------------------ the harness
    def _notify(self, message, severity="information", timeout=None) -> None:
        if self.harness is not None:
            self.harness.notifications.append((str(message), severity))
            self.harness.timeouts.append(timeout)

    @property
    def _notifications(self) -> list:
        h = self.harness
        return [type("Note", (), {"message": m, "severity": s})() for m, s in (h.notifications if h else [])]

    @property
    def is_running(self) -> bool:
        return self.harness is not None and not self.harness.exited

    @property
    def ready(self) -> bool:
        return self.harness is not None

    @property
    def title(self) -> str:
        return PE.editor_title()

    @property
    def screen(self):
        h = self.harness
        top = h.presenter if h is not None else self.ed
        return top if top is self.ed else ScreenView(self, top)

    @property
    def screen_stack(self) -> list:
        return list(self.harness.screens) if self.harness is not None else [self.ed]

    @property
    def main(self) -> HarnessEditor:
        return self

    @property
    def focused(self) -> EView | None:
        top = self.harness.presenter if self.harness is not None else self.ed
        cid = top.focused
        if cid is None:
            return None
        view = self.view_of(top, cid)
        wrapped = self.__dict__.get("_selects", {}).get(cid)  # a legend choice as the old Select was read
        return wrapped if wrapped is not None and wrapped.widget is view else view

    @property
    def theme(self) -> str:
        return "textual-light" if self.model.theme_tiles == "light" else "textual-dark"

    @theme.setter
    def theme(self, name: str) -> None:
        """A light theme draws the map side with `light`, as EditorApp.pick_tiles() does."""
        self.model.theme_tiles = "light" if "light" in name else "dark"
        self.model.refresh_tileset()

    def redraw(self) -> None:
        self.ed.touch()
        self.sync()

    def sync(self) -> None:
        """The records' tree nodes (`o.nodes`, `doc.node`) after the view changed, as EditorApp.sync_nodes().

        The view laid out first, as Textual lays it out after a change: a size-reporting component's size (the
        painter's) reaches the presenter (Sized).
        """
        if self.harness is not None:
            self.harness.settle()
        root = self.ed.view()
        if root is self._synced:
            return
        self.__dict__["_synced"] = root
        for o in self.owners:
            o.nodes = {}
        for doc in [*self.objects, *self.model.file_docs()]:
            doc.node = None
        tree = self.tree_comp()
        for nid, ref in self.ed.refs.items():
            if tree is None or tree.node(nid) is None:
                continue
            tn, kind = self.node(nid), ref[0]
            if kind == "owner" and ref[1] is not None:
                ref[1].nodes["owner"] = tn
            elif kind == "action" and ref[1] is not None and ref[2] is not None:
                ref[1].nodes[id(ref[2])] = tn
            elif kind in ("object", *FO.RECORD_LISTS) and len(ref) > 1 and ref[1] is not None:
                ref[1].node = tn

    # ------------------------------------------------------------------ the views by id
    def index_of(self, owner: Presenter) -> dict:
        root = owner.view()
        if owner is self.ed:
            if self._index[0] is not root:
                self.__dict__["_index"] = (root, K.by_id(root), _parent_ids(root))
            return self._index[1]
        return K.by_id(root)

    def parents_of(self, owner: Presenter) -> dict:
        if owner is self.ed:
            self.index_of(owner)
            return self._index[2]
        return _parent_ids(owner.view())

    def view_of(self, owner: Presenter, cid: str) -> EView:
        key = (id(owner), cid)
        got = self._views.get(key)
        if got is None or got.owner is not owner:
            got = self._views[key] = EView(self, owner, cid)
        return got

    def query_in(self, owner: Presenter, within: str | None, selector, kind=None) -> EView:
        found = self.query_all(owner, within, selector)
        if kind is not None:
            found = Query(found.results(kind))
        if not found:
            raise NoMatches(f"no {selector!r} in {within or type(owner).__name__}")
        return found[0]

    def query_all(self, owner: Presenter, within: str | None, selector=None) -> Query:
        root = owner.view()
        if within is not None:
            root = self.index_of(owner).get(within)
            if root is None:
                return Query()
        tokens = _tokens(selector) if selector is not None else []
        out = Query()
        for comp in K.walk(root):
            if comp is root or comp.id is None:
                continue
            if tokens and not _matches(comp, tokens[-1]):
                continue
            if len(tokens) > 1 and not self._under(owner, comp.id, tokens[:-1]):
                continue
            out.append(self.view_of(owner, comp.id))
        return out

    def _under(self, owner: Presenter, cid: str, tokens: list[str]) -> bool:
        """Whether `cid` is inside components matching `tokens`, outermost first."""
        parents, index = self.parents_of(owner), self.index_of(owner)
        want = list(tokens)
        up = parents.get(cid)
        while up is not None and want:
            if _matches(index[up], want[-1]):
                want.pop()
            up = parents.get(up)
        return not want

    def query_one(self, selector, kind=None) -> EView:
        return self.query_in(self.ed, None, selector, kind)

    def query(self, selector=None) -> Query:
        return self.query_all(self.ed, None, selector)

    # ------------------------------------------------------------------ the tree
    def tree_comp(self) -> K.Tree | None:
        comp = self.index_of(self.ed).get("tree")
        return comp if isinstance(comp, K.Tree) else None

    def kit_node(self, nid: str) -> K.TreeNode | None:
        tree = self.tree_comp()
        return tree.node(nid) if tree is not None else None

    def node(self, nid: str | None) -> NodeView:
        got = self._nodes.get(nid)
        if got is None:
            got = self._nodes[nid] = NodeView(self, nid)
        return got

    def tree_node(self, nid: str) -> NodeView | None:
        return self.node(nid) if self.kit_node(nid) is not None else None

    groups = E.EditorApp.groups
    maps_node = E.EditorApp.maps_node
    scenarios_node = E.EditorApp.scenarios_node
    creature_files = E.EditorApp.creature_files

    # ------------------------------------------------------------------ EditorApp's own, on the presenter
    rows = E.EditorApp.rows
    char_rows = E.EditorApp.char_rows
    step_lists = E.EditorApp.step_lists
    object_form = E.EditorApp.object_form
    tree_pane = E.EditorApp.tree_pane
    select = E.EditorApp.select
    select_char = E.EditorApp.select_char
    json_view = E.EditorApp.json_view
    show_json = E.EditorApp.show_json
    mark_dirty = E.EditorApp.mark_dirty
    show_dirty = E.EditorApp.show_dirty
    file_docs = E.EditorApp.file_docs
    entry_sources = E.EditorApp.entry_sources
    pending_deletes = E.EditorApp.pending_deletes
    unsaved = E.EditorApp.unsaved
    common_actions = E.EditorApp.common_actions
    problems_box = E.EditorApp.problems_box
    stats_box = E.EditorApp.stats_box
    write_field = E.EditorApp.write_field
    field_changed = E.EditorApp.field_changed
    sheet_owners = E.EditorApp.sheet_owners
    creature_owners = E.EditorApp.creature_owners
    used_by = E.EditorApp.used_by
    clear_panel = E.EditorApp.clear_panel
    object_templates = E.EditorApp.object_templates
    drawing_doc = E.EditorApp.drawing_doc
    tileset = E.EditorApp.tileset
    map_form = E.EditorApp.map_form
    tileset_form = E.EditorApp.tileset_form
    scenario_form = E.EditorApp.scenario_form
    tournament_form = E.EditorApp.tournament_form
    campaign_form = E.EditorApp.campaign_form
    world_form = E.EditorApp.world_form
    target_kind = E.EditorApp.target_kind
    action_new = E.EditorApp.action_new
    action_copy = E.EditorApp.action_copy
    action_export = E.EditorApp.action_export
    action_delete = E.EditorApp.action_delete
    action_save = E.EditorApp.action_save
    action_focus_panel = E.EditorApp.action_focus_panel
    confirm_delete = E.EditorApp.confirm_delete

    changed = E.EditorApp.changed

    def apply_json(self) -> None:
        self.ed.apply_json()
        self.redraw()

    def blocking_errors(self) -> list[str]:
        self.model.lint_hooks["objects"] = lambda d: PO.object_problems(self.model, d)
        return self.model.blocking_errors()

    def action_quit_safely(self) -> None:
        self.ed.action_quit_safely()
        self.sync()

    def exit(self, value=None) -> None:
        if self.harness is not None:
            self.harness.end(value)


def _parent_ids(root: K.Component) -> dict[str, str]:
    """Each component id's nearest container with an id."""
    out: dict[str, str] = {}

    def visit(comp: K.Component, up: str | None) -> None:
        if comp.id is not None and up is not None:
            out[comp.id] = up
        here = comp.id if comp.id is not None else up
        for child in comp.children:
            visit(child, here)

    visit(root, None)
    return out


# ---------------------------------------------------------------------------- building and driving


def editor_app(d: Path, tiles: str | None = None) -> HarnessEditor:
    """The editor on test_editor's copies in `d`, on the harness (test_editor.make_app()'s, without Textual)."""
    app = HarnessEditor(
        d / "common_actions", d / "common_creatures", d / "fighters", d / "refs" / "common_actions", d / "maps",
        tiles=tiles, scenarios=d / "scenarios", objects=d / "objects", tilesets=d / "tiles", logs=d / "logs",
        tournaments=d / "tournaments", campaigns=d / "campaigns", worlds=d / "worlds",
    )  # fmt: skip
    done = app.ed.on_worker_done

    def shown(event):  # which edit (`gen`) the figures on screen are for: stats() waits for the latest
        done(event)
        if isinstance(event.result, tuple) and event.result[0] == app.gen:
            app.stats_gen = app.gen

    app.stats_gen, app.ed.on_worker_done = None, shown
    return app


def drive(app: HarnessEditor, test, size=SIZE) -> HarnessEditor:
    """Put `app` in a Harness at `size` and run `await test(app, pilot)` (the workers at the start run first)."""
    h = EditorHarness(app.program, size, app=app)
    app.harness = h
    h.run_workers()
    asyncio.run(test(app, HarnessPilot(app, h)))
    return app


def is_harness(app) -> bool:
    """Whether `app` is the editor on the harness (else Textual's EditorApp)."""
    return isinstance(app, HarnessEditor)


# ---------------------------------------------------------------------------- the tree helpers, by node id


async def drag(pilot, view, a, b) -> None:
    """A mouse drag on a map view (a placer's, a picker's): the button down on cell `a`, up on cell `b`, then the
    click Textual sends on the release, as `tui.drag()` does on a MapView (in Textual: tui's).
    """
    from fight_harness import settled  # noqa: PLC0415
    from fights.present import behave as BH  # noqa: PLC0415

    if not isinstance(pilot, HarnessPilot):
        from tui import drag as tui_drag  # noqa: PLC0415

        await tui_drag(pilot, view, a, b)
        return
    h = pilot.harness
    owner = h.presenter
    cid = view.id
    state = owner.maps[cid]
    owner.handle(EV.Focused(cid))
    h.view()

    def at(cell):
        w = state.window
        return ((cell[0] - w.x0) * 2 + state.pad[0] + state.ruler[0], cell[1] - w.y0 + state.pad[1] + state.ruler[1])

    for action, cell in (("down", a), ("up", b), ("click", b)):
        h.view()
        for event in BH.map_mouse(state, action, at(cell)):
            owner.handle(event)
    h.synced()
    await settled(pilot)


async def tree_to(app: HarnessEditor, pilot, nid) -> EView:
    """The tree focused and its cursor on node `nid` (a NodeView, a record or an id), its parents opened first."""
    from tui import node_id  # noqa: PLC0415

    if isinstance(nid, NodeView):
        nid = nid.nid
    elif not isinstance(nid, str):
        nid = node_id(app, nid)
    h = app.harness
    h.presenter.handle(EV.Focused("tree"))
    h.tree_to("tree", nid)
    h.run_workers()
    app.sync()
    assert app.ed.cursors.get("tree") == nid, f"the cursor isn't on {nid}"
    return app.query_one("#tree")


# ---------------------------------------------------------------------------- the panel keys' checks


def shown_rows(app: HarnessEditor) -> list:
    """The editor's PANELS rows whose panel is shown now (the Form and JSON rows by their tabs)."""
    index = app.index_of(app.ed)
    shown = {c.id for c in K.shown_walk(app.ed.view()) if c.id}
    out = []
    for p in app.ed.PANELS:
        if (p.title in ("Form", "JSON") and "tabs" in index) or any(one in shown for one in p.id.split("|")):
            out.append(p)
    return out


def title_of(app: HarnessEditor, panel) -> str:
    """What the panel shows as its title: the tab's label, or the border title of the pane drawn for it."""
    tabs = app.index_of(app.ed).get("tabs")
    if panel.title in ("Form", "JSON") and isinstance(tabs, K.Tabs):
        return next(p.label for p in tabs.panes if p.id == ("formtab" if panel.title == "Form" else "jsontab"))
    for one in panel.id.split("|"):
        if one in app.index_of(app.ed):
            return app.view_of(app.ed, one).border_title
    return ""


def problems(app: HarnessEditor) -> list[str]:
    """What is wrong with the editor's panel keys as shown (panel_check.problems() on the presenter's view)."""
    rows = shown_rows(app)
    found = [f"{p.id}: the title {title_of(app, p)!r} does not show ({p.key})" for p in rows
             if f"({p.key})" not in title_of(app, p)]  # fmt: skip
    found += [
        f"{p.id}: the key {p.key!r} is not a plain letter" for p in rows if not (len(p.key) == 1 and p.key.isalpha())
    ]
    keys = [p.key for p in rows]
    found += [f"the key {k!r} is on two panels shown together" for k in sorted(set(keys)) if keys.count(k) > 1]
    return found
