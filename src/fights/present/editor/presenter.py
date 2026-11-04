"""The editor presenter: the Textual editor's shell and its record half (actions, fighters, creatures) as a presenter.

`EditorProgram` runs `EditorPresenter` over an `EditorModel`: the tree computed from the model on the left
(`fights.present.editor.tree`, ids by record) with the tool buttons under it, the Form and JSON tabs in the middle
(the forms generated from the field specs, `fights.present.editor.forms`), the help line, and on the right the
matchup, the checks and the figures. What an edit does to a record is `fights.present.editor.records`'; the figures
and the rating run as workers posting their progress, a stale result dropped by the model's `gen`. The kinds not
moved yet (scenarios, tournaments, campaigns, worlds) open nothing here: the form says so. Maps and tilesets are its
areas (`MapArea`, `TilesetArea`), drawn by every host.
The web host serves it for `uv run editor --web`; the Textual editor is still `fights.editor.EditorApp`.
"""

from __future__ import annotations

import copy
import json
import threading
from typing import TYPE_CHECKING

from rich.text import Text

from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import rating as RT
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.present import events as EV
from fights.present import keys as KY
from fights.present import kit as K
from fights.present.editor import codec as CD
from fights.present.editor import export as PX
from fights.present.editor import forms as FM
from fights.present.editor import mapform as MF
from fights.present.editor import moves as MV
from fights.present.editor import objects as PO
from fights.present.editor import records as PR
from fights.present.editor import scenarios as SCN
from fights.present.editor import scnform as SF
from fights.present.editor import steps as PS
from fights.present.editor import tileform as TF
from fights.present.editor import tree as TR
from fights.present.editor.dialogs import Ask
from fights.present.editor.docs import get_path, sorted_actions
from fights.present.editor.fields import FORMS, SECTIONS
from fights.present.editor.folders import KINDS, RECORD_LISTS, ROOT_ATTR
from fights.present.editor.inherit import Inherit
from fights.present.editor.model import ERRORS_SHOWN, SaveHooks
from fights.present.presenter import ERROR, INFO, WARNING, Presenter, Program

if TYPE_CHECKING:
    from pathlib import Path

    from fights.present.editor.docs import ObjectDoc, Owner
    from fights.present.editor.fields import Field
    from fights.present.editor.model import EditorModel

TITLE = "Brawl editor"
HELP_START = "Hover or focus a field to see what it does."
NOT_HERE = "{} aren't in the web version yet: run `uv run editor` for them"
NOT_HERE_DO = "{} isn't in the web version yet: run `uv run editor` for it"
KIND_WORDS = {
    "scenario": ("Scenarios", "scenario"),
    "tournament": ("Tournaments", "tournament"),
    "campaign": ("Campaigns", "campaign"),
    "world": ("Worlds", "world"),
}  # a kind not moved yet: its plural (the form's line), its word (an operation's)
KIND_OF_SCOPE = {"common": "action", "creature": "creature", "sheet": "fighter"}
NATIVE_FORMS = ("scenario", "tournament", "campaign", "world")  # the forms a host may draw natively (until wave 7b)
NATIVE_ATTR: dict[str, str] = {}  # a native kind -> the model's attribute of its open record (else its name)
AREA_KINDS = ("map", "tileset", "tile", "scenario")  # what the presenter's own areas make, copy and delete
GROUP_KIND = {
    "common": "action",
    "creature": "creature",
    "sheet": "fighter",
    "object": "object",
    "map": "map",
    "scenario": "scenario",
    "tileset": "tileset",
    "tournament": "tournament",
    "campaign": "campaign",
    "world": "world",
}  # a tree group -> what New / Copy / Delete act on
FIGURES, RATING = "figures", "rating"  # the debounce timers' and the workers' names
FIGURES_DELAY, RATING_DELAY = 0.3, 0.6
LOCK = threading.Lock()  # one simulation at a time (the AI keeps per-suggestion caches in module state)

# the panels (ui/editor/panes.py's EDITOR_PANELS): the record half's four, the map side's keys kept
TREE = KY.Panel("tree", "Records", "t")
FORM = KY.Panel("form|form-sheet|form-creature|form-object|form-tournament|form-campaign|form-world", "Form", "F")
JSON_PANEL = KY.Panel("json", "JSON", "n")
FIGURES_PANEL = KY.Panel("right", "Figures", "i")
EDITOR_PANELS = (
    TREE,
    FORM,
    JSON_PANEL,
    FIGURES_PANEL,
    KY.Panel("painter|placer|wd-placer", "Map", "M"),
    KY.Panel("palette", "Glyphs", "g"),
    KY.Panel("entries", "Entries", "e"),
    KY.Panel("entry-fields", "Entry", "d"),
    KY.Panel("scn-briefing", "Briefing", "b"),
    KY.Panel("tn-people", "People", "p"),
    KY.Panel("ts-tiles", "Tiles", "T"),
    KY.Panel("ts-right", "Rules", "R"),
)
NO_PANEL = "No {} for this record"

# EditorApp.CSS, as the components' styles
MAIN = {"height": "1fr"}
LEFT = {"width": "42"}
SCROLLBAR = {"scrollbar-size-vertical": "2"}  # Textual's (EditorApp has no `*` rule making it 1)
TREE_STYLE = {"height": "1fr", "border": "round $primary"} | SCROLLBAR
TOOLS = {"height": "2", "grid-size": "4", "grid-columns": "1fr", "grid-gutter": "0 1"}
TOOL = {"width": "100%", "min-width": "6", "content-align": "left middle", "text-align": "left"}
CENTER = {"width": "1fr"}
TABS = {"height": "1fr"}
FORM_STYLE = {"padding": "0 1"} | SCROLLBAR
OBJECT_FORM_STYLE = dict(SCROLLBAR)  # `#form, #form-sheet, #form-creature { padding: 0 1 }`: not the object's
HELP = {"height": "5", "border": "round $secondary", "padding": "0 1"}
RIGHT = {"width": "64", "border": "round $secondary", "padding": "0 1"} | SCROLLBAR
RIGHT_FOCUS = {"border": "round $warning"}
MATCHUP = {"height": "1"}
MLABEL = {"width": "10", "color": "$text-muted"}
INFO = {"padding": "0 1", "margin": "0 0 1 0"}
JSON_STYLE = {"height": "1fr"} | SCROLLBAR
JSONBAR = {"height": "1"}
PROBLEMS = {"margin": "1 0 0 0"}
TOOLS_ROW = (
    (
        "new",
        "New",
        "default",
        (
            "a new record of the highlighted kind: an action, fighter, creature, object, map, "
            "scenario, tileset or tile (ctrl+n)"
        ),
    ),
    ("copy", "Copy", "default", "duplicate the highlighted record"),
    (
        "export",
        "Export",
        "default",
        "a readable copy of the fighter, map, scenario, tournament or tileset, named after it (ctrl+e)",
    ),
    (
        "delete",
        "Delete",
        "error",
        "delete the highlighted record, or folder: its records move up (after a confirmation; on ctrl+s)",
    ),
    (
        "folder",
        "Folder",
        "default",
        "a new folder in the highlighted one (fighters, maps, scenarios, tournaments, tilesets; made on ctrl+s)",
    ),
    ("rename", "Rename", "default", "rename the highlighted folder"),
    (
        "move",
        "Move",
        "default",
        "move the marked records (m marks, Esc clears), or the highlighted one, into another folder",
    ),
)
STEP_ADD = "stepadd-"  # a step list's "+ step" choice: `stepadd-<list>`
STEP_DEL = "stepdel-"  # a step block's x: `stepdel-<list>-<index>`


def editor_title() -> str:
    """The title: "Brawl editor", and the active setting's name when the data holds settings."""
    active = SET.active()
    return f"{TITLE}: {active.name}" if active is not None and SET.is_tree() else TITLE


class EditorProgram(Program):
    """The editor as a program: its model, opening on the editor presenter (the program's own keys are none).

    `native`: the host's native forms of the map-side kinds (the Textual editor's; see `EditorPresenter`).
    """

    TITLE = TITLE
    HELP_GROUP = "Editor"
    BINDINGS = ()  # ctrl+q is the editor's own (it asks first when something is unsaved)

    def __init__(self, model: EditorModel, native: object | None = None) -> None:
        """The program over `model`."""
        self.model = model
        self.native = native
        self.editor: EditorPresenter | None = None

    def first(self) -> EditorPresenter:
        """The editor (made once: a host's native forms reach it through `editor`)."""
        if self.editor is None:
            self.editor = EditorPresenter(self.model, self.native)
        return self.editor


