"""The fight folder's files and the start menu's helpers, free of Textual.

What the start menu's presenters read (a fight folder's saved settings, a sheet's name and its card, the sheets and
scenarios a folder offers, a file as a picker shows it) and the constants they share with the fight screen. They
lived in `fights.fight`, which loads Textual; `fights.fight` re-exports every name here, so `F.load_settings()` and
the others keep working.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from rich.text import Text

from fights.engine import balance as B
from fights.engine import filenames as FN
from fights.engine import objectives as OB
from fights.engine import playout as PO
from fights.engine import resolve as R
from fights.engine.vocab import STATS

DELAY = 0.8  # default seconds between an auto fighter's pick showing and it being played, so the log can be followed
MIN_FIGHTERS = 2  # a fight needs at least this many fighters who can fight (a trap doesn't count)
ZONE_NUMS = 4  # a deploy zone's numbers: X1,Y1,X2,Y2 (two opposite corners)
SETTINGS = "fight.settings"  # in the fight's folder; not *.json, so nothing takes it for a sheet
SETTINGS_VERSION = 2  # sides, lethal, auto and scenario_state by fighter id; a file without "version" holds names
NBSP = "\u00a0"

FOLDER_OPTIONS = {  # the per-folder options and the constant each defaults to (settings.activate() sets them)
    "maps": ("fights.engine.resolve", "MAPS_PATH"),
    "scenarios": ("fights.engine.resolve", "SCENARIOS_PATH"),
    "tournaments": ("fights.engine.resolve", "TOURNAMENTS_PATH"),
    "campaigns": ("fights.engine.resolve", "CAMPAIGNS_PATH"),
    "worlds": ("fights.engine.resolve", "WORLDS_PATH"),
    "fighters": ("fights.engine.resolve", "FIGHTERS_PATH"),
}
zone_rect = PO.zone_rect
# a path as a save writes it and reads it (save-repo): $DATA/, $FIGHT/, $SAVES/ forms; they live in filenames.py,
# which session.py, tournament.py and world.py import (this module imports playout, which imports them)
portable = FN.portable
located = FN.located


def load_settings(folder: str | Path) -> dict:
    """A fight folder's saved settings.

    A fight folder's saved settings: {sheets (absolute paths), sides, lethal, attitude, goal, env, auto, delay,
    motion_speed, map, zones, scenario, scenario_name}. One without `attitude` has no attitude override, one without
    `goal` no goal zones (goal-zones: {fighter id: zone as a scenario writes it}). A file
    from before `auto` was saved loads with no auto fighters, one from before `delay` with the default delay, one
    without `motion_speed` (or with a value that isn't a positive number) at motion speed 1, one
    from before `map` on the default arena (None), one from before `zones` with no deploy zones, one from before
    `scenario` with none (None), one from before scenario objectives with no `objectives` / `waves` /
    `scenario_state` (None: the fight ends as one without a scenario), one from before `round` in round 1. One
    without `version` keys its fighters by name: `sides`, `lethal`, `auto` and `scenario_state` are translated to
    ids (R.name_index(folder); a name it doesn't know is dropped).
    """
    path = Path(folder) / SETTINGS
    data = R.read_json(
        path,
        [
            (
                FileNotFoundError,
                lambda _e: f"{folder}: no {SETTINGS} (not a fight folder, or a fight from before settings were saved)",
            ),
            (ValueError, lambda e: f"{path}: invalid JSON ({e})"),
        ],
    )
    data = FN.located_tree(data, folder)  # the paths as this machine finds them (save-repo: portable forms)
    if "version" not in data:
        data = _settings_ids(data, R.name_index(folder))
    return {
        "sheets": list(data.get("sheets", [])),
        "sides": dict(data.get("sides", {})),
        "lethal": dict(data.get("lethal", {})),
        "attitude": dict(data.get("attitude") or {}),
        "goal": {i: list(z) for i, z in (data.get("goal") or {}).items() if isinstance(z, list)},
        "env": str(data.get("env", "")),
        "auto": list(data.get("auto", [])),
        "delay": data.get("delay", DELAY),
        "motion_speed": _motion_speed(data.get("motion_speed")),
        "map": data.get("map"),
        "scenario": data.get("scenario"),
        "scenario_name": data.get("scenario_name"),
        "objectives": data["objectives"] if isinstance(data.get("objectives"), list) else None,
        "waves": list(data.get("waves") or []) if isinstance(data.get("waves"), list) else [],
        "scenario_state": data.get("scenario_state") if isinstance(data.get("scenario_state"), dict) else None,
        "round": data["round"] if isinstance(data.get("round"), int) and data["round"] >= 1 else 1,
        "zones": {  # as written: a 5th number is the zone's level (the map turns them into cells: _main_zones())
            str(s): (*zone_rect(r[:2], r[2:4]), *r[4:])
            for s, r in dict(data.get("zones") or {}).items()
            if isinstance(r, list) and len(r) in {ZONE_NUMS, ZONE_NUMS + 1} and all(isinstance(v, int) for v in r)
        },
    }


def _motion_speed(value: object) -> float:
    """A saved `motion_speed`: a positive finite number, else 1 (the default)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0:
        return float(value)
    return 1.0


def _settings_ids(data: dict, index: dict[str, str]) -> dict:
    """load_settings(): a settings file written with names (no `version`), its fighters by id through `index`."""
    out = dict(data)
    for key in ("sides", "lethal", "attitude"):
        out[key] = {index[n]: v for n, v in dict(data.get(key) or {}).items() if n in index}
    out["auto"] = [index[n] for n in data.get("auto") or [] if n in index]
    if isinstance(data.get("scenario_state"), dict):
        out["scenario_state"] = OB.migrate_state(data["scenario_state"], index)
    return out


def map_file(path: str, folder: str | Path | None = None) -> str:
    """A map's file as the picker shows it: relative to the maps folder when it is under it, else its name."""
    try:
        return Path(path).relative_to(Path(folder)).as_posix() if folder is not None else Path(path).name
    except ValueError:
        return Path(path).name


def scenario_raw(path: str | Path) -> dict:
    """A scenario file's record as written (balance.lint_scenario() lints this, not load_scenario()'s)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def lint_scenario_file(path: str | Path, *, warn: bool = True) -> tuple[list[str], list[str]]:
    """balance.lint_scenario() of a file on disk (its own errors when it can't be read); `warn` False: errors only."""
    try:
        data = scenario_raw(path)
    except (OSError, ValueError) as e:
        return [f"can't read the scenario ({e})"], []
    return B.lint_scenario(data, path, warn=warn)


def scenario_sort_key(entry: dict) -> tuple[str, str]:
    """A catalog entry's place in a scenario list: by the scenario's name (any case), else its file name."""
    sc = entry.get("scenario")
    name = sc.get("name") if isinstance(sc, dict) else None
    file = Path(entry["path"]).name
    return (str(name or file).casefold(), file)


def scenario_entries(folder: str | Path) -> list[dict]:
    """The scenarios of `folder` (R.scenario_catalog()), each loaded one linted, in alphabetical order.

    R.scenario_catalog(folder) with each loaded scenario linted for errors only (lint_scenario_file(), warn False: a
    map's warnings are slow and the list never shows them): one with lint errors gets `error` (its first message) and
    stays listed, unusable. Sorted by name, any case (scenario_sort_key(): one that doesn't load by its file name). A
    missing folder raises SystemExit.
    """
    out = []
    for e in R.scenario_catalog(folder):
        entry = e
        if e["scenario"] is not None:
            errors, _ = lint_scenario_file(e["path"], warn=False)
            if errors:
                entry = {**e, "error": errors[0]}
        out.append(entry)
    return sorted(out, key=scenario_sort_key)


def picker_scenarios(folder: str | Path) -> tuple[list[dict], str | None]:
    """The scenario picker's entries (scenario_entries()) and, when none is usable, why, for the menu to say.

    The reason starts "no usable scenario in <folder>" and goes on with the real error: what stopped the folder
    loading (a missing folder, a common pool that doesn't load), or the first broken scenario's name and error, with
    how many more are broken. An empty folder has no more to say.
    """
    lead = f"no usable scenario in {folder}"
    try:
        entries = scenario_entries(folder)
    except SystemExit as e:
        return [], f"{lead}: {e.code}" if isinstance(e.code, str) and e.code else lead
    if any(e["scenario"] is not None and not e["error"] for e in entries):
        return entries, None
    if not entries:
        return entries, lead
    first = entries[0]
    sc = first.get("scenario")
    name = (sc.get("name") if isinstance(sc, dict) else None) or Path(first["path"]).name
    more = f" (and {len(entries) - 1} more)" if len(entries) > 1 else ""
    return entries, f"{lead}: {name}: {first['error']}{more}"


def sheet_options(folder: str | Path) -> list[tuple[str, str]]:
    """The sheets the slot screen offers: (name, absolute path) of every sheet under `folder` that loads.

    The sheets the slot screen offers: (name, absolute path) of every sheet under `folder` (R.data_files() order)
    that loads; none for a missing folder.
    """
    out = []
    try:
        files = R.data_files(folder)
    except SystemExit:
        return out
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except OSError, ValueError:
            continue
        if isinstance(data, dict) and R.schema.load_error(data) is None:
            out.append((data["name"], str(f.resolve())))
    return out


def sheet_name(path: str | Path) -> str | None:
    """The `name` of the sheet in `path`, or None when it can't be read."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    return data.get("name") if isinstance(data, dict) else None


def sheet_card(path: str | Path | None) -> Text:
    """The slot screen's Fighter pane for the sheet in `path`.

    The slot screen's Fighter pane for the sheet in `path` (None: "(choose a sheet)"): the name, tier and style,
    the six stats, HP and stamina as a fight starts them (R.fresh_status()), initiative and speed, what they hold,
    and how many actions of their own. It only reads the file.
    """
    if path is None:
        return Text("(choose a sheet)", style="dim")
    name = Path(path).name
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return Text(f"can't read {name} ({e})", style="red")
    if err := R.schema.load_error(data):
        return Text(f"{name}: {err}", style="red")
    status = R.fresh_status(data)
    out = Text(end="")
    out.append(data["name"], style="bold")
    out.append(f"\n{data.get('tier') or '-'} · {data.get('style') or '-'}", style="dim")
    out.append("\n")
    for i, s in enumerate(STATS):  # a stat and its value never part on a narrow pane
        out.append(f"{'  ' if i else ''}{s}{NBSP}", style="bold")
        out.append(str(data["stats"][s]))
    out.append(
        f"\nHP{NBSP}{status['max_hp']} · stamina{NBSP}{status['max_stamina']}"
        f"\ninitiative{NBSP}{R.initiative_of(data)} · speed{NBSP}{R.speed(R.Fighter.stub(data, status))}"
    )
    if held := status.get("holding"):
        out.append(f"\nholding {R.held_label(held)}")
    if packed := R.pack_label(R.Fighter.stub(data, status)):
        out.append(f"\n{packed}")
    if worn := R.worn_label(R.Fighter.stub(data, status)):
        out.append(f"\n{worn}")
    n = len(data.get("actions") or [])
    out.append(f"\n{n} own action{'' if n == 1 else 's'}", style="dim")
    return out
