## 0. Before starting

- [x] 0.1 Branch `changes/v2-fighter-ids` from `origin/v2` (not `main`); the PR goes against `v2`
- [x] 0.2 Read `docs/dev/engine.md` (Fight state, sheets), `docs/dev/narration.md`, `docs/dev/fight-screen.md` (logs
  and fight folders, resume), `docs/dev/scenarios.md` (objectives, tournaments), `docs/dev/ai.md`

## 1. The id and the state (engine)

- [x] 1.1 `resolve.py`: `fid(c)` (raises without `_id`); `load()` sets `_id = Path(path).stem`; `creature_sheet()`
  sets `_id = file_slug(name)`; `check_scene(chars)` (unique ids naming both files and `fights-uuid-names`, unique
  names as today)
- [x] 1.2 `fight.state` by id: `load()` looks up `FIGHT["status"][fid]`, `save_all()` writes it, `forget_status(ids)`;
  `_write_fight()` writes `"version": 2`
- [x] 1.3 Every status reference by id: `relate()` / `get_range()` / `set_range()` / `sync_ranges()` / `_PLACED`,
  the pin branch, `submit()` (`submission_by`, `submission_hold.by`), `compel()` (`by`, `target`),
  `forget_target(c, gone_id)`, `flee()`, `obeys()`, `compel_target_problem()`, `cleanup()` / `let_go()` and the
  holder lookups (`o["name"] != h["name"]`, `pinned_by == h["name"]`), `side_of()` (`sides[fid(c)]`),
  `move_block()` / `_held_still()`'s scene dict, `enemies_adjacent()` users' `ignore` lists, `positions_prose()`'s
  relation lookups (names still said)
- [x] 1.4 `name_index(folder, sheets=())` and the name-keyed state migration in `open_fight(folder, grid=None,
  sheets=())` (design Decision 6): keys and references translated, unresolved dropped with the stderr line; the
  legacy leftover translated when `load()` adopts it
- [x] 1.5 `spawn_creature()` writes `FN.new_path(out_dir)`; docstring loses "names are identities everywhere"
- [x] 1.6 Grep `src/` for `["name"] ==`, `["name"] !=`, `["name"]]`, `["name"]:` and `.get("name")` on fighters, and
  sort each hit into identity (to `fid()`) or display (stays); the inventory in design.md Context is the checklist

## 2. The outcome and the CLI

- [x] 2.1 `_new_event()` and the skipped turn: `actor` / `target` ids, `names`; a helper `name_ref(ev, c)` used by
  `released`, `kept_down_by`, `contests[].vs`, `moved.toward` / `away` / `dragging` / `ally`, `flanked_by`,
  `compelled.target`; `band()`'s `range` and `pinned_by` by id
- [x] 2.2 The 15 tag flag sites write `f"{fid(c)}:{tag}"`; the prose flags keep names; `summary_flag()`,
  `_flag_said_elsewhere()` (compares the subject with `e["target"]`), `_tagged_flag_words()`, `_beat_flag()` and every
  sentence in `summary()` / `beat()` that prints a fighter field read the name from `e["names"]`
- [x] 2.3 CLI: `_act_scene()` uses `check_scene()`; `_held_sheets_error()` and `_compel_args()` by id (the
  `--compel-target` and `status --actor` match name or id); `cmd_options`, `cmd_range`, `cmd_initiative`,
  `cmd_status`, `cmd_spawn_creature` print ids with `names`; `main()` passes the resolved sheet arguments to
  `open_fight(..., sheets=...)`

## 3. AI, rating, balance

- [x] 3.1 `ai.py`: `lethal`, `acts`, `holder_name()` (returns an id), `victims`, `byname`, `_must_targets`, the move
  simulation's range save and restore, the `stop` / `way` / potential cache keys, `situation_key`, the rollout's turn
  order, `Repeats`, `Recent`, the stall clock by id; the four tie-breaks keep the name
- [x] 3.2 `rating.py`: `fresh()` passes ids `fighter` / `opponent`; `DUEL_SIDES`, `pickers`, `acts`, the memory by id
- [x] 3.3 `balance.py`: `fighter(sheet, name, fid=None)` and `baseline()` set `_id`; `give(..., "pinned", by)`
  stores `fid(by)`; `simulate()` reads `who` as the id (`attacker`, `defender`)

## 4. Scenarios and tournaments

- [x] 4.1 `objectives.py`: `ScenarioState` by id with `names`; `met()` by id; outcome texts through `names`;
  `from_json()` translates a name-keyed state with a name -> id map
- [x] 4.2 `tournament.py`: fighter records get `id` (stem of the file `sheet_for()` would give, without writing it);
  `members`, `status`, `control`, `killed`, each match's `fighters`, `sides`, `start_knockdowns` by id; `fighter()` /
  `members()` / `open_match()` by id; `"version": 2`; `load()` translates a state without it