class EditorPresenter(Presenter):
    """The editor's screen: the tree, the record forms, the JSON, the checks and the figures (module docstring)."""

    PANELS = EDITOR_PANELS
    HELP_GROUP = "Editor"
    INLINE_STYLES = True  # the Textual adapter: the forms change with the record, their styles go inline
    REDRAW_ON_FOCUS = True  # the help line and the footer follow the focus
    SIZED = True  # the painter's window is fitted to its size (Sized)
    BINDINGS = (
        KY.Binding("ctrl+q", "quit_safely", "Quit", priority=True),  # first: where App's own ctrl+q stands
        KY.Binding("ctrl+s", "save", "Save", priority=True),
        KY.Binding("ctrl+n", "new", "New", priority=True),
        KY.Binding("alt+n", "new", "New", priority=True, show=False),  # ctrl+n never reaches a browser tab
        KY.Binding("ctrl+e", "export", "Export", priority=True),
        KY.Binding("escape", "leave_field", "Leave the field", show=False),
        *KY.panel_bindings(EDITOR_PANELS),
    )
    TREE_BINDINGS = (
        KY.Binding(
            "m",
            "mark",
            "Mark",
            tooltip="mark or unmark the highlighted fighter, map, scenario, tournament or tileset (Move moves the "
            "marked ones)",
        ),
        KY.Binding("escape", "clear_marks", "Clear marks", tooltip="clear every mark"),
    )

    def __init__(self, model: EditorModel, native: object | None = None) -> None:
        """The editor over `model`: nothing open until it is mounted.

        `native`: the forms a host draws itself (the Textual editor's scenarios, tournaments, campaigns and worlds:
        `Native` slots in `#forms`), or None (the web: those kinds aren't here yet). It answers `open(kind, doc)`,
        `verb(verb)` (New, Copy or Delete of its kinds), `export()`, `apply_json()`, `changed()`, `focus_panel(pid)`,
        `lint_hooks()`, `dialog(d, then)`, `saved()` and `open_target(what)`. The maps and tilesets are its own areas.
        """
        super().__init__()
        self.model = model
        self.native = native
        self.kept_form: K.Component | None = None  # the record form while a native form is shown (kept as it was)
        self.inherit = Inherit(model)
        if not isinstance(model.folders, MV.FolderModel):  # the folders, the marks, the moves (the model's unsaved)
            model.folders = MV.FolderModel(model)
        self.folders: MV.FolderModel = model.folders
        self.highlighted_ref: tuple | None = None  # the tree node last highlighted: (kind, record, ...)
        self.new_file: object | None = None  # the creatures or objects file last highlighted: where New puts one
        self.fields: dict[str, FM.FieldState] = {}  # the open record's fields, by path
        self.steps: dict[str, list[dict[str, FM.FieldState]]] = {}  # the action's step blocks' fields, per list
        self.step_stash: dict[str, dict[str, dict]] = {}  # a step removed this session, per list
        self.index = FM.FormIndex(self.opened)
        self.refs: dict[str, tuple] = {}  # each tree node's record
        self.problems = Text()
        self.stats = Text()
        self.help = Text(HELP_START)
        self.json_text = ""
        self.json_version = 0
        self.not_here: str | None = None  # the open kind isn't here yet: the form's line
        self.sub_title = ""
        self.values["attacker"], self.values["defender"] = "owner", "base:5"
        self.map_area = MF.MapArea(self)  # the map form
        self.tileset_area = TF.TilesetArea(self)  # the tileset form
        self.scenario_area = SF.ScenarioArea(self)  # the scenario form (a host without native forms)

    # ------------------------------------------------------------------ the model's parts

    def root(self, kind: str) -> Path | None:
        """A one-file kind's folder (None: the editor has none)."""
        return getattr(self.model, ROOT_ATTR[kind], None)

    def templates(self) -> list[dict]:
        """The common objects as the editor holds them (a holding, a pack read against them)."""
        return self.model.object_templates()

    @property
    def dirs(self) -> dict[str, set[str]]:
        """Each one-file kind's folders as the editor holds them (the folders')."""
        return self.folders.dirs

    @property
    def marks(self) -> list:
        """The records marked for Move (the folders')."""
        return self.folders.marks

    @property
    def mode(self) -> str:
        """What the middle panel edits (the model's)."""
        return self.model.mode

    # ------------------------------------------------------------------ the start

    def mounted(self) -> None:
        """The tree's start (Common actions and each file open), the first action open, the tree focused."""
        self.expanded["tree"] = TR.default_expanded(self.model)
        for what, skipped, why in (
            ("objects", self.model.skipped_objects, "has no 'objects' list"),
            ("maps", self.model.skipped_maps, "is not a JSON object"),
            ("scenarios", self.model.skipped_scenarios, "is not a JSON object"),
            ("tournaments", self.model.skipped_tournaments, "is not a JSON object"),
            ("campaigns", self.model.skipped_campaigns, "is not a JSON object"),
            ("worlds", self.model.skipped_worlds, "is not a JSON object"),
            ("tiles", self.model.skipped_tilesets, "is not a JSON object"),
        ):
            for rel in skipped:
                self.notify(f"{what}/{rel} {why}: skipped", WARNING, 8)
        for problem in SET.problems()[0]:
            self.notify(problem, ERROR, 8)
        if self.native is None:
            self.model.lint_hooks["scenarios"] = lambda d: SCN.scenario_problems(self.model, d)
        if self.model.open_at and self.native is None:
            self.notify(NOT_HERE_DO.format("--open"), WARNING)
        first = next((o for o in self.model.owners if o.actions), None)
        if first is not None:
            a = sorted_actions(first.actions)[0]
            self.open_action(first, a)
            self.expanded["tree"].add(f"category:{first.key}:{a.get('category') or '?'}")
            self.cursors["tree"] = TR.owner_id(first).replace("owner:", "action:", 1) + f":{a.get('id') or '?'}"
        self.focused = "tree"
        self.model.lint_hooks["objects"] = lambda d: PO.object_problems(self.model, d)
        if self.native is not None:
            self.native.mounted()  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ opening a record

    def open_action(self, o: Owner, a: dict) -> None:
        """Open action `a` of `o` in the form, with its matchup and figures."""
        m = self.model
        m.owner, m.new_owner, m.action = o, o, a
        m.new_category = a.get("category") if a.get("category") in R.CATEGORIES else None
        m.mode, m.char, m.map, m.new_kind = "action", None, None, "action"
        m.stash = {}
        self.not_here = None
        self.fields = {
            f.path: FM.field_state(f, get_path(a, f.path), FM.slug(f.path), self.templates())
            for _, fs in SECTIONS
            for f in fs
        }
        self.step_stash = {name: {} for name in PS.LIST_TITLES}
        self.load_steps()
        if o.migrated and not o.told:
            o.told = True
            self.notify("old action format: converted here, save to rewrite the file", WARNING)
        self.sub_title = f"{o.scope}: {o.label}"
        self.show_json()
        self.changed(recompute=True)

    def load_steps(self) -> None:
        """The action's step blocks' fields, from its lists."""
        a = self.model.action or {}
        self.steps = {}
        for name in PS.LIST_TITLES:
            blocks = []
            for i, step in enumerate(a.get(name) or []):
                kind = step.get("step", "?")
                fs = PS.step_fields(kind) if kind in PS.S.STEP_MODELS else []
                base = f"{name}-{i}"
                blocks.append(
                    {f.path: FM.field_state(f, get_path(step, f.path), f"{base}-{FM.slug(f.path)}", None) for f in fs}
                )
            self.steps[name] = blocks

    def open_char(self, o: Owner) -> None:
        """Open a fighter's sheet or a creature's template in the form (its actions stay in the tree)."""
        m = self.model
        m.owner, m.new_owner, m.action = o, o, None
        m.new_category = None
        m.mode, m.char, m.map, m.new_kind = o.scope, o.record(), None, KIND_OF_SCOPE[o.scope]
        self.not_here = None
        self.fields = {
            f.path: FM.field_state(f, get_path(m.char, f.path), FM.slug(f.path), self.templates())
            for _, fs in FORMS[o.scope]
            for f in fs
        }
        self.steps = {}
        self.sub_title = f"{o.scope}: {o.label}"
        self.show_json()
        self.changed(recompute=True)

    def open_object(self, doc: ObjectDoc) -> None:
        """Open a common object in the form (ObjectForm.select_object())."""
        m = self.model
        m.owner = m.new_owner = None
        m.action, m.map, m.object, m.char = None, None, doc, doc.obj
        m.mode, m.new_kind = "object", "object"
        self.not_here = None
        self.fields = {
            f.path: FM.field_state(f, get_path(doc.obj, f.path), FM.slug(f.path), self.templates())
            for _, fs in FORMS["object"]
            for f in fs
        }
        self.steps = {}
        self.sub_title = f"object: {doc.name} ({doc.source.rel})"
        self.show_json()
        self.changed(recompute=True)

    def open_not_here(self, kind: str) -> None:
        """A record of a kind not moved yet highlighted: nothing opens, the form and the JSON say so."""
        self.model.new_kind = kind
        self.not_here = NOT_HERE.format(KIND_WORDS[kind][0])

    def clear_panel(self) -> None:
        """The open record was deleted: nothing in the middle panel edits it any more."""
        m = self.model
        m.owner = m.char = m.action = None
        m.map = m.object = None
        m.gen += 1  # a rating or stats worker still running for it drops its result
        if m.new_owner is not None and m.new_owner not in m.owners:
            m.new_owner = None
        m.mode = "action"
        self.fields, self.steps = {}, {}
        self.problems, self.stats = Text(), Text()
        self.sub_title = ""
        self.show_json()

    def show_json(self) -> None:
        """The JSON tab shows the open record (a new text: its version goes up)."""
        m = self.model
        if self.not_here is not None:
            text = self.not_here
        elif m.mode == "action" and m.action is None:
            text = "null"
        else:
            text = json.dumps(m.json_view(), indent=2, ensure_ascii=False)
        self.json_text = text
        self.json_version += 1

    # ------------------------------------------------------------------ the tree

    def on_highlighted(self, event: EV.Highlighted) -> None:
        """The other tab shown: a focus left in the tab now hidden goes to the tab bar."""
        if (area := self.area_of(event.target)) is not None:
            area.on_highlighted(event.target, event.option)
            return
        if event.target != "tabs" or self.focused is None:
            return
        self.touch()
        if self.focused not in {c.id for c in K.shown_walk(self.view())}:
            self.focused = "tabs"

    def on_node_highlighted(self, event: EV.NodeHighlighted) -> None:  # noqa: PLR0912, PLR0915  one case per kind of node
        """The tree's cursor moved: New acts on that kind, a record opens in the form."""
        if event.target != "tree":
            return
        ref = self.refs.get(event.node)
        if ref is None:
            return
        kind = ref[0]
        m = self.model
        self.highlighted_ref = ref
        if kind == "folder":
            self.folders.highlight_folder(ref[1], ref[2])
            m.new_kind = ref[1]
            return
        if kind == "group":
            one = {"sheet": "fighter"}.get(ref[1], ref[1])
            if one in KINDS:
                self.folders.highlight_group(one)
            else:
                self.folders.folder_at = None
            m.new_kind = GROUP_KIND[ref[1]]
            return
        self.folders.highlight_record(ref[1] if kind in ("owner", *KINDS) else None)
        if kind == "file":
            m.new_kind = "creature" if ref[1].kind == "creatures" else "object"
            self.new_file = ref[1]
            return
        if kind == "object":
            if ref[1] is not None and ref[1] is not m.object:
                self.open_object(ref[1])
            m.new_kind = "object"
            return
        if kind == "action":
            if ref[2] is not m.action:
                self.open_action(ref[1], ref[2])
        elif kind == "owner":
            o = ref[1]
            if o.scope != "common":
                if o.record() is not m.char:
                    self.open_char(o)
                m.new_kind = KIND_OF_SCOPE[o.scope]
            else:
                m.new_kind, m.new_owner, m.new_category = "action", o, None
        elif kind in ("category", "noactions"):
            m.new_kind, m.new_owner = "action", ref[1]
            cat = ref[2] if kind == "category" else None
            m.new_category = cat if cat in R.CATEGORIES else None
        elif kind == "map":
            if ref[1] is not None and (m.map is not ref[1] or m.mode != "map"):
                self.map_area.open(ref[1])
            m.new_kind = "map"
        elif kind == "tileset":
            if ref[1] is not None and (m.tileset_doc is not ref[1] or m.mode != "tileset"):
                self.tileset_area.open(ref[1])
            m.new_kind = "tileset"
        elif kind == "scenario" and self.native is None:
            if ref[1] is not None and (m.scenario is not ref[1] or m.mode != "scenario"):
                self.scenario_area.open(ref[1])
            m.new_kind = "scenario"
        elif kind in KIND_WORDS and self.native is not None and ref[1] is not None:
            if getattr(m, NATIVE_ATTR.get(kind, kind), None) is not ref[1] or m.mode != kind:
                self.native.open(kind, ref[1])  # type: ignore[attr-defined]
            m.new_kind = kind
        elif kind in KIND_WORDS:
            self.open_not_here(kind)

    def tree(self) -> K.Tree:
        """The tree of the model, its ids remembered with their records."""
        builder = RefBuilder(
            self.model, dirs=self.dirs, expanded=self.expanded.setdefault("tree", set()), marks=self.marks
        )
        nodes = builder.nodes()
        self.refs = builder.refs
        return K.Tree(id="tree", nodes=nodes, cursor=self.cursors.get("tree"), style=TREE_STYLE)

    def cursor_record(self) -> object | None:
        """The one-file record (a fighter, map, scenario, ...) under the tree's cursor, else None."""
        ref = self.refs.get(self.cursors.get("tree") or "")
        if ref is None or ref[0] not in ("owner", *KINDS):
            return None
        rec = ref[1]
        return rec if self.folders.kind_of(rec) is not None else None

    def action_mark(self) -> None:
        """m: mark or unmark the highlighted record for Move (marks of another kind cleared first)."""
        rec = self.cursor_record()
        if rec is None:
            self.notify(MV.MARKABLE, timeout=4)
            return
        self.folders.toggle_mark(rec)

    def action_clear_marks(self) -> None:
        """Esc in the tree: no record marked."""
        self.folders.marks = []

    # ------------------------------------------------------------------ the folders

    def new_folder(self) -> None:
        """New folder: ask its name; it goes in the folder highlighted (the kind's root on its group or a record)."""
        place = self.folders.new_folder_place()
        if place is None:
            self.notify(MV.HIGHLIGHT_KIND, WARNING)
            return
        kind, parent, heading = place

        def done(v: dict) -> None:
            rel = self.folders.add_folder(kind, parent, v["name"])
            self.folders_changed(kind, TR.folder_id(kind, rel))

        self.ask(
            [Ask("name", placeholder="its name (act_one)")],
            heading,
            lambda v: self.folders.name_problem(kind, parent, v["name"]),
            done,
        )

    def rename_folder(self) -> None:
        """Rename: ask a new name for the folder highlighted; its records move with it."""
        if self.folders.folder_at is None:
            self.notify(MV.HIGHLIGHT_FOLDER, WARNING)
            return
        kind, old = self.folders.folder_at

        def done(v: dict) -> None:
            new, why = self.folders.rename(kind, old, v["name"])
            if why is not None:
                self.notify(why, ERROR)
            elif new is not None:
                self.folders_changed(kind, TR.folder_id(kind, new))

        self.ask(
            [Ask("name", default=old.rpartition("/")[2])],
            f"Rename the folder {old!r}",
            lambda v: self.folders.rename_check(kind, old, v["name"]),
            done,
        )

    def delete_folder(self) -> bool:
        """Delete on a folder node: once confirmed, its records and subfolders move up; True when it was one."""
        if self.folders.folder_at is None or not str(self.cursors.get("tree") or "").startswith("folder:"):
            return False
        kind, rel = self.folders.folder_at
        question, why = self.folders.delete_question(kind, rel)
        if why is not None:
            self.notify(why, ERROR)
            return True
        into = rel.rpartition("/")[0]

        def go() -> None:
            if (clash := self.folders.regroup(kind, rel, into)) is not None:
                self.notify(clash, ERROR)
                return
            self.folders.folder_at = None
            self.folders_changed(kind, TR.folder_id(kind, into))

        self.confirm(question, "Delete folder", go)
        return True

    def move(self) -> None:
        """Move: ask the target folder, then move the marked records (or the highlighted one) there."""
        recs = self.folders.moving(self.cursor_record())
        if not recs:
            self.notify(MV.NOTHING_TO_MOVE, WARNING)
            return
        kind = self.folders.kind_of(recs[0]) or ""

        def got(rel: object) -> None:
            if not isinstance(rel, str):
                return
            if (clash := self.folders.move_into(kind, recs, rel)) is not None:
                self.notify(clash, ERROR)
                return
            self.open_folder(kind, rel)
            self.folders_changed(kind, self.record_node_id(recs[0]))
            self.notify(MV.moved_note(len(recs), rel), timeout=4)

        self.show(FolderPickPresenter(self.folders.move_rows(recs)), got)

    def record_node_id(self, rec: object) -> str:
        """The tree node id of a one-file record (a fighter's owner node, a map's leaf, ...)."""
        kind = self.folders.kind_of(rec)
        return TR.owner_id(rec) if kind == "fighter" else TR.doc_id(kind or "", rec)  # type: ignore[arg-type]

    def open_folder(self, kind: str, rel: str) -> None:
        """Folder `rel` of `kind` shown open in the tree, its parents and its group too."""
        tree_open = self.expanded.setdefault("tree", set())
        tree_open.add(TR.group_id(TR.GROUP_OF_KIND.get(kind, kind)))
        while rel:
            tree_open.add(TR.folder_id(kind, rel))
            rel = rel.rpartition("/")[0]

    def folders_changed(self, kind: str, cursor: str) -> None:
        """After a folder operation or a move: the folder's parents open, the cursor on `cursor`, the lint."""
        if cursor.startswith("folder:"):
            self.open_folder(kind, cursor.split(":", 2)[2].rpartition("/")[0])
        else:
            self.open_folder(kind, "")
        self.cursor_to(cursor)
        if self.model.mode in ("sheet",):
            self.changed(recompute=False)

    def cursor_to(self, nid: str) -> None:
        """The tree's cursor put on `nid` by the editor, highlighted as if the user had moved it there."""
        self.cursors["tree"] = nid
        self.tree()  # the refs of the tree as it is now
        self.on_node_highlighted(EV.NodeHighlighted("tree", nid))
        if self.native_mode():
            self.native.changed()  # type: ignore[union-attr]

    # ------------------------------------------------------------------ editing a field

    def on_changed(self, event: EV.Changed) -> None:
        """A field typed or picked, the JSON's text, the matchup, a step added."""
        cid = event.target
        if cid == "json":
            self.json_text = event.value
            return
        if (area := self.area_of(cid)) is not None:
            area.on_changed(cid, event.value)
            return
        if cid in ("attacker", "defender"):
            self.changed(recompute=True)
            return
        if cid.startswith(STEP_ADD):
            if event.value != K.BLANK:
                self.add_step(cid.removeprefix(STEP_ADD), event.value)
            self.values.pop(cid, None)
            return
        self.component_changed(cid, event.value)

    def on_toggled(self, event: EV.Toggled) -> None:
        """A tick box of a field."""
        if (area := self.area_of(event.target)) is not None:
            area.on_toggled(event.target, event.on)
            return
        self.component_changed(event.target, event.on)

    def area_of(self, cid: str) -> MF.MapArea | TF.TilesetArea | SF.ScenarioArea | None:
        """The map, tileset or scenario form when it is up and component `cid` is its, else None."""
        mode = self.model.mode
        areas: dict = {"map": self.map_area, "tileset": self.tileset_area}
        if self.native is None:
            areas["scenario"] = self.scenario_area
        area = areas.get(mode)
        return area if area is not None and area.owns(cid) else None

    def on_submitted(self, event: EV.Submitted) -> None:
        """Enter in a field: the map form's size or table, else the presenter's Enter binding."""
        if (area := self.area_of(event.target)) is not None and area.on_submitted(event.target):
            return
        super().on_submitted(event)

    def on_map(self, event: EV.MapEvent) -> None:
        """The painter's Enter, Esc and clicks."""
        if (area := self.area_of(getattr(event, "target", ""))) is not None:
            area.on_map(event)

    # the painter's and the map form's own keys (MapArea's)
    def action_map_paint(self) -> None:
        """Space on the painter."""
        self.map_area.action_paint()

    def action_map_tool(self, kind: str) -> None:
        """r, o, - on the painter."""
        self.map_area.action_tool(kind)

    def action_map_eyedrop(self) -> None:
        """The painter's `e`."""
        self.map_area.action_eyedrop()

    def action_map_digit(self, d: int) -> None:
        """A digit on the painter's risk layer."""
        self.map_area.action_digit(d)

    def action_map_undo(self) -> None:
        """ctrl+z on a map."""
        if self.model.mode == "map":
            self.map_area.action_undo()

    def action_map_redo(self) -> None:
        """ctrl+y on a map."""
        if self.model.mode == "map":
            self.map_area.action_redo()

    # the scenario placer's and the scenario form's own keys (ScenarioArea's)
    def action_scn_add(self, kind: str) -> None:
        """f, s, o on the placer."""
        self.scenario_area.add(kind)

    def action_scn_add_wave(self) -> None:
        """W on the placer."""
        if self.scenario_area.usable():
            self.scenario_area.add_wave()

    def action_scn_zone(self) -> None:
        """Z on the placer."""
        self.scenario_area.zone()

    def action_scn_party_zone(self) -> None:
        """Y on the placer."""
        self.scenario_area.party_zone()

    def action_scn_clear_party_zone(self) -> None:
        """Y on the placer."""
        self.scenario_area.clear_key("party_zone")

    def action_scn_trigger_zone(self) -> None:
        """X on the placer."""
        self.scenario_area.trigger_zone()

    def action_scn_clear_triggers(self) -> None:
        """X on the placer."""
        self.scenario_area.clear_key("triggers")

    def action_scn_clear_slot(self) -> None:
        """C on the placer."""
        self.scenario_area.clear_slot()

    def action_scn_remove(self) -> None:
        """Delete on the placer."""
        self.scenario_area.remove()

    def action_scn_undo(self) -> None:
        """ctrl+z on a scenario."""
        if self.model.mode == "scenario":
            self.scenario_area.undo(back=True)

    def action_scn_redo(self) -> None:
        """ctrl+y on a scenario."""
        if self.model.mode == "scenario":
            self.scenario_area.undo(back=False)

    def action_tileset_undo(self) -> None:
        """ctrl+z on a tileset."""
        if self.model.mode == "tileset":
            self.tileset_area.action_undo()

    def action_tileset_redo(self) -> None:
        """ctrl+y on a tileset."""
        if self.model.mode == "tileset":
            self.tileset_area.action_redo()

    def confirm_presenter(self, text: str, yes: str) -> Presenter:
        """A yes / cancel question (its answer True or False)."""
        return ConfirmPresenter(text, yes)

    def cursor_on(self, kind: str, doc: object) -> None:
        """The tree's cursor on a one-file record of `kind`, its folder and group opened (EditorApp.tree_cursor())."""
        rel = self.folders.rel_dir(kind, doc)
        self.open_folder(kind, rel if rel in self.folders.dirs.get(kind, set()) else "")
        self.cursors["tree"] = TR.doc_id(kind, doc)
        self.folders.highlight_record(doc)

    def component_changed(self, cid: str, value: object) -> None:
        """A field's component changed: its part set, then the field written into the record."""
        if (hit := self.index.parts.get(cid)) is not None:
            st, part = hit
            FM.set_part(st, part, value)
            self.field_changed(st)
        elif (row := self.index.cond.get(cid)) is not None:
            st, i, key = row
            if 0 <= i < len(st.rows):
                st.rows[i].values[key] = str(value)
                self.field_changed(st)

    def field_changed(self, st: FM.FieldState) -> None:
        """A field changed: to the record it edits (the action, a step of it, or the character)."""
        if any(st in block.values() for blocks in self.steps.values() for block in blocks):
            self.step_field_changed(st)
        elif self.model.mode == "action":
            self.action_field_changed(st)
        elif self.model.mode in ("sheet", "creature"):
            self.char_field_changed(st)
        elif self.model.mode == "object":
            self.object_field_changed(st)

    def object_field_changed(self, st: FM.FieldState) -> None:
        """An object field: written into the object (unsaved), then its lint and summary."""
        doc = self.model.object
        if doc is None:
            return
        try:
            new = st.value(self.templates())
        except ValueError:  # half typed
            return
        f = st.f
        cleared = PO.apply_object_field(doc, f.path, new, CD.canon(f, get_path(doc.obj, f.path)))
        if cleared is None:
            return
        for head in cleared:
            for p, fs in self.fields.items():
                if p.startswith(f"{head}."):
                    self.fields[p] = FM.field_state(fs.f, None, FM.slug(p), self.templates())
        if f.path == "name":
            self.sub_title = f"object: {doc.name} ({doc.source.rel})"
        self.show_json()
        self.changed(recompute=True)

    def action_field_changed(self, st: FM.FieldState) -> None:
        """An action field: written into the action (unsaved), then its lint and figures."""
        a = self.model.action
        if a is None:
            return
        try:
            new = st.value(self.templates())
        except ValueError:  # half typed
            return
        f = st.f
        old = None if f.kind == "toggle" else CD.canon(f, get_path(a, f.path))
        edit = PR.apply_action_field(
            a, self.model.stash, paths=self.fields, path=f.path, kind=f.kind, new=new, canon_old=old
        )
        if not edit.changed:
            return
        for p in edit.rewrite:
            self.fields[p] = FM.field_state(self.fields[p].f, get_path(a, p), FM.slug(p), self.templates())
        if edit.retree and self.model.owner is not None:  # re-sorted, or in its new category: the cursor follows
            self.follow(self.model.owner, a)
        self.mark_dirty()
        self.show_json()
        self.changed(recompute=True)

    def follow(self, o: Owner, a: dict) -> None:
        """The tree's cursor on action `a` of `o`, its owner and category open (TreePane.fill_owner(o, a))."""
        self.expanded.setdefault("tree", set()).update({TR.owner_id(o), f"category:{o.key}:{a.get('category') or '?'}"})
        self.cursors["tree"] = f"action:{o.key}:{a.get('id') or '?'}"

    def char_field_changed(self, st: FM.FieldState) -> None:
        """A character field: written into the sheet or template, then its lint and rating."""
        m = self.model
        c = m.char
        if c is None or m.owner is None:
            return
        try:
            new = st.value(self.templates())
        except ValueError:
            return
        f = st.f
        o = m.owner
        held = [w for w in ("attacker", "defender") if m.matchup_keys.get(self.values.get(w, "")) is o]
        edit = PR.apply_char_field(
            o, c, mode=m.mode, path=f.path, kind=f.kind, new=new, canon_old=CD.canon(f, get_path(c, f.path))
        )
        if not edit.changed:
            return
        for w in held:  # the matchup keeps the same character under its new key (an id renamed)
            self.values[w] = o.key
        if f.path == "stats.END" and m.mode == "sheet":
            for p in [p for p in self.fields if p.startswith("starting_status.")]:
                self.fields[p] = FM.field_state(self.fields[p].f, get_path(c, p), FM.slug(p), self.templates())
        if edit.retree:
            self.sub_title = f"{m.owner.scope}: {m.owner.label}"
        self.mark_dirty()
        self.show_json()
        self.changed(recompute=True)
        if f.kind == "pack":
            self.help = self.help_of(f)

    # ------------------------------------------------------------------ the step lists

    def step_field_changed(self, st: FM.FieldState) -> None:
        """A step block's field: the step rewritten from its rows, the list written back."""
        a = self.model.action
        if a is None:
            return
        for name, blocks in self.steps.items():
            for i, block in enumerate(blocks):
                if st not in block.values():
                    continue
                step = a[name][i]
                try:
                    read = {path: s.value(None) for path, s in block.items()}
                except ValueError:
                    return
                new = PS.collect_step(step, read)
                if new == step:
                    return
                step.clear()
                step.update(new)
                self.steps_changed()
                return

    def add_step(self, name: str, kind: str) -> None:
        """A step of `kind` added to list `name` at the place the engine plays it (its old values when removed)."""
        a = self.model.action
        if a is None:
            return
        items = list(a.get(name) or [])
        PS.add_step(items, self.step_stash.setdefault(name, {}), kind, name)
        PS.write_list(a, name, items)
        self.load_steps()
        self.steps_changed()

    def remove_step(self, name: str, i: int) -> None:
        """Block `i` of list `name` removed (its values kept for adding it back)."""
        a = self.model.action
        if a is None or i >= len(a.get(name) or []):
            return
        items = list(a[name])
        PS.remove_step(items, self.step_stash.setdefault(name, {}), items[i])
        PS.write_list(a, name, items)
        self.load_steps()
        self.steps_changed()

    def steps_changed(self) -> None:
        """A step list changed: the action is unsaved, the JSON and lint follow."""
        self.mark_dirty()
        self.show_json()
        self.changed(recompute=True)

    # ------------------------------------------------------------------ unsaved, the checks, the figures

    def mark_dirty(self, owner: Owner | None = None) -> None:
        """The owner's file (default the open one) is unsaved."""
        o = owner or self.model.owner
        if o is not None:
            o.source.dirty = True

    def title(self) -> str:
        """The header's title: the editor's, with the count of unsaved files."""
        n = len(self.model.unsaved())
        base = editor_title()
        return f"{base} ({n} unsaved file{'s' if n != 1 else ''})" if n else base

    def changed(self, *, recompute: bool) -> None:
        """After an edit: lint the open record and, with `recompute`, its figures (or rating) again, debounced."""
        m = self.model
        if m.mode == "action" and m.action is not None and m.owner is not None:
            self.problems = PR.lint_text(*m.problems(m.owner, m.action))
            delay, name = FIGURES_DELAY, FIGURES
        elif m.mode in ("sheet", "creature") and m.owner is not None:
            self.problems = PR.lint_text(*m.char_problems(m.owner))
            delay, name = RATING_DELAY, RATING
        elif m.mode == "object" and m.object is not None:
            self.problems = PR.lint_text(*PO.object_problems(m, m.object))
            self.stats = PO.object_summary(m, m.object)
            return
        else:
            return
        if recompute and self.ctx is not None:
            m.gen += 1
            self.ctx.cancel(FIGURES)
            self.ctx.cancel(RATING)
            self.ctx.set_timer(delay, name)

    def on_timer(self, event: EV.Timer) -> None:
        """The debounced figures or rating fell due (the scenario's difficulty: its area's)."""
        if self.scenario_area.on_timer(event.name):
            return
        if event.name == FIGURES:
            self.compute_stats()
        elif event.name == RATING:
            self.compute_rating()

    def compute_stats(self) -> None:
        """Simulate the open action in the matchup in a worker."""
        m = self.model
        if m.action is None or m.owner is None or self.ctx is None:
            return
        gen = m.gen
        a = copy.deepcopy(m.action)
        akey, dkey = self.values.get("attacker", "owner"), self.values.get("defender", "base:5")
        try:
            att, dfn = PR.fighter_for(m, akey), PR.fighter_for(m, dkey)
        except (KeyError, TypeError, ValueError) as ex:
            self.stats = Text(f"can't build the matchup: {ex}", "red")
            return
        pool = copy.deepcopy(m.common_actions())
        mkey = (akey, dkey, m.owner.label if akey == "owner" else "")
        cache = m.peer_cache

        def work() -> object:
            with LOCK:
                if gen != m.gen:
                    return None
                return (gen, a, PR.run_stats(a, att, dfn, pool, cache=cache, mkey=mkey))

        self.ctx.run_worker(work, FIGURES)

    def compute_rating(self) -> None:
        """Rate the open character in a worker (cached; the errors first), its rungs posted as they end."""
        m = self.model
        o, c = m.owner, m.char
        if m.mode not in ("sheet", "creature") or c is None or o is None or self.ctx is None:
            return
        gen = m.gen
        if m.char_problems(o)[0]:
            self.stats = Text(PR.RATING_FIX, "yellow")
            return
        char = PR.rating_input(o, c)
        if R.fixed(char):  # nothing to play: the reason at once
            self.show_rating(RT.rate(char))
            return
        pool = copy.deepcopy(m.common_actions())
        roster = PR.roster_sheets(m) if o.scope == "sheet" else None
        key = json.dumps([char, pool, roster], sort_keys=True, default=str)
        if key in m.rating_cache:
            self.show_rating(m.rating_cache[key])
            return
        self.stats = Text(PR.RATING_BUSY, "dim")

        def work(post: object) -> object:
            with LOCK:
                if gen != m.gen:
                    return None
                r = PR.run_rating(
                    char,
                    pool,
                    roster,
                    stop=lambda: gen != m.gen,
                    progress=lambda partial: post((gen, "rungs", partial)),  # type: ignore[operator]
                    level=lambda r: post((gen, "level", r)),  # type: ignore[operator]
                    say=lambda r: post((gen, "level", r)),  # type: ignore[operator]
                )
            return None if r is None else (gen, key, r)

        self.ctx.run_worker(work, RATING, progress=True)

    def on_worker_progress(self, event: EV.WorkerProgress) -> None:
        """The rating's rungs as they end, then its level while the roster or the pack runs."""
        if event.name == SF.RATING:
            self.scenario_area.on_worker_progress(event.value)
            return
        if event.name != RATING or not isinstance(event.value, tuple):
            return
        gen, what, value = event.value
        if gen != self.model.gen:
            return
        if what == "rungs":
            self.stats = PR.rating_progress_text(value)
        else:
            self.show_rating(value)

    def on_worker_done(self, event: EV.WorkerDone) -> None:
        """The figures or the rating, unless a newer edit made them stale."""
        if event.name == SF.RATING and event.error is None:
            self.scenario_area.on_worker_done(event.result)
            return
        if event.error is not None:
            self.stats = Text(f"Strength: the duels failed: {event.error}", "bold red")
            return
        if not isinstance(event.result, tuple) or event.result[0] != self.model.gen:
            return
        if event.name == FIGURES:
            _, a, got = event.result
            self.model.last_stats = got
            self.stats = PR.render_stats(a, got["report"], got["grid"], got["peers"])
        elif event.name == RATING:
            _, key, r = event.result
            if "error" not in r:
                self.model.rating_cache[key] = r
            self.show_rating(r)

    def show_rating(self, r: dict | None) -> None:
        """The rating in the right column."""
        m = self.model
        if m.owner is None or r is None:
            return
        m.last_rating = r
        self.stats = PR.render_rating(r, m.char or {}, m.owner.scope)

    # ------------------------------------------------------------------ the buttons

    def on_pressed(self, event: EV.Pressed) -> None:
        """A tool button, Apply JSON, a step's or a condition's x, + add condition."""
        cid = event.target
        if (area := self.area_of(cid)) is not None:
            area.on_pressed(cid)
            return
        tools = {
            "new": self.action_new,
            "copy": self.action_copy,
            "delete": self.action_delete,
            "export": self.action_export,
            "folder": self.new_folder,
            "rename": self.rename_folder,
            "move": self.move,
            "apply": self.apply_json,
        }
        if cid in tools:
            tools[cid]()
        elif cid.startswith(STEP_DEL):
            name, _, i = cid.removeprefix(STEP_DEL).rpartition("-")
            self.remove_step(name, int(i))
        elif (row := self.index.cond.get(cid)) is not None:
            st, i, key = row
            if key == FM.ADD:
                st.rows.append(CD.cond_row_parts(None, list(st.f.choices), st.stats))
            elif 0 <= i < len(st.rows):
                del st.rows[i]
                self.field_changed(st)

    # ------------------------------------------------------------------ New, Copy, Delete

    def kind_not_here(self, verb: str) -> bool:
        """New, Copy, Delete or Export on a kind not moved yet: the native form's (True), or said, else False."""
        kind = self.target_kind()
        if kind in AREA_KINDS and (kind != "scenario" or self.native is None):
            if verb == "Export":
                return False
            area = {"map": self.map_area, "scenario": self.scenario_area}.get(kind, self.tileset_area)
            getattr(area, f"{verb.lower()}_{kind}")()
            return True
        if kind in KIND_WORDS and self.native is not None:
            if verb == "Export":
                self.native.export()  # type: ignore[attr-defined]
            else:
                self.native.verb(verb.lower())  # type: ignore[attr-defined]
            return True
        if kind in KIND_WORDS:
            self.notify(NOT_HERE_DO.format(f"{verb} {KIND_WORDS[kind][1]}"), WARNING)
            return True
        return False

    def action_new(self) -> None:
        """New (ctrl+n): a record of the highlighted kind."""
        if self.kind_not_here("New"):
            return
        kind = self.target_kind()
        if kind == "fighter":
            self.ask(
                PR.new_fighter_asks(),
                "New fighter (written on ctrl+s)",
                lambda v: PR.check_new_fighter(self.model, v),
                self.new_fighter,
            )
        elif kind == "creature":
            self.new_creature()
        elif kind == "object":
            self.new_object()
        else:
            self.new_action()

    def new_object(self) -> None:
        """New object: ask its name and file, then add it."""
        m = self.model
        if not m.objects_root.is_dir():
            self.notify("No objects folder (--objects)", ERROR)
            return
        nf = self.new_file
        here = nf if getattr(nf, "kind", None) == "objects" else (m.object.source if m.object is not None else None)
        self.ask(
            PO.new_object_asks(m, here),  # type: ignore[arg-type]
            PO.NEW_OBJECT_HEADING,
            lambda v: PO.check_new_object(m, v),
            lambda v: self.add_object({"name": v["name"], "tags": []}, PO.new_object_source(m, v)),
        )

    def add_object(self, obj: dict, src: object, after: ObjectDoc | None = None) -> None:
        """An object added (after `after`), unsaved, opened, the cursor on it."""
        doc = PO.add_object(self.model, obj, src, after)  # type: ignore[arg-type]
        tree_open = self.expanded.setdefault("tree", set())
        tree_open.update({TR.group_id("object"), f"file:object:{doc.source.path}"})
        self.open_object(doc)
        self.cursors["tree"] = f"object:{doc.source.path}:{doc.name}"

    def new_fighter(self, v: dict) -> None:
        """The New fighter dialog's answer: the sheet, in the highlighted folder, opened."""
        root = self.root("fighter")
        if root is None:
            return
        path = self.folders.new_path("fighter")  # in the folder highlighted
        o = PR.add_sheet(self.model, PR.new_sheet_data(v["name"], v["tier"], v["style"]), path)
        self.opened_new(o)

    def new_creature(self) -> None:
        """New creature: ask its id, name, type and file, then add it."""
        m = self.model
        if not m.creatures_root.is_dir():
            self.notify("No creatures folder (--creatures)", ERROR)
            return
        here = m.owner.source if m.owner is not None and m.owner.scope == "creature" else None
        self.ask(
            PR.new_creature_asks(m, here),
            "New creature (written on ctrl+s)",
            lambda v: PR.check_new_creature(m, v),
            lambda v: self.add_creature(*PR.new_creature(m, v)),
        )

    def add_creature(self, tpl: dict, src: object, after: Owner | None = None) -> None:
        """A creature template added (after `after`), opened."""
        o, _ = PR.add_creature(self.model, tpl, src, after)  # type: ignore[arg-type]
        self.expanded.setdefault("tree", set()).update({TR.group_id("creature"), f"file:creature:{o.source.path}"})
        self.opened_new(o)

    def opened_new(self, o: Owner) -> None:
        """A new character: open it, its group open and the tree's cursor on it."""
        group = "sheet" if o.scope == "sheet" else "creature"
        self.expanded.setdefault("tree", set()).add(TR.group_id(group))
        self.open_char(o)
        self.cursors["tree"] = TR.owner_id(o)

    def new_action(self) -> None:
        """A new action for the highlighted owner (in the highlighted category)."""
        m = self.model
        o = m.new_owner or m.owner
        if o is None:
            self.notify("Highlight a file, creature or fighter first", WARNING)
            return
        self.shown_new(o, PR.new_action(m, o, m.new_category))

    def shown_new(self, o: Owner, a: dict) -> None:
        """Action `a`, just added to `o`: unsaved, opened, its category open and the cursor on it."""
        self.mark_dirty(o)
        self.open_action(o, a)
        self.expanded.setdefault("tree", set()).update({TR.owner_id(o), f"category:{o.key}:{a.get('category') or '?'}"})
        self.cursors["tree"] = f"action:{o.key}:{a.get('id') or '?'}"

    def action_copy(self) -> None:
        """Copy: the highlighted kind of record, else the open action as `<id>_copy`."""
        if self.kind_not_here("Copy"):
            return
        m = self.model
        kind = self.target_kind()
        if kind == "fighter" and m.mode == "sheet" and m.owner is not None:
            src = m.owner
            o = PR.add_sheet(m, PR.fighter_copy(m, src), FN.new_path(src.source.path.parent), like=src.source)
            self.opened_new(o)
        elif kind == "creature" and m.mode == "creature" and m.owner is not None:
            self.add_creature(PR.creature_copy(m, m.owner), m.owner.source, after=m.owner)
        elif kind == "object":
            if m.mode != "object" or m.object is None:
                self.notify("Open an object to copy it", WARNING)
                return
            self.add_object(PO.object_copy(m, m.object), m.object.source, after=m.object)
        elif kind in ("fighter", "creature"):
            self.notify(f"Open a {kind} to copy it", WARNING)
        elif m.action is not None and m.owner is not None:
            a = copy.deepcopy(m.action)
            a["id"] = PR.unique_id(m, m.owner, f"{a.get('id', 'action')}_copy")
            m.owner.actions.append(a)
            self.shown_new(m.owner, a)

    def action_delete(self) -> None:
        """Delete: the highlighted folder (its records move up), else the highlighted kind of record (asked first)."""
        if self.delete_folder() or self.kind_not_here("Delete"):
            return
        m = self.model
        kind = self.target_kind()
        o = m.owner
        if kind == "object":
            doc = m.object if m.mode == "object" else None
            if doc is None:
                self.notify("Open an object to delete it", WARNING)
                return
            users = PO.scenarios_naming_object(m, doc.name)
            self.confirm_delete(
                f"Delete the object {doc.name!r} from {doc.source.rel}?" + m.used_by(users, "it"),
                lambda: self.drop_object(doc),
            )
            return
        if kind == "fighter":
            if m.mode != "sheet" or o is None:
                self.notify("Open a fighter to delete it", WARNING)
                return
            users = PR.fighter_users(m, o)
            self.confirm_delete(
                f"Delete {o.label} ({o.source.rel})?" + m.used_by(users, "this sheet"), lambda: self.drop_owner(o)
            )
        elif kind == "creature":
            if m.mode != "creature" or o is None:
                self.notify("Open a creature to delete it", WARNING)
                return
            users = PR.creature_users(m, o)
            self.confirm_delete(
                f"Delete the creature {o.creature.get('id')!r} ({o.label}) from {o.source.rel}?"
                + m.used_by(users, "this creature"),
                lambda: self.drop_owner(o),
            )
        elif m.action is not None and o is not None:
            a = m.action
            self.confirm_delete(f"Delete {a.get('id')!r} from {o.label}?", lambda: self.drop_action(o, a))

    def drop_object(self, doc: ObjectDoc) -> None:
        """An object deleted (its file rewritten on ctrl+s)."""
        if PO.drop_object(self.model, doc) and self.model.object is doc:
            self.clear_panel()

    def drop_owner(self, o: Owner) -> None:
        """A fighter or a creature deleted (its file on ctrl+s)."""
        if PR.drop_owner(self.model, o) and self.model.owner is o:
            self.clear_panel()

    def drop_action(self, o: Owner, a: dict) -> None:
        """An action deleted: the next one of its owner opens."""
        nxt = PR.remove_action(o, a)
        self.mark_dirty(o)
        self.model.action = None
        if nxt is not None:
            self.open_action(o, nxt)
            self.cursors["tree"] = f"action:{o.key}:{nxt.get('id') or '?'}"
        else:
            self.problems, self.stats = Text(), Text()
            self.show_json()

    def confirm_delete(self, question: str, go: object) -> None:
        """Every delete asks first, and says it happens on save (an inherited record: whether to hide it)."""
        if (name := self.inherit.open_inherited()) is not None:
            text, yes = f"Hide {name} in this setting? (Nothing changes until ctrl+s.)", "Hide"
        else:
            text, yes = f"{question} (Nothing is deleted until ctrl+s.)", "Delete"
        self.confirm(text, yes, go)

    def confirm(self, text: str, yes: str, go: object) -> None:
        """A yes / cancel question; `go()` on yes."""
        self.show(ConfirmPresenter(text, yes), lambda ok: go() if ok else None)  # type: ignore[operator]

    def ask(self, asks: list[Ask], heading: str, check: object, done: object, create: str = "Create") -> None:
        """A dialog asking for `asks`; `done(values)` once `check(values)` has no objection."""
        self.show(AskPresenter(asks, heading, check, create), lambda v: done(v) if v else None)  # type: ignore[operator]

    def show(self, dialog: Presenter, then: object) -> None:
        """A dialog, its answer to `then(value)` and the view built again.

        A host with native forms shows it as its own dialog of the same spec (`native.dialog()`, the Textual
        editor's AskScreen, ConfirmScreen, FolderPickScreen), else it is pushed as a presenter.
        """
        done = lambda v: self.answered(lambda: then(v))  # type: ignore[operator]  # noqa: E731
        if self.native is not None:
            self.native.dialog(dialog, done)  # type: ignore[attr-defined]
        elif self.ctx is not None:
            self.ctx.push(dialog, done)

    def answered(self, then: object) -> None:
        """A dialog's answer: `then()` (None: nothing), and the view built again."""
        if then is not None:
            then()  # type: ignore[operator]
        self.touch()

    def action_export(self) -> None:
        """Export (ctrl+e): a readable copy of the open fighter, map or tileset (the other kinds: the native's)."""
        if self.kind_not_here("Export"):
            return
        found = PX.export_source(self.model) if self.target_kind() != "tile" else None
        if found is None:
            self.notify(PX.ONLY_FILES, WARNING)
            return
        name, src = found

        def done(v: dict) -> None:
            text, ok = PX.do_export(src, v["folder"], name)
            self.notify(text, INFO if ok else ERROR)

        self.ask(PX.export_asks(), PX.export_heading(name), PX.check_export, done, create="Export")

    # ------------------------------------------------------------------ the JSON

    def json_object(self, what: str) -> dict | None:
        """The JSON tab's text as an object, or None once it is said why it isn't one (`what`: "an action"...)."""
        try:
            new = json.loads(self.json_text)
        except json.JSONDecodeError as e:
            self.notify(f"invalid JSON: {e}", ERROR)
            return None
        if not isinstance(new, dict):
            self.notify(f"{what} is a JSON object", ERROR)
            return None
        return new

    def apply_json(self) -> None:  # noqa: PLR0911  one return per kind of record
        """Apply the JSON tab to the open record."""
        m = self.model
        if self.native_mode():
            self.native.apply_json()  # type: ignore[union-attr]
            return
        if self.not_here is not None:
            return
        if m.mode == "map":
            self.map_area.apply_json()
            return
        if m.mode == "tileset":
            self.tileset_area.apply_json()
            return
        if m.mode == "scenario":
            self.scenario_area.apply_json()
            return
        if m.mode == "action" and m.action is not None and m.owner is not None:
            if (new := self.json_object("an action")) is None:
                return
            a = m.action
            a.clear()
            a.update(new)
            self.mark_dirty()
            self.open_action(m.owner, a)
            self.cursors["tree"] = f"action:{m.owner.key}:{a.get('id') or '?'}"
        elif m.mode in ("sheet", "creature") and m.char is not None and m.owner is not None:
            if (new := self.json_object("a character")) is None:
                return
            PR.merge_char_json(m.char, new)
            m.owner.label = str(m.char.get("name") or "?")
            self.mark_dirty()
            self.open_char(m.owner)
        elif m.mode == "object" and m.object is not None:
            if (new := self.json_object("an object")) is None:
                return
            doc = m.object
            doc.obj.clear()
            doc.obj.update(new)
            doc.source.dirty = True
            self.open_object(doc)
        else:
            return
        self.notify("JSON applied")

    # ------------------------------------------------------------------ save and quit

    def action_save(self) -> None:
        """ctrl+s: write every changed file (removes the deleted ones), unless an error blocks it."""
        m = self.model
        if self.native is not None:
            m.lint_hooks.update(self.native.lint_hooks())  # type: ignore[attr-defined]
        if errs := m.blocking_errors():
            more = f" (+{len(errs) - ERRORS_SHOWN} more)" if len(errs) > ERRORS_SHOWN else ""
            self.notify("Not saved, fix first:\n" + "\n".join(errs[:ERRORS_SHOWN]) + more, ERROR, 8)
            return
        m.saving = SaveHooks(self.inherit, self.folders, self.map_area.forget)
        saved = m.save()
        for text in self.folders.kept:
            self.notify(text, WARNING, 8)
        if not saved:
            self.notify("Nothing to save")
            return
        R.reload_library()  # the engine rereads the folders
        for d in m.objects:
            d.new, d.orig_name = False, str(d.obj.get("name", ""))
        m.peer_cache.clear()
        self.map_area.saved_now()
        m.refresh_tileset()  # the drawing tileset as saved
        self.map_area.changed()
        self.tileset_area.changed()
        if self.native is not None:
            self.native.saved()  # type: ignore[attr-defined]
        self.notify("Saved " + ", ".join(saved))

    def action_quit_safely(self) -> None:
        """ctrl+q: quit, asking first when changes aren't saved."""
        dirty = sorted(self.model.unsaved())
        if self.ctx is None:
            return
        if not dirty:
            self.ctx.exit()
            return
        self.confirm(f"Unsaved changes in {', '.join(dirty)}. Quit anyway?", "Discard and quit", self.ctx.exit)

    # ------------------------------------------------------------------ focus

    def action_leave_field(self) -> None:
        """Esc in a choice or the JSON: the focus to the pane that holds it, else the tree."""
        comp = self.focused_component()
        if not isinstance(comp, (K.Input, K.Select, K.CodeEditor)):
            return
        from fights.present import focus as FO  # noqa: PLC0415  the base presenter's helper

        self.focused = FO.field_pane(self.view(), self.focused or "") or "tree"

    def leave_field(self) -> None:
        """Esc in a text field: the focus to the pane that holds it, else the tree (as the Textual editor's Esc)."""
        from fights.present import focus as FO  # noqa: PLC0415  the base presenter's helper

        if self.focused:
            self.focused = FO.field_pane(self.view(), self.focused) or "tree"

    def action_focus_panel(self, pid: str) -> None:
        """A panel key: the Form and JSON tabs open first; one that isn't shown says so."""
        if pid == FORM.id:
            self.highlighted["tabs"] = 0
        elif pid == JSON_PANEL.id:
            self.highlighted["tabs"] = 1
        self.touch()  # the tab shown first, then what it holds is found
        from fights.present import focus as FO  # noqa: PLC0415  the base presenter's helper

        target = FO.panel_target(self.view(), pid)
        if target is None and pid == FORM.id and self.model.mode in ("map", "tileset", "scenario"):
            target = self.first_field()  # a form that doesn't take the focus itself: its first field (focus_form())
        if target is not None:
            self.focused = target
            return
        if self.native is not None and self.native.focus_panel(pid):  # type: ignore[attr-defined]
            return
        title = next(p.title for p in EDITOR_PANELS if p.id == pid)
        self.notify(NO_PANEL.format(title.lower()), WARNING)

    def first_field(self) -> str | None:
        """The id of the open form's first shown text field, or None."""
        form = K.find(self.view(), self.form_id())
        shown = K.shown_walk(form) if form is not None else ()
        return next((c.id for c in shown if isinstance(c, K.Input) and c.id), None)

    def help_of(self, f: Field) -> Text:
        """A field's help line: its path and help; a sheet's pack adds its load against the capacity."""
        extra = ""
        c = self.model.char
        if f.kind == "pack" and isinstance(c, dict):
            try:
                pack = (c.get("starting_status") or {}).get("pack") or []
                extra = f"  Now: load {sum(R.weight(o) for o in pack)} of {R.capacity(c)}."
            except KeyError, TypeError, ValueError, AttributeError:
                extra = ""
        return Text.assemble((f.path, "bold"), "  ", f.help + extra)

    # ------------------------------------------------------------------ the view

    # ------------------------------------------------------------------ the view, built once per change

    def touch(self) -> None:
        """The state changed: the next view() builds the screen again."""
        self.version = getattr(self, "version", 0) + 1

    def run_action(self, action: str) -> None:
        """Presenter.run_action() (a pane's scoped binding comes here), the view built again after it."""
        self.touch()
        try:
            super().run_action(action)
        finally:
            self.touch()

    def handle(self, event: EV.Event) -> bool:
        """Presenter.handle(), the view built again after it (whatever the event changed)."""
        self.touch()
        try:
            return super().handle(event)
        finally:
            self.touch()

    @property
    def focused(self) -> str | None:
        """The id of the focused component (Presenter's)."""
        return Presenter.focused.fget(self)  # type: ignore[attr-defined]

    @focused.setter
    def focused(self, target: str | None) -> None:
        """Presenter's, the view built again after (the help line and the footer follow the focus)."""
        Presenter.focused.fset(self, target)  # type: ignore[attr-defined]
        self.touch()

    def view(self) -> K.Root:
        """The editor's screen (EditorApp.compose()), built once per change of the state (touch())."""
        version = getattr(self, "version", 0)
        cached = getattr(self, "cached_view", None)
        if cached is not None and cached[0] == version:
            return cached[1]
        root = self.build_view()
        self.cached_view = (version, root)
        return root

    def build_view(self) -> K.Root:
        """The editor's screen, built from the state."""
        self.index.clear()
        tree_pane = K.Pane(title=TREE.title, key=TREE.key, body=(self.tree(),), classes="")
        tools = K.Grid(
            *(
                K.Button(id=bid, label=label, compact=True, variant=variant, style=TOOL, tooltip=tip)
                for bid, label, variant, tip in TOOLS_ROW
            ),
            id="tools",
            style=TOOLS,
        )
        left = K.Pane(id="left", body=(tree_pane, tools), classes="", style=LEFT, bindings=self.TREE_BINDINGS)
        center = K.Column(self.tabs(), K.Static(self.help, id="help", style=HELP), id="center", style=CENTER)
        main = K.Row(left, center, self.right(), id="main", style=MAIN)
        focused = self.focused
        area = self.area_of(focused) if focused else None
        map_help = area.help_of(focused) if area is not None else None  # type: ignore[arg-type]
        if map_help is not None:
            self.help = map_help
            center = K.Column(self.tabs_cached, K.Static(self.help, id="help", style=HELP), id="center", style=CENTER)
            main = K.Row(left, center, main.items[2], id="main", style=MAIN)
        elif focused is not None and (hit := self.index.parts.get(focused)) is not None:
            self.help = self.help_of(hit[0].f)
            center = K.Column(self.tabs_cached, K.Static(self.help, id="help", style=HELP), id="center", style=CENTER)
            main = K.Row(left, center, main.items[2], id="main", style=MAIN)
        return K.Root(K.Header(title=self.title(), sub_title=self.sub_title), main, K.Footer())

    def tabs(self) -> K.Tabs:
        """The Form tab (the forms' switcher) and the JSON tab."""
        forms = K.Switcher(id="forms", current=self.form_id(), body=(self.record_form(), *self.native_slots()))
        tabs = K.Tabs(
            id="tabs",
            active=("formtab", "jsontab")[self.highlighted.get("tabs") or 0],
            style=TABS,
            panes=(
                K.TabPane("formtab", KY.title_with_key(FORM), (forms,)),
                K.TabPane(
                    "jsontab",
                    KY.title_with_key(JSON_PANEL),
                    (
                        K.CodeEditor(
                            id="json",
                            text=self.json_text,
                            version=self.json_version,
                            soft_wrap=True,  # Textual's TextArea() wraps by default: the JSON tab always did
                            style=JSON_STYLE,
                        ),
                        K.Row(
                            K.Button(id="apply", label="Apply JSON", compact=True, variant="primary"),
                            id="jsonbar",
                            style=JSONBAR,
                        ),
                    ),
                ),
            ),
        )
        self.tabs_cached = tabs
        return tabs

    def native_mode(self) -> bool:
        """Whether a native form (a map-side kind's, the host's own) is shown."""
        return self.native is not None and self.model.mode in NATIVE_FORMS

    def native_slots(self) -> tuple[K.Component, ...]:
        """The native forms' slots (always there, so the host mounts each once), when the host has them."""
        if self.native is None:
            return ()
        return tuple(K.Native(id=f"form-{k}", name=k) for k in NATIVE_FORMS)

    def record_form(self) -> K.Component:
        """The record form in the switcher (while a native form shows, the last one, kept as it was)."""
        if self.native_mode() and self.kept_form is not None:
            return self.kept_form
        self.kept_form = self.form()
        return self.kept_form

    def target_kind(self) -> str:
        """What New, Copy and Delete act on (the model's; a tile while the native tileset form's list is focused)."""
        return self.model.target_kind(tile_focus=self.tileset_area.tile_focus())

    def form_id(self) -> str:
        """The id of the form the switcher shows."""
        if self.native_mode():
            return f"form-{self.model.mode}"
        if self.not_here is not None:
            return "form-notyet"
        if self.model.mode in ("map", "tileset", "scenario"):
            return f"form-{self.model.mode}"
        modes = {"action": "form", "sheet": "form-sheet", "creature": "form-creature", "object": "form-object"}
        return modes.get(self.model.mode, "form")

    def form(self) -> K.Component:  # noqa: PLR0911  one return per kind of record
        """The open record's form."""
        if self.not_here is not None:
            return K.Native(id="form-notyet", name="not-here", text=self.not_here)
        m = self.model
        if m.mode == "action" and self.fields:  # (nothing open yet before the start: an empty form)
            return K.Pane(id="form", body=tuple(self.action_sections()), scroll=True, classes="", style=FORM_STYLE)
        if m.mode in ("sheet", "creature") and m.owner is not None and m.char is not None:
            body: list[K.Component] = [
                K.Static(PR.info_text(m.owner, m.char), id=f"info-{m.mode}", classes="info", style=INFO)
            ]
            for title, fs in FORMS[m.mode]:
                rows = [FM.field_row(self.fields[f.path], self.index, self.templates()) for f in fs]
                body.append(
                    self.section(f"sec-{m.mode}-{FM.slug(title.lower())}", title, rows, collapsed=title == "Reasons")
                )
            return K.Pane(id=f"form-{m.mode}", body=tuple(body), scroll=True, classes="", style=FORM_STYLE)
        if m.mode == "object" and m.object is not None:
            return self.object_form(m.object)
        if m.mode == "map" and m.map is not None:
            return self.map_area.view()
        if m.mode == "tileset" and m.tileset_doc is not None:
            return self.tileset_area.view()
        if m.mode == "scenario" and m.scenario is not None:
            return self.scenario_area.view()
        return K.Pane(id="form", body=(), scroll=True, classes="", style=FORM_STYLE)

    def object_form(self, doc: ObjectDoc) -> K.Pane:
        """An object's form (ObjectForm): what it does in a fight, then its fields by section (Reasons closed)."""
        body: list[K.Component] = [
            K.Static(Text(PO.object_words(doc.obj), "dim"), id="info-object", classes="info", style=INFO)
        ]
        hint = PO.weight_hint(doc.obj)
        for title, fs in FORMS["object"]:
            rows = []
            for f in fs:
                row = FM.field_row(self.fields[f.path], self.index, self.templates())
                if f.path == "weight" and hint:  # the derived weight, as a hint
                    wid = self.fields[f.path].cid()
                    for c in K.walk(row):
                        if isinstance(c, K.Input) and c.id == wid:
                            c.placeholder = hint
                rows.append(row)
            body.append(self.section(f"sec-object-{FM.slug(title.lower())}", title, rows, collapsed=title == "Reasons"))
        return K.Pane(id="form-object", body=tuple(body), scroll=True, classes="", style=OBJECT_FORM_STYLE)

    def section(
        self, sid: str, title: str, rows: list[K.Component], *, collapsed: bool, shown: bool = True
    ) -> K.Collapsible:
        """A section, open or closed as the user left it (else as the editor opens it)."""
        is_open = self.opened.get(sid, not collapsed)
        return FM.section(sid, title, rows, collapsed=not is_open, shown=shown)

    def action_sections(self) -> list[K.Component]:
        """An action's sections (Basics, Roll and Area open), the step lists after Roll (On success open)."""
        a = self.model.action or {}
        out: list[K.Component] = []
        rolled = PS.rolled(a)
        for title, fs in SECTIONS:
            rows = [
                FM.field_row(
                    self.fields[f.path],
                    self.index,
                    self.templates(),
                    shown=PR.action_row_shown(a, f.path),
                    rolled=rolled if f.rolled else False,
                )
                for f in fs
            ]
            sid = f"sec-{title.lower()}"
            shown = PR.area_shown(a) if sid == "sec-area" else True
            out.append(self.section(sid, title, rows, collapsed=title not in ("Basics", "Roll", "Area"), shown=shown))
            if title == "Roll":
                out.extend(self.step_sections(a))
        return out

    def step_sections(self, a: dict) -> list[K.Component]:
        """The five step lists, each in its section (StepList)."""
        out: list[K.Component] = []
        rolled = PS.rolled(a)
        for name, heading in PS.LIST_TITLES.items():
            blocks: list[K.Component] = []
            items = a.get(name) or []
            for i, block in enumerate(self.steps.get(name, [])):
                if i >= len(items):
                    break
                step = items[i]
                rows = [
                    FM.field_row(
                        st, self.index, None, shown=path != "min_margin" or PS.margin_shown(step, name, rolled=rolled)
                    )
                    for path, st in block.items()
                ]
                head = K.Row(
                    K.Static(PS.step_title(step, name, a), classes="steptitle", id=f"steptitle-{name}-{i}"),
                    K.Button(
                        id=f"{STEP_DEL}{name}-{i}",
                        label="x",
                        compact=True,
                        classes="stepremove",
                        tooltip="remove this step",
                    ),
                    classes="stephead",
                )
                blocks.append(K.Column(head, *rows, classes="stepblock", id=f"step-{name}-{i}"))
            opts = tuple((k, k) for k in PS.allowed_kinds(name, a))
            blocks.append(
                K.Select(
                    id=f"{STEP_ADD}{name}",
                    expanded=self.opened.get(f"{STEP_ADD}{name}", False),
                    options=opts,
                    prompt="+ step",
                    compact=True,
                    parts={"overlay": FM.CHOICE["overlay"]},
                    classes="stepadd",
                    tooltip="add a step",
                )
            )
            lst = K.Column(*blocks, id=f"steps-{name}", classes="steplist")
            shown = PR.step_list_shown(a, name)
            out.append(self.section(f"sec-steps-{name}", heading, [lst], collapsed=name != "on_hit", shown=shown))
        return out

    def right(self) -> K.Pane:
        """The right column: the matchup (an action's), the checks, the figures."""
        m = self.model
        matchup = m.mode == "action" and self.not_here is None
        hide = {} if matchup else FM.HIDDEN
        rows: list[K.Component] = []
        for wid, attacker in (("attacker", True), ("defender", False)):
            opts = tuple(m.matchup_options(attacker=attacker))
            value = self.values.get(wid, "owner" if attacker else "base:5")
            if value not in {v for _, v in opts}:
                value = "base:5"
            rows.append(
                K.Row(
                    K.Static(wid, classes="mlabel", style=MLABEL),
                    K.Select(
                        id=wid,
                        expanded=self.opened.get(wid, False),
                        options=opts,
                        value=value,
                        allow_blank=False,
                        compact=True,
                        parts={"overlay": FM.CHOICE["overlay"]},
                        style={"width": "1fr"},
                        tooltip="who uses the action in the figures below" if attacker else "who it is used on",
                    ),
                    id=f"matchup-{wid}",
                    classes="matchup",
                    style=MATCHUP | hide,
                )
            )
        problems = Text() if self.not_here is not None else self.problems
        stats = Text() if self.not_here is not None else self.stats
        body = (*rows, K.Static(problems, id="problems", style=PROBLEMS), K.Static(stats, id="stats"))
        return K.Pane(
            id="right",
            title=FIGURES_PANEL.title,
            key=FIGURES_PANEL.key,
            body=body,
            scroll=True,
            classes="",
            style=RIGHT,
            focus_style=RIGHT_FOCUS if self.focused == "right" else {},  # `#right:focus`, not within
        )


