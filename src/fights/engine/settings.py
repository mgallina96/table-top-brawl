"""Settings: libraries of content that extend one another, and the one a program works in.

A setting is a folder `data/settings/<id>/` holding a `setting.json` (`name`, optional `extends`, `hide` and `currency`)
and the folders of each kind (`common/actions`, `fighters`, `maps`, ...). Its library is its own items over its parent's
merged view, hidden items taken out: `Layers` is that view for one kind, the folders top first, and the loaders
(filenames.data_files(), resolve.load_entries(), ...) read through it. A data root with no `settings/` folder is one
setting, `default`, whose folders are the root's own.

A setting folder may also hold a `lighting.json` (lighting-config): the web light's look, merged key by key along the
chain over DEFAULT_LIGHTING (lighting()).

activate() points every module constant a command line or a test reassigns at a setting's layers: the one place that
knows them all (`TARGETS`).

Engine only.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from fights.engine import paths

if TYPE_CHECKING:
    import argparse
    from collections.abc import Iterable, Iterator, Sequence

DEFAULT_ID = "default"  # the implicit setting of a data root with no settings/ folder
ENV = "FIGHTS_SETTING"  # the environment variable naming the active setting (after --setting)
# each kind of item a setting holds: its folder under the setting, as `hide` names it
KINDS = {
    "actions": "common/actions",
    "objects": "common/objects",
    "creatures": "common/creatures",
    "finishers": "common/finishers",
    "fighters": "fighters",
    "maps": "maps",
    "tiles": "tiles",
    "icons": "icons",
    "portraits": "portraits",
    "scenarios": "scenarios",
    "tournaments": "tournaments",
    "campaigns": "campaigns",
    "worlds": "worlds",
}
FIELD_HELP = {  # a setting.json's fields, for the manual (docs/manual/generate.py)
    "name": "The setting's name, shown on the start menu, in the editor's title and beside each saved run. The "
    "folder's name is its id (what `--setting`, `extends` and a save use); either picks it.",
    "extends": "The id of the setting whose library this one builds on: its items are this setting's too, unless "
    "this setting has an item with the same key (it replaces it) or hides it. Empty: a setting of its own.",
    "hide": "Inherited items this setting (and every setting built on it) leaves out, each `<kind>/<key>`: kinds "
    "`actions`, `objects`, `creatures`, `finishers` (key: the id, an object's name) and `fighters`, `maps`, `tiles`, "
    "`scenarios`, `tournaments`, `campaigns`, `worlds`, `portraits` (key: the file name without `.json`), `icons` "
    "(key: the name without `.svg`).",
    "currency": 'The money\'s words, `{"one": "dollar", "many": "dollars"}`: screens say "37 dollars", the '
    'narrator "some dollars". Absent: the parent\'s, and coin/coins when no setting of the chain names one.',
    "finisher_chance": "The chance, in percent (0 to 100), that the prose narrator (`N`) makes a death a finisher: "
    "the action breaks the victim, then the killer ends them in a way that fits who they are. Read on every "
    "press, so a change needs no restart. Absent: the parent's, and 40 when no setting of the chain names one.",
}
# the kinds merged entry by entry (the others file by file, by stem)
POOLS = ("actions", "objects", "creatures", "finishers")
# every module constant activate() points at a setting's layers: (module, attribute, kind); a module not imported yet
# is skipped (it reads `paths` or resolve's constants when it is)
TARGETS = (
    ("fights.engine.resolve", "COMMON_PATH", "actions"),
    ("fights.engine.resolve", "COMMON_OBJECTS_PATH", "objects"),
    ("fights.engine.resolve", "COMMON_CREATURES_PATH", "creatures"),
    ("fights.engine.resolve", "COMMON_FINISHERS_PATH", "finishers"),
    ("fights.engine.resolve", "FIGHTERS_PATH", "fighters"),
    ("fights.engine.resolve", "MAPS_PATH", "maps"),
    ("fights.engine.resolve", "SCENARIOS_PATH", "scenarios"),
    ("fights.engine.resolve", "TOURNAMENTS_PATH", "tournaments"),
    ("fights.engine.resolve", "CAMPAIGNS_PATH", "campaigns"),
    ("fights.engine.resolve", "WORLDS_PATH", "worlds"),
    ("fights.engine.tilesets", "TILES_PATH", "tiles"),
    ("fights.engine.icons", "ICONS_PATH", "icons"),
    ("fights.engine.portraits", "PORTRAITS_PATH", "portraits"),
    ("fights.fight", "FIGHTERS_PATH", "fighters"),
    ("fights.editor", "FIGHTERS_PATH", "fighters"),
    ("fights.editor", "TILESETS_PATH", "tiles"),
)


class Layers(Path):
    """One kind's folders of a setting's chain, its own first, and what each setting of the chain hides.

    As a path it is the own folder (`own`: where the editor writes), so code that only writes or names a folder keeps
    working; the loaders read every layer. `hides[i]` is what the i-th setting hides from the layers after it: an
    item of layer i is seen unless a layer before it has its key or hides it.
    """

    def __init__(self, folders: Iterable[str | Path], hides: Iterable[Iterable[str]] | None = None) -> None:
        """The layers of these folders (top first), each hiding these keys (any case) from the ones below."""
        folders = tuple(Path(f) for f in folders)
        super().__init__(folders[0])
        self.folders: tuple[Path, ...] = folders
        given = list(hides) if hides is not None else []
        self.hides: tuple[frozenset[str], ...] = tuple(
            frozenset(k.lower() for k in (given[i] if i < len(given) else ())) for i in range(len(folders))
        )

    def with_segments(self, *segments: str | Path) -> Path:
        """A path derived from this one (a child, the parent, resolved) is a plain path."""
        return Path(*segments)

    def __reduce__(self) -> tuple:
        """Pickled with its layers."""
        return (Layers, (self.folders, self.hides))

    def __repr__(self) -> str:
        """The folders, top first."""
        return f"Layers({[str(f) for f in self.folders]})"

    @property
    def own(self) -> Path:
        """The setting's own folder of this kind: where new and overriding items go."""
        return self.folders[0]

    @property
    def key(self) -> tuple:
        """What tells two views apart (the library cache's key)."""
        return (tuple(str(f) for f in self.folders), self.hides)

    def hidden_above(self, i: int) -> frozenset[str]:
        """The keys hidden from layer `i` by the layers before it."""
        return frozenset().union(*self.hides[:i])


