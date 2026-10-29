> **V2, change 1 of 8** (see `docs/v2/plan.md`): based on and merged into branch `v2`, not `main`.

## Why

A fighter's display name is its identity everywhere a fight refers to it. `fight.state` keys every status by
`c["name"]` (`R.save_all()`, `R.load()`), and inside a status `range` is keyed by the other fighter's name,
`pinned_by`, `submission_by`, `submission_hold.by`, `compelled.by` and `compelled.target` hold names, and
`forget_target(c, gone)` compares names. The same goes for everything built on top: the fight screen's `sides`,
`lethal`, `auto` (in `fight.settings`), its turn `order`, `init_keys`, `last_action`, `last_target`, the selected
target; the scenario state (`refs`, `seen`, `started`, `fled`, `aftermath`); the tournament state (`status`,
`control`, `killed`, `members`, each match's `fighters`, `sides`, `start_knockdowns`); the AI's `Repeats`, `Recent`,
stall clock and cache keys; rating's `DUEL_SIDES`, pickers and acts; the outcome record's `actor`, `target`, the
`<name>:<tag>` flags, `released`, `moved.toward`, `dragging`, `flanked_by`, `compelled.target`, `contests[].vs`.

So renaming a sheet in the editor loses its fight state (the resume warns "no sheet named X (renamed?)"), two
fighters may never share a name even where the story wants it, rating and balance must rename their copies
("Fighter", "Opponent", "Attacker", "Defender", "Bystander") to keep the maps apart, and `spawn_creature()` documents
that "names are identities everywhere". The files themselves already moved to `<uuid4>.json`
(`data-file-names`): the id is there, only unused. V2's `FightState(fighters={id: Fighter})`
(`v2-fight-state-value`) needs it.

## What Changes

- **A fighter's id is its sheet file's stem.** `R.load(path)` sets `c["_id"] = Path(path).stem` (in memory only,
  like `_path`; never written to a sheet). Shipped sheets get their uuid; fixtures and hand-dropped files their
  readable stem (`aida_grassi`); spawned creatures the stem of the file `spawn_creature()` writes. Sheets built in
  memory (`creature_sheet()`, `balance.fighter()`, `balance.baseline()`, the tests' `sheet()`) are given one. One
  accessor, `R.fid(c)`, reads it everywhere.
- **Ids are unique in a scene**, checked where names are checked today (`_act_scene()`, the fight screen's
  `_main_chars()` and `join_blocker()`, tournaments). Names stay unique too, as a display rule (the narrator must
  tell two wolves apart), so spawned creatures keep their numbered names.
- **Every reference in the fight state uses ids**: the `fight.state` keys, `range` keys, `pinned_by`,
  `submission_by`, `submission_hold.by`, `compelled.by`, `compelled.target`, `let_go` stays a flag. The engine's
  `_PLACED` hint, `forget_target()`, `relate()`, `holders`, `obeys()`, `sync_ranges()` and every `o["name"] ==` /
  `{o["name"]: o}` used as identity switch to `fid()`.
- **The outcome record uses ids** for `actor`, `target`, `released`, `moved.toward` / `moved.away`, `moved.dragging`, `moved.ally`,
  `flanked_by`, `compelled.target`, `contests[].vs`, `kept_down_by`, the `range` and `pinned_by` inside
  `actor_state` / `target_state`, and the subject of every `<subject>:<tag>` flag (`<id>:down`, ...). A new field
  `names` (`{id: name}` for every fighter the record mentions) lets `summary()`, `beat()` and tools say them. The
  prose flags ("B loses 2 HP to bleeding", "A is kept down by B") stay sentences with names: they are display, and
  `v2-typed-events` replaces the whole flags list.
- **Every JSON the CLI prints** names fighters by id with a `names` map (`act`, `skip`, `options`, `range`,
  `initiative`, `status`). The command lines still take names (or files, or stems), and `--compel-target`,
  `--side`, `--lethality`, `--auto`, `--place` and `status --actor` accept a name or an id.
- **The fight screen and the scenario, tournament, AI, rating and balance code** key by id: `sides`, `lethal`,
  `auto`, `order`, `init_keys`, `last_action`, `last_target`, `target_name` / `compel_name` (renamed `target_id` /
  `compel_id`), the animation frames, `ScenarioState`, `TournamentState`, `Repeats`, `Recent`, the stall clock, the
  AI caches, `DUEL_SIDES`. What the user sees (the log, the roster, the narration, the map labels) still shows names.
  The AI's tie-breaks keep sorting by name, so no decision changes.
- **Old files migrate on read, one way.** `fight.state`, `fight.settings` and `tournament.json` get `"version": 2`;
  a file without it holds names and is translated on open (Design, Migration) through a name index built from the
  sheets the fight lists, its folder's own sheets and `data/fighters/`. It is written back in the new form on the
  next save. A name nothing resolves is dropped with a message on stderr. `fights-uuid-names` also rewrites the ids
  of the sheets it renames inside `fight.state`, `fight.settings` and tournament states.
- **`spawn_creature()` writes `<uuid4>.json`** (`FN.new_path()`) instead of `wolf_1.json`, so a creature's id can't
  meet a hand-dropped sheet's stem. Old fight folders' `wolf_1.json` still load (their id is `wolf_1`).
- **What a player sees:** renaming a sheet no longer loses its state (the resume warning becomes "no sheet for X
  (deleted?)"); the CLI's JSON carries ids and `names`; `fight.state` files have id keys. Seeded results don't change:
  no draw moves, no AI decision moves.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-state`: statuses keyed by id; the version marker; the migration of name-keyed files.
- `action-resolution`: the range cache keyed by the other's id.
- `grappling`: `pinned_by` (and the holds) record the id.
- `compulsion`: the compulsion's `by` and forced `target` are ids.
- `narration-output`: `actor`, `target` and the fighter fields of the record are ids, plus `names`; tag flags are
  `<id>:<tag>` and are said through `names`.
- `resolve-cli`: printed JSON by id with `names`; name-or-id arguments.
- `creatures`: instance files get uuid names; names stay numbered for display, not identity.
- `fight-ai`: the sides override is keyed by id.
- `fight-screen`: auto fighters (and sides, lethality) kept by id; the resume warning.
- `scenarios`: the scenario state holds ids.
- `tournaments`: the tournament state keys fighters by id.
- `data-file-names`: the uuid migration rewrites fighter ids in fight folders.
- `fight-invariants`: every reference in a status is an id.

## Impact

- `src/fights/engine/resolve.py`: `fid()`, `load()`, `open_fight()`, `save_all()`, `forget_status()`, `name_index()`
  and the name-keyed state migration, `relate()`, `set_range()`, `sync_ranges()`, `_PLACED`, `side_of()`, the pin,
  hold and compulsion writers, `forget_target()`, `cleanup()`, `_new_event()`, `band()`, every flag site, `summary()`
  / `beat()` / `summary_flag()` (names through `e["names"]`), `spawn_creature()`, `creature_sheet()`, the `cmd_*`
  outputs and argument matching.
- `src/fights/engine/ai.py` (about 31 identity uses), `rating.py` (6), `balance.py` (`fighter()`, `baseline()`,
  `give()`, `simulate()`'s flag parsing), `objectives.py` (`ScenarioState`), `tournament.py` (fighter records,
  state, `sheet_for()`), `filenames.py` (`migrate()`).
- `src/fights/fight.py`, `src/fights/ui/fight/*.py`, `src/fights/ui/mapview.py`: every fighter-keyed structure.
- Editor: `_id` stripped like `_path` where a loaded sheet is written back (`editor.py`, `ui/editor/records.py`).
- Tests: `conftest.py` (`make_char` writes `<name>.json` so its id is its name; `sheet()` sets `_id`), a new
  `tests/test_fighter_ids.py`, the fixture-based tests that assert names in ranges, pins and flags (fixtures have
  readable stems, so their ids differ from their names), migration fixtures under `tests/fixtures/data/`.
- Docs: `docs/dev/engine.md`, `cli.md`, `narration.md`, `fight-screen.md`, `scenarios.md`, `ai.md`, `testing.md`;
  manual `command-line.md`, `playing.md`.
- No data edit, no schema change for sheets, no AI snapshot refreeze, no rating rerun.