class RefBuilder(TR.TreeBuilder):
    """The tree builder that also remembers each node's record (`refs`: node id -> (kind, record, ...))."""

    def __init__(self, *args: object, **kw: object) -> None:
        """As TreeBuilder."""
        super().__init__(*args, **kw)  # type: ignore[arg-type]
        self.refs: dict[str, tuple] = {}
        self.pending: tuple | None = None
        self.owners: dict[str, Owner] | None = None  # the owners by key, made on first use
        self.actions: dict[int, dict[str, dict]] = {}  # each owner's actions by id (the first of an id), likewise

    def node(self, nid: str, label: str, children: object = (), *, leaf: bool = False) -> K.TreeNode:
        """A node, its record remembered from its id's kind."""
        n = super().node(nid, label, children, leaf=leaf)  # type: ignore[arg-type]
        self.refs[n.id] = self.ref_of(nid)
        return n

    def ref_of(self, nid: str) -> tuple:  # noqa: PLR0911  one answer per kind of node
        """What node `nid` stands for, from the model."""
        kind, _, rest = nid.partition(":")
        m = self.model
        if kind == "group":
            return ("group", rest)
        if kind == "folder":
            k, _, rel = rest.partition(":")
            return ("folder", k, rel)
        if kind == "file":
            _, _, path = rest.partition(":")
            src = next((o.source for o in m.owners if str(o.source.path) == path), None)
            src = src or next((s for s in m.object_sources if str(s.path) == path), None)
            return ("file", src)
        if kind == "owner":
            return ("owner", self.owner_by_key(rest))
        if kind in ("category", "action"):
            key, _, tail = rest.rpartition(":")
            o = self.owner_by_key(key)
            if kind == "category":
                return ("category", o, tail)
            if o is None:
                return ("action", None, None)
            if (by_id := self.actions.get(id(o))) is None:
                by_id = self.actions[id(o)] = {}
                for x in o.actions:
                    by_id.setdefault(str(x.get("id") or "?"), x)
            return ("action", o, by_id.get(tail))
        if kind == "noactions":
            return ("noactions", self.owner_by_key(rest))
        if kind == "object":
            path, _, name = rest.rpartition(":")
            doc = next((d for d in m.objects if str(d.source.path) == path and d.name == name), None)
            return ("object", doc)
        if kind in RECORD_LISTS:
            doc = next((d for d in getattr(m, RECORD_LISTS[kind]) if str(d.source.path) == rest), None)
            return (kind, doc)
        return (kind, None)

    def owner_by_key(self, key: str) -> Owner | None:
        """The owner whose key is `key` (the first of a key)."""
        if self.owners is None:
            self.owners = {}
            for o in self.model.owners:
                self.owners.setdefault(o.key, o)
        return self.owners.get(key)


