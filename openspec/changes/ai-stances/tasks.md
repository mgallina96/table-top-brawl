## 1. The field

- [ ] 1.1 `vocab.py`: `ATTITUDES` and `DEFAULT_ATTITUDE`, re-exported where `LETHALITY` is (`resolve.py`, `ai.py`)
- [ ] 1.2 `schema.py`: `attitude` on sheets, creature templates, scenario presets and wave fighters (optional, one of
  the five), with its field description for the editor and the manual's generated references
- [ ] 1.3 `balance.py`: lint an unknown attitude on a sheet, template, preset or wave fighter as an error naming the five
- [ ] 1.4 `creature_sheet()` copies `attitude` to every spawned instance

## 2. Who attacked them

- [ ] 2.1 `provoked_by` status key, following the "new status key" recipe in `docs/dev/engine.md`: added on every
  rolled attack (opponent action, or area action whose area held them), hit or miss, never by a fixture, no repeats
- [ ] 2.2 Tests: a miss still counts; a trap is no grudge; a replay rebuilds it

## 3. The AI

- [ ] 3.1 `attitude_of(c, attitudes)` next to `lethality_of()`; an `attitudes` dict threaded everywhere `lethal` is
  (moves, choose, suggest, play_turn, play_turn_scene, the playouts), default None = aggressive
- [ ] 3.2 `harmful(move, actor, scene, sides)` and the per-attitude filter in `moves()` (design's table)
- [ ] 3.3 Intents: away from enemies in reach (passive), the yield's towards-the-exit intent (avoiding, and follow
  without a leader), next to the leader preferring cells behind them (follow); `flee` for avoiding, and for follow
  once its leader has left
- [ ] 3.4 `leader_of()`: the nearest aggressive or defensive fighter on the map on the follower's side, ties by id
- [ ] 3.5 Passive yields at once when hit while cornered or pinned (`want_to_yield()`, no nerve roll)
- [ ] 3.6 `live_foes()` leaves out passive, avoiding and follow enemies while any other live foe is on the map
- [ ] 3.7 `rating.duel()` passes no attitudes (everyone aggressive)
- [ ] 3.8 Tests, one per scenario of `ai-attitudes` and `fight-ai`: no attitude is aggressive (ranked moves
  unchanged); the override wins; breaking free is harmless; a bystander covers up; cornered and hit; running for the
  door; heading for the door; holding its ground; answering an attack; in reach is enough; staying with the rescuer;
  out with the rescuer; nobody to follow; the thug ignores the bystander; nobody else left; no fear of a bystander
- [ ] 3.9 Frozen AI snapshots: run `tests/test_frozen_ai.py`; they should pass unchanged (every fixture plays
  aggressive). Refreeze only if a change there is intended

## 4. The fight screen and the command line

- [ ] 4.1 `fight.py`: an `attitude` override dict beside `lethal`: `fight.settings` key `attitude`, scenario setup
  from presets and wave fighters, the sides screen's attitude column, `--attitude NAME=ATTITUDE` (repeatable, checked
  like `--lethality`, also with `--resume`), passed to every AI call
- [ ] 4.2 Tests: setting an attitude survives a resume; a bad attitude on the command line is a usage error; a
  scenario preset's attitude reaches the overrides; a typo is a lint error

## 5. The editor

- [ ] 5.1 `ui/editor/fields.py`: an attitude select next to lethality on the sheet and creature forms; blank removes it
- [ ] 5.2 `ui/editor/scenarios.py`: the same on preset and wave fighter rows
- [ ] 5.3 Tests (`tui_editor`): making a creature avoid; clearing a preset's attitude

## 6. Content

- [ ] 6.1 `data/common/creatures/people.json`: `attitude: passive` on the man and the woman; test in
  `tests/test_shipped_data.py`

## 7. Docs

- [ ] 7.1 `docs/manual/ai.md`: an "Attitudes" section (the five, the leader, harmless foes last, where to set them)
- [ ] 7.2 `docs/manual/creatures.md`, `scenarios.md` (the field, and a rescue example with a following hostage),
  `fight-screen.md` (the sides screen column), `command-line.md` (`--attitude`)
- [ ] 7.3 `uv run python docs/manual/generate.py` (field references); `uv run python docs/manual/screenshots.py`
  for the shots that show the sides screen or the creature and scenario forms, if any visibly changes
- [ ] 7.4 `docs/dev/ai.md`: why attitudes filter `moves()` rather than weight it, why the override travels with
  `lethal`, and that ratings ignore attitudes
- [ ] 7.5 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green
