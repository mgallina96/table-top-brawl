## Why

Setting up a scene takes a long command line today: the sheets, `--map`, `--creature` once per creature, `--place` per
fighter, `--zone` per side, `--side`/`--auto`/`--lethality` per name, then spawning objects by hand with `n`. A scene
worth playing twice ("dogs loose in the alley", "a death match in the pit") can't be kept or shared.

A **scenario** is that setup in a file: a map, the fighters and creatures already in it (with their cells, sides and
whether the AI plays them), objects on the ground, and **slots** for the fighters the player brings.

## What Changes

- **Scenario files** in `scenarios/*.json` (`schema.Scenario`):
  - `name`, an optional `briefing` (the scene in words, logged at the start), `map` and scene `tags`;
  - `fighters`: preset fighters, each a sheet path or a common creature id, with a cell, and optionally a side, `auto`
    (default true) and a lethality;
  - `objects`: common objects by name, each on a cell;
  - `slots`: places for the player's fighters, each with a `label`, an optional side, and a cell or a deploy zone
    (`auto` and lethality optional).
- **Checks:** `balance.lint_scenario()` → `(errors, warnings)`: the schema, a map that loads and lints clean, sheets
  that load, known creature ids and object names, cells on the map that don't block and aren't shared, zones that hold
  their slots, unique names, at least two fighters who aren't fixed. `R.load_scenario()` resolves the paths;
  `R.scenario_catalog()` lists a folder like `R.map_catalog()`.
- **The fight screen:**
  - `fight.py --scenario PATH|NAME [sheets...]`: the sheets fill the slots in order. Missing ones are chosen on a slot
    screen.
  - `fight.py` with no sheets at all opens a **scenario picker** (when `scenarios/` has a usable one): the list, a
    preview (briefing, the map's overview, who is in it, the slots), then a sheet per slot.
  - The fight starts with everything in place: presets on their cells, creatures spawned into the fight's folder,
    objects on the ground, slot fighters on their cells or in their zones (else the placement screen, as today). The
    log opens with "Scenario: <name>" and the briefing.
  - `--side`, `--auto`, `--lethality` and `--env` still win. `--map`, `--place`, `--zone`, `--creature` and
    `--resume` can't be combined with `--scenario`.
  - The scenario's path is saved in `fight.settings`; `--resume` needs nothing new, since everything it set is already
    in the settings and the fight state.
- **Three shipped scenarios** on the new maps: dogs in the alley, wolves in the park, a death match in the pit.

Not in this change: the editor (`scenario-editor`, next), win conditions and reinforcements (planned after), any
rating of a scenario's difficulty.

## Capabilities

### New Capabilities

- `scenarios`: the scenario file, its checks, and how the fight screen starts one.

### Modified Capabilities

None (the fight screen's existing behaviour without a scenario is unchanged).

## Impact

- **`schema.py`:** `Scenario`, `ScenarioFighter`, `ScenarioObject`, `Slot`.
- **`resolve.py`:** `SCENARIOS_PATH`, `load_scenario()`, `scenario_catalog()`, `resolve_scenario_path()`.
- **`balance.py`:** `lint_scenario()` (with hooks so the editor can lint what it holds in memory).
- **`fight.py`:** `--scenario`, `--scenarios`, `--fighters`; `ScenarioApp` (the picker and slot screens, run by
  `main()` before `FightApp`); `scenario_setup()`; `intro` log lines; `scenario` in `fight.settings`.
- **Data:** `scenarios/` with three files.
- **Tests:** `tests/test_scenarios.py` (schema, lint, loading, setup), `tests/test_data.py` (shipped scenarios lint
  clean), `tests/test_fight.py` (starting a scenario, the picker and slot screens, resume).
