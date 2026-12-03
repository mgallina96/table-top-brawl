"""File names of one-file items: `<uuid4>.json`, finding an item by its name, and the migration to uuid names.

Fighter sheets, maps, scenarios, tournaments and tilesets are each one file, named `<uuid4>.json` when the editor makes
them and never renamed (other files link to them by path). People refer to them by their `name`: `find_by_name()` is
the command lines' lookup, after trying the argument as a path. `migrate()` (`fights-uuid-names`) gives every file
whose stem isn't a uuid4 a new uuid4 name and rewrites every link to it, in the data and in the fight folders.

Engine only: no Textual here.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import uuid
from pathlib import Path, PurePosixPath, PureWindowsPath

from fights.engine import paths
from fights.engine import settings as ST

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
FOLDERS = ("fighters", "maps", "scenarios", "tournaments", "tiles")  # the one-file items' folders under data/
LINK_FOLDERS = ("scenarios", "tournaments")  # the data files that link to others
LOG_FILES = ("fight.settings", "tournament.json")  # the files of a fight or tournament folder that link to data
ROUND_KEYS = ("rounds", "playoff_rounds")  # a tournament's lists of scenarios (by stem, name or path)
PLAN_FILE = ".uuid-migration.json"  # in the data folder while a migration runs (a rerun after a crash finishes it)


def is_uuid_name(path: str | Path) -> bool:
    """Whether the file's stem is a uuid4 (lowercase, with dashes)."""
    return bool(UUID_RE.match(Path(path).stem))


def new_path(folder: str | Path) -> Path:
    """A fresh `<uuid4>.json` in `folder` (another uuid when that file exists)."""
    while True:
        p = Path(folder) / f"{uuid.uuid4()}.json"
        if not p.exists():
            return p


def _folder_files(root: Path) -> list[Path]:
    """Every .json file under one folder, recursively, in path order, hidden files and folders skipped."""
    return sorted(
        (
            f
            for f in root.rglob("*.json")
            if f.is_file() and not any(p.startswith(".") for p in f.relative_to(root).parts)
        ),
        key=lambda f: f.relative_to(root).as_posix(),
    )


def data_files(root: str | Path) -> list[Path]:
    """Every .json file under `root`, recursively, in path order.

    Every .json file under `root`, recursively, in path order (so the merged list is stable); hidden files
    and folders are skipped. A file `root` is just itself. Layers (settings.Layers) merge by file stem: the deepest
    layer's order, a layer's own file replacing an ancestor's of the same stem in place, its new stems after, a
    hidden stem left out; a missing layer folder is skipped (all of them missing: the usual error).
    """
    if isinstance(root, ST.Layers) and len(root.folders) > 1:
        present = [(i, f) for i, f in enumerate(root.folders) if f.is_dir()]
        if not present:
            msg = f"{root.own}: no such folder"
            raise SystemExit(msg)
        files = {i: _folder_files(folder) for i, folder in present}  # each layer scanned once
        winner: dict[str, Path] = {}
        for i, _ in present:  # own first: the first file of a stem wins
            hidden = root.hidden_above(i)
            for f in files[i]:
                k = f.stem.lower()
                if k not in winner and k not in hidden:
                    winner[k] = f
        order: dict[str, Path] = {}
        for i, _ in reversed(present):  # the deepest layer's order, overrides in place
            for f in files[i]:
                k = f.stem.lower()
                if k in winner and k not in order:
                    order[k] = winner[k]
        return list(order.values())
    root = Path(root.own if isinstance(root, ST.Layers) else root)
    if root.is_file():
        return [root]
    if not root.is_dir():
        msg = f"{root}: no such folder"
        raise SystemExit(msg)
    return _folder_files(root)


def files_named(name: str, root: str | Path | None) -> list[Path]:
    """Every file called `name` under `root` (data_files(): subfolders, hidden ones skipped); [] without the folder.

    Through layers, the merged view's file of that name (an override counting once, a hidden one never).
    """
    if root is None:
        return []
    if isinstance(root, ST.Layers) and len(root.folders) > 1:
        try:
            return [f for f in data_files(root) if f.name == name]
        except SystemExit:
            return []
    if not Path(root).is_dir():
        return []
    return [f for f in data_files(root) if f.name == name]


