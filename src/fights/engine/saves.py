"""Save games of a chronicle: whole copies of its folder, kept in its own `saves/` folder (the `save-games` change).

Engine only (no Textual). A save is everything in the chronicle's folder but `saves/`, the lock and the DM's
heartbeat (the log, the state, every place's fight folder, a fight in progress included), copied into
`saves/<kind>-<id>/` beside a `meta.json` written last. Kinds: `auto` (one per day, `auto-day<day>`, the last KEEP
kept), `quick` (one slot), `backup` (one slot: the chronicle as it stood before the last load) and `named` (a slug of
the name and a number). `save()` writes one, `list_saves()` lists them in the Load screen's order, `delete()` removes a
named one, `load()` rewinds the chronicle to one after writing the backup, `autosave_due()` is the autosave rule that
`Chronicle.write()` applies after each command.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import re
import shutil
from pathlib import Path

from fights.engine import world as W

FOLDER = "saves"  # in a chronicle's folder
META = "meta.json"  # in each save's folder, written last
TMP = ".tmp"  # a save being written (or left by a crash): never listed, removed by the next save of its slot
STAGE = "load.tmp"  # the save being loaded, staged while the backup is written (its own slot may be the backup)
HEARTBEAT = "chronicle.dm"  # the DM app's presence file (dm-tools): a fact of the table, not of the story
AUTO, QUICK, BACKUP, NAMED = "auto", "quick", "backup", "named"
KINDS = (BACKUP, QUICK, AUTO, NAMED)  # the Load screen's order of kinds
KEEP = 10  # autosaves kept: those of the highest days
QUICK_ID, BACKUP_ID = f"{QUICK}-{QUICK}", f"{BACKUP}-{BACKUP}"
SLUG_MAX = 40
NO_SAVE = "no such save"
NO_QUICK = "no quick-save yet"
NO_SAVES = "no saves yet"
DM_HERE = "the DM is at the table: ask them to load"
DM_LOADED = "The DM loaded a save."
IN_PLACE = "the party is in a place: load when they are back on the map"
QUICK_SAVED = "Quick-saved."
LABELS = {BACKUP: "before loading", QUICK: "quick-save", AUTO: "autosave"}


def saves_dir(folder: str | Path) -> Path:
    """The chronicle's saves folder."""
    return Path(folder) / FOLDER


def skipped(path: Path) -> bool:
    """A path of the chronicle's folder that no save holds: the saves, the lock, the heartbeat, a temporary file."""
    if path.name in {FOLDER, W.LOCK_FILE, HEARTBEAT}:
        return True
    return path.is_file() and path.suffix == TMP


def slug(name: str) -> str:
    """A named save's id part: lower case, other runs a hyphen ("Before the docks!": before-the-docks)."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:SLUG_MAX].strip("-") or "save"


def auto_id(day: int) -> str:
    """The autosave slot of `day`."""
    return f"{AUTO}-day{day}"


def half_words(meta: dict) -> str:
    """A save's day and half in words: "day 7, by night"."""
    return f"day {meta['day']}, by {meta['half']}"


# ---------------------------------------------------------------------------- what a save says of itself


def _party(folder: Path, header: dict, state: dict) -> list[dict]:
    """Each party fighter as the chronicle keeps them: {name, hp, max_hp, dead} (hp None when the sheet is gone)."""
    shell = W.Chronicle(folder, {}, header | {"opening": state}, [])  # no entry: nothing is applied or written
    out = []
    for fid in state.get("party", []):
        try:
            status = shell.fresh(fid)
            hp, top = status.get("hp"), status.get("max_hp")
        except OSError, ValueError, KeyError, SystemExit:
            hp = top = None
        out.append({"name": shell.name_of(fid), "hp": hp, "max_hp": top, "dead": fid in state.get("dead", [])})
    return out


def _world_of(header: dict, world: dict | None) -> dict | None:
    """The chronicle's world for the names of its maps: `world`, else read from the header's file (None: unreadable)."""
    if world is not None:
        return world
    with contextlib.suppress(SystemExit, KeyError, OSError, ValueError):
        return W.load_world(W.world_file(header))
    return None