# ---------------------------------------------------------------------- the dialogs

DIALOG = {"align": "center middle"}
ASKBOX = {"width": "72", "height": "auto", "border": "thick $primary", "background": "$surface", "padding": "1 2"}
ASKLINE = {"height": "auto", "margin": "1 0 0 0"}
ASKLABEL = {"width": "16", "color": "$text-muted", "padding": "1 0 0 0"}
ASKBUTTONS = {"height": "auto", "margin": "1 0 0 0"}
ASKBUTTON = {"margin": "0 2 0 0"}
ASKERROR = {"color": "$error", "height": "auto"}
# `AskScreen .askline Static { width: 16; padding-top: 1 }` reaches a choice's label (its padding) and arrow (both)
ASKCHOICE = {
    "label": FM.CHOICE["label"] | {"padding": "1 0 0 0"},
    "label-value": FM.CHOICE["label-value"],
    "overlay": FM.CHOICE["overlay"],
    "arrow": {"width": "16", "padding": "1 0 0 0", "color": "$text-muted"},
}  # with the editor's own looks (EditorApp.CSS reaches the dialogs too)
CONFIRMBOX = {"width": "64", "height": "auto", "border": "thick $warning", "background": "$surface", "padding": "1 2"}
CONFIRMROW = {"height": "3", "margin": "1 0 0 0"}