def layers_of(root: str | Path) -> Layers:
    """`root` as layers: itself when it is a Layers, else one layer hiding nothing (a per-folder option)."""
    return root if isinstance(root, Layers) else Layers([root])


def find_named(root: str | Path, name: object, suffix: str) -> Path | None:
    """The file `<name><suffix>` of the first of `root`'s layers that has it (None: none, hidden, or no plain name)."""
    if not isinstance(name, str) or not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    root = layers_of(root)
    for i, folder in enumerate(root.folders):
        if name.lower() in root.hidden_above(i):
            return None
        path = folder / f"{name}{suffix}"
        if path.is_file():
            return path
    return None


def names_in(root: str | Path, suffix: str) -> list[str]:
    """The names of the `suffix` files along `root`'s layers, the hidden ones left out, sorted."""
    root, seen = layers_of(root), set()
    for i, folder in enumerate(root.folders):
        if folder.is_dir():
            hidden = root.hidden_above(i)
            seen |= {p.stem for p in folder.glob(f"*{suffix}") if p.is_file() and p.stem.lower() not in hidden}
    return sorted(seen)


@dataclass(frozen=True)
class Setting:
    """One setting: its id (the folder name), display name, folder, parent id, hides and own currency."""

    id: str
    name: str
    folder: Path
    extends: str | None = None
    hide: tuple[str, ...] = field(default=())
    currency: tuple[str, str] | None = None  # (one, many), when its setting.json names one


def _setting(folder: Path, value: dict) -> Setting:
    """The Setting of a valid `setting.json` value in `folder`."""
    cur = value.get("currency")
    return Setting(
        folder.name,
        value["name"],
        folder,
        value.get("extends"),
        tuple(value.get("hide") or ()),
        (cur["one"], cur["many"]) if cur else None,
    )


def _data(data: str | Path | None) -> Path:
    """The data root (default: paths.DATA)."""
    return paths.DATA if data is None else Path(data)


def is_tree(data: str | Path | None = None) -> bool:
    """Whether the data root holds settings (a `settings/` folder) rather than being one setting itself."""
    return (_data(data) / "settings").is_dir()


def read_file(path: Path) -> tuple[dict | None, list[str]]:
    """A `setting.json`'s value and every reason it is malformed (schema.setting_errors(), bad JSON)."""
    from fights.engine import schema  # noqa: PLC0415  schema is heavy and settings is read by paths-level code

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        return None, [f"can't read it ({e})"]
    except ValueError as e:
        return None, [f"invalid JSON ({e})"]
    found = schema.setting_errors(data)
    return (data if not found else None), found