def find_moved(path: str | Path, root: str | Path | None) -> Path | None:
    """The file `path` names, followed when it moved to another subfolder of `root`.

    `path` itself when it is a file; else, when its name is a uuid name (`<uuid4>.json`, unique by construction), the
    single file of that name under `root` (resolved; through layers, the merged view's); None when there is none, or
    several (a botched copy), or the name is a readable one (two `alley.json` may coexist, so it is never searched).
    """
    p = Path(path)
    if p.is_file():
        return p
    if not is_uuid_name(p):
        return None
    hits = files_named(p.name, root)
    return hits[0].resolve() if len(hits) == 1 else None


# --------------------------------------------------------------------------- portable paths in saves

FIGHT, SAVES, DATA = "$FIGHT", "$SAVES", "$DATA"  # a saved path's anchors: the save's folder, the saves root, data
KIND_PATHS = {  # a folder name in a saved path -> the resolve constant of that kind's (layered) folder
    "fighters": "FIGHTERS_PATH",
    "maps": "MAPS_PATH",
    "scenarios": "SCENARIOS_PATH",
    "tournaments": "TOURNAMENTS_PATH",
    "campaigns": "CAMPAIGNS_PATH",
    "worlds": "WORLDS_PATH",
}


def _anchors(folder: str | Path | None) -> tuple[tuple[str, Path | None], ...]:
    """The anchors in the order a path is tried: the save's own folder, then the saves root, then the data root."""
    return ((FIGHT, None if folder is None else Path(folder)), (SAVES, Path(paths.SAVES)), (DATA, Path(paths.DATA)))


def portable(path: str | Path, folder: str | Path | None = None) -> str:
    """`path` as a save writes it: `$FIGHT/...` in `folder`, `$SAVES/...` under the saves root, `$DATA/...` under data.

    Anything else (a relative path, a file outside the three, a form already portable) is returned as given. The rest
    of an anchored path is POSIX: a save written on one machine reads the same on another (located()).
    """
    s = str(path)
    if not s or s.startswith("$") or not Path(s).is_absolute():
        return s
    p = Path(os.path.abspath(s))  # noqa: PTH100  abspath: `..` collapsed, no symlink followed
    for prefix, root in _anchors(folder):
        if root is None:
            continue
        try:
            rest = p.relative_to(Path(os.path.abspath(root)))  # noqa: PTH100  as above
        except ValueError:
            continue
        return prefix if not rest.parts else f"{prefix}/{rest.as_posix()}"
    return s


def located(stored: str | Path, folder: str | Path | None = None, root: str | Path | None = None) -> str:
    """The file a saved path names here: an anchored form on this machine's folders, an old absolute path re-anchored.

    `$FIGHT/...` is under `folder` (left as stored without one), `$SAVES/...` under the saves root, `$DATA/...` under
    the data root. An absolute path that exists is itself; one that doesn't is tried by its segments (`.../data/<rest>`
    on the data root, `.../logs/<rest>` on the saves root), then by its name in `folder`, then by its uuid stem in
    `root` (else the layered folder of the kind its parent folders name: fighters, maps, ...). A relative path, and
    one nothing finds, is returned as stored (its load says why).
    """
    s = str(stored)
    if s.startswith("$"):
        for prefix, base in _anchors(folder):
            if s == prefix or s.startswith(prefix + "/"):
                return s if base is None else str(base.joinpath(*s[len(prefix) + 1 :].split("/")))
        return s
    if not _is_absolute(s) or Path(s).exists():
        return s
    found = _reanchored(s, folder, root)
    return s if found is None else str(found)


def _parts(s: str) -> tuple[str, ...]:
    """The segments of an absolute path written on any system (Windows' backslashes too)."""
    if "\\" in s or re.match(r"^[A-Za-z]:", s):
        return PureWindowsPath(s).parts
    return PurePosixPath(s).parts