PICKBOX = {"width": "64", "height": "24", "border": "thick $primary", "background": "$surface", "padding": "1 2"}


class PickPresenter(Presenter):
    """A list to pick one thing from (PickScreen, DimPickScreen and their kinds): its title, its options with ids,
    those that can't be picked dimmed. Enter or a click pops the option's id (less `PREFIX`); Esc pops None.
    """  # noqa: D205  two lines

    MODAL = True
    INLINE_STYLES = True
    BINDINGS = (KY.Binding("escape", "cancel", "Cancel"),)
    PREFIX = ""

    def __init__(self, title: str, rows: list[tuple[str, str, bool]]) -> None:
        """The picker over `rows`: (label, id, pickable)."""
        super().__init__()
        self.title_text = title
        self.rows = rows
        self.highlighted["picklist"] = next((i for i, (_, _, ok) in enumerate(rows) if ok), None)
        self.focused = "picklist"

    def view(self) -> K.Root:
        """The title and the list."""
        options = tuple(K.Option(self.PREFIX + oid, label, disabled=not ok) for label, oid, ok in self.rows)
        lst = K.OptionList(
            id="picklist", options=options, highlighted=self.highlighted.get("picklist"), style={"height": "1fr"}
        )
        box = K.Column(K.Static(self.title_text), lst, id="pickbox", style=PICKBOX)
        return K.Root(box)  # top left, as Textual draws the PickScreen kinds (their align is never applied)

    def on_selected(self, event: EV.Selected) -> None:
        """Enter or a click: the option picked."""
        if self.ctx is not None and event.option.startswith(self.PREFIX):
            self.ctx.pop(event.option.removeprefix(self.PREFIX))

    def action_cancel(self) -> None:
        """Esc: popped with None."""
        if self.ctx is not None:
            self.ctx.pop(None)


