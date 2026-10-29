## 0. Before starting

- [ ] 0.1 Branch `changes/v2-named-rolls` from `origin/v2` (not `main`); the PR targets `v2`
- [ ] 0.2 Record the baseline: `uv run fights-rating "Zoie Ross" -n 10` (level and range) and
  `uv run fights-resolve act "Aida Grassi" jab "Zoie Ross" --seed 3 --dry-run` (the outcome JSON), into `.scratch/`

## 1. The dice module

- [ ] 1.1 `src/fights/engine/dice.py`: `Dice(source)` (int seed, `random.Random`, anything with `randint`/`random`,
  None for the `random` module), `roll(name, who, spec="1d10")`, `tiebreak(name, who)`, `draw()`, `draws`, optional
  recording (`asked`, `Asked`), `ROLLS` (the 14 names of design Decision 2), `ValueError` on an unknown name
- [ ] 1.2 `Scripted(script, *, ties=None, otherwise=None)`: values, lists, `always()`, qualified `"name:who"` keys
  (matched by the fighter's name, or id when the sheet has one), unknown keys refused at construction, totals checked
  against the spec's range, `UnscriptedRoll` with the message of Decision 3, `otherwise` as a `Dice` or an int face,
  `exhausted()`, `names()`, `spare=`; the registry of scripts built in a test and the autouse teardown check
  (`LeftoverRolls`, only on a passed test), switched on in task 3.4
- [ ] 1.3 `Scripted.sequence(*values, random_values=())`, the temporary positional mode (die by die, bounds checked,
  `random()` default 0.5), and its `FIGHTS_RECORD_ROLLS` recording (design Decision 5, steps 1-2)
- [ ] 1.4 `tests/test_dice.py`: a seeded `Dice` draws exactly what `random.Random(seed)` draws for the same specs
  (`roll("damage", c, "2d6")` equals two `randint(1, 6)`), `tiebreak()` equals `random()`, `draws` counts dice,
  unknown name refused; `Scripted`: a value, a list in order, `always()`, a qualified key before the plain one, a
  total outside `2..12` for `2d6` refused, an unknown key refused, an unscripted roll's message, `otherwise` as a
  `Dice` and as an int (clamped), ties, `exhausted()`, `asked`; a leftover fails a passing test with its
  message, `always()` / `otherwise=` / `spare=True` don't

## 2. The engine and its callers on `Dice`

- [ ] 2.1 `src/fights/engine/resolve.py`: the 10 d10 sites and the 5 `roll()` callers asked by name (design
  Decision 2), `roll()` deleted, `rng` parameters renamed `dice` and typed `Dice`, the `rng or random` fallbacks in
  `end_turn()` / `upkeep()` / `stay_effects()` replaced by `Dice()`, `submit()`'s "Draw order" docstring reworded,
  `cmd_act()` and `cmd_initiative()` on `Dice(args.seed)` (initiative: `roll("initiative", c)`,
  `tiebreak("initiative", c)`); every call site keeps its place
- [ ] 2.2 `src/fights/engine/ai.py`: `Dice` class deleted; `lookahead()` on `dice.Dice(seed + i)` (`draws` for the
  shortcut), `play_turn()`, `roll_on()` and the picker protocol take `dice`; `src/fights/engine/rating.py`: `duel()`
  builds one `Dice(seed)` for initiative and turns, `pick_choose()` / `PickSuggest` signatures;
  `src/fights/engine/balance.py`: `simulate()` on `Dice(seed)`
- [ ] 2.3 `src/fights/fight.py`: `FightApp.rng` becomes `FightApp.dice` (`Dice(seed)`), `roll_initiative()`, the
  `resolve()` and `upkeep()` calls; any `src/fights/ui/fight/` reference
- [ ] 2.4 `conftest.ScriptedRNG` = `Scripted.sequence`; the other test rng stubs, `tests/invariants.py` (`play()`
  takes a `Dice`, `fight()` wraps its one `random.Random`, the chooser keeps it bare), `HypothesisDice` in
  `tests/test_properties.py`, the `random.Random` handed to the engine in tests and in `tests/bench_*.py` wrapped in
  `Dice`. Then: `uv run pytest -n auto --dist worksteal --full` green with no test's script changed;
  `uv run pytest tests/test_frozen_ai.py` passes without `--snapshot-update`; the two baseline commands of 0.2 print
  the same as before. If any of these differ, a call site moved: fix it, don't refreeze

## 3. Rewriting the tests to named rolls

- [ ] 3.1 Record: `FIGHTS_RECORD_ROLLS=.scratch/rolls.jsonl uv run pytest` (no `-n`: one writer) over the 21 files that
  build `ScriptedRNG` (`--full`, so every parametrized case runs)
- [ ] 3.2 `.scratch/rewrite_rolls.py`: literal constructions, spreads of module tuple constants, `random_values=`,
  `app.rng =` (design Decision 5, step 3), keeping each file's newline; run it, review the diff, read its report
- [ ] 3.3 By hand: the sites the report lists, the 7 stubs (design Decision 5, step 4), the `.calls` / `exhausted()`
  assertions that now read `asked` / `names()`; `conftest.py` re-exports `ScriptedDice`, `always`, `Dice`
- [ ] 3.4 Delete `Scripted.sequence`, the recording and `ScriptedRNG`; switch on the leftover check and fix
  what it finds (a stale value goes; a test that stops early on purpose gets `spare=True` with its reason); the
  explicit `exhausted()` assertions go; `grep -rn "ScriptedRNG\|randint" tests src`
  finds only `dice.py`, `tests/test_dice.py` and the not-dice uses (`tournament.py`, `ai.pick_varied()`, the
  invariants' chooser)
- [ ] 3.5 `uv run pytest -n auto --dist worksteal --full` green; `uv run pytest tests/test_frozen_ai.py` still
  passes unrefrozen

## 4. Quality and docs

- [ ] 4.1 `uv run ruff format --check .` and `uv run ruff check .` clean; `pyscn analyze src` grade B or better,
  every function at complexity 19 or less; `tests/test_layout.py` passes (`dice.py` imports no Textual)
- [ ] 4.2 `docs/dev/testing.md`: the draw-order parenthetical replaced by named scripts (values, lists, qualified
  keys, `always()`, `otherwise=`, `ties=`, `asked`), the order within a name for the names drawn several times
  (design Decision 3), `test_dice.py` in the file list, `HypothesisDice`'s labels
- [ ] 4.3 `docs/dev/engine.md`: the dice (`Dice`, `ROLLS` table, who a roll is about, seeded draws identical to a
  `random.Random`), and the rule that bites: a new roll adds its name to `ROLLS`; `docs/dev/ai.md`: playouts on
  `dice.Dice(SIM_SEED + i)`, `play_turn(actor, scene, dice, ...)`; `docs/dev/cli.md`: `resolve(actor, a, target, obj,
  dice, others, ...)` for library use; `docs/dev/grid.md`: `upkeep(c, dice, grid)`, `apply_set_range(..., dice)`
- [ ] 4.4 CLAUDE.md: the tests paragraph says `ScriptedDice` with named rolls (no draw order); "Rules that bite": a new
  roll goes in `dice.ROLLS`
- [ ] 4.5 No manual page and no screenshot change (nothing a player sees changes); no AI snapshot refreeze and no
  roster rating rerun, since 2.4 and 3.5 show seeded results unchanged: say so in the PR