def _reanchored(s: str, folder: str | Path | None, root: str | Path | None) -> Path | None:
    """located(): an absolute path that isn't here, found by its segments, its name in `folder` or its uuid stem."""
    parts = _parts(s)
    tries: list[Path] = []
    for i in range(len(parts) - 2, -1, -1):  # the last `data` or `logs` segment first
        seg = parts[i].lower()
        if seg == "data":
            tries.append(Path(paths.DATA).joinpath(*parts[i + 1 :]))
        elif seg == "logs":
            tries.append(Path(paths.SAVES).joinpath(*parts[i + 1 :]))
    if folder is not None:
        tries.append(Path(folder) / parts[-1])
    if (hit := next((t for t in tries if t.exists()), None)) is not None:
        return hit
    if not is_uuid_name(parts[-1]):
        return None
    if root is None:
        kind = next((KIND_PATHS[p.lower()] for p in reversed(parts[:-1]) if p.lower() in KIND_PATHS), None)
        if kind is None:
            return None
        from fights.engine import resolve as R  # noqa: PLC0415  resolve imports this module

        root = getattr(R, kind)
    hits = files_named(parts[-1], root)
    return hits[0].resolve() if len(hits) == 1 else None


def portable_tree(value: object, folder: str | Path | None = None) -> object:
    """A JSON value with every absolute path in it made portable() (a copy; the rest as it is)."""
    if isinstance(value, str):
        return portable(value, folder) if _is_absolute(value) else value
    if isinstance(value, list):
        return [portable_tree(v, folder) for v in value]
    if isinstance(value, dict):
        return {k: portable_tree(v, folder) for k, v in value.items()}
    return value


def located_tree(value: object, folder: str | Path | None = None) -> object:
    """A JSON value with every saved path in it located() (a copy; the rest as it is)."""
    if isinstance(value, str):
        return located(value, folder) if value.startswith("$") or _is_absolute(value) else value
    if isinstance(value, list):
        return [located_tree(v, folder) for v in value]
    if isinstance(value, dict):
        return {k: located_tree(v, folder) for k, v in value.items()}
    return value


def name_of(path: Path, key: str = "name") -> str:
    """The `key` field of a JSON file ("" when it can't be read or has none)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return ""
    v = data.get(key) if isinstance(data, dict) else None
    return v if isinstance(v, str) else ""


def find_by_name(arg: str | Path, folder: str | Path, *, key: str = "name") -> Path | None:
    """The file a command line names: `arg` as a file, else the file of `folder` whose stem or `key` is `arg`.

    The match ignores case and runs over data_files(folder) (a missing folder finds nothing). Two files matching is a
    SystemExit naming both; none is None.
    """
    p = Path(arg)
    if p.is_file():
        return p.resolve()
    try:
        files = data_files(folder)
    except SystemExit:
        return None
    want = str(arg).lower()
    hits = [f for f in files if f.stem.lower() == want or name_of(f, key).lower() == want]
    if len(hits) > 1:
        msg = f"{str(arg)!r} names more than one file: " + ", ".join(str(f) for f in hits)
        raise SystemExit(msg)
    return hits[0].resolve() if hits else None


def lookup(arg: str, folder: str | Path) -> str:
    """A command line's file argument: the file find_by_name() finds, else `arg` as given (its load says why)."""
    found = find_by_name(arg, folder)
    return str(found) if found is not None else arg


# --------------------------------------------------------------------------- the migration


def _key(p: str | Path) -> str:
    """A path as a lookup key: absolute, normalised, case-folded where the file system ignores case."""
    return os.path.normcase(os.path.abspath(p))  # noqa: PTH100  abspath: `..` collapsed, no symlink followed


def tops(data: str | Path) -> list[Path]:
    """The folders laid out like a data root under `data`: each setting's (data/settings/<id>/), else `data` itself."""
    tree = Path(data) / "settings"
    if tree.is_dir():
        return sorted(d for d in tree.iterdir() if d.is_dir() and not d.name.startswith("."))
    return [Path(data)]


def bases_of(data: Path, folder: Path) -> list[Path]:
    """The folders a link in a file of `folder` is tried against: it, every setting's maps and folder, data/, ROOT."""
    return [folder, *(t / "maps" for t in tops(data)), *tops(data), data, data.parent]


def plan(data: str | Path) -> list[tuple[Path, Path]]:
    """(old, new) for every file of the item folders whose stem is not a uuid4, in path order.

    The item folders of the data root `data`, or of each of its settings (tops()).
    """
    out = []
    for top in tops(data):
        for folder in FOLDERS:
            root = top / folder
            if root.is_dir():
                out += [(f, new_path(f.parent)) for f in data_files(root) if not is_uuid_name(f)]
    return out