class FolderPickPresenter(PickPresenter):
    """Move's folder picker (FolderPickScreen): the folders by path, the root first, the one they're in dimmed.

    Enter or a click pops the folder's rel ("" the root); Esc pops None.
    """

    PREFIX = "dir:"

    def __init__(self, rows: list[tuple[str, str, bool]]) -> None:
        """The picker over `rows`: (label, folder rel, pickable)."""
        super().__init__(MV.PICK_TITLE, rows)


class ConfirmPresenter(Presenter):
    """A yes / cancel question (ConfirmScreen): pops True for yes; Esc cancels."""

    MODAL = True
    INLINE_STYLES = True
    BINDINGS = (KY.Binding("escape", "no", "Cancel"),)

    def __init__(self, question: str, yes: str = "Yes") -> None:
        """The `question` and its yes button's label."""
        super().__init__()
        self.question, self.yes = question, yes
        self.focused = "yes"

    def view(self) -> K.Root:
        """The question and its two buttons, in the middle."""
        buttons = K.Row(
            K.Button(id="yes", label=self.yes, variant="error", style=ASKBUTTON),
            K.Button(id="no", label="Cancel", style=ASKBUTTON),
            style=CONFIRMROW,
        )
        box = K.Column(K.Static(self.question, id="question"), buttons, id="box", style=CONFIRMBOX)
        return K.Root(box, style=DIALOG)

    def on_pressed(self, event: EV.Pressed) -> None:
        """Yes or Cancel."""
        if self.ctx is not None:
            self.ctx.pop(event.target == "yes")

    def action_no(self) -> None:
        """Esc: cancel."""
        if self.ctx is not None:
            self.ctx.pop(False)


