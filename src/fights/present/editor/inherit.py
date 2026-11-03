"""The editor in a setting (editor.py): inherited records marked, saved as overrides, deleted as hides.

The editor's roots are the active setting's layers (settings.Layers); its loaders (editor/docs.py) give each file the
ancestor setting it comes from (`Source.origin`). An inherited record is shown dimmed "from base"; an own one that
replaces an inherited one says "overrides base". `Inherit` (the Textual editor's `app.inherit`, the editor
presenter's own) turns what ctrl+s would write into an inherited file into the active setting's own folder instead:

- an inherited one-file record (a sheet, a map, ...) is written to the same relative path in the own folder;
- an inherited common file is never written: its changed or new entries go into the own pool file of that kind
  (`actions.json`, `objects.json`, `creatures.json`, made when missing), its deleted entries into `hide`;
- a deleted inherited one-file record is hidden instead of removed;
- dropping an own entry that overrode an inherited one brings the inherited one back.

It works on the editor's records (an `EditorModel`, or the Textual editor, which reads its model's attributes); a
tree drawn from widgets is told what changed through the editor's `tree_pane` (`fill_owner()`, `add_owner_node()`,
`drop_owner_node()`, `fill_objects()`), which an editor whose tree is computed from the model doesn't have.
"""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from rich.markup import escape

from fights.engine import paths
from fights.engine import settings as SET
from fights.engine.steps.migrate import migrate_action, migrate_sheet
from fights.present.editor.folders import note  # re-exported
from fights.present.editor.docs import ObjectDoc, Owner, Source, write_atomic

if TYPE_CHECKING:
    from fights.present.editor.model import EditorModel

POOL_KEY = {"common": "actions", "creatures": "creatures", "objects": "objects"}  # a pool Source's kind -> its list
POOL_FILE = {"common": "actions.json", "creatures": "creatures.json", "objects": "objects.json"}  # the own pool file
HIDE_KIND = {  # a Source's kind -> the kind `hide` names it by
    "common": "actions",
    "creatures": "creatures",
    "objects": "objects",
    "sheet": "fighters",
    "map": "maps",
    "scenario": "scenarios",
    "tournament": "tournaments",
    "campaign": "campaigns",
    "world": "worlds",
    "tileset": "tiles",
}
POOL_ROOT = {"common": "common_root", "creatures": "creatures_root", "objects": "objects_root"}  # the app's roots
ROOTS = (  # the app's roots and the module constant each defaults to (refresh() points them at new layers)
    ("common_root", "fights.engine.resolve", "COMMON_PATH"),
    ("creatures_root", "fights.engine.resolve", "COMMON_CREATURES_PATH"),
    ("objects_root", "fights.engine.resolve", "COMMON_OBJECTS_PATH"),
    ("fighters_root", "fights.engine.resolve", "FIGHTERS_PATH"),
    ("maps_root", "fights.engine.resolve", "MAPS_PATH"),
    ("scenarios_root", "fights.engine.resolve", "SCENARIOS_PATH"),
    ("tournaments_root", "fights.engine.resolve", "TOURNAMENTS_PATH"),
    ("campaigns_root", "fights.engine.resolve", "CAMPAIGNS_PATH"),
    ("worlds_root", "fights.engine.resolve", "WORLDS_PATH"),
    ("tilesets_root", "fights.engine.tilesets", "TILES_PATH"),
)


def normal(kind: str, entry: object) -> object:
    """A pool entry as the editor holds it after loading (migrated, a creature's actions list made), to compare."""
    if not isinstance(entry, dict):
        return entry
    e = copy.deepcopy(entry)
    if kind == "common":
        return migrate_action(e)
    if kind == "creatures":
        e.setdefault("actions", [])
        e["actions"] = [migrate_action(a) if isinstance(a, dict) else a for a in e["actions"]]
        migrate_sheet(e)
    return e


