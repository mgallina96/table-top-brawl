"""The editor's files and documents (editor.py): what it loads, edits in memory and writes on ctrl+s.

A Source is one JSON file read raw (its indent, newline style and layout kept); an Owner is whoever an action list
belongs to (a common file, a creature template, a fighter sheet); ObjectDoc, MapDoc, ScenarioDoc and TilesetDoc are
the records the forms edit, with their undo history. The compact writers give maps, scenarios and tilesets the
shipped files' layout. The forms (editor/maps.py, editor/scenarios.py, ...) and the app share them.
"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from rich.text import Text
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static

from fights.engine import filenames as FN
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine.steps.migrate import is_old, migrate_action, migrate_sheet

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from textual.app import ComposeResult


PRUNE = ("requires", "use", "requires.self_size", "requires.target_size", "wear", "wear.mods")  # dropped when emptied


def get_path(a: dict, path: str) -> object:
    """The value at a dotted path of `a` (None when a part is missing)."""
    cur = a
    for p in path.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def set_path(a: dict, path: str, value: object) -> None:
    """Set (value not None) or remove a dotted path, creating and pruning the dicts on the way."""
    parts = path.split(".")
    if value is None:
        chain = [a]
        for p in parts[:-1]:
            nxt = chain[-1].get(p) if isinstance(chain[-1], dict) else None
            if not isinstance(nxt, dict):
                return
            chain.append(nxt)
        chain[-1].pop(parts[-1], None)
        for i in range(len(parts) - 1, 0, -1):  # prune emptied parents
            sub = ".".join(parts[:i])
            if chain[i]:
                break
            if sub in PRUNE:
                chain[i - 1].pop(parts[i - 1], None)
        return
    cur = a
    for p in parts[:-1]:
        if not isinstance(cur.get(p), dict):
            cur[p] = {}
        cur = cur[p]
    cur[parts[-1]] = value


class ConfirmScreen(ModalScreen[bool]):
    """A yes / cancel question: dismissed with True for yes."""

    CSS = """
    ConfirmScreen { align: center middle; }
    #box { width: 64; height: auto; border: thick $warning; background: $surface; padding: 1 2; }
    #box Horizontal { height: 3; margin-top: 1; }
    #box Button { margin-right: 2; }
    """
    BINDINGS: ClassVar[list[BindingType]] = [Binding("escape", "no", "Cancel")]

    def __init__(self, question: str, yes: str = "Yes") -> None:
        """Set up the dialog: the `question` and the label of its yes button."""
        super().__init__()
        self.question, self.yes = question, yes

    def compose(self) -> ComposeResult:
        """The question and its two buttons."""
        with Vertical(id="box"):
            yield Static(self.question)
            with Horizontal():
                yield Button(self.yes, id="yes", variant="error")
                yield Button("Cancel", id="no")

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        """A button: True for yes, False for cancel."""
        self.dismiss(ev.button.id == "yes")

    def action_no(self) -> None:
        """Esc: cancel (False)."""
        self.dismiss(result=False)


@dataclass
class Source:
    """A JSON file holding actions: a common actions file, a creatures file or a fighter sheet."""

    kind: str  # common | creatures | sheet | map | scenario
    path: Path
    data: dict
    indent: int = 2
    newline: str = "\n"
    trailing: bool = False
    dirty: bool = False
    rel: str = ""  # path relative to its folder (common files: also the mirror's)
    layout: str = (
        "json"  # maps and scenarios: compact (rows, legend entries, a scenario's entries one per line) or json
    )
    moved_from: Path | None = None  # Move (editor/folders.py): the file on disk until ctrl+s moves it to `path`
    # settings (editor/inherit.py): `origin` the ancestor setting an inherited file comes from (None: the active
    # setting's own file), `own` where its override goes, `overrides` the ancestor an own file's stem replaces;
    # a pool file's entries: `shadowed` (key -> entry) those a nearer setting replaces or hides (not shown, never
    # written), `entry_overrides` (key -> ancestor) the own entries that replace an inherited one
    origin: str | None = None
    own: Path | None = None
    overrides: str | None = None
    shadowed: dict = field(default_factory=dict)
    entry_overrides: dict = field(default_factory=dict)

    @classmethod
    def read(cls, kind: str, path: Path, rel: str = "") -> Source:
        """A JSON file, read raw: its data, indent, newline style and final newline."""
        raw = path.read_bytes().decode("utf-8")
        m = re.match(r"\{\r?\n( +)", raw)
        return cls(
            kind,
            path,
            json.loads(raw),
            len(m.group(1)) if m else 2,
            "\r\n" if "\r\n" in raw else "\n",
            raw.endswith("\n"),
            rel=rel or path.name,
        )

    @classmethod
    def read_map(cls, path: Path, rel: str = "") -> Source:
        """A map file, with the layout it was written in (compact when the compact writer gives back its text)."""
        src = cls.read("map", path, rel)
        raw = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
        if isinstance(src.data, dict) and raw.removesuffix("\n") == map_json_compact(src.data, src.indent):
            src.layout = "compact"
        return src

    @classmethod
    def read_scenario(cls, path: Path, rel: str = "", kind: str = "scenario") -> Source:
        """A scenario (or tournament) file, with the layout it was written in.

        Compact when scenario_json_compact() gives back its text (with the lists COMPACT_LISTS gives `kind`).
        """
        src = cls.read(kind, path, rel)
        raw = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
        lists = COMPACT_LISTS[kind]
        if isinstance(src.data, dict) and raw.removesuffix("\n") == scenario_json_compact(src.data, src.indent, lists):
            src.layout = "compact"
        return src

    @classmethod
    def read_tournament(cls, path: Path, rel: str = "") -> Source:
        """A tournament file, with the layout it was written in (compact: a participant per line)."""
        return cls.read_scenario(path, rel, "tournament")

    @classmethod
    def read_campaign(cls, path: Path, rel: str = "") -> Source:
        """A campaign file, with the layout it was written in (indented JSON)."""
        return cls.read("campaign", path, rel)

    @classmethod
    def read_world(cls, path: Path, rel: str = "") -> Source:
        """A world file, with the layout it was written in (indented JSON)."""
        return cls.read("world", path, rel)

    @classmethod
    def read_tileset(cls, path: Path, rel: str = "") -> Source:
        """A tileset file, with the layout it was written in.

        Compact when tileset_json_compact() gives back its text.
        """
        src = cls.read("tileset", path, rel)
        raw = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
        if isinstance(src.data, dict) and raw.removesuffix("\n") == tileset_json_compact(src.data, src.indent):
            src.layout = "compact"
        return src

    def text(self, data: dict | None = None) -> str:
        """The file's text for `data` (default its own), in its layout, indent and newline style."""
        data = self.data if data is None else data
        if self.kind == "tileset" and self.layout == "compact":
            t = tileset_json_compact(data, self.indent)
        elif self.kind == "map" and self.layout == "compact":
            t = map_json_compact(data, self.indent)
        elif self.kind in COMPACT_LISTS and self.layout == "compact":
            t = scenario_json_compact(data, self.indent, COMPACT_LISTS[self.kind])
        else:
            t = json.dumps(data, indent=self.indent, ensure_ascii=False)
        t += "\n" if self.trailing else ""
        return t.replace("\n", self.newline)