class AskPresenter(Presenter):
    """A dialog asking for its `asks` (AskScreen): Create (or Enter in a field) once `check()` agrees, or Cancel."""

    MODAL = True
    INLINE_STYLES = True
    BINDINGS = (
        KY.Binding("escape", "cancel", "Cancel"),
        KY.Binding("enter", "submit", "Create", show=False),  # Enter in a field (Input.Submitted in Textual)
    )

    def __init__(self, asks: list[Ask], heading: str, check: object, create: str = "Create") -> None:
        """The dialog's rows, its heading, `check(values)` (why they're refused, or None), the Create label."""
        super().__init__()
        self.asks, self.heading, self.check, self.create_label = asks, heading, check, create
        self.error = ""
        for a in asks:
            if a.kind == "tick":
                if a.default:
                    self.selected[f"ask-{a.key}"] = [f"ask-{a.key}"]
            elif a.kind == "select":
                self.values[f"ask-{a.key}"] = K.BLANK if a.default is None else str(a.default)
            else:
                self.values[f"ask-{a.key}"] = "" if a.default is None else str(a.default)
        first = next((a for a in asks if a.kind != "tick"), None)
        self.focused = f"ask-{first.key}" if first is not None else "ask-create"

    def view(self) -> K.Root:
        """The heading, a labelled row per ask, the error line and the buttons."""
        rows: list[K.Component] = [K.Static(self.heading, id="ask-heading")]
        for a in self.asks:
            cid = f"ask-{a.key}"
            if a.kind == "tick":
                rows.append(
                    K.Row(
                        K.Checkbox(id=cid, label=a.label, value=self.ticked(cid), compact=True, parts=FM.TICK),
                        classes="askline",
                        style=ASKLINE,
                    )
                )
                continue
            label = K.Static(a.label or a.key, style=ASKLABEL)
            if a.kind == "select":
                field: K.Component = K.Select(
                    id=cid,
                    expanded=self.opened.get(cid, False),
                    options=tuple(a.options or []),
                    value=self.values.get(cid, K.BLANK),
                    prompt=a.placeholder or "pick",
                    allow_blank=a.default is None,
                    parts=ASKCHOICE,
                    style={"width": "1fr"},
                )
            else:
                field = K.Input(
                    id=cid,
                    value=self.values.get(cid, ""),
                    placeholder=a.placeholder,
                    parts=FM.PLACEHOLDER,
                    style={"width": "1fr"},
                )
            rows.append(K.Row(label, field, classes="askline", style=ASKLINE))
        rows.append(K.Static(self.error, id="ask-error", style=ASKERROR))
        rows.append(
            K.Row(
                K.Button(id="ask-create", label=self.create_label, variant="primary", style=ASKBUTTON),
                K.Button(id="ask-cancel", label="Cancel", style=ASKBUTTON),
                id="askbuttons",
                style=ASKBUTTONS,
            )
        )
        return K.Root(K.Column(*rows, id="askbox", style=ASKBOX), style=DIALOG)

    def answers(self) -> dict:
        """The values by key: a tick's bool, a choice's value (None: blank), a field's text stripped."""
        out: dict = {}
        for a in self.asks:
            cid = f"ask-{a.key}"
            if a.kind == "tick":
                out[a.key] = self.ticked(cid)
            elif a.kind == "select":
                v = self.values.get(cid, K.BLANK)
                out[a.key] = None if v == K.BLANK else v
            else:
                out[a.key] = self.values.get(cid, "").strip()
        return out

    def create(self) -> None:
        """Create: popped with the values, or why check() refuses them shown."""
        values = self.answers()
        if why := self.check(values):  # type: ignore[operator]
            self.error = why
            return
        if self.ctx is not None:
            self.ctx.pop(values)

    def on_pressed(self, event: EV.Pressed) -> None:
        """Create or Cancel."""
        if event.target == "ask-create":
            self.create()
        elif self.ctx is not None:
            self.ctx.pop(None)

    def press(self, key: str) -> bool:
        """Enter in a field: Create (Input.Submitted); else the dialog's keys."""
        comp = self.focused_component()
        if key == "enter" and isinstance(comp, K.Input):
            self.create()
            return True
        return super().press(key)

    def action_cancel(self) -> None:
        """Esc: popped with None."""
        if self.ctx is not None:
            self.ctx.pop(None)

    def leave_field(self) -> None:
        """Esc in one of its fields: cancelled, as AskScreen's Esc (its Input binds no Esc of its own)."""
        self.action_cancel()

    def action_submit(self) -> None:
        """Enter in a field: Create."""
        self.create()