def read_settings(data: str | Path | None = None) -> dict[str, Setting]:
    """Every setting of the data root, by id (a flat root: `default` alone). A malformed file is a SystemExit."""
    root = _data(data)
    if not is_tree(root):
        return {DEFAULT_ID: Setting(DEFAULT_ID, DEFAULT_ID.capitalize(), root)}
    out = {}
    for folder in sorted(f for f in (root / "settings").iterdir() if f.is_dir() and not f.name.startswith(".")):
        path = folder / paths.SETTING_FILE
        if not path.is_file():
            continue
        value, problems = read_file(path)
        if problems:
            msg = f"{path}: {problems[0]}"
            raise SystemExit(msg)
        assert value is not None  # noqa: S101  read_file() gives a value whenever it finds no problem
        out[folder.name] = _setting(folder, value)
    return out


def default_id(data: str | Path | None = None) -> str | None:
    """`default` of the data root's `settings.json` (None: no file, or no such key)."""
    root = _data(data)
    try:
        value = json.loads((root / "settings.json").read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    found = value.get("default") if isinstance(value, dict) else None
    return found if isinstance(found, str) else None


def gore(data: str | Path | None = None) -> bool:
    """`gore` of the data root's `settings.json` (gore-effects): true only when it is `true` (no file, no key: false).

    A viewer preference: only what the web client draws depends on it, never a rule, a mark or a saved state.
    """
    return _flag("gore", data)


def gore_overkill(data: str | Path | None = None) -> bool:
    """`gore_overkill` of the data root's `settings.json` (overkill-unbound), read as gore(): true only when `true`.

    With gore() on, the web client draws what passes the overkill's usual caps bigger; nothing without it.
    """
    return _flag("gore_overkill", data)


GORE_MOST_COVERED = 0.35  # what a missing `gore_most_covered` reads as
GORE_SPARE_FACE = 0.6  # and a missing `gore_spare_face`


def gore_most_covered(data: str | Path | None = None) -> float:
    """`gore_most_covered` of the data root's `settings.json` (web-map-3d): a 0 to 1 share, else GORE_MOST_COVERED.

    How much of a fighter's 3D card one look of soil covers at its fullest. A viewer preference, as gore() is.
    """
    return _share("gore_most_covered", GORE_MOST_COVERED, data)


def gore_spare_face(data: str | Path | None = None) -> float:
    """`gore_spare_face` of the data root's `settings.json` (web-map-3d): from 0 to 1, else GORE_SPARE_FACE.

    How much later than the rest the face on a 3D card is stained (0: as soon). A viewer preference, as gore() is.
    """
    return _share("gore_spare_face", GORE_SPARE_FACE, data)


TEARING = 2.0  # what a missing `tearing` reads as
SHOES_SLIP = 1.0  # and a missing `shoes_slip`
TEARS_MOST = 3  # the highest either may be


def tearing(data: str | Path | None = None) -> float:
    """`tearing` of the data root's `settings.json` (torn-clothes): from 0 (never) to TEARS_MOST, else TEARING.

    How much a hit tears a fighter's clothes in the 3D view. A viewer preference, as gore() is: the rips are kept
    whatever it is.
    """
    return _share("tearing", TEARING, data, most=TEARS_MOST)


def shoes_slip(data: str | Path | None = None) -> float:
    """`shoes_slip` of the data root's `settings.json` (torn-clothes): from 0 (never) to TEARS_MOST, else SHOES_SLIP.

    How easily shoes come off in the 3D view. A viewer preference, as gore() is.
    """
    return _share("shoes_slip", SHOES_SLIP, data, most=TEARS_MOST)


MAP_3D_DEFAULT = True  # map-3d-motion: what a missing `map_3d` reads as (the tests' conftest makes it false)


def map_3d(data: str | Path | None = None) -> bool:
    """`map_3d` of the data root's `settings.json` (web-map-3d): false only when `false` (map-3d-motion).

    A missing file, a missing key or any value but a boolean reads as MAP_3D_DEFAULT (true: fights open in 3D). The view
    the fight screen opens its map in (the 3D view, else the flat map); `v` on it writes it (set_flag()).
    """
    root = _data(data)
    try:
        value = json.loads((root / "settings.json").read_text(encoding="utf-8"))
    except OSError, ValueError:
        value = None
    flag = value.get("map_3d") if isinstance(value, dict) else None
    return flag if isinstance(flag, bool) else MAP_3D_DEFAULT


def set_flag(key: str, value: bool, data: str | Path | None = None) -> None:  # noqa: FBT001 - the flag's new value
    """Write the boolean `key` into the data root's `settings.json`, its other keys kept (the file made if missing).

    A file that isn't a JSON object is started again with only this key: the reads above take it as empty anyway.
    """
    path = _data(data) / "settings.json"
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        found = {}
    record = found if isinstance(found, dict) else {}
    record[key] = bool(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _flag(key: str, data: str | Path | None) -> bool:
    """Whether `key` of the data root's `settings.json` is exactly `true`."""
    root = _data(data)
    try:
        value = json.loads((root / "settings.json").read_text(encoding="utf-8"))
    except OSError, ValueError:
        return False
    return isinstance(value, dict) and value.get(key) is True


def _share(key: str, default: float, data: str | Path | None, *, most: float = 1) -> float:
    """The number `key` of the data root's `settings.json`, from 0 to `most`; missing or anything else: `default`."""
    try:
        value = json.loads((_data(data) / "settings.json").read_text(encoding="utf-8"))
    except OSError, ValueError:
        return default
    found = value.get(key) if isinstance(value, dict) else None
    if isinstance(found, bool) or not isinstance(found, int | float) or not 0 <= found <= most:
        return default
    return float(found)


def hide_log(data: str | Path | None = None) -> bool:
    """`hide_log` of the data root's `settings.json`: the fight opens with no log pane (`q` on it writes it)."""
    return _flag("hide_log", data)


def narrator_model(data: str | Path | None = None) -> str | None:
    """`narrator_model` of the data root's `settings.json` (llm-narration): the model the narrator asks, read now.

    None: no file, no such key or anything but a text (the program's default, llm.DEFAULT_MODEL).
    """
    root = _data(data)
    try:
        value = json.loads((root / "settings.json").read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    found = value.get("narrator_model") if isinstance(value, dict) else None
    return (found.strip() or None) if isinstance(found, str) else None


def chain(setting: Setting, known: dict[str, Setting]) -> list[Setting]:
    """The setting and its ancestors, its own first; an unknown parent or a cycle is a SystemExit."""
    out = [setting]
    while out[-1].extends is not None:
        parent = out[-1].extends
        if parent == setting.id or any(s.id == parent for s in out):
            through = ", ".join(s.id for s in out[1:]) or setting.id
            msg = f"settings: {setting.id} extends itself through {through}"
            raise SystemExit(msg)
        if parent not in known:
            msg = f"settings: {out[-1].id} extends {parent!r}, which is no setting (known: {', '.join(known)})"
            raise SystemExit(msg)
        out.append(known[parent])
    return out


DEFAULT_CURRENCY = ("coin", "coins")  # a chain whose settings name no currency


def currency_of(setting: Setting, known: dict[str, Setting] | None = None) -> tuple[str, str]:
    """The setting's currency (one, many): the first along its chain that names one, else coin/coins."""
    known = read_settings(setting.folder.parent.parent) if known is None and setting.id != DEFAULT_ID else known
    for s in chain(setting, known or {setting.id: setting}):
        if s.currency is not None:
            return s.currency
    return DEFAULT_CURRENCY


def currency() -> tuple[str, str]:
    """The active setting's currency (one, many); without an active one, the one choose() would take."""
    if _ACTIVE:
        return currency_of(*_ACTIVE[0])
    try:
        return currency_of(choose())
    except SystemExit:
        return DEFAULT_CURRENCY


DEFAULT_LIGHTING = {  # the web light's look where no lighting.json names a key (base's file says the same)
    "eye": {"key": 0.6, "min": 0.05, "max": 16, "open_s": 0.8, "close_s": 0.15},
    "ambient": 0.12,
    "glow": 0.35,
    "tint": 0.5,
    "effects": {"brightness": 1, "color": "#ff8a30", "radius": 2.5},
}
_LIGHTINGS: dict[tuple, dict] = {}  # ((lighting.json, its mtime or None), ...) -> its merged lighting


def read_lighting(folder: Path) -> tuple[dict, list[str]]:
    """A setting folder's own `lighting.json` ({} without one, its notes dropped) and every reason it is malformed."""
    from fights.engine import schema  # noqa: PLC0415  schema is heavy and settings is read by paths-level code

    path = folder / paths.LIGHTING_FILE
    if not path.is_file():
        return {}, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        return {}, [f"can't read it ({e})"]
    except ValueError as e:
        return {}, [f"invalid JSON ({e})"]
    found = schema.lighting_errors(data)
    if found:
        return {}, found
    return {k: v for k, v in data.items() if not k.startswith("_")}, []


def merge_lighting(own_first: Iterable[dict]) -> dict:
    """Lightings merged key by key, nested keys too: the first to name a key wins, DEFAULT_LIGHTING fills the rest."""
    out = {k: dict(v) if isinstance(v, dict) else v for k, v in DEFAULT_LIGHTING.items()}
    for layer in reversed(list(own_first)):
        for k, v in layer.items():
            out[k] = {**out[k], **v} if isinstance(v, dict) else v
    return out


def lighting_limits(merged: dict) -> str | None:
    """What a merged lighting gets wrong across its files (the eye's `max` below its `min`), None when nothing."""
    eye = merged["eye"]
    return f"eye.max ({eye['max']}) is below eye.min ({eye['min']})" if eye["max"] < eye["min"] else None


def _lighting_at(folders: Sequence[Path]) -> dict:
    """The merged lighting of a chain's setting folders (own first), cached on the files' times.

    A malformed file, or limits that clash once merged, is a SystemExit naming the file and the key. The value is
    shared: don't change it.
    """
    files = [f / paths.LIGHTING_FILE for f in folders]
    key = tuple((p, p.stat().st_mtime_ns if p.is_file() else None) for p in files)
    if (hit := _LIGHTINGS.get(key)) is not None:
        return hit
    layers = []
    for path in files:
        value, found = read_lighting(path.parent)
        if found:
            msg = f"{path}: {found[0]}"
            raise SystemExit(msg)
        layers.append(value)
    merged = merge_lighting(layers)
    if why := lighting_limits(merged):
        msg = f"{files[0]}: {why}"
        raise SystemExit(msg)
    _LIGHTINGS[key] = merged
    return merged


def lighting_of(setting: Setting, known: dict[str, Setting] | None = None) -> dict:
    """The setting's lighting: each key from the first setting along its chain naming it, else DEFAULT_LIGHTING."""
    known = read_settings(setting.folder.parent.parent) if known is None and setting.id != DEFAULT_ID else known
    return _lighting_at([s.folder for s in chain(setting, known or {setting.id: setting})])


def lighting() -> dict:
    """The active chain's lighting (chain_folders(): paths.DATA's alone when no setting is active)."""
    return _lighting_at(chain_folders())


DEFAULT_FINISHER_CHANCE = 40.0  # percent, when no setting of the chain names one


def finisher_chance(folders: Sequence[Path] | None = None) -> float:
    """The narrator's finisher chance in percent: the first `finisher_chance` along the setting folders `folders`
    (default: the active chain, own first), read from their setting.json now, else DEFAULT_FINISHER_CHANCE.

    A file that can't be read or is malformed is passed over (the setting lint reports it).
    """  # noqa: D205  the summary is one sentence over two lines
    for folder in chain_folders() if folders is None else folders:
        path = folder / paths.SETTING_FILE
        if not path.is_file():
            continue
        value, _ = read_file(path)
        if value is not None and value.get("finisher_chance") is not None:
            return float(value["finisher_chance"])
    return DEFAULT_FINISHER_CHANCE


def narrator_style() -> str:
    """The narrator's style (llm-narration): the nearest narrator.md along the active chain (own first), else "".

    Nearest wins, nothing is merged: a child's tone replaces its parent's; the rules every narrator follows are the
    narrator's fixed prompt (narrator.SYSTEM), not these files.
    """
    for folder in chain_folders():
        path = folder / paths.NARRATOR_FILE
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    return ""


def hides_of(setting: Setting, kind: str) -> frozenset[str]:
    """The keys of `kind` the setting's `hide` names (lowercase)."""
    prefix = f"{kind}/"
    return frozenset(h[len(prefix) :].lower() for h in setting.hide if h.startswith(prefix))


def folder_of(setting: Setting, kind: str) -> Path:
    """The setting's own folder of `kind` (KINDS)."""
    return setting.folder / KINDS[kind]


def layers(setting: Setting, kind: str, known: dict[str, Setting] | None = None) -> Layers:
    """`kind`'s layers of the setting: its folder and its ancestors', own first, with each one's hides."""
    known = read_settings(setting.folder.parent.parent) if known is None and setting.id != DEFAULT_ID else known
    line = chain(setting, known or {setting.id: setting})
    return Layers([folder_of(s, kind) for s in line], [hides_of(s, kind) for s in line])


def find(name: str, known: dict[str, Setting]) -> Setting | None:
    """The setting `name` names: its id or its display name, ignoring case."""
    want = name.strip().lower()
    return next((s for s in known.values() if want in {s.id.lower(), s.name.lower()}), None)


def unknown(name: str, known: dict[str, Setting]) -> str:
    """The error for a name that is no setting."""
    return f"unknown setting {name!r} (known: {', '.join(known)})"


def choose(name: str | None = None, data: str | Path | None = None, *, env: bool = True) -> Setting:
    """The setting a program works in: `name` (--setting), else FIGHTS_SETTING, else the default, else the only one.

    `env` False skips the environment (an older save belongs to the default setting). An unknown name, a default
    naming no setting, or several settings and nothing to choose by is a SystemExit.
    """
    known = read_settings(data)
    for given in (name, (os.environ.get(ENV) or None) if env else None):
        if given:
            found = find(given, known)
            if found is None:
                raise SystemExit(unknown(given, known))
            return found
    wanted = default_id(data)
    if wanted is not None:
        if wanted not in known:
            msg = f"settings.json: the default {wanted!r} is no setting (known: {', '.join(known)})"
            raise SystemExit(msg)
        return known[wanted]
    if len(known) == 1:
        return next(iter(known.values()))
    msg = f"several settings ({', '.join(known)}) and no default: give --setting NAME"
    raise SystemExit(msg)


_ACTIVE: list[tuple[Setting, dict[str, Setting]]] = []  # the setting activate() made active, and its known settings


def active() -> Setting | None:
    """The setting activate() made active (None: none was, the modules read `paths`' folders)."""
    return _ACTIVE[0][0] if _ACTIVE else None


def active_id() -> str:
    """The active setting's id, else the one choose() would take (`default` when that fails)."""
    if _ACTIVE:
        return _ACTIVE[0][0].id
    try:
        return choose().id
    except SystemExit:
        return DEFAULT_ID


def chain_folders() -> list[Path]:
    """The active chain's setting folders, own first (paths.DATA alone when no setting is active)."""
    if not _ACTIVE:
        return [paths.DATA]
    setting, known = _ACTIVE[0]
    return [s.folder for s in chain(setting, known)]


_INSTALLED: dict[tuple[str, str], object] = {}  # what activate() last put in each constant of TARGETS


def _default(kind: str) -> Path:
    """The folder `paths` gives `kind` by default (what a constant of TARGETS holds until activate() sets it)."""
    return {
        "actions": paths.COMMON_ACTIONS,
        "objects": paths.COMMON_OBJECTS,
        "creatures": paths.COMMON_CREATURES,
        "finishers": paths.COMMON_FINISHERS,
        "fighters": paths.FIGHTERS,
        "maps": paths.MAPS,
        "tiles": paths.TILES,
        "icons": paths.ICONS,
        "portraits": paths.PORTRAITS,
        "scenarios": paths.SCENARIOS,
        "tournaments": paths.TOURNAMENTS,
        "campaigns": paths.CAMPAIGNS,
        "worlds": paths.WORLDS,
    }[kind]


def activate(setting: Setting, known: dict[str, Setting] | None = None) -> None:
    """Make `setting` the active one: every constant of TARGETS points at its layers, the libraries are read anew.

    A constant is replaced only while it holds its default or what activate() put there: one set on purpose (a test,
    a caller pointing one kind at a folder) is left alone. Switching from another active setting also drops the app's
    own library (resolve.use_library()).
    """
    if known is None:
        known = read_settings(setting.folder.parent.parent) if setting.id != DEFAULT_ID else {setting.id: setting}
    from fights.engine import icons, portraits, resolve, tilesets  # noqa: PLC0415  imported so their constants are set now

    lighting_of(setting, known)  # a malformed lighting.json stops the setting here, as a bad setting.json does
    for module, attr, kind in TARGETS:
        if (m := sys.modules.get(module)) is None:
            continue
        current = getattr(m, attr)
        if current is _default(kind) or current is _INSTALLED.get((module, attr)):
            _INSTALLED[module, attr] = value = layers(setting, kind, known)
            setattr(m, attr, value)
    switching = bool(_ACTIVE) and _ACTIVE[0][0] != setting
    _ACTIVE[:] = [(setting, known)]
    if switching:
        resolve.use_library(None)
    resolve.reload_library()
    resolve.forget_default_map()


@contextlib.contextmanager
def using(setting: Setting, known: dict[str, Setting] | None = None) -> Iterator[Setting]:
    """`setting` active for the block (the lint of every setting), then everything as it was."""
    from fights.engine import resolve  # noqa: PLC0415  resolve imports this module

    saved = [(m, a, getattr(sys.modules[m], a)) for m, a, _ in TARGETS if m in sys.modules]
    before, lib, installed = list(_ACTIVE), resolve.default_library(), dict(_INSTALLED)
    activate(setting, known)
    try:
        yield setting
    finally:
        for m, a, value in saved:
            setattr(sys.modules[m], a, value)
        _ACTIVE[:] = before
        _INSTALLED.clear()
        _INSTALLED.update(installed)
        resolve.reload_library()
        resolve.use_library(lib)
        resolve.forget_default_map()


MIRRORED = "base"  # the setting whose common actions and objects the brawl-character skill mirrors


def mirrors(setting: Setting | None = None) -> bool:
    """Whether saving a common file of `setting`'s own folder (default: the active one) updates the skill's mirror.

    The base setting's do; so does a flat data root's (its one setting is the library); no other setting's does.
    """
    setting = setting or active()
    return setting is None or setting.id in (MIRRORED, DEFAULT_ID)


def snapshot() -> tuple:
    """Everything activate() changes (the constants, the active setting): restore() puts it back (the tests)."""
    values = [(m, a, getattr(sys.modules[m], a)) for m, a, _ in TARGETS if m in sys.modules]
    return values, list(_ACTIVE), dict(_INSTALLED)


def restore(saved: tuple) -> None:
    """Put back what snapshot() took."""
    values, active_, installed = saved
    for m, a, value in values:
        setattr(sys.modules[m], a, value)
    _ACTIVE[:] = active_
    _INSTALLED.clear()
    _INSTALLED.update(installed)


def problems(data: str | Path | None = None) -> tuple[list[str], list[str]]:
    """The setting lint: (errors, warnings) of the data root's settings.

    Errors: a `setting.json` that is invalid, an `extends` naming no setting, a cycle, a `hide` entry that isn't
    `<kind>/<key>` with a kind of KINDS, a `settings.json` default naming no setting, a malformed `lighting.json` or
    one whose eye limits clash once merged along the chain. Warnings: a `hide` naming nothing
    inherited, or an item the setting defines itself.
    """
    root = _data(data)
    if not is_tree(root):
        return [], []
    errors: list[str] = []
    warnings: list[str] = []
    known: dict[str, Setting] = {}
    for folder in sorted(f for f in (root / "settings").iterdir() if f.is_dir() and not f.name.startswith(".")):
        path = folder / paths.SETTING_FILE
        if not path.is_file():
            continue
        value, found = read_file(path)
        if found:
            errors += [f"{path}: {p}" for p in found]
            continue
        assert value is not None  # noqa: S101  read_file() gives a value whenever it finds no problem
        known[folder.name] = _setting(folder, value)
        errors += [f"{folder / paths.LIGHTING_FILE}: {p}" for p in read_lighting(folder)[1]]
    wanted = default_id(root)
    if wanted is not None and wanted not in known:
        errors.append(f"settings.json: the default {wanted!r} is no setting (known: {', '.join(known)})")
    for s in known.values():
        try:
            line = chain(s, known)
        except SystemExit as e:
            errors.append(str(e))
            continue
        if why := lighting_limits(merge_lighting(read_lighting(x.folder)[0] for x in line)):
            errors.append(f"{s.folder / paths.LIGHTING_FILE}: {why}")
        for h in s.hide:
            kind, sep, key = h.partition("/")
            if not sep or not key or kind not in KINDS:
                errors.append(f"{s.id}: hide {h!r} is not <kind>/<key> (kinds: {', '.join(KINDS)})")
                continue
            warn = _hide_warning(s, known, kind, key)
            if warn:
                warnings.append(f"{s.id}: hide {h!r} {warn}")
    return list(dict.fromkeys(errors)), warnings


def _hide_warning(setting: Setting, known: dict[str, Setting], kind: str, key: str) -> str | None:
    """Why a valid hide is useless: it names the setting's own item, or nothing inherited (None: it hides something)."""
    if key.lower() in item_keys(folder_of(setting, kind), kind):
        return "names an item the setting defines itself"
    if setting.extends is None or setting.extends not in known:
        return "names nothing inherited"
    parent = layers(known[setting.extends], kind, known)
    return None if key.lower() in view_keys(parent, kind) else "names nothing inherited"


def item_keys(folder: Path, kind: str) -> set[str]:
    """The keys (lowercase) of the items in one folder of `kind`: entry identities for a pool, else file stems."""
    from fights.engine import filenames as FN  # noqa: PLC0415  filenames imports this module

    if not folder.exists():
        return set()
    files = FN.data_files(folder)
    if kind not in POOLS:
        return {f.stem.lower() for f in files}
    out = set()
    for f in files:
        try:
            value = json.loads(f.read_text(encoding="utf-8"))
        except OSError, ValueError:
            continue
        for e in value.get(kind, []) if isinstance(value, dict) else []:
            k = entry_key(kind, e)
            if k is not None:
                out.add(k)
    return out


def entry_key(kind: str, entry: object) -> str | None:
    """A pool entry's identity (lowercase): an action's, a creature's or a finisher's `id`, an object's `name`."""
    if not isinstance(entry, dict):
        return None
    k = entry.get("name" if kind == "objects" else "id")
    return k.lower() if isinstance(k, str) else None


def view_keys(view: Layers, kind: str) -> set[str]:
    """The keys (lowercase) the merged view of `kind` holds."""
    out: set[str] = set()
    for i, folder in enumerate(view.folders):
        hidden = view.hidden_above(i)
        out |= {k for k in item_keys(folder, kind) if k not in hidden}
    return out


def origin(path: str | Path, view: Layers) -> int | None:
    """The index of the layer of `view` a file lies under (None: under none)."""
    p = Path(path).resolve()
    for i, folder in enumerate(view.folders):
        if p.is_relative_to(folder.resolve()):
            return i
    return None


def setting_of_folder(folder: Path) -> str:
    """The id of the setting a layer folder belongs to (its folder under settings/), else the folder's name."""
    parts = folder.resolve().parts
    for i in reversed(range(len(parts) - 1)):  # the last one: the project's own folder may be called settings
        if parts[i] == "settings":
            return parts[i + 1]
    return folder.name


def add_argument(p: argparse.ArgumentParser) -> None:
    """A command line's `--setting NAME`."""
    p.add_argument(
        "--setting",
        metavar="NAME",
        help=f"the setting to work in: its id or name (default: ${ENV}, else data/settings.json's default)",
    )


def activate_from(p: argparse.ArgumentParser, args: argparse.Namespace) -> Setting:
    """The setting `--setting` (or the environment, or the default) names, made active; a bad one is p.error().

    With `--resume DIR`, the run's own setting (for_run()): a `--setting` naming another one is refused.
    """
    try:
        resume = getattr(args, "resume", None)
        given = getattr(args, "setting", None)
        setting = for_run(resume, given) if resume else choose(given)
        activate(setting)
    except SystemExit as e:
        p.error(str(e))
    return setting


CHRONICLE_STATE = "chronicle.state"  # a chronicle's state file (world.STATE_FILE)
RUN_FILES = (
    "campaign.json",
    "tournament.json",
    CHRONICLE_STATE,
    "fight.settings",
)  # the files a run's folder records its setting in


def run_setting(folder: str | Path) -> str | None:
    """The setting id a run's folder records (its campaign, tournament or fight file's `setting`; None: none).

    A file that can't be read is a SystemExit naming it.
    """
    for name in RUN_FILES:
        path = Path(folder) / name
        if not path.is_file():
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            msg = f"{path}: can't be read ({e})"
            raise SystemExit(msg) from e
        found = value.get("setting") if isinstance(value, dict) else None
        return found if isinstance(found, str) else None
    return None


def for_run(folder: str | Path, name: str | None = None, data: str | Path | None = None) -> Setting:
    """The setting a run resumes in: the one its folder records, else the default one.

    A recorded setting that doesn't exist, or a `name` (--setting) naming another setting, is a SystemExit.
    """
    known = read_settings(data)
    saved = run_setting(folder)
    if saved is None:
        setting = choose(None, data, env=False)
    elif saved in known:
        setting = known[saved]
    elif (Path(folder) / CHRONICLE_STATE).is_file():
        msg = f"this chronicle belongs to the setting {saved!r}, which doesn't exist"
        raise SystemExit(msg)
    else:
        raise SystemExit(unknown(saved, known))
    if name:
        other = find(name, known)
        if other is None:
            raise SystemExit(unknown(name, known))
        if other.id != setting.id:
            msg = f"this run belongs to the setting {setting.id}"
            raise SystemExit(msg)
    return setting