class Inherit:
    """The active setting's side of the editor (`app.inherit`)."""

    def __init__(self, editor: EditorModel) -> None:
        """No hide written yet (`editor`: the model, or an editor reading its model's attributes)."""
        self.editor = editor
        self.hid = False  # a hide was written by this save: the setting is read again after it

    @property
    def tree(self) -> object | None:
        """The editor's tree of widgets to tell (None: its tree is computed from the records)."""
        return getattr(self.editor, "tree_pane", None)

    def tree_call(self, name: str, *args: object) -> None:
        """Tell the tree of widgets what changed (`name`: one of its methods), when there is one."""
        if (tree := self.tree) is not None:
            getattr(tree, name)(*args)

    # ------------------------------------------------------------------ labels
    def label(self, rec: object) -> str:
        """A record node's label after its own: an owner, an object or a one-file record."""
        if isinstance(rec, Owner):
            key = str(rec.creature.get("id") or "") if rec.scope == "creature" else None
            return note(rec.label, rec.source, key) if rec.scope != "common" or rec.source.origin else rec.label
        if isinstance(rec, ObjectDoc):
            return note(rec.label, rec.source, rec.name)
        return note(rec.label, rec.source)

    def action_label(self, o: Owner, a: dict) -> str:
        """An action's leaf in the tree."""
        aid = str(a.get("id") or "?")
        return note(aid, o.source, aid)

    # ------------------------------------------------------------------ delete
    def open_inherited(self) -> str | None:
        """The name of the open record when it is inherited (Delete hides it), else None."""
        ed = self.editor
        if ed.mode == "action" and ed.action is not None and ed.owner is not None:
            return str(ed.action.get("id")) if ed.owner.source.origin else None
        if ed.mode in ("sheet", "creature") and ed.owner is not None:
            return ed.owner.label if ed.owner.source.origin else None
        attr = {"object": "object", "tileset": "tileset_doc"}.get(ed.mode, ed.mode)
        rec = getattr(ed, attr, None)
        src = getattr(rec, "source", None)
        return getattr(rec, "label", None) if isinstance(src, Source) and src.origin else None

    # ------------------------------------------------------------------ save
    def before_save(self) -> None:
        """ctrl+s, before anything is written: inherited files' changes turned into the own folder's and hides."""
        self.hid = False
        ed = self.editor
        for src in ed.entry_sources():
            if src.origin is not None and src.dirty:
                self.split_pool(src)
        for src in [*(o.source for o in ed.owners if o.scope == "sheet"), *(d.source for d in ed.file_docs())]:
            if src.origin is not None and src.dirty and src.own is not None:
                src.overrides, src.origin, src.path = src.origin, None, src.own

    def remove_inherited(self, src: Source) -> bool:
        """A deleted one-file record: an inherited one is hidden (True), its file left as it is."""
        if src.origin is None:
            return False
        self.hide(HIDE_KIND[src.kind], src.path.stem)
        return True

    def split_pool(self, src: Source) -> None:
        """An inherited pool file the user changed: changed and new entries to the own file, deleted ones hidden."""
        key, kind = POOL_KEY[src.kind], HIDE_KIND[src.kind]
        try:
            disk = json.loads(src.path.read_text(encoding="utf-8")).get(key, [])
        except OSError, ValueError, AttributeError:
            disk = []
        on_disk = {k: e for e in disk if (k := SET.entry_key(kind, e)) is not None}
        current = src.data.get(key, [])
        keys = {SET.entry_key(kind, e) for e in current}
        moved = [
            e
            for e in current
            if (k := SET.entry_key(kind, e)) is None or k not in on_disk or normal(src.kind, on_disk[k]) != e
        ]
        for e in moved:
            k = SET.entry_key(kind, e)
            current[:] = [x for x in current if x is not e]
            if k in on_disk:
                src.shadowed[k] = on_disk[k]
            self.to_own(src, e, k)
        for k, entry in on_disk.items():
            if k not in keys and k not in src.shadowed:
                self.hide(kind, k)
                src.shadowed[k] = entry
        src.dirty = False
        if src.kind == "common":
            o = next((o for o in self.editor.owners if o.source is src), None)
            if o is not None and "owner" in o.nodes:
                self.tree_call("fill_owner", o)

    def own_source(self, src: Source) -> Source:
        """The own pool file of `src`'s kind (POOL_FILE in the own folder), made in memory when missing."""
        ed = self.editor
        root = getattr(ed, POOL_ROOT[src.kind])
        own_dir = root.own if isinstance(root, SET.Layers) else Path(root)
        path = own_dir / POOL_FILE[src.kind]
        for s in ed.entry_sources():
            if s.kind == src.kind and s.origin is None and s.path == path:
                return s
        new = Source(
            src.kind, path, {POOL_KEY[src.kind]: []}, src.indent, src.newline, src.trailing, rel=POOL_FILE[src.kind]
        )
        if src.kind == "common":
            o = Owner(new, new.data["actions"], "common", new.rel)
            ed.owners.append(o)
            self.tree_call("add_owner_node", o)
        elif src.kind == "objects":
            ed.object_sources.append(new)
        return new

    def to_own(self, src: Source, entry: dict, k: str | None) -> None:
        """One entry of an inherited pool file moved into the own file (replacing one of its key there)."""
        ed = self.editor
        own = self.own_source(src)
        key = POOL_KEY[src.kind]
        own.data[key].append(entry)
        own.dirty = True
        if k is not None and k in src.shadowed:
            own.entry_overrides[k] = src.origin
        if src.kind == "common":
            o = next(o for o in ed.owners if o.source is own)
            if ed.action is entry:
                ed.owner = o
            self.tree_call("fill_owner", o)
        elif src.kind == "creatures":
            o = next((o for o in ed.owners if o.creature is entry), None)
            if o is not None:
                self.tree_call("drop_owner_node", o)
                o.source = own
                self.tree_call("add_owner_node", o)
        else:
            for d in ed.objects:
                if d.obj is entry:
                    d.source = own
            self.tree_call("fill_objects")

    def after_save(self) -> None:
        """After ctrl+s: own entries that overrode an inherited one and are gone bring it back; hides take effect."""
        for own in self.editor.entry_sources():
            if own.origin is not None or not own.entry_overrides:
                continue
            kind = HIDE_KIND[own.kind]
            present = {SET.entry_key(kind, e) for e in own.data.get(POOL_KEY[own.kind], [])}
            for k in [k for k in own.entry_overrides if k not in present]:
                del own.entry_overrides[k]
                self.bring_back(own.kind, k)
        if self.hid:
            self.refresh()

    def bring_back(self, kind: str, k: str) -> None:
        """The inherited entry `k` an own one replaced, shown again."""
        ed = self.editor
        src = next((s for s in ed.entry_sources() if s.kind == kind and s.origin is not None and k in s.shadowed), None)
        if src is None or k in SET.hides_of(SET.active() or _none(), HIDE_KIND[kind]):
            return
        entry = normal(kind, src.shadowed.pop(k))
        src.data[POOL_KEY[kind]].append(entry)
        if kind == "common":
            o = next(o for o in ed.owners if o.source is src)
            self.tree_call("fill_owner", o)
        elif kind == "creatures":
            o = Owner(src, entry.setdefault("actions", []), "creature", entry.get("name", entry.get("id", "?")), entry)
            o.orig_name = o.label
            ed.owners.append(o)
            self.tree_call("add_owner_node", o)
        else:
            ed.objects.append(ObjectDoc(src, entry))
            self.tree_call("fill_objects")

    # ------------------------------------------------------------------ hide
    def hide(self, kind: str, key: str) -> None:
        """Add `<kind>/<key>` to the active setting's `hide` (its file's indent and newline kept)."""
        active = SET.active()
        if active is None or not SET.is_tree():
            return
        path = active.folder / paths.SETTING_FILE
        raw = path.read_bytes().decode("utf-8")
        data = json.loads(raw)
        entry = f"{kind}/{key}"
        hides = data.setdefault("hide", [])
        if entry in hides:
            return
        hides.append(entry)
        m = re.match(r"\{\r?\n( +)", raw)
        text = json.dumps(data, indent=len(m.group(1)) if m else 2, ensure_ascii=False)
        text += "\n" if raw.endswith("\n") else ""
        write_atomic(path, text.replace("\n", "\r\n" if "\r\n" in raw else "\n"))
        self.hid = True

    def refresh(self) -> None:
        """The active setting read again (a hide was written): the constants, the app's roots and its library."""
        from fights.engine import resolve as R  # noqa: PLC0415  the module's constants as they are now

        active = SET.active()
        if active is None:
            return
        known = SET.read_settings()
        old = {attr: getattr(self.editor, attr, None) for attr, _, _ in ROOTS}
        SET.activate(known.get(active.id, active), known)
        for attr, module, const in ROOTS:
            if isinstance(old[attr], SET.Layers):
                setattr(self.editor, attr, getattr(sys.modules[module], const))
        R.use_library(R.library(self.editor.common_root, self.editor.objects_root, self.editor.creatures_root))


def _none() -> SET.Setting:
    """A setting that hides nothing (no setting is active)."""
    return SET.Setting(SET.DEFAULT_ID, "", Path())
