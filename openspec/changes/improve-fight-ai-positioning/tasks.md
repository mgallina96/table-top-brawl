## 1. Position term (`ai.py`)

- [x] 1.1 Add `POSITION_WEIGHT` (1.0) and `potential(c, scene, env, sides, lethal)` (can_act only; best shallow `value()` over `options()` moves with an opponent target and no `set_range`; 0 if none)
- [x] 1.2 Add the position term to `evaluate()` (new `env` argument); keep `value()` and `choose()` unchanged
- [x] 1.3 Thread `env` through `lookahead()` and `suggest()`; cache potential per `suggest()` call by situation key
- [x] 1.4 Grep that `evaluate()` is only reached through `lookahead()`; confirm `choose()` and `rating.py` don't use it

## 2. Anti-loop (`fight.py`)

- [x] 2.1 `FightApp.history` (per fighter, action id, fingerprint), a `fingerprint()` helper (names, HP, ranges, condition names without timers, `guarding`, `bracing`) and `REPEAT_STEP`
- [x] 2.2 Record every real turn in `do_action(dry=False)` with the fingerprint taken before it
- [x] 2.3 `rank_with_repeats()`: penalty `REPEAT_STEP * n * (n + 1) / 2`, re-rank only the simulated block (tied at the best's score, order kept without penalties, rest behind); use it in `action_ai_suggest()`
- [x] 2.4 Say the penalty in the explain/log line of a penalized pick; history is not saved or resumed

## 3. Tests

- [x] 3.1 Position term, synthetic `make_char` sheets (one strong at striking, one weak): the strong one's top suggestion at apart closes in, the weak one's doesn't; a fighter who can't act adds nothing
- [x] 3.2 Kiting: the strong and the weak fighter played against each other for a fixed number of turns end with damage dealt (no endless dance)
- [x] 3.3 `suggest()` timing on a two-fighter and a pack scene, within the budget in the design (about 100 ms for two fighters)
- [x] 3.4 Anti-loop in `tests/test_fight.py`: penalty values (0.5, 1.5, 3.0), alternation counts, stances ignored, clear best kept, tie order kept without penalties, nothing after resume, the user's turns count
- [x] 3.5 Adjust any suggestion/lookahead test whose expectation legitimately changes, with the reason; `tests/test_rating.py` and the rest unchanged

## 4. Verify and document

- [x] 4.1 `uv run pytest -n auto` green; `uv run python rating.py fighters/*.json --creature wolf --creature cyclops -n 30` identical to before
- [x] 4.2 Replay Ghoul vs Julia from fresh sheets with both auto: the Ghoul closes in within a few turns
- [x] 4.3 Update `CLAUDE.md` (AI lookahead and fight-screen sections)