- [x] 4.3 `filenames.migrate()`: rewrite renamed sheets' ids in version-2 `fight.state`, `fight.settings` and
  `tournament.json` under `--logs`, keeping each file's indent and newline

## 5. Fight screen

- [x] 5.1 `fight.py`: `order`, `init_keys`, `last_action`, `last_target`, `target_id`, `compel_id`, `by_id()`,
  `remove_fighter()`, `join_blocker()` (`check_scene()`), `cleanup()` marks, the dry-run scene copy,
  `positions_line()`, the stale pin check, `bring_wave()`, `spawn_creature()`'s return, `_setup_chars()` (`refs` by
  id), `_main_pairs()` / `_main_place()` / `--auto` (name or id in, id stored), `unknown_entries()` (ids; "no sheet
  for X (deleted?)")
- [x] 5.2 `fight.settings`: `sides`, `lethal`, `auto` by id with `"version": 2`; `load_settings()` translates an
  old file through `R.name_index(folder)`; `_open_main_fight()` passes the sheets to `open_fight()`
- [x] 5.3 `ui/fight/*`: `auto.py` (`memory`, `recent`, `varied`, `move_key`, `ai_note`, `select_pick`),
  `actions.py` (`set_target()`), `roster.py` (`roster_lines`, the holder lookup), `map.py`, `start.py`
  (`PlacementScreen` undo, `SidesScreen`), `tournament.py` (control, auto checkboxes, `resumed_match_app()` sides);
  every widget still labelled by name
- [x] 5.4 `mapview.py`: `_start_cells`, the frames, `dragging`, `moved` by id; labels by name
- [x] 5.5 Editor: strip `_id` with `_path` where a loaded sheet is written (`editor.py`, `ui/editor/records.py`)

## 6. Tests

- [x] 6.1 `conftest.py`: `make_char` writes `<name>.json` (id = name); `sheet()` sets `_id = name`
- [x] 6.2 New `tests/test_fighter_ids.py`, sheets in uuid-named files: ids from stems; range, pin, choke, compel
  (`actor`, `choose`), `forget_target` on flee and on death, interrupt `released`, `kept_down_by`, sides and lethality
  overrides; the record's id fields and `names`; summary and beat identical to a run with name stems; suggestions
  identical (fight-ai scenario); a rename keeps state; duplicate stems refused; `fid()` raises without `_id`
- [x] 6.3 Migration tests with fixtures under `tests/fixtures/data/logs_v1/` (an old CLI `fight.state`, a fight
  folder with old `fight.settings` and scenario state, an old `tournament.json`, a pre-fight-state folder): each
  spec scenario in fight-state, fight-screen, scenarios and tournaments; the unresolved name's stderr line; a dry
  run leaves the file alone
- [x] 6.4 `test_filenames.py`: the id rewrite (data-file-names, "A fight state follows the rename") and idempotence
- [x] 6.5 `tests/invariants.py`: references are ids (fight-invariants); `test_properties.py` runs once on
  uuid-named copies
- [x] 6.6 Update the fixture-based tests that assert names in ranges, pins, holds, compulsions, flags, outcome
  fields, sides, `ScenarioState` and tournament state (their ids are the fixtures' stems); `test_creatures.py`'s
  spawn file names
- [x] 6.7 `uv run pytest tests/test_frozen_ai.py` passes unchanged (no refreeze: a change there is a bug of this
  change); no roster rating rerun (decisions and draws are unchanged)
- [x] 6.8 `uv run python tests/select.py --run --full` (the change touches every layer)

## 7. Docs

- [x] 7.1 `docs/dev/engine.md`: Fight state (ids, `fid()`, `version`, the migration, `name_index()`), sheets (`_id`
  in memory), the status keys that hold ids; drop "Names are the keys, so a renamed sheet loses its state"
- [x] 7.2 `docs/dev/narration.md`: `names`, id fields, `<id>:<tag>` flags, prose flags still names
- [x] 7.3 `docs/dev/cli.md`: printed ids and `names`, name-or-id arguments, `open_fight(..., sheets=)`
- [x] 7.4 `docs/dev/fight-screen.md` (settings by id, resume warning), `docs/dev/scenarios.md` (`ScenarioState`,
  tournament state), `docs/dev/ai.md` (keys by id, tie-breaks by name), `docs/dev/testing.md` (`make_char` ids,
  `test_fighter_ids.py`, the migration fixtures)
- [x] 7.5 Manual: `docs/manual/command-line.md` (the outcome's `actor` / `target` are ids, `names`, flags
  `<id>:<event>`), `docs/manual/playing.md` (resume: a renamed sheet keeps its state; old fights still resume);
  rerun `uv run python docs/manual/generate.py`; no screenshot changes (nothing on screen changes)
- [x] 7.6 CLAUDE.md: one rule that bites ("fighters are referred to by `R.fid(c)`, never by name, in state, outcomes
  and maps; names are display")
