"""The editor's tree computed from the model: every record by kind, as the kit's `TreeNode`s with stable ids.

The groups in the Textual editor's order (Common actions, Creatures, Fighters, Objects, Maps, Scenarios, Tournaments,
Campaigns, Worlds, Tilesets); an owner's actions under a node per category (alphabetical, a count in the label), its
actions sorted by id; a creatures file's templates under the file's node; the objects under a node per file when
there are several; the one-file kinds' folders first (nested, by name in any case, a count of what they hold), then
the records in each. A record's label is marked (`●`), then unsaved (`*`), then its own, dimmed "from base" or
"overrides base" in a setting. Each node's id stays the same across rebuilds while its record does:

- `group:<key>` (`common`, `creature`, `sheet`, `object`, `map`, `scenario`, `tournament`, `campaign`, `world`,
  `tileset`), `folder:<kind>:<rel>`, `file:creature:<path>`, `file:object:<path>`;
- `owner:<Owner.key>`, `category:<Owner.key>:<category>`, `action:<Owner.key>:<id>`, `noactions:<Owner.key>`;
- `object:<path>:<name>`, `<kind>:<path>` for a map, scenario, tournament, campaign, world or tileset.

An id that would repeat (two actions with one id) gets `~2`, `~3`, ... after it, in tree order.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.present import kit as K
from fights.present.editor import folders as FO
from fights.present.editor.docs import scenario_order, sorted_actions

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from fights.present.editor.docs import ObjectDoc, Owner
    from fights.present.editor.model import EditorModel

GROUPS = (
    ("common", "Common actions"),
    ("creature", "Creatures"),
    ("sheet", "Fighters"),
    ("object", "Objects"),
    ("map", "Maps"),
    ("scenario", "Scenarios"),
    ("tournament", "Tournaments"),
    ("campaign", "Campaigns"),
    ("world", "Worlds"),
    ("tileset", "Tilesets"),
)  # the tree's top nodes: (key, label)
GROUP_OF_KIND = {"fighter": "sheet"}  # a one-file kind -> its group's key (the same name for the others)
NO_ACTIONS = "[dim](no own actions: New adds one)[/dim]"


def group_id(key: str) -> str:
    """The id of group `key`'s node."""
    return f"group:{key}"


def folder_id(kind: str, rel: str) -> str:
    """The id of folder `rel`'s node of `kind` (the group's for "")."""
    return f"folder:{kind}:{rel}" if rel else group_id(GROUP_OF_KIND.get(kind, kind))


def owner_id(o: Owner) -> str:
    """The id of an owner's node."""
    return f"owner:{o.key}"


def doc_id(kind: str, doc: object) -> str:
    """The id of a one-file record's node (a map, scenario, ...): its kind and file."""
    return f"{kind}:{doc.source.path}"  # type: ignore[attr-defined]


def default_expanded(model: EditorModel) -> set[str]:
    """The nodes the Textual editor opens at the start: Common actions, each common file, each creatures file."""
    out = {group_id("common")}
    out |= {owner_id(o) for o in model.owners if o.scope == "common"}
    out |= {f"file:creature:{o.source.path}" for o in model.owners if o.scope == "creature"}
    if len(model.object_sources) > 1:
        out |= {f"file:object:{s.path}" for s in model.object_sources}
    return out