@dataclass
class Owner:
    """Whoever an action list belongs to: the common pool (one file of it), a creature template, a sheet."""

    source: Source
    actions: list  # the very list inside source.data
    scope: str  # common | creature | sheet
    label: str
    creature: dict | None = None
    nodes: dict = field(default_factory=dict)
    orig_name: str = ""
    new: bool = False  # not on disk yet (New / Copy): a sheet's file is written on ctrl+s
    deleted: bool = False  # Delete: out of the tree and every list; its file or entry goes on ctrl+s
    migrated: bool = False  # it had actions in the old format: converted in memory, the file unsaved
    told: bool = False  # the editor said so already

    @property
    def key(self) -> str:
        """A stable key for the matchup lists: `sheet:<path>`, `creature:<file>#<id>`, `common:<path>`."""
        if self.scope == "creature":
            return f"creature:{self.source.path}#{self.creature.get('id')}"
        return f"{self.scope}:{self.source.path}"

    def record(self) -> dict | None:
        """What the character form edits: the creature template, or the whole sheet."""
        return self.creature if self.scope == "creature" else self.source.data if self.scope == "sheet" else None


@dataclass
class ObjectDoc:
    """A common object being edited: the very dict inside its Source's `objects` list, and the Source (the file)."""

    source: Source
    obj: dict
    new: bool = False  # added by New / Copy: its file is rewritten on ctrl+s
    deleted: bool = False
    node: object = None
    orig_name: str = ""
    in_file = True  # an entry of a file's list, not a file of its own (whole_file())

    def __post_init__(self) -> None:
        """Remember the name the object was loaded with."""
        self.orig_name = self.orig_name or str(self.obj.get("name", ""))

    @property
    def name(self) -> str:
        """The object's name ("?" when it has none)."""
        n = self.obj.get("name")
        return n if isinstance(n, str) and n.strip() else "?"

    @property
    def label(self) -> str:
        """What the tree shows: the object's name."""
        return self.name


def present(root: Path | None) -> bool:
    """Whether a folder (or file) exists; for layers, whether any of their folders does."""
    if root is None:
        return False
    if isinstance(root, SET.Layers):
        return any(f.exists() for f in root.folders)
    return Path(root).exists()


