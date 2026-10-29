## Context

- **Where names are identities today** (inventory, `src/`):
  - `resolve.py`: `load()` reads `FIGHT["status"].get(data["name"])`, `save_all()` writes `f["status"][c["name"]]`,
    `forget_status(names)`; `relate()` / `get_range()` key `st(c)["range"]` by `b["name"]`; `pinned_by` (set in the
    pin branch, `st(target)["pinned_by"] = actor["name"]`, and by `balance.give()`), `submission_by` and
    `submission_hold["by"]` (`submit()`), `compelled["by"]` and `["target"]` (`compel()`), `forget_target(c, gone)`,
    `obeys()`, `side_of()` (`sides[c["name"]]`), `_PLACED` (name -> status, `set_range()`'s hint), `sync_ranges()`,
    `cleanup()`'s `changed` list and notes, the CLI's `_act_scene()` / `_held_sheets_error()` / `_compel_args()`
    (`by_name = {c["name"]: c}`); the outcome: `_new_event()` (`actor`, `target`), the skipped turn (`actor`),
    `band()` (the status's `range`, `pinned_by`), `released`, `kept_down_by`, `contests[].vs`, `moved.toward` /
    `away` / `dragging`, `flanked_by`, `compelled.target`, and 15 `"<name>:<tag>"` flag sites read back by
    `summary_flag()` (`f.rpartition(":")`).
  - `ai.py` (about 31 uses): `lethal.get(c["name"])`, `acts.get(c["name"])`, `holder_name()`, `victims`,
    `_must_targets`, the move simulation's range save and restore, the `stop` / `way` / potential cache keys,
    `situation_key`, the turn order in the rollout (`names.index(n)`), `Repeats` (history key `(name, action_id,
    fp)`), `Recent`, the stall clock (`fighters[c["name"]]`). Four tie-breaks sort by name (`min(holders, key=...
    h["name"])`, `seen`, `order()`, `foes`).
  - `rating.py`: `DUEL_SIDES = {"Fighter": ..., "Opponent": ...}`, `pickers` and `acts` by name, `Repeats` by name;
    `fresh()` renames both copies so a mirror duel's two sheets differ.
  - `balance.py`: `fighter(sheet, name)`, `baseline(level, name="Baseline")`, `scenario()` renames its copies
    "Attacker", "Defender", "Bystander" (a second copy of the defender); `give(..., "pinned", by)`; `simulate()`
    parses `who:tag` flags against those names.
  - `objectives.py`: `ScenarioState.refs` (preset id -> name), `fled`, `started`, `seen`, `aftermath`,
    `aftermath_cycle`; `met()`'s `by_name`; outcome texts `f"{name} is down"`.
  - `tournament.py`: fighter records `{name, sheet, creature, auto}`; entrants' `members` (names); `status`,
    `control`, `killed`, each match's `fighters`, `sides`, `start_knockdowns`; `fighter(name)`, `sheet_for(name)`
    (writes `participants/<slug>.json` for a numbered copy or a creature), `open_match()` copies `carried[n]` into
    `fight["status"][n]`.
  - `fight.py` and `ui/fight/*`: `fight.settings` `sides`, `lethal`, `auto` (by name; `sheets` are paths);
    `order`, `init_keys`, `last_action`, `last_target`, `target_name`, `compel_name`, `by_name()`, `memory`
    (Repeats), `recent`, `varied`, `ai_note["actor"]`, `remove_fighter()`, `join_blocker()`, `unknown_entries()`
    ("no sheet named X (renamed?)"), `_main_pairs()` / `_main_place()` / `--auto`, `PlacementScreen`'s undo
    stack, `SidesScreen`, `bring_wave()`, the roster's `roster_lines`; `mapview.py`'s `_start_cells`, animation
    frames keyed by `ev["actor"]` / `ev["target"]`, `moved` names.
- **What is display only and stays a name:** `log.txt` and `narration.txt` (free text, never read back), the
  summary, the beat, the prose flags, the map labels (`label_of()`), the roster rows, explanations, lint messages,
  `positions_prose()`.
- **Files:** sheets, maps, scenarios, tournaments and tilesets are `<uuid4>.json` in `data/` (`filenames.py`,
  `fights-uuid-names`). Fixtures (`tests/fixtures/data/fighters/aida_grassi.json`, ...) and `make_char`'s
  `a.json` have readable stems. Spawned creatures are `<fight folder>/wolf_1.json` (`file_slug(name)`), tournament
  copies `<tournament>/participants/<slug>.json`. A sheet has no `id` field.

## Goals / Non-Goals

**Goals:**
- One identity per fighter in a fight, stable across a rename, used by every reference the engine, the apps and the
  saved files keep.
- Every old `fight.state`, `fight.settings` and `tournament.json` still loads.
- Same dice, same decisions: seeded results and the AI reference snapshots don't move.

**Non-Goals:**
- Allowing two fighters with the same display name in one fight (names stay unique within a fight: the author's decision).
- Changing `log.txt`, `narration.txt` or the summary's words.
- Typed events (`v2-typed-events`) or the state value (`v2-fight-state-value`): flags stay strings, the state stays
  in `current_status` and `R.FIGHT`.
- Ids for objects (they stay named; the ground is a list).

## Decisions

### 1. The id is the sheet file's stem

`R.load(path)` sets `c["_id"] = Path(path).stem`; `R.fid(c)` returns `c["_id"]` (a `KeyError` when missing: no
fallback to the name, which would hide a missed site).

- Shipped sheets: their uuid. Already unique by construction, and never renamed by the editor (a rename changes
  `name`, not the file), so a rename keeps the fight state.
- Fixtures and hand-dropped files: the readable stem (`aida_grassi`). Sheets load from any file name, as today.
- In memory, without a file: `creature_sheet(tpl, name)` sets `_id = file_slug(name)` (overwritten by `load()`
  when the sheet is written and loaded); `balance.fighter(sheet, name, fid=None)` sets `fid or file_slug(name)`
  (`attacker`, `defender`, `bystander`, `fighter`, `opponent`), `baseline()` likewise.
- `_id` is in memory only, like `_path`: `editor.py` (line 699, 1169) and `ui/editor/records.py` (630, 839) strip it
  when they write a sheet back.

Alternatives:
- **An `id` field in each sheet**, written by a migration and by the editor's New/Copy. More robust against a file
  being renamed by hand, but it touches every sheet, the schema, the skill, the editor's Copy (a fresh id) and
  `fights-uuid-names`; and the file name is already the uuid. Rejected: two sources of the same identity.
- **The resolved path.** Unique, but changes when a folder moves (`find_moved()` exists for that) and is long in
  every outcome. Rejected.
- **A fresh uuid per fight instance.** Breaks resume (the next run would mint new ones) unless stored per path: the
  stem already is that.

### 2. Unique ids, still unique names

`R.check_scene(chars)` refuses two fighters with the same id ("two fighters have the id 'aida_grassi' (PATH, PATH):
give one a uuid name with fights-uuid-names") and keeps today's refusal of two with the same name. Called by
`_act_scene()` (instead of its `len({c["name"]...})` check), `place` / `range` / `options`' scenes, `_main_chars()`,
`join_blocker()` and the tournament's match setup. The same file twice was already refused (same name).

Names stay unique because the narrator, the log, the roster and `--auto NAME` must tell fighters apart. So
`spawn_creature()` keeps numbering ("Wolf 1", "Wolf 2", unique against `taken` names and the folder's sheets), and
tournaments (`balance.numbered()`, `sheet_for()`) keep their numbered copies. Only the justification ("names are identities
everywhere") goes.

### 3. Spawned creatures get uuid files

`spawn_creature()` writes `FN.new_path(out_dir)` instead of `out / f"{file_slug(name)}.json"`, so a creature's id
can never meet a readable stem in the same scene (`wolf_1.json` spawned next to a hand-dropped `wolf_1.json` sheet in
`--fighters`). Old folders' `wolf_1.json` still load, with id `wolf_1`. `cmd_spawn_creature` already prints each
`path`. Tournament `participants/<slug>.json` copies keep their names: the tournament finds them by name
(`sheet_for()`), and they are one per tournament name.

Alternative: keep slug files and rely on Decision 2's check. Rejected: the collision is cheap to rule out.

### 4. What carries ids, what carries names

- **State** (every `current_status` key that points at a fighter): `range` keys, `pinned_by`, `submission_by`,
  `submission_hold.by`, `compelled.by`, `compelled.target`. `forget_target(c, gone_id)`, `forget_status(ids)`.
- **Outcome record**: `actor`, `target`, `released`, `kept_down_by`, `contests[].vs`, `moved.toward` / `away` /
  `dragging` / `ally`, `flanked_by`, `compelled.target`, the states' `range` and `pinned_by`; plus `names: {id: name}` for
  every fighter the record mentions (the actor and target always; built by `_new_event()` and filled as fields are
  set, through one helper `name_ref(ev, c)` that records the name and returns the id).
- **Flags**: the 15 tag flags become `f"{fid(c)}:{tag}"`; `summary_flag()` / `_beat_flag()` look the subject up in
  `e["names"]` (`rpartition(":")` already splits on the last colon; a uuid or a stem has none). The prose flags
  ("B loses 2 HP to bleeding", "B is held in a choke", "A is kept down by B", "B's guarding absorbs part of it",
  "A drops a bottle") keep names: they are sentences, `summary()` reads their name prefix as display, and
  `v2-typed-events` removes them. Rewording them as `<id>:<tag>` now would be churn that change deletes.
- **Rolls' parts** keep `flanked by NAME` (a label, display).
- **The fight screen**: `sides`, `lethal`, `auto` (in memory and in `fight.settings`), `order`, `init_keys`,
  `last_action`, `last_target`, `target_id`, `compel_id`, `by_id()` (replacing `by_name()`), the placement screen's
  undo stack, the roster's line keys, `mapview`'s frames and `_start_cells`; shown through each fighter's name.
- **AI, rating, balance**: every map and cache key in the inventory. The four tie-breaks keep `o["name"]`: names are
  unique in a scene, and sorting by id would reorder ties and move decisions (and the frozen snapshots).
- **Scenario state**: `refs` (preset id -> fighter id), `fled`, `started`, `seen`, `aftermath`, `aftermath_cycle` by
  id, plus `names: {id: name}` recorded when a fighter is first seen, so an outcome text about someone gone ("Aida
  Grassi is down") still has the name.
- **Tournament state**: each fighter record gets `id` (the stem of the file its matches load: its own sheet, else its
  `participants/` copy, computed without writing it); `members`, `status`, `control`, `killed`, each match's
  `fighters`, `sides`, `start_knockdowns` by id. Entrants (teams, or a solo fighter's entrant) stay keyed by entrant
  name: an entrant is not a fighter, and slots, `winner`, `tiebreak`, `seeds` are about entrants.

### 5. Command lines take names, print ids

Arguments still name sheets the way they do (`FN.lookup()`: a path, a stem or a `name`). The arguments that name a
fighter already in the scene (`--compel-target`, `status --actor`, `--side NAME=SIDE`, `--lethality`, `--auto`,
`--place`, tournament `--auto`) match a name or an id, any case, and are stored by id. Every printed JSON keys or
lists fighters by id and has a top-level `names` (`range`'s `between` and `positions`, `initiative`'s `order`,
`options`' `actor` / `defender`, `status`'s states, `spawn-creature`'s list gains `id`).

### 6. Migration on read

**Marker.** `fight.state`, `fight.settings` and `tournament.json` get `"version": 2` on every write. A file
without `version` is name-keyed. (`v2-fight-state-value` will bump `fight.state` again and read 2.)

**The name index.** `R.name_index(folder, sheets=())` maps each display name to an id, first hit wins:
1. `sheets` (the CLI's sheet arguments, the fight screen's files) and the folder's `fight.settings` `sheets`
   (each path as `_resume_settings()` finds it: as written, next to the folder, `FN.find_moved()`);
2. the `*.json` sheets directly in the folder (spawned creatures) and in a sibling or parent `participants/`
   (tournament copies);
3. `R.FIGHTERS_PATH` by `name` (`FN.find_by_name()`; two matches = unresolved).

**`fight.state`.** `open_fight(folder, grid=None, sheets=())` translates a name-keyed file in memory: each status
key, each `range` key, `pinned_by`, `submission_by`, `submission_hold.by`, `compelled.by`, `compelled.target`. A
key nothing resolves is dropped (stderr: "fight.state: no sheet named 'X'; their state is dropped"); a reference to
it is dropped too (`range` entry removed, `pinned_by` / `submission_*` / `compelled.by` / `.target` set to None,
the `pinned` condition left for `cleanup()`'s stale-pin release). The translated state is written as version 2 on
the next save; until then the file is untouched (a dry run leaves it). A pre-fight-state folder (`legacy`) translates
each sheet's leftover `current_status` the same way when `load()` adopts it.

**`fight.settings`.** `load_settings()` translates `sides`, `lethal`, `auto` and `scenario_state` with the same
index (`R.name_index(folder)`); `scenario_state.names` is filled from it.

**`tournament.json`.** `TournamentState.load()` (after `normalized()`) gives each fighter record its `id` and maps
`members`, `status`, `control`, `killed` and each match's `fighters`, `sides`, `start_knockdowns` from names to ids
through the record's own fighters (names are unique there: `balance.numbered()`). A match folder's own files migrate when
the match is resumed.

**`fights-uuid-names`.** Renaming `fighters/x.json` to a uuid changes that sheet's id: `migrate()` also rewrites the
id `x` in each version-2 `fight.state` (keys and references), `fight.settings` (`sides`, `lethal`, `auto`,
`scenario_state`) and `tournament.json` (fighter `id`s and the id-keyed maps) under `--logs`. Name-keyed (old) files
need nothing: they resolve by name on read, through the rewritten `sheets` paths.

Alternatives:
- **Translate when the whole scene is loaded** (`R.adopt(chars)`), with no index. Simpler, but the entries of
  fighters not in the scene (one who fled, `Entries for characters not in the scene SHALL be kept`) would stay
  name-keyed forever. Rejected.
- **A one-off rewrite tool** for every log folder. Rejected by the V2 rule "old files still load".

### 7. Tests keep their ids readable

`make_char("A")` writes `A.json` (today `a.json`), so its id is `A`, its name's own spelling, and the many tests
that assert `st(a)["range"]["B"]` or `"B:down"` keep passing unchanged; `sheet()` sets `_id = name` for in-memory
sheets. That alone would hide a site that still uses the name, so:
- the fixtures (`aida_grassi.json` = "Aida Grassi") have ids unlike their names, and every test built on them now
  exercises the difference (their name assertions change to ids);
- `tests/test_fighter_ids.py` builds sheets in uuid-named files and covers each reference: range, pin, hold,
  compulsion (`actor` and `choose`), `forget_target` on flee and death, interrupt `released`, sides, the stall clock,
  the outcome's fields and `names`, a summary unchanged word for word against a name-stem run, save and load, a
  rename keeping state, each migration, `fights-uuid-names`.

Alternative: slug stems with ids differing from names in every test. Catches more, costs about 240 assertion edits
in 76 files for no behaviour. Rejected (house rule: fast loop).

## Risks / Trade-offs

- **A missed site** (a name compared with an id) fails silently: an empty lookup, a range of `apart`. Mitigation:
  `fid()` raises without `_id`; `test_fighter_ids.py`; the fixtures' ids differ from their names; a grep for
  `["name"] ==`, `["name"]]` and `{... ["name"]: ` in `src/` is part of the tasks.
- **Hand-renamed sheet files** lose their state, the mirror image of today's display rename. Rare: files are uuids
  and nobody renames them; `fights-uuid-names` handles its own renames.
- **Two readable stems in one scene** (`--fighters` folders with the same `aida_grassi.json`): refused with the fix
  named.
- **Unresolvable names in an old state** lose that fighter's state, which is what happens today when a sheet is
  renamed. The stderr line says so.
- **Narrator tools reading the CLI JSON** see ids where names were. `names` gives them back, and `summary` is
  unchanged; the manual says so.

## Migration Plan

One-way on read (Decision 6); old files are rewritten only by the next save. No data file changes. Rollback: a
version-2 `fight.state` opened by pre-V2 code would load everyone fresh (its keys match no name): acceptable on a
branch, and `v2` merges into `main` only when V2 is done.

## Open Questions

- None left. Decided (author, 2026-10-29): display names stay unique within a fight, for good: the narrator, the log,
  the roster and `--auto NAME` tell fighters apart by name.
- Decided (author, 2026-10-29): the CLI's JSON carrying ids plus `names` is fine. The external narrator reads only
  the beat (the fight screen's blue `[ACT]` line), the summary (the orange `[...]` line) and `narration.txt`, which
  keep their exact words here.

## What changed in practice

- **`summary()` and `beat()` read a named view.** Instead of each sentence looking its fighter up in `e["names"]`,
  `said(e)` gives them the record with every fighter field and tag flag's subject replaced by its name; the sentence
  code is unchanged, so the words can't drift. `names` is filled by `_new_event()`, `name_ref()` and, at the end of
  `resolve()` / `upkeep()`, `name_all(ev, scene)` (anyone `record_ids()` finds: tag flags, the states' grips, a
  `moved_after` ally).
- **`FightApp.by_name()` stays** beside the new `by_id()`: identity goes through `by_id()`, `by_name()` is only what a
  user or a test types (names are unique in a fight). Tests keep asserting names where a fighter's id equals its name.
- **A fall record (`fell`) gains `id`** (the animation follows the faller by id); its `name` stays for the words, as the
  terrain records' do.
- **`fights-uuid-names` rewrites ids as text**: in a version-2 `fight.state` / `fight.settings` (by the sheets the
  folder's settings list; a folder without settings, the CLI's, by every renamed sheet) and `tournament.json` (its
  fighters whose own sheet was renamed), each JSON string equal to an old stem is replaced, before the links, so
  indent and newlines stay as they were.
- **`open_match()`'s `names` are ids** (slot order); `TN.find_fighter()` / `state.find()` / `state.name_of()` match and
  say them.
- **The uuid migration's id test** lives in `tests/test_fighter_ids.py` with the other migration tests, not in
  `test_filenames.py`.
- **`ruff format` on four other changes' design.md files** (their Python code blocks): `ruff format --check .` reported
  them on `v2`, so CI's lint job would have failed on this PR.
