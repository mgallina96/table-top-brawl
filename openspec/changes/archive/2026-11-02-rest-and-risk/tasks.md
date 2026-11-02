## 0. Before starting

- [x] 0.1 Read `world-and-chronicle`'s final design (or its archived specs) and rename this change's hooks to match:
  the map's turn length field, the clock, the chronicle's commands, events, `Dice`, party status after a fight, the
  world screen's DM view

## 1. Data and lint

- [x] 1.1 `schema.py`: `risk` (rows of `0`-`9`/`.`), `areas` (`rows`, `legend` of `{name, encounters}`) and
  `encounters` on an overworld map, entries `{scenario, weight (>= 1, default 1), when (day|night)}`, field help for
  the manual's generated reference; `party_zone` on a scenario
- [x] 1.2 `balance.py`: the world lint's encounter checks (risk without a table, an unresolved or broken scenario, no
  slot, no or too small `party_zone`, an unknown area glyph; warnings for an area painted nowhere and a table with no
  night entry on a short-turn map); the scenario lint's `party_zone` checks
- [x] 1.3 Tests, one per scenario: a painted dock, a wrong character, the docks' table, risk with nothing to meet, a
  zone too small, a camp in the clearing, off the map

## 2. Rest

- [x] 2.1 `src/fights/engine/rest.py`: `slept(status)` (beside `tournament.recover()`, `KEPT_WOUND` and `RESET_KEYS`
  reused), `short_rest(status)`, the clock helpers (next day half)
- [x] 2.2 The chronicle: `short_rest` flag (ready at the start), the `wait` and `sleep` commands on overworld maps,
  `sleep` refused on a long-turn map, long turns' sleep after the roll; in a world no HP back after a fight
- [x] 2.3 Tests, one per scenario of `world-rest`: a city and a region, a short rest, never above the max, a second
  wait, a full night, sleeping by day, no sleep on the region map, a week on the road, hurt after a fight

## 2b. Wounds

- [x] 2b.1 The `mend` step (`engine/steps/`, schema, lint, `expected()`), the `Mended` event and its words, the status
  key `mended`, the roll `mend_check` in `dice.ROLLS`, `use.mend` in `use_held`; following the step, event and status
  key recipes in `docs/dev/engine.md` and `docs/dev/narration.md`; `balance.scenario()` gives the target a knockdown
- [x] 2b.2 Common data: `first aid kit` in the common objects, `patch_up` in the common actions; mirror both folders
  into the skill's `references/common_actions/` and `references/common_objects/`
- [x] 2b.3 `rest.slept()` clears `mended` and `charges_used`
- [x] 2b.3a Action `charges`: schema field and help, the status key `charges_used` (status key recipe), spent in
  `resolve` when an action is played, refused when none is left, cleared by `fresh_status()`, `campaign.carry()` and
  `tournament.recover()`; the action list's "1/2"; the lint's unlimited-healing warning; the brawl-character skill's
  references explain `charges`
- [x] 2b.3b Data: `charges` on Aria Calder's `field_dressing` (2) and `full_patch_up` (1); `uv run fights-balance`
  shows no unlimited-healing warning left
- [x] 2b.4 The chronicle's `use` command (a recovery action on the party outside a fight, consumables from hand or
  pack, only limited actions, charges spent, no clock, no roll for an encounter) and its key on the world screen
- [x] 2b.5 Tests, one per scenario: one wound tended, the last wound, not twice a day, a clumsy hand, nothing to tend,
  a first aid kit, patched up by hand, nothing a kit can do, a kit by the fire, tomorrow then, no free top-up, only
  recovery, twice a day, spent on a miss, a new fight, between campaign steps, Aria's dressing, help is limited
  already
- [x] 2b.6 If the AI's decisions change, refreeze `tests/test_frozen_ai.py` (that file only)

## 3. Encounters

- [x] 3.1 `dice.py`: `encounter`, `encounter_pick`, `camp_cell` in `ROLLS`
- [x] 3.2 `rest.py`: `cell_risk()`, `path_risk()` (average rounded half up), `table_at()`, `pick()` (time filter,
  weights in file order), `camp_cells()` (free standable cells of the zone, row order)
- [x] 3.3 The chronicle: the roll on sleep and on long turns, the pending rest saved and resumed, the fight started
  with the whole living party placed in `party_zone`, the outcome applied (win: the sleep; else a rough night; nobody
  alive: party lost)
- [x] 3.4 Events `Waited`, `ShortRest`, `Slept`, `Ambushed`, `Encountered`, `RoughNight` with their words, following
  the chronicle's event recipe and `docs/dev/narration.md` (no digits, never "turn")
- [x] 3.5 Tests, one per scenario of `world-encounters`: a safe camp, an unlucky night, the average of the road,
  walking the city by day, weighted, only by day, placed at random, ambushed and won, driven off, resumed mid-ambush,
  the narrator's night

## 4. Screens

- [x] 4.1 The world screen: `wait` and `sleep` keys, the DM view's heat overlay and the cursor's area and chance
- [x] 4.2 The editor's map form: the risk and area layers, the area legend with its tables, the default table; the
  scenario form's `party_zone` in the placer
- [x] 4.3 Tests (`tui_editor` / `tui_fight`): the docks glow, painting risk, an area table, marking the camp

## 5. Docs

- [x] 5.1 Manual: the world page (wait, sleep, the short rest, long turns, encounters), `maps.md` (risk, areas,
  encounter tables), `scenarios.md` (`party_zone`), `editor.md` (the layers, the party zone), `keys.md`, the objects and actions pages (mending); rerun
  `uv run python docs/manual/generate.py`
- [x] 5.2 Screenshots: rerun the map form's and the world screen's recipes with `docs/manual/screenshots.py --only
  NAME` where the layers show
- [x] 5.3 `docs/dev/`: why the average of the road, why the encounter roll is drawn even when the table filters to
  nothing (seeded dice don't shift), the pending rest's invariant (owed until the fight's outcome)
- [x] 5.4 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