def _saved_plan(data: Path) -> list[tuple[Path, Path]] | None:
    """The plan a migration that didn't finish left in `data` (None: none)."""
    f = data / PLAN_FILE
    if not f.is_file():
        return None
    return [(data / old, data / new) for old, new in json.loads(f.read_text(encoding="utf-8"))]


def _save_plan(data: Path, renames: list[tuple[Path, Path]]) -> None:
    """Keep the plan in `data` until the migration is done."""
    rows = [[old.relative_to(data).as_posix(), new.relative_to(data).as_posix()] for old, new in renames]
    (data / PLAN_FILE).write_text(json.dumps(rows, indent=2), encoding="utf-8")


class Links:
    """What a migration rewrites in a linking file: paths to renamed files, and tournament rounds named by stem."""

    def __init__(self, data: Path, renames: list[tuple[Path, Path]]) -> None:
        """The renames by old path, and the renamed scenarios' stems."""
        self.data = data
        self.by_path = {_key(old): new for old, new in renames}
        scenarios = [t / "scenarios" for t in tops(data)]
        self.stems = {
            old.stem.lower(): new.stem for old, new in renames if any(old.is_relative_to(s) for s in scenarios)
        }

    def path(self, s: str, bases: list[Path]) -> str | None:
        """`s` with its file renamed when it is a path (absolute, or relative to one of `bases`) to a renamed file."""
        if not s.lower().endswith(".json"):
            return None
        if s.startswith((f"{DATA}/", f"{FIGHT}/")):  # a portable path: on this data root, in the file's own folder
            tries = [str((self.data if s.startswith(DATA) else bases[0]).joinpath(*s.split("/")[1:]))]
        else:
            tries = [s] if _is_absolute(s) else [str(b / s) for b in bases]
        for t in tries:
            new = self.by_path.get(_key(t))
            if new is not None:
                cut = max(s.rfind("/"), s.rfind("\\")) + 1
                return s[:cut] + new.name
        return None

    def rewrite(self, value: object, bases: list[Path], *, rounds: bool = False) -> object:
        """`value` (a JSON value) with every link rewritten; `rounds`: a tournament file's own round lists too."""
        if isinstance(value, str):
            return self.path(value, bases) or value
        if isinstance(value, list):
            return [self.rewrite(v, bases) for v in value]
        if not isinstance(value, dict):
            return value
        out = {}
        for k, v in value.items():
            if rounds and k in ROUND_KEYS and isinstance(v, list):
                out[k] = [self.round_entry(r, bases) for r in v]
            else:
                out[k] = self.rewrite(v, bases)
        return out

    def round_entry(self, r: object, bases: list[Path]) -> object:
        """A tournament's round entry with its scenario rewritten: by stem, else as a path (in an object too)."""
        if isinstance(r, dict) and isinstance(r.get("scenario"), str):
            return {**r, "scenario": self.round_entry(r["scenario"], bases)}
        if isinstance(r, str):
            r = self.stems.get(r.lower(), r)
        return self.rewrite(r, bases)


def _is_absolute(s: str) -> bool:
    """A path absolute here or on another system (a drive letter, or a leading slash)."""
    return Path(s).is_absolute() or bool(re.match(r"^[A-Za-z]:[\\/]", s)) or s.startswith(("/", "\\"))


def _strings(a: object, b: object) -> list[tuple[str, str]]:
    """Every (old, new) pair of strings that differ between two JSON values of one shape."""
    if isinstance(a, str):
        return [(a, b)] if a != b else []
    if isinstance(a, list):
        return [p for x, y in zip(a, b, strict=True) for p in _strings(x, y)]
    if isinstance(a, dict):
        return [p for k in a for p in _strings(a[k], b[k])]
    return []


