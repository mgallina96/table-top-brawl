## 0. Before starting

- [x] 0.1 `fighter-size` is merged into main (footprints, `cells_of()`, `fighter_dist()`); branch from the main that has it

## 1. The record and the cells

- [x] 1.1 `schema.py`: `target: "area"`, the `Area` model (`shape`, `size`, `aim_range` for a burst), the validation of
  refused steps, requires and `range` in an area action (design Decision 6); `Field` help for the generated reference
- [x] 1.2 `resolve.py`: `area_cells()` for the four shapes with line of effect (Decision 2), `caught()` with its order
  (Decision 3); `why_not()`: "too far to aim", "nobody in the area", an aim on an `around`
- [x] 1.3 `Command.aim`, carried into the command log and back
- [x] 1.4 Tests (a new `tests/test_area.py`): Scenarios "A burst of one", "Out of throwing range", "The wall shields",
  "Down the corridor", "The breath's wedge", "Around a big actor", "Friends in the blast", "A big fighter caught
  once", "Nobody there", "No clinching a crowd"

## 2. Resolution

- [x] 2.1 `_resolve_area()`: the shared slots, one `attack` die with the attack side once, a `defense` die per caught
  fighter with their defense side and cover / darkness / high ground from the origin, an `Attacked` each (Decision 4)
- [x] 2.2 Slots 9-19 per fighter hit through one helper shared with `_resolve_hit()`; damage rolled once on the first
  hit; the actor's steps once; `on_miss` once; `throw_held` to the aimed cell; pushes away from the origin, nearest
  first (Decision 5)
- [x] 2.3 `events.AreaStruck` with its `TELL` entry
- [x] 2.4 Tests: Scenarios "Some hit, some clear", "A crit for one", "Cover from the burst", "A shove for everyone",
  "A firebomb lobbed", "The same as one target"; the steps golden snapshot changes only by the new fixture actions

## 3. Data

- [x] 3.1 `data/common/actions/actions.json`: `sweep`, `lob_firebomb` (Decision 10); `data/common/creatures/`: the
  `drake` with `fire_breath`
- [x] 3.2 Mirror into the skill's `references/common_actions/`; `action_schema.md` gets `target: area`, `area` and what
  an area action refuses
- [x] 3.3 `tests/fixtures/data/`: `sweep`, `lob_firebomb`, a drake
- [x] 3.4 `balance.scenario()` arranges an area action (the defender caught, the aim), `analyze()` against it; tests:
  Scenarios "Sweep needs company", "Lobbed, not thrown", "Breath down the line", "Out of breath";
  `test_scenarios_make_every_shipped_action_legal` and `tests/test_shipped_data.py` green

## 4. Words, AI, CLI, screens

- [x] 4.1 Narration of the area (Decision 8); tests: Scenarios "The sweep in words", "All clear"
- [x] 4.2 AI: candidate aims, the sum of one-target worths (Decision 9); tests: Scenarios "Into the crowd", "Not on a
  friend", "Two for one"
- [x] 4.3 `fights-resolve act --aim`; tests: Scenarios "A lob from the command line", "Aim without an area"
- [x] 4.4 Fight screen: the cursor as the aim, the shaded area, the caught marked, the details with chances; tests
  (`tui_fight`): Scenarios "Aiming the firebomb", "Out of reach on the map"
- [x] 4.5 Editor: `target: area` and the Area section, `range` hidden; tests (`tui_editor`): Scenarios "A new sweep",
  "A grab in an area"; the actions round trip stays byte equal
- [x] 4.6 `uv run pytest tests/test_frozen_ai.py` — refreeze with `--snapshot-update` (that file only) if it moved

## 5. Docs and finish

- [x] 5.1 `docs/manual/actions.md`: an "Area actions" section (shapes, line of effect, one attack and a defense each,
  friends caught, what an area refuses); `fight-screen.md` (aiming); `command-line.md` (`--aim`); `creatures.md` (the
  drake)
- [x] 5.2 `uv run python docs/manual/generate.py`; `uv run python docs/manual/screenshots.py --only editor-action` if
  the haymaker's form shows the new target choice; a new recipe only if the manual's aiming section needs a shot
- [x] 5.3 `docs/dev/engine.md`: `_resolve_area()` beside `_resolve_hit()` and the shared slot helper, the dice order
  (attack, then defenses in catch order, damage on the first hit); `docs/dev/ai.md`: why summing one-target worths is
  exact for the expected worth
- [x] 5.4 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green