def meta_of(folder: str | Path, kind: str, name: str | None = None, world: dict | None = None) -> dict:
    """The meta.json of a save of the chronicle in `folder` as its files stand now (its state file, its header)."""
    folder = Path(folder)
    header, _ = W.read_log(folder)
    state = json.loads((folder / W.STATE_FILE).read_text(encoding="utf-8"))
    clock = state["clock"]
    mid = state["at"]["map"]
    rec = _world_of(header, world)
    cur = state.get("current") or {}
    return {
        "kind": kind,
        "name": name if kind == NAMED else LABELS[kind],
        "seq": state["seq"],
        "clock": clock,
        "day": W.day_of(clock),
        "half": "night" if W.night(clock) else "day",
        "map": mid,
        "map_name": W.map_name(rec, mid) if rec is not None else mid,
        "place": cur.get("place"),
        "place_name": cur.get("name"),
        "party": _party(folder, header, state),
        "made": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def party_words(meta: dict) -> str:
    """A save's party as the Load screen says it: "Aida 20/30, Zoie 12/24, Thug dead"."""
    out = []
    for f in meta.get("party", []):
        if f.get("dead"):
            out.append(f"{f['name']} dead")
        elif f.get("hp") is None:
            out.append(f["name"])
        else:
            out.append(f"{f['name']} {f['hp']}/{f['max_hp']}")
    return ", ".join(out)


def where_words(meta: dict) -> str:
    """Where a save is: the place in progress's name, else the map's."""
    return meta.get("place_name") or meta.get("map_name") or meta.get("map") or ""


def made_words(meta: dict) -> str:
    """When a save was made, as the Load screen says it: "3 Nov 14:02"."""
    try:
        when = dt.datetime.fromisoformat(meta["made"])
    except KeyError, TypeError, ValueError:
        return ""
    return f"{when.day} {when:%b %H:%M}"


def label(meta: dict) -> str:
    """A save's name on the Load screen: its kind's ("quick-save", "autosave"), or the name it was given."""
    return meta.get("name") or LABELS.get(meta.get("kind"), "save")


# ---------------------------------------------------------------------------- writing, listing, deleting


def _copy_chronicle(src: Path, dst: Path) -> None:
    """Every file and folder of the chronicle in `src` that a save holds, copied into `dst` (made)."""
    dst.mkdir(parents=True)
    for p in src.iterdir():
        if skipped(p):
            continue
        if p.is_dir():
            shutil.copytree(p, dst / p.name)
        else:
            shutil.copy2(p, dst / p.name)


def _write_slot(folder: Path, sid: str, meta: dict) -> dict:
    """The chronicle copied into slot `sid` (the caller holds the lock): a temporary folder, meta.json last, swapped."""
    root = saves_dir(folder)
    tmp = root / f"{sid}{TMP}"
    if tmp.exists():  # a crash's leftover
        shutil.rmtree(tmp)
    _copy_chronicle(folder, tmp)
    meta = {**meta, "id": sid}
    (tmp / META).write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    final = root / sid
    if final.exists():
        shutil.rmtree(final)
    tmp.rename(final)
    return meta


def _named_id(folder: Path, name: str) -> str:
    """A new named save's id: the name's slug and the next number for it (named-docks-1, named-docks-2, ...)."""
    stem = f"{NAMED}-{slug(name)}"
    taken = [0]
    root = saves_dir(folder)
    if root.is_dir():
        for p in root.iterdir():
            m = re.fullmatch(re.escape(stem) + r"-(\d+)", p.name)
            if m and p.is_dir():
                taken.append(int(m.group(1)))
    return f"{stem}-{max(taken) + 1}"


def slot_id(folder: str | Path, kind: str, name: str | None = None, day: int | None = None) -> str:
    """The slot a new save of `kind` goes to (an autosave's `day`; a named save's `name`)."""
    if kind == AUTO:
        if day is None:
            msg = "an autosave needs its day"
            raise ValueError(msg)
        return auto_id(day)
    if kind == NAMED:
        return _named_id(Path(folder), name or "save")
    if kind in {QUICK, BACKUP}:
        return f"{kind}-{kind}"
    msg = f"unknown kind of save: {kind!r}"
    raise ValueError(msg)


def save(folder: str | Path, kind: str, name: str | None = None, *, world: dict | None = None) -> dict:
    """Save the chronicle in `folder` as a save of `kind` (a named one called `name`), under its lock; its meta.

    Nothing is written to the chronicle's log. An autosave is the day's (`auto-day<day>`, overwritten), followed by the
    retention (only the KEEP of the highest days stay).
    """
    folder = Path(folder)
    with W.locked(folder):
        meta = meta_of(folder, kind, name, world)
        sid = slot_id(folder, kind, name, meta["day"])
        meta = _write_slot(folder, sid, meta)
    if kind == AUTO:
        prune(folder)
    return meta


def read_meta(path: Path) -> dict | None:
    """A save folder's meta.json (None: none, or unreadable: the save isn't whole)."""
    try:
        meta = json.loads((path / META).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    return meta if isinstance(meta, dict) else None


def _number(meta: dict) -> int:
    """A named save's number (the last part of its id; 0 for none)."""
    found = re.search(r"-(\d+)$", meta.get("id", ""))
    return int(found.group(1)) if found else 0


def _ordered(metas: list[dict]) -> list[dict]:
    """The Load screen's order: the backup, the quick-save, the autosaves by day, the named saves, newest first."""
    out = []
    for kind in KINDS:
        mine = [m for m in metas if m.get("kind") == kind]
        if kind == AUTO:
            mine.sort(key=lambda m: int(m.get("day", 0)), reverse=True)
        else:
            mine.sort(key=lambda m: (m.get("made", ""), _number(m)), reverse=True)
        out += mine
    return out


def list_saves(folder: str | Path) -> list[dict]:
    """Every whole save of the chronicle in `folder` (its meta with `id` and `path`), in the Load screen's order."""
    root = saves_dir(folder)
    if not root.is_dir():
        return []
    out = []
    for p in root.iterdir():
        if not p.is_dir() or p.name.endswith(TMP):
            continue
        meta = read_meta(p)
        if meta is None:
            continue
        out.append(meta | {"id": p.name, "path": str(p)})
    return _ordered(out)


def find(folder: str | Path, sid: str) -> dict | None:
    """The save `sid` of the chronicle in `folder`, or None."""
    return next((m for m in list_saves(folder) if m["id"] == sid), None)


def delete(folder: str | Path, sid: str) -> bool:
    """Delete the named save `sid`; False when there is no such named save (the others can't be deleted)."""
    meta = find(folder, sid)
    if meta is None or meta.get("kind") != NAMED:
        return False
    shutil.rmtree(meta["path"])
    return True


def prune(folder: str | Path) -> list[str]:
    """Only the KEEP autosaves of the highest days kept; the ids deleted."""
    autos = [m for m in list_saves(folder) if m.get("kind") == AUTO]
    gone = autos[KEEP:]
    for m in gone:
        shutil.rmtree(m["path"])
    return [m["id"] for m in gone]


# ---------------------------------------------------------------------------- loading


def _clear_chronicle(folder: Path) -> None:
    """The chronicle's own files and place folders removed (its saves, its lock and the heartbeat stay)."""
    for p in folder.iterdir():
        if p.name in {FOLDER, W.LOCK_FILE, HEARTBEAT}:
            continue
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()


def load(folder: str | Path, sid: str, *, world: dict | None = None) -> dict:
    """Rewind the chronicle in `folder` to the save `sid`, under its lock; the save's meta.

    The save is staged first; then the chronicle as it stands is written as the backup (so loading the backup swaps
    the two), its own files and place folders are removed and the save's are copied in. Nothing is written to the
    log: the caller reopens the chronicle from disk (Chronicle.load()), which trusts the copied state file.
    A ValueError when there is no such save.
    """
    folder = Path(folder)
    meta = find(folder, sid)
    if meta is None:
        raise ValueError(NO_SAVE)
    stage = saves_dir(folder) / STAGE
    with W.locked(folder):
        if stage.exists():
            shutil.rmtree(stage)
        shutil.copytree(meta["path"], stage)
        _write_slot(folder, BACKUP_ID, meta_of(folder, BACKUP, world=world))
        _clear_chronicle(folder)
        for p in stage.iterdir():
            if p.name == META:
                continue
            if p.is_dir():
                shutil.copytree(p, folder / p.name)
            else:
                shutil.copy2(p, folder / p.name)
        shutil.rmtree(stage)
    return meta


def loaded_words(meta: dict) -> str:
    """The screen's line after a load: "Loaded: day 5, by day."."""
    return f"Loaded: {half_words(meta)}."


def saved_words(meta: dict) -> str:
    """The screen's line after a save: "Quick-saved.", "Saved: docks.", or an autosave's "Saved: day 7, by day."."""
    if meta.get("kind") == QUICK:
        return QUICK_SAVED
    if meta.get("kind") == NAMED:
        return f"Saved: {meta.get('name')}."
    return f"Saved: {half_words(meta)}."


def backup_after(folder: str | Path, when: float) -> bool:
    """The backup was written after `when` (a time.time()): someone loaded a save since."""
    try:
        return (saves_dir(folder) / BACKUP_ID / META).stat().st_mtime >= when
    except OSError:
        return False


# ---------------------------------------------------------------------------- the autosave rule


def autosave_due(before: int, after: int) -> bool:
    """A command that took the clock from `before` to `after` is autosaved: it reached a later day's day half."""
    return after % W.HALF_DAYS == 0 and W.day_of(after) > W.day_of(before)


def load_refusal(folder: str | Path) -> str | None:
    """Why the players' screens can't load now: a DM app is at the table (its heartbeat is fresh), else None."""
    from fights.engine import dm as DM  # noqa: PLC0415  dm imports world, which imports this module lazily

    return DM_HERE if DM.present(folder) else None