def layer_files(root: Path, *, pool: bool = False) -> list[tuple[Path, str, str | None, Path]]:
    """(file, rel, origin, own path) of every file under `root`: one folder, or a setting's layers.

    One-file kinds (`pool` False) see the merged view (R.data_files()); a pool kind every file of every layer, the
    deepest first (its entries are merged by key: mark_pool()). `origin` is the ancestor setting a file comes from
    (None: the own folder), `own` the path an override of it takes in the own folder (same relative path).
    """
    if not (isinstance(root, SET.Layers) and len(root.folders) > 1):
        root = Path(root.own if isinstance(root, SET.Layers) else root)
        if not root.exists():
            return []
        files = R.data_files(root)
        return [(f, f.relative_to(root).as_posix() if root.is_dir() else f.name, None, f) for f in files]
    if pool:
        found = [
            (f, i)
            for i in reversed(range(len(root.folders)))
            if root.folders[i].exists()
            for f in R.data_files(root.folders[i])
        ]
    else:
        found = [(f, SET.origin(f, root) or 0) for f in R.data_files(root)]
    out = []
    for f, i in found:
        rel = f.relative_to(root.folders[i]).as_posix()
        origin = None if i == 0 else SET.setting_of_folder(root.folders[i])
        out.append((f, rel, origin, root.own / rel))
    return out


def ancestors_view(root: Path) -> SET.Layers | None:
    """The layers a setting inherits (its parent's merged view): None for a single folder."""
    if isinstance(root, SET.Layers) and len(root.folders) > 1:
        return SET.Layers(root.folders[1:], root.hides[1:])
    return None


def mark_file(src: Source, root: Path) -> Source:
    """An own one-file record whose stem an ancestor has: `overrides` that ancestor."""
    parent = ancestors_view(root)
    if src.origin is None and parent is not None:
        hits = FN.files_named(src.path.name, parent)
        if hits:
            i = SET.origin(hits[0], parent)
            src.overrides = SET.setting_of_folder(parent.folders[i or 0])
    return src


def mark_pool(sources: list[Source], key: str, kind: str, root: Path) -> None:
    """A setting's pool files (layer_files()): the entries a nearer setting replaces or hides.

    Each entry whose key a nearer layer has, or hides, is taken out of its inherited file's list into `shadowed`;
    an own entry whose key an ancestor had is in its file's `entry_overrides`. A single folder: nothing to do.
    """
    if not (isinstance(root, SET.Layers) and len(root.folders) > 1):
        return
    origins = [None, *(SET.setting_of_folder(f) for f in root.folders[1:])]  # own first
    seen: dict[str, Source] = {}  # key -> the file that has it (the nearest)
    for i, origin in enumerate(origins):
        blocked = root.hidden_above(i)
        for s in (x for x in sources if x.origin == origin):
            lst = s.data.get(key) if isinstance(s.data, dict) else None
            if not isinstance(lst, list):
                continue
            keep = []
            for e in lst:
                k = SET.entry_key(kind, e)
                if i > 0 and k is not None and (k in seen or k in blocked):
                    s.shadowed[k] = e
                    if k in seen and seen[k].origin is None:  # the own setting replaces it
                        seen[k].entry_overrides.setdefault(k, origin)
                    continue
                keep.append(e)
                if k is not None:
                    seen.setdefault(k, s)
            lst[:] = keep


def load_objects(root: Path | None) -> tuple[list[ObjectDoc], list[Source], list[str]]:
    """Every common object under `root` (R.data_files()), read raw: a Source per file and an ObjectDoc per entry.

    A file that isn't an object with an `objects` list is skipped (its relative path in the third list). Through a
    setting's layers, every layer's files, the entries a nearer setting replaces or hides left out (mark_pool()).
    """
    if not present(root):
        return [], [], []
    docs, sources, skipped = [], [], []
    for f, rel, origin, own in layer_files(root, pool=True):
        try:
            src = Source.read("objects", f, rel)
        except OSError, ValueError:
            skipped.append(rel)
            continue
        if not isinstance(src.data, dict) or not isinstance(src.data.get("objects"), list):
            skipped.append(rel)
            continue
        src.origin, src.own = origin, own
        sources.append(src)
    mark_pool(sources, "objects", "objects", root)
    for src in sources:
        docs += [ObjectDoc(src, o) for o in src.data["objects"] if isinstance(o, dict)]
    return docs, sources, skipped


def sorted_actions(actions: list) -> list:
    """Display order in the tree (the files keep theirs): by category, then id."""
    return sorted(actions, key=lambda a: (str(a.get("category") or "?"), str(a.get("id") or "")))


def numbered(base: str, taken: Callable[[str], bool], sep: str = " ") -> str:
    """`base`, or `base<sep>2`, `base<sep>3`... the first that `taken()` refuses."""
    if not taken(base):
        return base
    n = 2
    while taken(f"{base}{sep}{n}"):
        n += 1
    return f"{base}{sep}{n}"


def whole_file(r: object) -> bool:
    """A record that is a file of its own (a sheet, a map, a scenario, a tileset), not an entry of a list."""
    return not (isinstance(r, Owner) and r.scope != "sheet") and not getattr(r, "in_file", False)


