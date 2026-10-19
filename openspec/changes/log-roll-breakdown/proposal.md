## Why

The fight log reports a contest as totals only: `attack 9 vs defense 7 (margin 2), damage 3`. To see why a blow landed or missed you have to work back from the sheets: which die came up, which stat counted (`STR|AGI` takes the higher), and which of the many modifiers applied (conditions, knockdowns, being winded, `to_hit`, flanking, a charge, a ranged weapon's range, an escape penalty, a stance's +3, being cornered). The checks are the same: `nerve check: 6 vs 7 -> FAILED` doesn't say that the die was 3, NRV 5 and rattled −2. Showing the die and every part makes a turn readable at a glance, and makes it easier to spot a rule misbehaving.

## What Changes

- Every d10 roll in an outcome record gets its parts: the die, then each term added, by name. This covers attack and defense rolls, `vs_clinchers` contests, and the nerve, yield, pass-out, compulsion resist and terrain checks. New fields:
  - `attack_parts` and `defense_parts` on an action's record;
  - `attack_parts` and `defense_parts` in each `contests` entry;
  - `parts` in each check record.
  Each is a list of `[label, value]` pairs, for example `[["d10", 5], ["AGI", 5], ["rattled", -1]]`, summing to the total that is already reported.
- The fight screen's log shows the breakdown inline:
  `attack 9 (d10 5 + AGI 5 - 1 rattled) vs defense 7 (d10 2 + AGI 5)` on one line, then `margin 2 -> hit, damage 3` on the next. Scramble contests and checks show it the same way. A zero term is left out.
- The initiative lines already show the die (`Aida: d10=4 + 6 = 10`); they keep that information, in the same `d10 4 + 6` form.
- The CLI's outcome JSON carries the new fields. The narrator's `summary` is unchanged: no numbers, no new words.
- Same rolls, same order, same results: the parts are recorded where the totals are computed, and no die is drawn differently.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `narration-output`: the outcome record carries the parts of every roll.
- `fight-screen`: the log shows each roll's die and parts.

## Impact

- `engine/resolve.py`: the attack/defense computation in `resolve()`, the scramble contests, `hurt()`'s nerve check, `submit()`'s pass-out and yield checks, `resist_compulsion()`, the terrain cell effect; a helper that turns `mods()` into named parts (conditions by name, knockdowns, out of stamina).
- `fight.py`: the `[ACT]` lines, `log_checks()`, the terrain lines, the initiative lines.
- Tests: `tests/test_narration.py`/`test_resolve.py` (parts sum to totals, labels), `tests/test_fight.py` (log text); `ScriptedRNG` draw order unchanged.
- Docs: `docs/dev/narration.md`, `docs/manual/playing.md` / `rules.md` / `command-line.md` (the log and the outcome fields), screenshots that show the log (rerun).
- No AI or rating change: `frozen_ai.json` stays as it is.