class TreeBuilder:
    """The tree of a model: `nodes()` builds it, with `expanded` the ids of the open nodes and `marks` the marked."""

    def __init__(
        self, model: EditorModel, *, dirs: dict[str, set[str]], expanded: set[str], marks: Iterable[object] = ()
    ) -> None:
        """A builder over `model` (`dirs`: each one-file kind's folders as the editor holds them)."""
        self.model = model
        self.dirs = dirs
        self.expanded = expanded
        self.marks = list(marks)
        self.seen: dict[str, int] = {}

    def unique(self, nid: str) -> str:
        """`nid`, or `nid~N` once it has been used N-1 times in this tree."""
        n = self.seen.get(nid, 0) + 1
        self.seen[nid] = n
        return nid if n == 1 else f"{nid}~{n}"

    def node(self, nid: str, label: str, children: Iterable[K.TreeNode] = (), *, leaf: bool = False) -> K.TreeNode:
        """A node (`leaf`: it never opens, Textual's add_leaf(); else add(), which can open even when empty)."""
        nid = self.unique(nid)
        return K.TreeNode(nid, label, tuple(children), expanded=nid in self.expanded, allow_expand=not leaf)

    # ------------------------------------------------------------------ labels

    def record_label(self, rec: object) -> str:
        """A record node's label: marked, then unsaved (written, moved), then its own (from or overrides)."""
        mark = FO.MARK if any(m is rec for m in self.marks) else ""
        return mark + (FO.UNSAVED if FO.pending(rec) else "") + self.own_label(rec)

    @staticmethod
    def own_label(rec: object) -> str:
        """A record's own label, marked "from base" or "overrides base" (Inherit.label())."""
        src = rec.source  # type: ignore[attr-defined]
        if getattr(rec, "scope", None) is not None:  # an Owner
            o: Owner = rec  # type: ignore[assignment]
            key = str(o.creature.get("id") or "") if o.scope == "creature" else None
            return FO.note(o.label, src, key) if o.scope != "common" or src.origin else o.label
        if getattr(rec, "obj", None) is not None:  # an ObjectDoc
            return FO.note(rec.label, src, rec.name)  # type: ignore[attr-defined]
        return FO.note(rec.label, src)  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ the tree

    def nodes(self) -> tuple[K.TreeNode, ...]:
        """The top nodes, in the editor's order."""
        self.seen = {}
        build: dict[str, Callable[[], list[K.TreeNode]]] = {
            "common": lambda: [self.owner(o) for o in self.model.owners if o.scope == "common"],
            "creature": self.creatures,
            "sheet": lambda: self.folder_children("fighter", ""),
            "object": self.objects,
        }
        out = []
        for key, label in GROUPS:
            kids = build[key]() if key in build else self.folder_children(key, "")
            out.append(self.node(group_id(key), label, kids))
        return tuple(out)

    def owner(self, o: Owner) -> K.TreeNode:
        """An owner's node: a node per category holding its actions (a placeholder for a character with none)."""
        oid = owner_id(o)
        groups: dict[str, list[dict]] = {}
        for a in sorted_actions(o.actions):
            groups.setdefault(str(a.get("category") or "?"), []).append(a)
        kids = []
        if not groups and o.scope != "common":
            kids.append(self.node(f"noactions:{o.key}", NO_ACTIONS, leaf=True))
        for cat in sorted(groups):
            leaves = [self.action_leaf(o, a) for a in groups[cat]]
            kids.append(self.node(f"category:{o.key}:{cat}", f"{cat} [dim]({len(groups[cat])})[/dim]", leaves))
        return self.node(oid, self.record_label(o), kids)

    def action_leaf(self, o: Owner, a: dict) -> K.TreeNode:
        """An action's leaf (Inherit.action_label())."""
        aid = str(a.get("id") or "?")
        return self.node(f"action:{o.key}:{aid}", FO.note(aid, o.source, aid), leaf=True)

    def creatures(self) -> list[K.TreeNode]:
        """The Creatures group: a node per creatures file (in the order they come), its templates inside."""
        files: dict[str, list[Owner]] = {}
        for o in self.model.owners:
            if o.scope == "creature":
                files.setdefault(str(o.source.path), []).append(o)
        return [
            self.node(f"file:creature:{path}", owners[0].source.rel, [self.owner(o) for o in owners])
            for path, owners in files.items()
        ]

    def objects(self) -> list[K.TreeNode]:
        """The Objects group: a leaf per object in file order, under a node per file when there are several."""
        sources = self.model.object_sources
        many = len(sources) > 1
        out: list[K.TreeNode] = []
        for s in sources:
            leaves = [self.object_leaf(d) for d in self.model.objects if d.source is s]
            if many:
                label = f"{s.rel} [dim]· from {s.origin}[/dim]" if s.origin else s.rel
                out.append(self.node(f"file:object:{s.path}", label, leaves))
            else:
                out.extend(leaves)
        return out

    def object_leaf(self, d: ObjectDoc) -> K.TreeNode:
        """An object's leaf."""
        return self.node(f"object:{d.source.path}:{d.name}", self.record_label(d), leaf=True)

    def records(self, kind: str) -> list:
        """The live records of a one-file kind (the scenarios by name, a new one too)."""
        if kind == "fighter":
            return self.model.sheet_owners()
        recs = list(getattr(self.model, FO.RECORD_LISTS[kind]))
        return sorted(recs, key=scenario_order) if kind == "scenario" else recs

    def root(self, kind: str) -> object:
        """The kind's folder (None: the editor has none)."""
        return getattr(self.model, FO.ROOT_ATTR[kind], None)

    def folder_children(self, kind: str, rel: str) -> list[K.TreeNode]:
        """What folder `rel` of `kind` holds: its subfolders (by name, any case), then its records."""
        kind = {"sheet": "fighter"}.get(kind, kind)
        dirs = self.dirs.get(kind, set())
        subs = sorted((d for d in dirs if FO.parent_rel(d) == rel), key=FO.folder_order)
        out = [self.folder(kind, d) for d in subs]
        root = self.root(kind)
        for rec in self.records(kind):
            if self.placed_in(kind, root, rec) == rel:
                out.append(self.owner(rec) if kind == "fighter" else self.doc_leaf(kind, rec))
        return out

    def placed_in(self, kind: str, root: object, rec: object) -> str:
        """The folder a record's node is under: its own when the editor holds that folder, else the root."""
        rel = FO.rel_dir(root, rec)  # type: ignore[arg-type]
        return rel if rel in self.dirs.get(kind, set()) else ""

    def folder(self, kind: str, rel: str) -> K.TreeNode:
        """A folder's node: its name and how many records it holds (its subfolders' too)."""
        root = self.root(kind)
        count = sum(1 for r in self.records(kind) if FO.under(FO.rel_dir(root, r), rel))  # type: ignore[arg-type]
        kids = self.folder_children(kind, rel)
        return self.node(folder_id(kind, rel), f"{rel.rpartition('/')[2]} ({count})", kids)

    def doc_leaf(self, kind: str, rec: object) -> K.TreeNode:
        """A one-file record's leaf (a map, a scenario, ...)."""
        return self.node(doc_id(kind, rec), self.record_label(rec), leaf=True)


def tree_nodes(
    model: EditorModel, dirs: dict[str, set[str]], expanded: set[str], marks: Iterable[object] = ()
) -> tuple[K.TreeNode, ...]:
    """The editor's tree of `model` (see the module's docstring)."""
    return TreeBuilder(model, dirs=dirs, expanded=expanded, marks=marks).nodes()
