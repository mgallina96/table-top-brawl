## 1. The playout in the engine

- [x] 1.1 Move the placement rules out of `src/fights/fight.py` into the engine as they are: zone placement
  (`zone_rect`, `nearest_zone_cell`, `_setup_zones()`'s rule), `wave_cell()`'s rule, the turn order (`roll_initiative`,
  `slot_in_order`); `fight.py` calls them (Session, log lines and widgets stay in the app)
- [x] 1.2 `src/fights/engine/playout.py`: `setup()` (a state value, presets and wave creatures from templates in
  memory, the party side, slots filled in party order, empty and left-out names, statuses replacing starting status,
  the dead left out), `play()` (initiative, rounds, waves, objectives through `objectives.due_waves()` /
  `check_outcome()`, `AI.play_turn()` with lethality and the fighters' own styles, `MAX_ROUNDS = 40`, the result by
  `campaign.step_result()`, the per-fighter record)
- [x] 1.3 `skirmish()`: two sides of any size, columns 4 apart, swapped every other seed, neutral styles, a side out,
  the turn limit; `rating.pick_choose()` takes the scene tags (empty by default)
- [x] 1.4 Tests, one per scenario of "A scenario set up without a fight folder" and "Playing a scenario out": two in
  the alley, a party of one, hurt going in, dead stays out, the same placement as the screen, the fourth dog, scripted
  to a win, out of time, repeatable; and of "Group fights": a side is out, two against one
- [x] 1.5 (ai-stances done; `party_zone` left for rest-and-risk, not landed: see design.md) If `ai-stances` has landed: pass each fighter's attitude to `play_turn()` as the fight screen does, and a
  test that a passive preset never attacks in a playout. If `rest-and-risk` has landed: `party_zone` places the whole
  party at random in the zone, and a test

## 2. Difficulty

- [x] 2.1 `src/fights/engine/difficulty.py`: `difficulty()` (runs `seed + i`, `RUNS = 48`, `BATCH = 8`, workers like
  `rating.rung()`, results in run order, progress per batch, stop), the summary numbers, `band()` and its range, the
  per-fighter breakdown (shares over the runs a fighter took part in, with that count), `table_difficulty()`
- [x] 2.2 Tests: a first answer, one job or four, stopped, strong against weak (`slow` if over 5 s); nobody hurt, won
  but bloody, someone dies (`band()` directly); Aida's line, not in every run; a weighted table (with stubbed entry
  results)

## 3. The scale

- [x] 3.1 `rating.ladder()` takes the rung function; `party_level()` (a party of one through `rate()`),
  `scenario_level()` (the party side's slots, `size`, "no party side"), `pack()` (`MAX_PACK = 6`, the reference rung),
  `quick()`; the seed offsets of the design
- [x] 3.2 Tests: a party of one, baselines rate themselves, wolves for three, no party side, strong alone, weak alone,
  comfortably stronger, different sizes, a scenario level stopped (`slow` where over 5 s)

## 4. The single rating's refinements

- [x] 4.1 Roster comparison (`ROSTER_DUELS = 20`, the sheet itself left out by path or name, beats at one half)
- [x] 4.2 Gated actions: from the defender requirement predicates in `engine/steps/requires.py` against the reference
  opponent, each in words (the predicates' own description), and the share
- [x] 4.3 Tag-matched ladder (the tags asked, minus the excluded ones, same seeds)
- [x] 4.4 Map and scene tags for duels and skirmishes, the defaults unchanged
- [x] 4.5 Tests: not its own opponent, strong beats more, a move for beasts, nothing gated, gated moves get used, an
  excluded tag is never given, throwing dirt, default unchanged (a sheet's rating before and after, same numbers)

## 5. Command line

- [x] 5.1 `fights-rating`: `--party` (sheets and `creature:ID`), `--party-status` (a campaign folder), `--scenario`,
  `--side`, `--size`, `--quick`, `--pack`, `--roster`, `--match-tags`, `--map`, `--env`; `-n` per mode; progress on
  stderr when it is a terminal
- [x] 5.2 Tests: rating a baseline from the CLI (unchanged), a party in a scenario, a scenario alone, a pack

## 6. Editor

- [x] 6.1 The scenario form's right panel: the level in the rating's worker (cache, stale abort, progress), the "Rate
  for" field (not saved), the difficulty per batch, the unknown-name error
- [x] 6.2 The strength panel: gated actions, the roster line for a sheet, the pack figure for a creature, after the
  level in the same worker
- [x] 6.3 Tests (`tui_editor`, waits through `tests/tui.py`): the level appears, rated for a party, nobody by that
  name, a creature's pack, a sheet's roster line

## 7. Docs and wrap-up

- [x] 7.1 Manual: `characters.md` (the rating's new lines: gated actions, roster, pack; the options), `scenarios.md`
  (a scenario's level and difficulty: what the bands mean, their thresholds, "the AI plays both sides"),
  `editor.md` (the scenario panel, the strength panel's new lines), `command-line.md` (every new flag); rerun
  `uv run python docs/manual/generate.py`
- [x] 7.2 Screenshots: rerun `editor-strength` and add the scenario panel's shot with
  `uv run python docs/manual/screenshots.py --only NAME`
- [x] 7.3 `docs/dev/`: `ai.md`'s rating section (why `skirmish()` sits beside `duel()`, the seed offsets, styles
  neutral in ladders but own in playouts), `scenarios.md` (the playout shares the screen's placement and turn order:
  change them in one place)
- [x] 7.4 The four superseded change folders are gone (`add-pack-rating`, `add-roster-rating`, `tag-aware-rating`,
  `rate-with-scene-tags`)
- [x] 7.5 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`; the frozen
  AI snapshots must not change (if they do, something moved in the AI: find it, don't refreeze)
