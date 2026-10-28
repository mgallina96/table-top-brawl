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
from pathlib import Path

from fights.engine import paths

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


def data_files(root: str | Path) -> list[Path]:
    """Every .json file under `root`, recursively, in path order.

    Every .json file under `root`, recursively, in path order (so the merged list is stable); hidden files
    and folders are skipped. A file `root` is just itself.
    """
    root = Path(root)
    if root.is_file():
        return [root]
    if not root.is_dir():
        msg = f"{root}: no such folder"
        raise SystemExit(msg)
    return sorted(
        (
            f
            for f in root.rglob("*.json")
            if f.is_file() and not any(p.startswith(".") for p in f.relative_to(root).parts)
        ),
        key=lambda f: f.relative_to(root).as_posix(),
    )


def files_named(name: str, root: str | Path | None) -> list[Path]:
    """Every file called `name` under `root` (data_files(): subfolders, hidden ones skipped); [] without the folder."""
    if root is None or not Path(root).is_dir():
        return []
    return [f for f in data_files(root) if f.name == name]


def find_moved(path: str | Path, root: str | Path | None) -> Path | None:
    """The file `path` names, followed when it moved to another subfolder of `root`.

    `path` itself when it is a file; else, when its name is a uuid name (`<uuid4>.json`, unique by construction), the
    single file of that name under `root` (resolved); None when there is none, or several (a botched copy), or the
    name is a readable one (two `alley.json` may coexist, so it is never searched).
    """
    p = Path(path)
    if p.is_file():
        return p
    if not is_uuid_name(p):
        return None
    hits = files_named(p.name, root)
    return hits[0].resolve() if len(hits) == 1 else None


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


def plan(data: str | Path) -> list[tuple[Path, Path]]:
    """(old, new) for every file of the item folders under `data` whose stem is not a uuid4, in path order."""
    out = []
    for folder in FOLDERS:
        root = Path(data) / folder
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
        scenarios = data / "scenarios"
        self.stems = {old.stem.lower(): new.stem for old, new in renames if old.is_relative_to(scenarios)}

    def path(self, s: str, bases: list[Path]) -> str | None:
        """`s` with its file renamed when it is a path (absolute, or relative to one of `bases`) to a renamed file."""
        if not s.lower().endswith(".json"):
            return None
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
    bases = [path.parent, links.data / "maps", links.data, links.data.parent]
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
    for folder in LINK_FOLDERS:
        root = data / folder
        if root.is_dir():
            out += [(f, folder == "tournaments") for f in data_files(root)]
    if logs.is_dir():
        out += [(f, False) for name in LOG_FILES for f in sorted(logs.rglob(name)) if f.is_file()]
    return out


def migrate(data: str | Path, logs: str | Path | None = None, *, dry_run: bool = False) -> list[tuple[Path, Path]]:
    """Give every non-uuid file of the item folders a uuid4 name and rewrite every link to it.

    Links (scenarios, tournaments, and the fight and tournament folders under `logs`, default `data/logs`) are
    written first, with the plan kept in `data/.uuid-migration.json`, then the files are renamed and the plan
    removed: a rerun after a crash takes the same plan and finishes. `dry_run` writes nothing. Returns the
    (old, new) renames.
    """
    data = Path(data).resolve()
    logs = data / "logs" if logs is None else Path(logs).resolve()
    renames = _saved_plan(data) or plan(data)
    if not renames:
        return []
    links = Links(data, renames)
    if not dry_run:
        _save_plan(data, renames)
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
