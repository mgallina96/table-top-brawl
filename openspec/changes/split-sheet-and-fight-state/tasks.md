## 1. Engine: the fight state

- [ ] 1.1 `resolve.py`: `STATE = "fight.state"`, `FIGHT` (None), `open_fight(folder)` (reads the file when it exists,
  `legacy` when the folder has `fight.settings` but no state, loads the ground into `POOL` with `place_pool()`;
  invalid JSON or shape: `SystemExit` naming the file), `close_fight()` (FIGHT None, `POOL` emptied)
- [ ] 1.2 `load(path)`: `current_status` from the open fight's entry by name, else (legacy) the sheet's leftover, else
  a deep copy of `starting_status` without `position` / `died_at`; with no fight open always the starting status
- [ ] 1.3 `save(c)`, `save_all(chars)`, `save_pool()` write `fight.state` atomically (whole file, `indent=2`,
  `ensure_ascii=False`, folder created on first save); `RuntimeError("no fight open")` with no fight;
  `forget_status(names)`; never write a sheet
- [ ] 1.4 Remove `POOL_PATH` and the old `load_pool()` file read; `creature_sheet()` writes no `current_status`

## 2. CLI

- [ ] 2.1 Global `--fight DIR` (default `HERE / "logs" / "cli"`), opened in `main()` in place of `load_pool()`;
  `--pool` removed
- [ ] 2.2 `act`, `place`, `range`, `upkeep`, `spawn` save through the fight state (`save_all()` where several sheets are
  saved); dry runs and blocked actions write nothing
- [ ] 2.3 `reset FILES...`: `forget_status()` for their names and empty the ground, no sheet written
- [ ] 2.4 `status` reads the fight's state and prints `"fight": "<dir>"`

## 3. Schema and lint

- [ ] 3.1 `schema.LoadSheet` / `Sheet`: `current_status` optional (still checked as a `Status` when present)
- [ ] 3.2 `balance.lint_sheet()`: the leftover warning `current_status is left over from before fight states: only
  resuming an old fight reads it`
- [ ] 3.3 `tests/test_data.py`: no shipped sheet has `current_status`; checks that used a sheet's current status use
  its starting status

## 4. Fight screen

- [ ] 4.1 `main()`: `R.open_fight(creature_dir)` before loading sheets (new folder or `--resume`, `--no-log` too);
  `--pool` removed; `--reset` with `--resume` forgets every entry and empties the ground; without `--resume` a word
  on stderr and nothing else; the "already over (use --reset)" refusal unchanged
- [ ] 4.2 Every `R.save()` loop becomes `R.save_all()`; `join()` loads through `R.load()` (this fight's state for a
  returning fighter), the roster's reset toggle unchanged
- [ ] 4.3 On resume, a state entry matching no loaded sheet is kept and reported on stderr ("fight.state: no sheet
  named Marco")

## 5. Editor

- [ ] 5.1 `sheet_to_save()` writes what the editor holds; remove `Owner.orig_start`, `Owner.reset_current`, the
  "Reset current status" button and `#json-status`; a leftover `current_status` is written back as loaded
- [ ] 5.2 The JSON tab leaves out `actions` and a leftover `current_status` and keeps both on apply

## 6. Data and the builder skill

- [ ] 6.1 Strip `current_status` from every `fighters/*.json`, keeping each file's indent, newline style and final
  newline; `git rm objects.json`
- [ ] 6.2 `.claude/skills/brawl-character/scripts/build_character.py` stops writing `current_status`; `SKILL.md`
  says where the state lives now

## 7. Tests

- [ ] 7.1 `conftest.py`: autouse fixture `R.open_fight(tmp_path / "fight")` / `R.close_fight()`; helper
  `state_of(folder, name)`; drop the `R.POOL_PATH` monkeypatches (about 10 files)
- [ ] 7.2 New `tests/test_fight_state.py`: fresh load in a new fight; the fight's entry wins; a leftover ignored; a
  legacy folder uses the leftover and writes `fight.state` on the first save; `save()` leaves the sheet file
  byte-for-byte; `save_all()` writes once with both; entries of absent fighters kept; a broken state stops with the
  file's name; `save()` with no fight raises "no fight open"; two fights keep separate grounds
- [ ] 7.3 `tests/test_cli.py`: `act` leaves the sheets unchanged and records the hit in `--fight <tmp>`; `--fight`
  elsewhere leaves the default untouched; `reset` forgets and empties the ground; `status` of a newcomer is fresh
  and prints `fight`; `--pool` is gone
- [ ] 7.4 `tests/test_fight.py`: a new fight is fresh whatever a sheet's leftover says; Act writes `fight.state` and
  not the sheet; resume brings back hp, positions and the ground; `--reset` with `--resume`; a fled fighter rejoins
  as they left; a renamed sheet's entry reported
- [ ] 7.5 `tests/test_editor.py`: saving a sheet writes no `current_status` and keeps a leftover as it was; no reset
  button; the JSON tab without status
- [ ] 7.6 `tests/test_creatures.py`: a spawned instance's file has no `current_status`
- [ ] 7.7 Adjust the tests that read a sheet's status back from its file after a CLI or TUI act; `uv run pytest -n
  auto` green; `tests/test_frozen_ai.py` and the ratings unchanged (no engine change)

## 8. Docs

- [ ] 8.1 CLAUDE.md: Commands (`--fight`, `reset`, no `--pool`), Character sheets (no `current_status` on disk),
  Object pool (the fight's `ground`), the fight paragraphs (`fight.state` next to `fight.settings`, `--reset` with
  `--resume`), the editor's sheet saving, Library use (`open_fight`, `save_all`), the tests paragraph (the conftest
  fight, "Tests never write" now enforced); `openspec/config.yaml` house rule about objects.json