def rewrite_file(path: Path, links: Links, *, rounds: bool = False, dry_run: bool = False) -> bool:
    """Rewrite the links in one JSON file, keeping its text (indent, layout, newline) but for the strings changed.

    Each changed string is replaced as a JSON string in the text; when that doesn't give the expected JSON back (an
    odd escape), the file is written whole with its indent and newline. Returns whether it changed.
    """
    raw = path.read_bytes().decode("utf-8")
    try:
        old = json.loads(raw)
    except ValueError:
        return False
    bases = bases_of(links.data, path.parent)
    new = links.rewrite(old, bases, rounds=rounds)
    if new == old:
        return False
    text = raw
    for a, b in dict(_strings(old, new)).items():
        for ascii_only in (False, True):
            text = text.replace(json.dumps(a, ensure_ascii=ascii_only), json.dumps(b, ensure_ascii=ascii_only))
    if json.loads(text) != new:
        m = re.match(r"\{\r?\n( +)", raw)
        text = json.dumps(new, indent=len(m.group(1)) if m else 2, ensure_ascii=False)
        text = (text + ("\n" if raw.endswith("\n") else "")).replace("\n", "\r\n" if "\r\n" in raw else "\n")
    if not dry_run:
        _write_atomic(path, text)
    return True


def _write_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` through a temporary file in its folder (bytes: the newlines are the text's own)."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "wb") as fh:
        fh.write(text.encode("utf-8"))
    Path(tmp).replace(path)


def link_files(data: Path, logs: Path) -> list[tuple[Path, bool]]:
    """(file, is a tournament file) for every file whose links a migration rewrites."""
    out = []
    for top in tops(data):
        for folder in LINK_FOLDERS:
            root = top / folder
            if root.is_dir():
                out += [(f, folder == "tournaments") for f in data_files(root)]
    if logs.is_dir():
        out += [(f, False) for name in LOG_FILES for f in sorted(logs.rglob(name)) if f.is_file()]
    return out


ID_FILES = ("fight.state", "fight.settings")  # a fight folder's files that name fighters by id (with "version")
COMMANDS_FILE = "fight.commands"  # the fight's command log: JSON lines naming fighters by id, and sheets by path


def _stem_of(s: str) -> str:
    """The stem of a path as written (either separator)."""
    return s.replace("\\", "/").rsplit("/", 1)[-1].removesuffix(".json")


def _sheet_ids(sheets: object, links: Links, bases: list[Path]) -> dict[str, str]:
    """Old id -> new id of each sheet path in `sheets` that the migration renames (an id is a sheet's stem)."""
    out = {}
    for s in sheets if isinstance(sheets, list) else []:
        if isinstance(s, str) and (new := links.path(s, bases)) is not None:
            out[_stem_of(s)] = _stem_of(new)
    return out


def _read_json(path: Path) -> object:
    """A JSON file's value (None when it can't be read)."""
    try:
        return json.loads(path.read_bytes().decode("utf-8"))
    except OSError, ValueError:
        return None


def _replace_ids(path: Path, ids: dict[str, str], *, dry_run: bool) -> bool:
    """Every JSON string equal to an old id in `path` (keys and values) replaced by the new one, the text kept.

    Only a file written with `"version"` (by fighter id) is touched: one without holds names, which the migration on
    read resolves through the rewritten sheet paths. Returns whether it changed.
    """
    data = _read_json(path)
    if not ids or not isinstance(data, dict) or "version" not in data:
        return False
    raw = path.read_bytes().decode("utf-8")
    text = raw
    for old, new in ids.items():
        text = text.replace(json.dumps(old), json.dumps(new))
    if text == raw:
        return False
    json.loads(text)  # still JSON: the ids are plain stems
    if not dry_run:
        _write_atomic(path, text)
    return True


def _rewrite_commands(path: Path, ids: dict[str, str], links: Links, bases: list[Path], *, dry_run: bool) -> bool:
    """A command log with the renamed sheets' ids and paths rewritten (line by line: each line is a JSON value)."""
    try:
        raw = path.read_bytes().decode("utf-8")
    except OSError:
        return False
    out = []
    for line in raw.splitlines():
        try:
            value = links.rewrite(json.loads(line), bases)
        except ValueError:
            out.append(line)
            continue
        text = json.dumps(value, ensure_ascii=False)
        for old, new in ids.items():
            text = text.replace(json.dumps(old, ensure_ascii=False), json.dumps(new, ensure_ascii=False))
        out.append(text)
    text = "\n".join(out) + ("\n" if raw.endswith("\n") else "")
    if text == raw:
        return False
    if not dry_run:
        _write_atomic(path, text)
    return True


def _tournament_ids(path: Path, links: Links) -> dict[str, str]:
    """Old id -> new id of a tournament state's fighters whose own sheet the migration renames."""
    data = _read_json(path)
    record = data.get("tournament") if isinstance(data, dict) else None
    out = {}
    for f in (record or {}).get("fighters", []) if isinstance(record, dict) else []:
        if isinstance(f, dict) and isinstance(f.get("id"), str) and isinstance(f.get("sheet"), str):
            new = links.path(f["sheet"], [path.parent])
            if new is not None and f["id"] == _stem_of(f["sheet"]):
                out[f["id"]] = _stem_of(new)
    return out


def rewrite_ids(
    data: Path, logs: Path, links: Links, renames: list[tuple[Path, Path]], *, dry_run: bool = False
) -> None:
    """The renamed sheets' ids (their old stems) rewritten in the fight and tournament folders under `logs`.

    A fight folder's `fight.settings` and `fight.state` by the sheets its settings list (a folder without settings,
    the CLI's: every renamed fighter's id); a `tournament.json` by its fighters' own sheets. Files without `version`
    hold names and are left to the migration on read. Run before the links are rewritten (the old paths say which).
    """
    if not logs.is_dir():
        return
    every = {old.stem: new.stem for old, new in renames if any(old.is_relative_to(t / "fighters") for t in tops(data))}
    for state in sorted(logs.rglob(LOG_FILES[1])):
        _replace_ids(state, _tournament_ids(state, links), dry_run=dry_run)
    folders = {p.parent for name in (*ID_FILES, COMMANDS_FILE) for p in logs.rglob(name) if p.is_file()}
    for folder in sorted(folders):
        settings = _read_json(folder / ID_FILES[1])
        bases = bases_of(data, folder)
        ids = _sheet_ids(settings.get("sheets"), links, bases) if isinstance(settings, dict) else every
        for name in ID_FILES:
            if (folder / name).is_file():
                _replace_ids(folder / name, ids, dry_run=dry_run)
        if (folder / COMMANDS_FILE).is_file():
            _rewrite_commands(folder / COMMANDS_FILE, ids, links, bases, dry_run=dry_run)


def migrate(data: str | Path, logs: str | Path | None = None, *, dry_run: bool = False) -> list[tuple[Path, Path]]:
    """Give every non-uuid file of the item folders a uuid4 name and rewrite every link to it.

    Links (scenarios, tournaments, and the fight and tournament folders under `logs`, default `<data>/logs`), and a
    renamed sheet's fighter id in the fight and tournament states written by id (rewrite_ids()), are written first,
    with the plan kept in `data/.uuid-migration.json`, then the files are renamed and the plan removed: a rerun after
    a crash takes the same plan and finishes. `dry_run` writes nothing. Returns the (old, new) renames.
    """
    data = Path(data).resolve()
    logs = data / "logs" if logs is None else Path(logs).resolve()
    renames = _saved_plan(data) or plan(data)
    if not renames:
        return []
    links = Links(data, renames)
    if not dry_run:
        _save_plan(data, renames)
    rewrite_ids(data, logs, links, renames, dry_run=dry_run)
    for f, rounds in link_files(data, logs):
        rewrite_file(f, links, rounds=rounds, dry_run=dry_run)
    if dry_run:
        return renames
    for old, new in renames:
        if old.exists() and not new.exists():
            old.replace(new)
    (data / PLAN_FILE).unlink()
    return renames


def parser() -> argparse.ArgumentParser:
    """The command line's parser."""
    p = argparse.ArgumentParser(
        description="Give every fighter, map, scenario, tournament and tileset file a uuid4 name, and rewrite every "
        "link to it (scenarios, tournaments, fight and tournament folders)."
    )
    p.add_argument("--data", default=str(paths.DATA), help="the data folder (default: data/)")
    p.add_argument("--logs", help="the fight folders' folder (default: the data folder's logs/)")
    p.add_argument("--dry-run", action="store_true", help="print the renames, write nothing")
    return p


def main(argv: list[str] | None = None) -> int:
    """The command line: migrate, and print each old name with its new one."""
    args = parser().parse_args(argv)
    data = Path(args.data).resolve()
    renames = migrate(data, args.logs, dry_run=args.dry_run)
    lines = [f"{old.relative_to(data).as_posix()} -> {new.relative_to(data).as_posix()}" for old, new in renames]
    if not renames:
        lines = ["nothing to rename"]
    elif args.dry_run:
        lines.append("(dry run: nothing written)")
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