def write_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` through a temporary file (no half-written file on a crash)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    Path(tmp).replace(path)


def load_owners(common: Path, creatures: Path, fighters: Path | None) -> list[Owner]:
    """Every action list, with what it belongs to (see Owner), in tree order.

    Through a setting's layers: every layer's common and creatures files (the entries a nearer setting replaces or
    hides left out, mark_pool()), and the merged view of the fighters.
    """
    owners = []
    commons = []
    for f, rel, origin, own in layer_files(common, pool=True):
        src = Source.read("common", f, rel)
        src.origin, src.own = origin, own
        src.data.setdefault("actions", [])
        commons.append(src)
    mark_pool(commons, "actions", "actions", common)
    owners += [Owner(src, src.data["actions"], "common", src.rel) for src in commons]
    tpls = []
    for f, rel, origin, own in layer_files(creatures, pool=True):
        src = Source.read("creatures", f, rel)
        src.origin, src.own = origin, own
        tpls.append(src)
    mark_pool(tpls, "creatures", "creatures", creatures)
    for src in tpls:
        for t in src.data.get("creatures", []):
            owners.append(Owner(src, t.setdefault("actions", []), "creature", t.get("name", t.get("id", "?")), t))
    if present(fighters):
        for f, rel, origin, own in layer_files(fighters):  # subfolders too (editor/folders.py), hidden ones skipped
            try:
                src = Source.read("sheet", f, rel)
            except OSError, ValueError:
                continue
            src.origin, src.own = origin, own
            mark_file(src, fighters)
            if isinstance(src.data, dict) and isinstance(src.data.get("actions"), list):
                owners.append(Owner(src, src.data["actions"], "sheet", src.data.get("name", f.stem)))
    for o in owners:
        o.orig_name = o.label
        migrate_owner(o)
    return owners


def migrate_owner(o: Owner) -> None:
    """Convert the owner's old-format actions and size tags in place (steps.migrate): the file unsaved, `migrated`.

    A file already in the new format is left exactly as it is, so opening and closing it writes nothing.
    """
    old = False
    for i, a in enumerate(o.actions):
        if isinstance(a, dict) and (new := migrate_action(a)) is not a:
            old = old or is_old(a)
            o.actions[i] = new
            o.migrated = True
    if isinstance(rec := o.record(), dict):
        before = list(rec.items())
        if list(migrate_sheet(rec).items()) != before:
            o.migrated = True
    if o.migrated:
        o.source.dirty = True
        if old and o.scope == "sheet" and isinstance(o.source.data, dict):
            o.source.data["schema_version"] = max(o.source.data.get("schema_version", 1), 2)


XY = 2  # a cell: [x, y]

ZONE = 4  # a zone: [x1, y1, x2, y2]

UNDO_MAX = 100  # strokes, resizes and legend changes kept for ctrl+z

UNDO_KEYS = (
    "rows",
    "legend",
    "levels",
    "ground_name",
    "dark",
    "risk",
    "areas",
    "encounters",
)  # what a map's undo step keeps (MapDoc.state())

XYZ = 3  # a cell with its level: [x, y, z]

LEVELED_ZONE = 5  # a zone with its level: [x1, y1, x2, y2, z]


def map_json_compact(data: dict, indent: int = 2) -> str:
    """A map as arena.json is written: the rows one per line, each legend entry on one line, other keys inline.

    A map with levels writes each level as an object on its lines: its keys one per line, its rows one per line.
    """
    pad = " " * indent

    def dump(v: object) -> str:
        return json.dumps(v, ensure_ascii=False)

    def rows(v: list, depth: int) -> str:
        body = ",\n".join(f"{pad * (depth + 1)}{dump(r)}" for r in v)
        return f"[\n{body}\n{pad * depth}]"

    def level(lv: object) -> str:
        if not isinstance(lv, dict) or not lv:
            return f"{pad * 2}{dump(lv)}"
        keys = [
            f"{pad * 3}{dump(k)}: " + (rows(v, 3) if k == "rows" and isinstance(v, list) and v else dump(v))
            for k, v in lv.items()
        ]
        return f"{pad * 2}{{\n" + ",\n".join(keys) + f"\n{pad * 2}}}"

    parts = []
    for k, v in data.items():
        if k == "rows" and isinstance(v, list) and v:
            parts.append(f"{pad}{dump(k)}: {rows(v, 1)}")
        elif k == "levels" and isinstance(v, list) and v:
            body = ",\n".join(level(lv) for lv in v)
            parts.append(f"{pad}{dump(k)}: [\n{body}\n{pad}]")
        elif k == "legend" and isinstance(v, dict) and v:
            body = ",\n".join(f"{pad * 2}{dump(g)}: {dump(e)}" for g, e in v.items())
            parts.append(f"{pad}{dump(k)}: {{\n{body}\n{pad}}}")
        else:
            parts.append(f"{pad}{dump(k)}: {dump(v)}")
    return "{\n" + ",\n".join(parts) + "\n}" if parts else "{}"


def slug(name: str) -> str:
    """A file stem from a map name: "Back Alley" -> back_alley."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "map"


def paint_rows(rows: list, cells: Iterable[tuple[int, int]], glyph: str) -> list:
    """The rows with `glyph` on every cell of `cells` on the map (strings replaced, never ragged)."""
    out = [list(r) for r in rows]
    for x, y in cells:
        if 0 <= y < len(out) and 0 <= x < len(out[y]):
            out[y][x] = glyph
    return ["".join(r) for r in out]


class _SourceDoc:
    """What every edited file shares: its data is its Source's, its name the record's or the file's stem."""

    @property
    def data(self) -> dict:
        return self.source.data

    @property
    def name(self) -> str:
        n = self.data.get("name")
        return n if isinstance(n, str) and n.strip() else self.source.path.stem


class _WholeDocUndo(_SourceDoc):
    """Undo stacks of whole-record snapshots against `saved`, the record as on disk (ScenarioDoc, TilesetDoc)."""

    def touched(self) -> bool:
        return self.new or self.data != self.saved

    def snapshot(self) -> None:
        self.undo.append(copy.deepcopy(self.data))
        del self.undo[:-UNDO_MAX]
        self.redo.clear()

    def restore(self, st: dict) -> None:
        self.data.clear()
        self.data.update(copy.deepcopy(st))

    def step_back(self) -> bool:
        if not self.undo:
            return False
        self.redo.append(copy.deepcopy(self.data))
        self.restore(self.undo.pop())
        return True

    def step_forward(self) -> bool:
        if not self.redo:
            return False
        self.undo.append(copy.deepcopy(self.data))
        self.restore(self.redo.pop())
        return True


@dataclass
class MapDoc(_SourceDoc):
    """A map file being edited: its Source and the undo stacks of (rows, legend) snapshots.

    A map file being edited: its Source (the data is the file's, not the engine's grid) and the undo stacks of
    (rows, legend) snapshots.
    """

    source: Source
    undo: list = field(default_factory=list)
    redo: list = field(default_factory=list)
    new: bool = False  # not written yet (New / Copy): saved on ctrl+s
    node: object = None
    deleted: bool = False  # Delete: out of the tree and every list; the file is removed on ctrl+s

    @property
    def label(self) -> str:
        """The tree label: the name (a map in a subfolder is under its folder's node)."""
        return self.name

    def state(self) -> tuple:
        """What an undo step keeps: copies of the rows, the legend, the levels, the ground's name and dark."""
        return tuple(copy.deepcopy(self.data.get(k)) for k in UNDO_KEYS)

    def restore(self, st: tuple) -> None:
        """Put back the rows, legend, levels, ground name and dark of an undo step (None: the key is removed)."""
        for key, v in zip(UNDO_KEYS, st, strict=False):
            if v is None:
                self.data.pop(key, None)
            else:
                self.data[key] = v

    def snapshot(self) -> None:
        """Before a stroke, a resize or a legend change: what ctrl+z goes back to."""
        self.undo.append(self.state())
        del self.undo[:-UNDO_MAX]
        self.redo.clear()

    def step_back(self) -> bool:
        """Undo (ctrl+z): False when there is nothing to undo."""
        if not self.undo:
            return False
        self.redo.append(self.state())
        self.restore(self.undo.pop())
        return True

    def step_forward(self) -> bool:
        """Redo (ctrl+y): False when there is nothing to redo."""
        if not self.redo:
            return False
        self.undo.append(self.state())
        self.restore(self.redo.pop())
        return True

    def level_rows(self, z: int) -> list | None:
        """The rows of level `z` (0: the ground's `rows`), or None when the map has no such level."""
        if z == 0:
            return self.data.get("rows")
        levels = self.data.get("levels")
        lv = levels[z - 1] if isinstance(levels, list) and 0 < z <= len(levels) else None
        return lv.get("rows") if isinstance(lv, dict) and isinstance(lv.get("rows"), list) else None

    def paint(self, cells: Iterable[tuple[int, int]], glyph: str) -> bool:
        """Put `glyph` on `cells` (one undo step); False when nothing changed.

        The cells are the engine's (every level stacked: level z's row y is row y + z * (h + 1)), so a stroke paints
        the level it is on; a cell of the row between two levels is no cell and is left out.
        """
        h = len(self.data["rows"])
        by_level: dict = {}
        for x, y in cells:
            z, row = divmod(y, h + 1)
            if row < h:
                by_level.setdefault(z, []).append((x, row))
        new = {z: paint_rows(rows, cs, glyph) for z, cs in by_level.items() if (rows := self.level_rows(z)) is not None}
        new = {z: rows for z, rows in new.items() if rows != self.level_rows(z)}
        if not new:
            return False
        self.snapshot()
        for z, rows in new.items():
            if z == 0:
                self.data["rows"] = rows
            else:
                self.data["levels"][z - 1]["rows"] = rows
        return True


def load_maps(root: Path | None) -> tuple[list[MapDoc], list[str]]:
    """Every map file R.map_catalog() lists under `root`, read raw, and the files skipped.

    Every map file R.map_catalog() lists under `root`, read raw (a file the engine rejects is still opened when
    it is a JSON object; its lint shows why), and the files skipped because they aren't one.
    """
    return _load_docs(root, None, Source.read_map, MapDoc)


def _load_docs(
    root: Path | None, files: object, read: Callable[[Path, str], Source], make: Callable[[Source], object]
) -> tuple[list, list[str]]:
    """The documents `make` builds from the files under `root`, and the files skipped (load_maps(), load_scenarios()).

    The documents `make` builds from each file under `root` (layer_files(): a setting's merged view, each inherited
    file with its origin) that `read` reads as a JSON object, and the files skipped because they aren't one.
    `files` is unused (kept for the callers' shape).
    """
    del files
    if not present(root):
        return [], []
    docs, skipped = [], []
    for f, rel, origin, own in layer_files(root):
        try:
            src = read(f, rel)
        except OSError, ValueError:
            skipped.append(rel)
            continue
        if not isinstance(src.data, dict):
            skipped.append(rel)
            continue
        src.origin, src.own = origin, own
        mark_file(src, root)
        docs.append(make(src))
    return docs, skipped


SCENARIO_LISTS = ("fighters", "slots", "objects")  # the entry lists, in the entry list's order

SCENARIO_COMPACT = (*SCENARIO_LISTS, "objectives", "waves")  # lists written an entry per line
COMPACT_LISTS = {"scenario": SCENARIO_COMPACT, "tournament": ("participants",)}  # by Source kind


def scenario_json_compact(data: dict, indent: int = 2, lists: tuple = SCENARIO_COMPACT) -> str:
    """A scenario (or a tournament) as the shipped ones are written.

    A scenario as the shipped ones are written: each key on its line, each entry of `fighters`, `objects`,
    `slots`, `objectives` and `waves` (`lists`; a tournament's `participants`) on one line, everything else inline.
    """
    pad = " " * indent

    def dump(v: object) -> str:
        return json.dumps(v, ensure_ascii=False)

    parts = []
    for k, v in data.items():
        if k in lists and isinstance(v, list) and v:
            body = ",\n".join(f"{pad * 2}{dump(e)}" for e in v)
            parts.append(f"{pad}{dump(k)}: [\n{body}\n{pad}]")
        else:
            parts.append(f"{pad}{dump(k)}: {dump(v)}")
    return "{\n" + ",\n".join(parts) + "\n}" if parts else "{}"


def _ints(v: object, *lengths: int) -> bool:
    """`v` is a list of `lengths` integers (no bools)."""
    return isinstance(v, list) and len(v) in lengths and all(isinstance(n, int) and not isinstance(n, bool) for n in v)


def zone_of(e: dict, grid: dict | None = None) -> tuple | None:
    """A slot's zone as (x1, y1, x2, y2), corners sorted; None without a well-formed one.

    A zone with its level (a 5th number) is an engine zone on `grid` (the map's, every level: R.zone_to_cells();
    None for a level it lacks); without a grid it stays as written, its level last: (x1, y1, x2, y2, z).
    """
    z = e.get("zone") if isinstance(e, dict) else None
    if not _ints(z, ZONE, LEVELED_ZONE):
        return None
    out = (min(z[0], z[2]), min(z[1], z[3]), max(z[0], z[2]), max(z[1], z[3]))
    if len(z) == ZONE:
        return out
    if grid is None:
        return (*out, z[4])
    try:
        return R.zone_to_cells([*out, z[4]], grid)
    except ValueError:
        return None


def cell_of(e: dict, grid: dict | None = None) -> tuple | None:
    """An entry's `at` as a cell; None without a well-formed one.

    A cell with its level ([x, y, z]) is an engine cell on `grid` (R.to_cell(); None for a level it lacks); without
    a grid it stays as written, (x, y, z).
    """
    at = e.get("at") if isinstance(e, dict) else None
    if not _ints(at, XY, XYZ):
        return None
    if len(at) == XY or grid is None:
        return tuple(at)
    try:
        return R.to_cell(at, grid)
    except ValueError:
        return None


def entry_list_in(data: dict, sel: tuple | None) -> list | None:
    """The list of a scenario record holding entry `sel` (a wave's fighters for ("wave_fighters", wave, i))."""
    if sel is None or not isinstance(data, dict):
        return None
    if sel[0] == "wave_fighters":
        w = entry_in(data, ("waves", sel[1]))
        v = w.get("fighters") if w is not None else None
    else:
        v = data.get(sel[0])
    return v if isinstance(v, list) else None


def entry_in(data: dict, sel: tuple | None) -> dict | None:
    """The entry `sel` names in `data`, or None."""
    lst = entry_list_in(data, sel)
    i = sel[-1] if sel is not None else None
    if lst is not None and 0 <= i < len(lst) and isinstance(lst[i], dict):
        return lst[i]
    return None


@dataclass
class ScenarioDoc(_WholeDocUndo):
    """A scenario file being edited: its Source and undo stacks of whole-scenario snapshots.

    A scenario file being edited: its Source (the record as written) and undo stacks of whole-scenario
    snapshots; `saved` is the record as on disk (an edit undone back to it isn't unsaved).
    """

    source: Source
    undo: list = field(default_factory=list)
    redo: list = field(default_factory=list)
    new: bool = False  # not written yet (New / Copy): saved on ctrl+s
    node: object = None
    saved: object = None
    deleted: bool = False  # Delete: out of the tree and every list; the file is removed on ctrl+s

    def __post_init__(self) -> None:
        """Remember the record as on disk (a new scenario has none)."""
        if self.saved is None and not self.new:
            self.saved = copy.deepcopy(self.data)

    @property
    def label(self) -> str:
        """What the tree shows: the name (a scenario in a subfolder is under its folder's node)."""
        return self.name

    def entries(self, kind: str) -> list:
        """The entries of list `kind` that are objects."""
        v = self.data.get(kind)
        return [e for e in v if isinstance(e, dict)] if isinstance(v, list) else []

    def entry(self, sel: tuple | None) -> dict | None:
        """The entry `sel` names.

        The entry `sel` names: (list, index) of fighters, slots, objects, objectives or waves, or
        ("wave_fighters", wave, index).
        """
        return entry_in(self.data, sel)

    entry_of = staticmethod(entry_in)

    def entry_list(self, sel: tuple | None) -> list | None:
        """The list holding entry `sel` (a wave's fighters for a wave fighter)."""
        return entry_list_in(self.data, sel)

    def waves(self) -> list:
        """The scenario's waves."""
        return self.entries("waves")


def load_scenarios(root: Path | None) -> tuple[list[ScenarioDoc], list[str]]:
    """Every scenario file under `root`, read raw; the files that aren't a JSON object are skipped.

    Every scenario file under `root` (R.data_files(), the order R.scenario_catalog() lists), read raw: a file the
    schema rejects still opens when it is a JSON object (its lint shows why); the others are skipped.
    """
    return _load_docs(root, R.data_files, Source.read_scenario, ScenarioDoc)


@dataclass
class TournamentDoc(_WholeDocUndo):
    """A tournament file being edited: its Source and undo stacks of whole-tournament snapshots (like ScenarioDoc)."""

    source: Source
    undo: list = field(default_factory=list)
    redo: list = field(default_factory=list)
    new: bool = False  # not written yet (New / Copy): saved on ctrl+s
    node: object = None
    saved: object = None
    deleted: bool = False  # Delete: out of the tree and every list; the file is removed on ctrl+s

    def __post_init__(self) -> None:
        """Remember the record as on disk (a new tournament has none)."""
        if self.saved is None and not self.new:
            self.saved = copy.deepcopy(self.data)

    @property
    def label(self) -> str:
        """What the tree shows: the name (a tournament in a subfolder is under its folder's node)."""
        return self.name

    def participants(self) -> list:
        """The participant entries that are objects."""
        v = self.data.get("participants")
        return [e for e in v if isinstance(e, dict)] if isinstance(v, list) else []

    def rounds(self, key: str = "rounds") -> list:
        """The rounds (or, with `key`, the playoff rounds) as written (a list, else none)."""
        v = self.data.get(key)
        return list(v) if isinstance(v, list) else []

    def teams(self) -> list | None:
        """The team entries that are objects, or None when the tournament lists participants."""
        v = self.data.get("teams")
        if v is None:
            return None
        return [t for t in v if isinstance(t, dict)] if isinstance(v, list) else []

    def entrant_count(self) -> int:
        """How many entrants the tournament has: its teams, else its participants."""
        teams = self.teams()
        return len(teams) if teams is not None else len(self.participants())


def load_tournaments(root: Path | None) -> tuple[list[TournamentDoc], list[str]]:
    """Every tournament file under `root`, read raw (like load_scenarios()); files that aren't an object skipped."""
    return _load_docs(root, R.data_files, Source.read_tournament, TournamentDoc)


@dataclass
class CampaignDoc(_WholeDocUndo):
    """A campaign file being edited: its Source and undo stacks of whole-campaign snapshots (like TournamentDoc)."""

    source: Source
    undo: list = field(default_factory=list)
    redo: list = field(default_factory=list)
    new: bool = False  # not written yet (New / Copy): saved on ctrl+s
    node: object = None
    saved: object = None
    deleted: bool = False  # Delete: out of the tree and every list; the file is removed on ctrl+s

    def __post_init__(self) -> None:
        """Remember the record as on disk (a new campaign has none)."""
        if self.saved is None and not self.new:
            self.saved = copy.deepcopy(self.data)

    @property
    def label(self) -> str:
        """What the tree shows: the name (a campaign in a subfolder is under its folder's node)."""
        return self.name

    def steps(self) -> list:
        """The step entries that are objects."""
        v = self.data.get("steps")
        return [e for e in v if isinstance(e, dict)] if isinstance(v, list) else []

    def endings(self) -> list:
        """The ending entries that are objects."""
        v = self.data.get("endings")
        return [e for e in v if isinstance(e, dict)] if isinstance(v, list) else []

    def roster(self) -> list | None:
        """The party's roster entries that are objects, or None when the party has no roster."""
        party = self.data.get("party")
        v = party.get("roster") if isinstance(party, dict) else None
        if v is None:
            return None
        return [e for e in v if isinstance(e, dict)] if isinstance(v, list) else []

    def people(self) -> list:
        """Every entry that names a sheet or a creature: the roster's and every step's `joins`."""
        joins = [j for st in self.steps() for j in st.get("joins") or [] if isinstance(j, dict)]
        return [*(self.roster() or []), *joins]


def load_campaigns(root: Path | None) -> tuple[list[CampaignDoc], list[str]]:
    """Every campaign file under `root`, read raw (like load_tournaments()); files that aren't an object skipped."""
    return _load_docs(root, R.data_files, Source.read_campaign, CampaignDoc)


@dataclass
class WorldDoc(CampaignDoc):
    """A world file being edited: its Source and undo stacks of whole-world snapshots (like CampaignDoc)."""

    def maps(self) -> list:
        """The map entries that are objects."""
        v = self.data.get("maps")
        return [e for e in v if isinstance(e, dict)] if isinstance(v, list) else []

    def places(self) -> list:
        """The place entries that are objects."""
        v = self.data.get("places")
        return [e for e in v if isinstance(e, dict)] if isinstance(v, list) else []

    def people(self) -> list:
        """Every entry that names a sheet or a creature: the roster's."""
        return list(self.roster() or [])


def load_worlds(root: Path | None) -> tuple[list[WorldDoc], list[str]]:
    """Every world file under `root`, read raw (like load_campaigns()); files that aren't an object skipped."""
    return _load_docs(root, R.data_files, Source.read_world, WorldDoc)


@dataclass
class TilesetDoc(_WholeDocUndo):
    """A tileset file being edited: its Source and undo stacks of whole-tileset snapshots.

    A tileset file being edited: its Source (the record as written) and undo stacks of whole-tileset snapshots;
    `saved` is the record as on disk (an edit undone back to it isn't unsaved).
    """

    source: Source
    undo: list = field(default_factory=list)
    redo: list = field(default_factory=list)
    new: bool = False
    node: object = None
    saved: object = None
    deleted: bool = False

    def __post_init__(self) -> None:
        """Remember the record as on disk (a new tileset has none)."""
        if self.saved is None and not self.new:
            self.saved = copy.deepcopy(self.data)

    @property
    def label(self) -> str:
        """What the tree shows: the name, with the file when its stem differs (and isn't a uuid)."""
        plain = self.source.path.stem == self.name or FN.is_uuid_name(self.source.path)
        return self.name + ("" if plain else f" ({self.source.path.name})")

    @property
    def tiles(self) -> dict:
        """The tileset's tiles ({} when they aren't an object)."""
        t = self.data.get("tiles")
        return t if isinstance(t, dict) else {}


def load_tilesets(root: Path | None) -> tuple[list[TilesetDoc], list[str]]:
    """Every tileset file under `root` (subfolders too), read raw; the files that aren't a JSON object are skipped.

    Every tileset file under `root` (R.data_files()), read raw: a file the schema refuses still opens when it is a
    JSON object (its lint says why); the others are skipped.
    """
    if not present(root):
        return [], []
    return _load_docs(root, R.data_files, Source.read_tileset, TilesetDoc)


def _new_file_problem(v: dict, root: Path, sources: Callable[[], Iterable[Source]], example: str) -> str | None:
    """Why a New dialog's file choice won't do (a new file's name, or none picked), or None (creatures, objects)."""
    if v.get("new_file"):
        nf = v["new_file"]
        if not re.fullmatch(r"[a-z0-9_]+(\.json)?", nf):
            return f"A new file is a snake_case name ({example}, or {example}.json)."
        rel = nf if nf.endswith(".json") else f"{nf}.json"
        if (root / rel).exists() or rel in {s.rel for s in sources()}:
            return f"{rel} already exists: pick it in the list."
    elif not v.get("file"):
        return "Pick a file, or name a new one."
    return None


def _put_problems(box: Static, errors: list, warnings: list) -> None:
    """The lint into #problems: errors, warnings, or "no problems" (the map's, the scenario's, the tileset's)."""
    t = Text()
    for e in errors:
        t.append(f"error: {e}\n", "bold red")
    for w in warnings:
        t.append(f"warning: {w}\n", "yellow")
    if not errors and not warnings:
        t.append("no problems\n", "green")
    box.update(t)


TILESET_COMPACT = ("tiles", "defaults", "objects")  # written an entry per line, as the shipped ones


def tileset_json_compact(data: dict, indent: int = 2) -> str:
    """A tileset as the shipped ones are written: each key on its line, each tile and rule on one line.

    A tileset as the shipped ones are written: each key on its line, each tile, default rule and object rule on one
    line, everything else inline.
    """
    pad = " " * indent

    def dump(v: object) -> str:
        return json.dumps(v, ensure_ascii=False)

    parts = []
    for k, v in data.items():
        if k == "tiles" and isinstance(v, dict) and v:
            body = ",\n".join(f"{pad * 2}{dump(n)}: {dump(t)}" for n, t in v.items())
            parts.append(f"{pad}{dump(k)}: {{\n{body}\n{pad}}}")
        elif k in TILESET_COMPACT and isinstance(v, list) and v:
            body = ",\n".join(f"{pad * 2}{dump(e)}" for e in v)
            parts.append(f"{pad}{dump(k)}: [\n{body}\n{pad}]")
        else:
            parts.append(f"{pad}{dump(k)}: {dump(v)}")
    return "{\n" + ",\n".join(parts) + "\n}" if parts else "{}"
