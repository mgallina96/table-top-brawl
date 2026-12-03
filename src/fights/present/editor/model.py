"""The editor's records and its open record, as data: what `EditorApp` held, with the operations that don't draw.

`EditorModel` loads every kind of record the editor edits (the map-side kinds raw, as the forms load them, so links,
uses and the folders work on them), and holds the open record (`mode` and the record of that kind), the trash, the
generation counter `gen` that drops a stale worker's result, the caches and the matchup keys. Its operations are the
lint, the unsaved files, the blocking errors (every kind's lint on the model: the scenarios', tournaments',
campaigns' and worlds' from `fights.present.editor`'s module of that kind), the scenarios naming a record and the
words a confirmation says about them, and what New, Copy and Delete act on. Nothing in it draws: the Textual editor
keeps it as `app.model` and reads its attributes through properties.
"""

from __future__ import annotations

import copy
import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import balance as B
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import settings as SET
from fights.engine import tilesets as T
from fights.present.editor import layers as LY
from fights.present.editor import maps as MP
from fights.present.editor.docs import (
    load_campaigns,
    load_maps,
    load_objects,
    load_owners,
    load_scenarios,
    load_tilesets,
    load_tournaments,
    load_worlds,
    whole_file,
    write_atomic,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from fights.present.editor.docs import (
        CampaignDoc,
        MapDoc,
        ObjectDoc,
        Owner,
        ScenarioDoc,
        Source,
        TilesetDoc,
        TournamentDoc,
        WorldDoc,
    )

ERRORS_SHOWN = 3  # blocking errors a refused save lists
MODE_KIND = {
    "action": "action",
    "sheet": "fighter",
    "creature": "creature",
    "object": "object",
    "map": "map",
    "scenario": "scenario",
    "tournament": "tournament",
    "campaign": "campaign",
    "world": "world",
    "tileset": "tileset",
}  # the open form -> what New / Copy / Delete act on
DOC_LISTS = ("maps", "scenarios", "tournaments", "campaigns", "worlds", "tilesets")  # the whole-file kinds' lists
LINTED = ("objects", "tilesets", *DOC_LISTS[:-1])  # the lists whose unsaved records' lint blocks a save
MATCHUP_BASES = range(2, 10)  # the every-stat-N baselines the matchup offers


def _resolve_in(
    doc: ScenarioDoc,
    raw: object,
    bases: Callable[[], list[Path] | tuple],
    at: Callable[[Path], object],
    *,
    own: bool = True,
    search: Path | None = None,
) -> object:
    """What `at` finds at the path `raw` names in scenario `doc` (R.resolve_scenario_path()'s order), or None.

    The scenario's folder first when `own`, then `bases()`.
    """
    if not isinstance(raw, str) or not raw:
        return None
    folder = doc.source.path.resolve().parent if own else None
    p = R.resolve_scenario_path(raw, folder, bases(), exists=lambda q: at(q) is not None, search=search)
    return None if p is None else at(p)


def _at(src: Source, key: Path) -> bool:
    """Whether a record's file is `key` (resolved), or was until a move that ctrl+s hasn't made yet."""
    return src.path.resolve() == key or (src.moved_from is not None and src.moved_from.resolve() == key)


@dataclass
class SaveHooks:
    """What a save asks of the editor around the model: the setting's side, the folders' moves, a map file read anew.

    `inherit`: before_save(), after_save(), remove_inherited(source) (fights.ui.editor.inherit.Inherit);
    `folders`: before_save(saved), after_save(saved) (Folders); `forget_map`: a saved or removed map file's path.
    """

    inherit: object | None = None
    folders: object | None = None
    forget_map: Callable[[Path], None] | None = None


def root_of(folder: str | Path) -> Path:
    """A folder the editor edits: a setting's layers as they are, anything else as a path."""
    return folder if isinstance(folder, SET.Layers) else Path(folder)


class EditorModel:
    """The editor's records, the open one and the state around it (see the module's docstring)."""

    def __init__(
        self,
        common: Path,
        creatures: Path,
        fighters: Path | None,
        mirror: Path | None,
        maps: Path | None,
        *,
        scenarios: Path | None,
        objects: Path,
        tilesets: Path,
        logs: Path | None,
        tournaments: Path | None,
        campaigns: Path | None,
        worlds: Path | None,
    ) -> None:
        """Load every record of the folders given (None: that kind isn't edited)."""
        self.objects_root = root_of(objects)
        self.tilesets_root = root_of(tilesets)
        self.logs_root = None if logs is None else Path(logs)  # saved fights, read only (a deleted map's users)
        self.objects, self.object_sources, self.skipped_objects = load_objects(self.objects_root)
        self.tilesets, self.skipped_tilesets = load_tilesets(self.tilesets_root)
        self.maps_root = None if maps is None else root_of(maps)
        self.maps, self.skipped_maps = load_maps(self.maps_root)
        self.scenarios_root = None if scenarios is None else root_of(scenarios)
        self.scenarios, self.skipped_scenarios = load_scenarios(self.scenarios_root)
        self.tournaments_root = None if tournaments is None else root_of(tournaments)
        self.tournaments, self.skipped_tournaments = load_tournaments(self.tournaments_root)
        self.campaigns_root = None if campaigns is None else root_of(campaigns)
        self.campaigns, self.skipped_campaigns = load_campaigns(self.campaigns_root)
        self.worlds_root = None if worlds is None else root_of(worlds)
        self.worlds, self.skipped_worlds = load_worlds(self.worlds_root)
        self.common_root, self.creatures_root = root_of(common), root_of(creatures)
        self.fighters_root = None if fighters is None else root_of(fighters)
        if not SET.mirrors():  # only the base setting's common files are the skill's (settings.mirrors())
            mirror = None
        self.mirror = mirror if mirror and Path(mirror).is_dir() else None
        objects_mirror = Path(mirror).parent / "common_objects" if mirror else None  # the actions mirror's sibling
        self.objects_mirror = objects_mirror if objects_mirror is not None and objects_mirror.is_dir() else None
        self.owners: list[Owner] = load_owners(self.common_root, self.creatures_root, fighters)
        self.reset_open()
        self.trash: list = []  # deleted records, still on disk until ctrl+s (Owner, ObjectDoc, MapDoc, ...)
        self.extra_creature_sources: list = []  # creatures files no template the editor holds is in (New uses them)
        self.matchup_keys: dict[str, Owner] = {}  # matchup key -> Owner (matchup_options())
        self.rating_cache: dict = {}
        self.last_rating: dict | None = None
        self.peer_cache: dict = {}
        self.last_stats: dict | None = None
        self.gen = 0  # the figures' generation: results of an older edit are dropped
        self.open_at: str | None = None  # --open world:NAME[/ID]: shown once the editor is up
        self.folders: object | None = None  # the folders and marks (its unsaved() joins the model's)
        self.lint_hooks: dict[str, Callable[[object], tuple[list, list]]] = {}  # list name -> its lint (objects)
        self.saving = SaveHooks()  # what save() asks of the editor around it
        self.tiles: str | None = None  # --tiles NAME|PATH: what the map side draws with (None: by the theme)
        self.theme_tiles = "dark"  # what --tiles defaults to: dark, or light on a light theme (the host says)
        self._tileset: dict | None = None  # the drawing tileset, as refresh_tileset() last made it

    def reset_open(self) -> None:
        """Nothing open: the action form shown empty, nothing to put a new record next to."""
        self.mode = "action"  # what the middle panel edits: action | sheet | creature | object | map | ...
        self.owner: Owner | None = None  # whose action or character is open
        self.action: dict | None = None
        self.char: dict | None = None  # the sheet or creature template open
        self.object: ObjectDoc | None = None
        self.map: MapDoc | None = None
        self.scenario: ScenarioDoc | None = None
        self.tournament: TournamentDoc | None = None
        self.campaign: CampaignDoc | None = None
        self.world: WorldDoc | None = None
        self.tileset_doc: TilesetDoc | None = None
        self.tile_sel: str | None = None  # the tile the tileset form shows
        self.entry: tuple | None = None  # the scenario's selected entry
        self.new_owner: Owner | None = None  # where New puts an action: the file/creature/fighter last highlighted
        self.new_category: str | None = None  # ... and its category, when a category node was highlighted
        self.new_kind: str | None = None  # the kind of the node last highlighted: what New makes
        self.stash: dict[str, object] = {}  # sections switched off, kept to switch back on

    # ------------------------------------------------------------------ the records by kind

    def file_docs(self) -> list:
        """Every live record that is a whole file of its own: maps, scenarios, tournaments, campaigns, tilesets."""
        return [d for name in DOC_LISTS for d in getattr(self, name)]

    def sheet_owners(self) -> list[Owner]:
        """Every fighter sheet the editor holds."""
        return [o for o in self.owners if o.scope == "sheet"]

    def creature_owners(self) -> list[Owner]:
        """Every creature template the editor holds, by owner."""
        return [o for o in self.owners if o.scope == "creature"]

    def common_actions(self) -> list:
        """Every common action the editor holds (unsaved edits too)."""
        return [a for o in self.owners if o.scope == "common" for a in o.actions]

    def object_templates(self) -> list:
        """The common objects as the editor holds them (unsaved edits too: the holding field, the lint use them)."""
        return [d.obj for d in self.objects]

    def json_view(self) -> dict | None:
        """What the JSON tab shows: the open record (a character without its actions, fight state or file keys)."""
        if self.mode == "action":
            return self.action
        if self.mode in ("map", "scenario", "tournament", "campaign", "world"):
            return getattr(self, self.mode).data
        if self.mode == "object":
            return self.object.obj
        if self.mode == "tileset":
            return self.tileset_doc.data
        return {k: v for k, v in self.char.items() if k not in ("actions", "current_status", "_path", "_id")}

    def target_kind(self, *, tile_focus: bool = False) -> str:
        """What New, Copy and Delete act on: the kind of the node last highlighted, else of the open form.

        `tile_focus`: the tileset form's tile list has the focus (a tile, then).
        """
        if self.mode == "tileset" and tile_focus:
            return "tile"
        return self.new_kind or MODE_KIND.get(self.mode, "action")

    # ------------------------------------------------------------------ unsaved files

    def entry_sources(self) -> list[Source]:
        """Every file of records kept in a list (common actions, creatures, objects), deleted entries' too, once."""
        srcs = [o.source for o in self.owners if o.scope != "sheet"] + [d.source for d in self.objects]
        srcs += self.object_sources
        srcs += [r.source for r in self.trash if not whole_file(r)]
        return list({id(s): s for s in srcs}.values())

    def pending_deletes(self) -> list:
        """The deleted records whose own file ctrl+s removes (never written ones aside)."""
        return [r for r in self.trash if whole_file(r) and not r.new]

    def unsaved(self) -> set[str]:
        """The relative paths of every file ctrl+s would write or remove."""
        out = {s.rel for s in self.entry_sources() if s.dirty}
        out |= {o.source.rel for o in self.owners if o.scope == "sheet" and o.source.dirty}
        out |= {d.source.rel for d in self.file_docs() if d.source.dirty}
        if self.folders is not None:
            out |= self.folders.unsaved()  # type: ignore[attr-defined]  # moved files, folders made or removed
        return out | {r.source.rel for r in self.pending_deletes()}

    # ------------------------------------------------------------------ saving

    def save(self) -> list[str]:
        """Write every changed file and remove the deleted ones (the caller checked blocking_errors()).

        The relative paths written or removed, in order (a removed one says so).
        """
        hooks = self.saving
        inherit, folders = hooks.inherit, hooks.folders
        if inherit is not None:
            inherit.before_save()  # type: ignore[attr-defined]  # inherited records' changes: the own folder, or hide
        saved: list[str] = []
        for r in self.pending_deletes():
            self.remove_file(r)
            saved.append(f"{r.source.rel} (deleted)")
        sources = [*self.entry_sources(), *(o.source for o in self.owners if o.scope == "sheet")]
        self.trash.clear()
        if folders is not None:
            folders.before_save(saved)  # type: ignore[attr-defined]  # new folders, links rewritten, moved copied
        for src in sources:
            if not src.dirty:
                continue
            self.save_source(src)
            src.dirty = False
            saved.append(src.rel)
        for o in self.owners:
            o.new = False
        self.save_docs(saved)
        if folders is not None:
            folders.after_save(saved)  # type: ignore[attr-defined]  # moved files' old copies, emptied folders go
        if inherit is not None:
            inherit.after_save()  # type: ignore[attr-defined]  # dropped overrides come back; hides take effect
        return saved

    def save_docs(self, saved: list[str]) -> None:
        """save(): the unsaved maps, scenarios, tournaments, campaigns, worlds and tilesets written, into `saved`."""
        for d in self.maps:
            if d.source.dirty:
                LY.prune_ceiling(d.data)  # no ceiling light left: no `ceiling` (ceiling-lights)
                self.save_source(d.source)
                d.source.dirty, d.new = False, False
                saved.append(d.source.rel)
        for d in [*self.scenarios, *self.tournaments, *self.campaigns, *self.worlds, *self.tilesets]:
            if d.source.dirty:
                self.save_source(d.source)
                d.source.dirty, d.new, d.saved = False, False, copy.deepcopy(d.data)
                saved.append(d.source.rel)

    def save_source(self, src: Source) -> None:
        """Write `src` to its file (and to the mirror for a common actions or objects file)."""
        data = self.sheet_to_save(src) if src.kind == "sheet" else src.data
        text = src.text(data)
        write_atomic(src.path, text)
        if src.kind == "common" and self.mirror:
            write_atomic(Path(self.mirror) / src.rel, text)
        if src.kind == "objects" and self.objects_mirror:
            write_atomic(Path(self.objects_mirror) / src.rel, text)
        if src.kind == "map" and self.saving.forget_map is not None:  # the next load_map() reads the new file
            self.saving.forget_map(src.path)
        if src.kind == "tileset":  # the engine and the map drawing load the saved file from now on
            T.forget(src.path)

    def sheet_to_save(self, src: Source) -> dict:
        """A sheet as the editor holds it (a definition only; a leftover `current_status` written back as loaded)."""
        o = next(x for x in self.owners if x.source is src)
        data = {k: v for k, v in src.data.items() if k not in ("_path", "_id")}
        o.orig_name = data.get("name", o.orig_name)
        return data

    def remove_file(self, r: object) -> None:
        """A deleted sheet's, map's, scenario's or tileset's file removed (an inherited one hidden instead)."""
        src = r.source  # type: ignore[attr-defined]
        inherit = self.saving.inherit
        if inherit is not None and inherit.remove_inherited(src):  # type: ignore[attr-defined]
            return
        src.path.unlink(missing_ok=True)
        if src.moved_from is not None:  # moved, then deleted: the file is still where it was
            src.moved_from.unlink(missing_ok=True)
        if src.kind == "map" and self.saving.forget_map is not None:
            self.saving.forget_map(src.path)
        if src.kind == "tileset":
            T.forget(src.path)

    # ------------------------------------------------------------------ lint

    def known_tags(self) -> set[str]:
        """Every tag a fighter or creature carries (in memory, unsaved edits included)."""
        out: set[str] = set()
        for o in self.owners:
            rec = o.record()
            if rec is not None and isinstance(rec.get("tags"), list):
                out |= {t for t in rec["tags"] if isinstance(t, str)}
        return out

    def map_feature_tags(self) -> set[str] | None:
        """Every feature tag of the maps the editor holds, saved or not (None without a maps folder)."""
        if self.maps_root is None:
            return None
        out: set[str] = set()
        for d in self.maps:
            legend = d.data.get("legend")
            for e in legend.values() if isinstance(legend, dict) else ():
                tags = e.get("tags") if isinstance(e, dict) else None
                out |= {t for t in tags if isinstance(t, str)} if isinstance(tags, list) else set()
        return out

    def problems(self, o: Owner, a: dict) -> tuple[list, list]:
        """An action's lint: (errors, warnings)."""
        common = self.common_actions()
        siblings = common if o.scope == "common" else o.actions
        kind = R.creature_type(o.creature if o.creature is not None else o.source.data)
        return B.lint(
            a,
            [s for s in siblings if s is not a],
            common,
            o.scope,
            kind,
            known_tags=self.known_tags(),
            features=self.map_feature_tags(),
        )

    def char_problems(self, o: Owner) -> tuple[list, list]:
        """A character's lint: (errors, warnings) of its sheet or creature template."""
        c = o.record()
        if c is None:  # a common file: no character to check
            return [], []
        if o.scope == "sheet":
            names = {x.record().get("name") for x in self.owners if x.scope == "sheet" and x is not o}
            errors, warnings = B.lint_sheet(c, names)
            if c.get("name") != o.orig_name:
                warnings.append(
                    f"renamed: a saved fight (fight.state) knows them as {o.orig_name!r} and won't find their status"
                )
        else:
            rest = {x.creature.get("id"): x.creature for x in self.owners if x.scope == "creature" and x is not o}
            errors, warnings = B.lint_creature(c, set(rest), rest)
        bad = [a.get("id") for a in o.actions if self.problems(o, a)[0]]
        if bad:
            errors.append(f"actions with errors: {', '.join(map(str, bad))}")
        return errors, warnings

    def owner_errors(self) -> list[str]:
        """The blocking errors of the unsaved sheets, creature files and common files, and their actions."""
        out = []
        for o in self.owners:
            if not o.source.dirty:
                continue
            if o.scope != "common":
                errors, _ = self.char_problems(o)
                out += [f"{o.label}: {e}" for e in errors if not e.startswith("actions with errors")]
            for a in o.actions:
                errors, _ = self.problems(o, a)
                out += [f"{o.label}.{a.get('id')}: {e}" for e in errors]
        return out

    # ------------------------------------------------------------------ the map side's drawing and lint

    def drawing_doc(self) -> TilesetDoc | None:
        """The editor's record of the tileset the map side draws with (--tiles, else by the theme), if it holds it.

        By its `name` (or file stem) for a name (`dark`), by path for a file.
        """
        name = self.tiles or self.theme_tiles
        p = Path(name)
        if p.suffix == ".json" or p.exists():
            key = p.resolve()
            return next((d for d in self.tilesets if d.source.path.resolve() == key), None)
        return next((d for d in self.tilesets if name in (d.name, d.source.path.stem)), None)

    def drawing_tileset(self) -> dict:
        """The tileset the map side draws with (made once, and again by refresh_tileset())."""
        if self._tileset is None:
            self.refresh_tileset()
        return self._tileset  # type: ignore[return-value]

    def refresh_tileset(self) -> bool:
        """The drawing tileset made again: the editor's record when it is valid (unsaved edits show), else the file.

        Returns whether it changed.
        """
        doc = self.drawing_doc()
        ts = MP.live(doc.data) if doc is not None else None
        if ts is None:
            ts = T.load_tileset(self.tiles or self.theme_tiles)
        old = self._tileset

        def strip(t: dict) -> dict:
            return {k: v for k, v in t.items() if k != "_memo"}

        if old is not None and strip(ts) == strip(old):
            return False
        self._tileset = ts
        return True

    def map_problems(self, doc: MapDoc) -> tuple[list, list]:
        """balance.lint_map() with the other maps' names and every action the editor holds (unsaved ones too)."""
        others = [d.data.get("name") for d in self.maps if d is not doc]
        actions = [a for o in self.owners for a in o.actions]
        return B.lint_map(doc.data, others, actions, tileset=self.drawing_tileset())

    def tileset_problems(self, doc: TilesetDoc) -> tuple[list, list]:
        """balance.lint_tileset() against the other tilesets the editor holds, ascii aside (it has its own few)."""
        if doc.name == MP.ASCII:
            return B.lint_tileset(doc.data, [])
        return B.lint_tileset(doc.data, [d.data for d in self.tilesets if d is not doc and d.name != MP.ASCII])

    def blocking_errors(self) -> list[str]:
        """Every error that blocks ctrl+s, by record (each kind's lint; the objects' through `lint_hooks`)."""
        from fights.present.editor import campaigns as CPM  # noqa: PLC0415  they import the model's module
        from fights.present.editor import scenarios as SCM  # noqa: PLC0415
        from fights.present.editor import tournaments as TNM  # noqa: PLC0415
        from fights.present.editor import worlds as WDM  # noqa: PLC0415

        out = self.owner_errors()
        own = {
            "maps": self.map_problems,
            "tilesets": self.tileset_problems,
            "scenarios": lambda d: SCM.scenario_problems(self, d),
            "tournaments": lambda d: TNM.tournament_problems(self, d),
            "campaigns": lambda d: CPM.campaign_problems(self, d),
            "worlds": lambda d: WDM.world_problems(self, d),
        }
        for name in LINTED:
            lint = own.get(name) or self.lint_hooks.get(name)
            if lint is None:
                continue
            for d in getattr(self, name):
                if d.source.dirty:
                    out += [f"{d.label}: {e}" for e in lint(d)[0]]
        return out

    # ------------------------------------------------------------------ uses

    def scenarios_naming(self, test: Callable[[ScenarioDoc, dict], bool]) -> list[str]:
        """The names of the scenarios with a preset or a wave fighter for which `test(doc, entry)`."""
        out = []
        for doc in self.scenarios:
            waves = doc.data.get("waves") if isinstance(doc.data.get("waves"), list) else []
            entries = doc.entries("fighters") + [
                f for w in waves if isinstance(w, dict) for f in (w.get("fighters") or []) if isinstance(f, dict)
            ]
            if any(test(doc, e) for e in entries):
                out.append(doc.name)
        return out

    def scenario_sheet_bases(self) -> tuple:
        """Where a scenario's preset `sheet` is looked up: the folder holding the fighters folder, then the project."""
        if self.fighters_root is None:
            return tuple(R.scenario_sheet_bases())
        return (Path(self.fighters_root).parent, paths.ROOT)

    def sheet_owner_at(self, p: str | Path) -> Owner | None:
        """The sheet held at file `p` (or that a move not saved yet takes from there), or None."""
        key = Path(p).resolve()
        return next((o for o in self.owners if o.scope == "sheet" and _at(o.source, key)), None)

    def preset_owner(self, doc: ScenarioDoc, raw: object) -> Owner | None:
        """The fighter a scenario preset's `sheet` names (the model's), or None."""
        bases, at = self.scenario_sheet_bases, self.sheet_owner_at
        return _resolve_in(doc, raw, bases, at, search=self.fighters_root)  # type: ignore[return-value]

    def scenario_map_bases(self) -> tuple:
        """Where a scenario's map is looked for (not its own folder): the maps folder, then the project."""
        return tuple(R.scenario_map_bases()) if self.maps_root is None else (self.maps_root, paths.ROOT)

    def map_doc_at(self, p: str | Path) -> MapDoc | None:
        """The map held at file `p` (or that a move not saved yet takes from there), or None."""
        key = Path(p).resolve()
        return next((d for d in self.maps if _at(d.source, key)), None)

    def scenario_map(self, doc: ScenarioDoc) -> MapDoc | None:
        """The map a scenario names (R.resolve_scenario_path()'s order, with the editor's folders)."""
        raw = doc.data.get("map")
        return _resolve_in(doc, raw, self.scenario_map_bases, self.map_doc_at, own=False, search=self.maps_root)  # type: ignore[return-value]

    @staticmethod
    def ref_to(path: Path, base: Path | None, folder: Path) -> str:
        """How a scenario writes a file: relative to `base` when it is inside it, else to the scenario's folder."""
        path = path.resolve()
        if base is not None:
            try:
                return path.relative_to(Path(base).resolve()).as_posix()
            except ValueError:
                pass
        return Path(os.path.relpath(path, folder.resolve())).as_posix()

    def map_ref(self, mdoc: MapDoc) -> str:
        """How a scenario names map `mdoc`: relative to the first of its map folders holding it, else absolute."""
        path = mdoc.source.path.resolve()
        for base in self.scenario_map_bases():  # a map is never found from the scenario's folder
            if base is not None and path.is_relative_to(Path(base).resolve()):
                return path.relative_to(Path(base).resolve()).as_posix()
        return str(path)

    def sheet_ref(self, folder: Path, o: Owner) -> str:
        """How a scenario in `folder` names the sheet of `o`."""
        base = None if self.fighters_root is None else Path(self.fighters_root).parent
        return self.ref_to(o.source.path, base, folder)

    @staticmethod
    def used_by(names: list[str], what: str) -> str:
        """The confirmation's words for the scenarios `names` that name `what` ("" for none)."""
        if not names:
            return ""
        one = len(names) == 1
        return (
            f" {', '.join(names)} {'names' if one else 'name'} {what}: "
            f"{'its' if one else 'their'} lint will show the error."
        )

    # ------------------------------------------------------------------ the matchup

    def matchup_options(self, *, attacker: bool) -> list[tuple[str, str]]:
        """The attacker / defender choices: the owner, the baselines, then the creatures and fighters by key.

        The keys (`creature:<file>#<id>`, `sheet:<path>`: Owner.key) are remembered in `matchup_keys`.
        """
        opts = [("its owner (common: every stat 5)", "owner")] if attacker else []
        opts += [(f"every stat {n}", f"base:{n}") for n in MATCHUP_BASES]
        chars = self.creature_owners() + self.sheet_owners()
        self.matchup_keys.update({o.key: o for o in chars})
        opts += [(f"{'creature' if o.scope == 'creature' else 'fighter'}: {o.label}", o.key) for o in chars]
        return opts
