## Context

- **`fight.py main()`** builds a fight from the command line: sheets (`R.load`), `--creature` (`R.spawn_creature()`
  into the fight's folder `creature_dir`), `--place` (`R.place()`), `--zone` (`parse_zone()`, `zone_problem()`),
  `--side`/`--lethality`/`--auto`, `--env`, `--map`, then `FightApp(...)`. The map picker (`MapPickScreen`) runs inside
  `FightApp`, which needs its fighters at construction.
- **Deploy zones** are per side (`FightApp.zones`, `{side: (x1, y1, x2, y2)}`); a fighter on their own can't have one.
- **The ground:** `R.spawn_object(name, count, at=, grid=)` puts common objects on cells; `R.save_pool()` writes them.
- **`fight.settings`** keeps `sheets` (absolute paths, spawned creatures' sheets in the fight's folder included),
  `sides`, `lethal`, `env`, `auto`, `delay`, `map`, `zones`; the statuses and the ground are in `fight.state`.
- **Map files** are found by `R.map_catalog()`, linted by `balance.lint_map()`.

## Goals / Non-Goals

**Goals:**
- A scene set up once, played many times, from one file.
- Starting one is a short command, or none at all (`fight.py` alone).
- The editor (next change) can lint a scenario it holds in memory with the same function.

**Non-Goals:**
- Win conditions, objectives, reinforcements (a later change).
- Rating a scenario's difficulty.
- Constraints on what a slot accepts (any sheet fits any slot).
- Editing scenarios (`scenario-editor`).

## Decisions

### 1. The file

An example (the shipped `dogs_in_the_alley.json` has three dogs and no sheet):

```json
{
  "name": "Dogs in the Alley",
  "briefing": "Three guard dogs, off the chain, between you and the avenue.",
  "map": "alley.json",
  "tags": [],
  "fighters": [
    {"creature": "guard_dog", "at": [22, 4], "side": "dogs"},
    {"creature": "guard_dog", "at": [24, 6], "side": "dogs"},
    {"sheet": "fighters/aida_grassi.json", "at": [27, 8], "side": "dogs", "auto": true, "lethality": "down"}
  ],
  "objects": [{"name": "iron pipe", "at": [6, 6]}, {"name": "brick", "at": [10, 9]}],
  "slots": [
    {"label": "First in", "side": "players", "zone": [1, 3, 4, 6]},
    {"label": "Second in", "side": "players", "zone": [1, 3, 4, 6]}
  ]
}
```

- **`schema.Scenario`** (strict like the other models; `_`-prefixed keys are notes): `name` (required), `briefing`
  (optional text), `map` (required), `tags` (scene tags, default `[]`), `fighters`, `objects`, `slots` (each default
  `[]`).
- **`ScenarioFighter`:** exactly one of `sheet` (a path) or `creature` (a common creature id); `at` (required: presets
  are placed); `side`, `auto` (default true: presets are usually the AI's), `lethality` (`R.LETHALITY`).
- **`ScenarioObject`:** `name` (a common object, any case) and `at`.
- **`Slot`:** `label` (required, shown on the slot screen), `side`, `auto` (default false), `lethality`, and at most one
  of `at` (a cell) or `zone` (`[x1, y1, x2, y2]`, inclusive). Neither: placed like any fighter without a cell.
- **Paths:** `map` is tried relative to the scenario's folder, then `R.MAPS_PATH`, then the project folder (`R.HERE`);
  `sheet` relative to the scenario's folder, then `R.HERE`. `R.resolve_scenario_path(raw, folder, bases)` does it and
  returns None when nothing exists.

### 2. Loading and checks

- **`R.load_scenario(path)`** → the record plus `path`, `map_path` (absolute, or None for the default arena) and each
  preset's absolute `sheet`; a missing file, bad JSON or a schema error is a `SystemExit` naming the file. It loads
  no sheet and spawns nothing.
- **`R.scenario_catalog(folder)`** → `[{path, scenario, error}]` in `data_files()` order, a broken file kept with its
  reason (like `map_catalog()`), never raising for one. `R.SCENARIOS_PATH = HERE / "scenarios"`.
- **`balance.lint_scenario(data, path=None, *, grid_for=None, sheet_for=None, creatures=None, objects=None)`** →
  `(errors, warnings)`. The hooks default to disk (`R.load_map`, `R.load`, `R.common_creatures()`,
  `R.common_objects()`); the editor passes its in-memory versions.
  - **Errors:** every schema message; the map not found, or with `lint_map()` errors; a sheet not found or rejected by
    `R.load`; an unknown creature id or object name; a cell off the map or on a blocking cell; two fighters or slots on
    one cell; a zone off the map, or with fewer free standable cells than the slots that use it; slots of one side
    with two different zones ("slots of players use two zones"); a zone on a slot with no side ("a zone needs a
    side"); two presets with the same name (sheets; creatures get unique names when spawned); fewer than two fighters
    who aren't fixed, presets and slots together ("a scenario needs at least two fighters who aren't fixed").
  - **Warnings:** no slots ("nothing for the player to fill") and the map's own lint warnings, prefixed "map: ".

### 3. Starting a scenario

- **`--scenario PATH|NAME`:** a file, else a scenario in `--scenarios DIR` (default `R.SCENARIOS_PATH`) whose file stem
  or `name` matches (any case). Loaded and linted; any error is `p.error` with each message.
- **Refused with it:** `--resume`, `--map`, `--place`, `--zone`, `--creature` ("--scenario sets the map, the cells and
  the creatures"). Kept: `--side`, `--auto`, `--lethality`, `--env` (added to the scenario's tags), `--seed`,
  `--delay`, `--tiles`, `--motion`, `--callouts`, `--auto-place`, `--logs`, `--no-log`.
- **Sheets on the command line** fill the slots in order. More than the slots: `p.error("the scenario has 2 slots")`.
  Fewer: the slot screen asks for the rest (the given ones shown filled).
- **`fight.py` with no sheets, no `--creature` and no `--resume`:** when `--scenarios DIR` has a usable scenario, the
  picker opens; otherwise the old "need at least two characters".
- **`ScenarioApp`** (a small Textual app in `fight.py`, run by `main()` before `FightApp`, so `FightApp` still gets its
  fighters at construction):
  - **Pick screen** (`ScenarioPickScreen`, skipped with `--scenario`): an `OptionList` of the catalog, broken ones
    dimmed and unusable ("can't use x.json: <first error>"); a preview: name, map name and size, the briefing, the map
    by `overview_text()` with the presets and slots drawn, the presets (name, side, AI), the slots (label, side).
  - **Slot screen** (`SlotScreen`): a row per slot (label, side, cell or zone) with a `Select` of the sheets in
    `--fighters DIR` (default `fighters/` next to `resolve.py`, `R.data_files()` order, by sheet name); a name already
    taken by a preset or another slot is refused ("Aida Grassi is already in the scene"). Enter starts once every slot
    is filled; Esc goes back to the picker (or quits with `--scenario`); ctrl+q quits. Nothing is written before the
    fight starts.
  - It returns `(scenario path, sheet paths)` or None (quit).
- **`scenario_setup(sc, slot_files, creature_dir, grid)`** (after `R.open_fight(creature_dir)`, before `FightApp`):
  1. load the preset sheets, then the slot sheets (`R.load`; the folder is new, so everyone is fresh);
  2. spawn each preset creature into `creature_dir` (`R.spawn_creature(cid, creature_dir, taken)`, in file order, so
     two guard dogs are `Guard dog` and `Guard dog 2`);
  3. place every preset and every slot with `at` (`R.place()`);
  4. the zones of the slot sides → `FightApp.zones`;
  5. spawn the objects on their cells (`R.spawn_object(name, at=cell, grid=grid)`), then `R.save_all(chars, pool=True)`;
  6. sides, lethality and auto from the presets and slots, then the command line's on top;
  7. `env` = the scenario's tags + `--env`.
  It returns `(chars, sides, lethal, auto, zones, env, map_path, intro)`.
- **The log:** `FightApp(..., intro=[...])` writes "Scenario: Dogs in the Alley" and the briefing (dimmed) first, like
  `pending_log`.
- **Placement:** slot fighters without a cell go through the placement screen (zones first) unless `--auto-place`, as
  today; presets never do.
- **Settings:** `fight.settings` gains `scenario` (the absolute path, None otherwise; older files load with None),
  shown in the sub-title as the scenario's name. Resume restores everything from the existing fields; the scenario
  isn't re-read.

### 4. Shipped scenarios

- `scenarios/dogs_in_the_alley.json`: the alley, three guard dogs (side `dogs`) by the avenue, an iron pipe and a brick
  on the ground, two slots in a zone by the street.
- `scenarios/wolves_in_the_park.json`: the park, a wolf alpha and three wolves (side `pack`) by the pond, a baseball bat
  by a bench, three slots in a zone by the north gate.
- `scenarios/death_match.json`: the pit, two blade traps by the central pit, a katana and a frying pan in the middle,
  two slots on opposite sides (`red` at the north gate, `blue` at the south gate).

## Risks / Trade-offs

- **A sheet moved or renamed** breaks a scenario that names it: the lint says which, and the picker dims it.
- **`ScenarioApp` is a second Textual app** run before the fight's. It keeps `FightApp` unchanged (it still gets its
  fighters at construction) at the cost of a brief screen switch.
- **Presets default to `auto: true`:** a preset the player wants to play needs `"auto": false` (or `A` in the fight).

## Open Questions

None.
