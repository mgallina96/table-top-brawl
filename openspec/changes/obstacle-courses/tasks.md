## 1. The jump in the rules

- [ ] 1.1 `schema.py`: a `jump` step (no fields, in `before`); an action with one is aimed (`Q.aims()` true, `aim`
      required); `docs/manual/generate.py` picks the step up in the step reference
- [ ] 1.2 `dice.py` roll names `jump_distance`, `jump_precision`, `jump_scatter`; constants `JUMP_DISTANCE_DC` (4),
      `JUMP_PRECISION_BASE` (2), `JUMP_PRECISION_DC` (2), `JUMP_SHORT_PER` (2) in one place
- [ ] 1.3 Legality (`resolve.py`, `why_not()` / `reach_problem()` style): aim present, on the actor's level, a cell a
      move can end on, length ≥ 1, within the speed left after `to` ("too far"), within agility reach ("too far to
      jump"), the air line (walls, the corner rule, standing enemies), zone of control as a move, `move_block()`,
      larger than medium refused ("too big to jump")
- [ ] 1.4 `then` after a jump gets `speed − move cost − length`; zone of control judged on the landing cell (the
      existing after-the-action rule)
- [ ] 1.5 The `Jump` step (`steps/place.py`): the two checks with a terrain check's modifiers, the short landing
      (`ceil(miss / 2)`, at least one out, back one cell for a taken cell or a crossable obstacle with its `shoved`
      effects), the scatter, the landing's `enter` effects (interruption `during` "action"), a fall in open air
      through the existing fall code; air cells apply and spend nothing
- [ ] 1.6 `events.py` `Jump` event (actor, origin, aim, landed, length, short, scattered, fell) with the rolls; its
      `TELL` entry in `narration.py` (a clean leap, short, off target; the fall in the fall's words), no digits
- [ ] 1.7 The common action `jump` in `data/settings/base/common/actions/actions.json` (target self, movement, cost
      1, a description and narration), mirrored in
      `.claude/skills/brawl-character/references/common_actions/`
- [ ] 1.8 `balance.scenario()` taught the jump (an aim it can use) so the balance figures cover it; the CLI's
      `options` lists jump aims sensibly (or the cells in reach), `act A jump --aim X,Y` works

## 2. The AI

- [ ] 2.1 Jump moves in `moves()`: take-off cells already considered, aims that cross open air, an effect cell or a
      crossable obstacle, or save path steps; pruned to keep the budget profiles' cost
- [ ] 2.2 Expected value over landings (`expect.py`): the distance distribution (each short landing), precision and
      each scatter cell, place parts per landing, the fall priced like a shove off a ledge
- [ ] 2.3 Jump links in the goal's path field (per goal and agility reach), used only for goal progress
- [ ] 2.4 Refreeze the AI snapshots (`uv run pytest tests/test_frozen_ai.py --snapshot-update`, that file only)

## 3. The finish objective

- [ ] 3.1 `schema.py` / `objectives.py`: `finish` (`zone` required, `side` and `count` optional); runners
- [ ] 3.2 `ScenarioState.finished` ([{id, round}]), to/from JSON, `migrate_state`; a state without it reads empty
- [ ] 3.3 Finishing after a runner's own turn, before the objectives are checked: recorded, taken off the map like a
      fleer (not in `fled`), out of the turn order; in the fight screen's logic (`present/fight/`) and the playout
      (`playout.py`); undo restores
- [ ] 3.4 `_met_finish`: count, or everyone finished/out; win or "nobody made it"; the `finish` list in the outcome
      and the order in its text; sideless: the first finisher's side
- [ ] 3.5 Finished runners in `last_side`, `survive`, `defeat`, `protect` (standing, safe) and `escape` (not fled)
- [ ] 3.6 `goal_for()`: the side's first `reach` or `finish`, then a sideless `finish` for a fighter who isn't fixed
- [ ] 3.7 Lint (`balance.py`): one fighter who isn't fixed is enough with a `finish`; a `finish` without a zone or
      with no standable cell in it is an error
- [ ] 3.8 The sub-title's "Finished 1/3"; a lone runner's turns each begin a round

## 4. Screens

- [ ] 4.1 Fight screen (`present/fight/board.py` and the details): jump aimed with the cursor, the jumpable cells
      shaded from the take-off cell, the distance and precision chances for the cursor's cell, refusals shown; works
      in Textual and the web through the presenter
- [ ] 4.2 Scenario form (`present/editor/`): the `finish` type, side optional for it, its zone with `z`, `count`

## 5. Content

- [ ] 5.1 modern-city map Rooftops: the street on level 0, roofs on level 1 with open-air gaps of 1 to 4 cells, fire
      escapes (`up`) from the street, crossable obstacles (AC units, crates), loose tiles (enter: AGI check or prone)
      and a broken skylight or two (enter: bleeding); clean map lint (no warnings)
- [ ] 5.2 Rooftop Run: `finish` for `players`, one to four slots, no opponents; Rooftop Chase: the same with two
      security guards (side `guards`, aggressive) and their objective listed after the players' finish; both lint
      clean (`tests/test_shipped_data.py`)
- [ ] 5.3 A quick auto-played check (a `.scratch/` script) that an AI runner gets round Rooftop Run in a sensible
      number of rounds, jumping the narrow gaps and going round the wide ones; tune the AI constants only if not

## 6. Docs

- [ ] 6.1 `docs/manual/`: the actions page (jump: how it's aimed, the two checks, reach, what it crosses, landing,
      falls), the scenarios page (`finish`, courses, mixing with opponents, one runner), the fight screen page
      (aiming a jump, "Finished n/m"), the scenario editor page (the finish row); `uv run python
      docs/manual/generate.py`; screenshots only where a shot visibly changes (`docs/manual/screenshots.py --only
      NAME`)
- [ ] 6.2 `docs/dev/`: engine.md (the jump's budget and landing order, why air cells apply nothing, the dice order),
      ai.md (jump pruning, expected landings, jump links only in the goal field), scenarios.md (finishing in the
      scenario layer, finished is not beaten)
- [ ] 6.3 Record any decision taken in practice under "What changed in practice" in `design.md`

## 7. Tests (one per Scenario; fixtures under `tests/fixtures/data/`, a small course map with a level named for it)

- [ ] 7.1 jumping: jumping to a cell, no aim, prone can't jump, in the common pool, a run-up, out of legs, what's left
      after the jump, caught next to an enemy, agility six, agility two, over the table, not through a wall, over the
      plate, across the gap, a little short, far short, short into the gap, off target, onto the glass, the dice
      order, tripped on landing, short off the roof ends the run, told, round-trip
- [ ] 7.2 obstacle-courses: a course objective, a free-for-all race, no zone, over the line, pushed in doesn't count,
      taken back, resumed, everyone home, one down one home, nobody made it, first across wins, the chase, caught on
      the roofs, the protected runner, a lone runner, rounds of one, shipped and clean, somebody makes it (`slow` if
      over 5 s)
- [ ] 7.3 scenarios: traps one slot and a finish line, only traps and one slot (updated), finish, runners home,
      runners head for the finish
- [ ] 7.4 goal-zones: the side's finish line, everyone races, no goal (updated)
- [ ] 7.5 fight-ai: over the gap to the finish, not a leap of faith, over the plate, the far roof is near, too wide to
      count
- [ ] 7.6 fight-screen: aiming across the gap, out of reach (presenter harness, `tests/present.py`)
- [ ] 7.7 editor: a finish line, a race for everyone (presenter harness)
- [ ] 7.8 `tests/select.py` RULES cover the new tests; the selection stays within the five-minute budget
