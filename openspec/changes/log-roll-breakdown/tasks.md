## 1. Engine: record the parts

- [x] 1.1 `engine/resolve.py`: a `Roll` builder (`add(label, value)` skipping 0, `.total`, `.parts`) and `mod_parts(c, which)` giving `mods()`'s terms by name (each condition, `knocked down xN`, `out of stamina`); `mods()` unchanged
- [x] 1.2 `resolve()`: build attack and defense as `Roll`s with the same draws in the same order (stat resolved by name for `A|B`, `to hit`, conditions, `range`, `charge`, `flanked by NAME`, `escape penalty`, `cornered`, the stance); add `attack_parts` / `defense_parts` to the record
- [x] 1.3 The `vs_clinchers` contests: `attack_parts` / `defense_parts` per entry
- [x] 1.4 Checks: `parts` on `nerve_check` (`hurt()`), `pass_out_check` and `yield_check` (submissions), `resist_check` (`resist_compulsion()`), the terrain record's `check`
- [x] 1.5 The CLI `initiative` rows keep their die and bonus (no change needed beyond checking)

## 2. Fight screen: show them

- [x] 2.1 `fight.py`: `fmt_parts(parts)` (`d10 5 + AGI 5 - 1 rattled`: the die and stats label first, other terms value first, zeros already left out)
- [x] 2.2 `[ACT]` lines: `attack T (parts) vs defense T (parts)` then `margin M -> hit|crit|miss[, damage D]`; contests; `log_checks()`; terrain check lines if they show a roll; the initiative lines as `NAME: T (d10 D + B)`

## 3. Tests

- [x] 3.1 Scripted-RNG tests for each scenario in the delta specs (rattled jab, `STR|AGI`, guarding stance, rattled nerve check, flanked miss), checking the parts and the log text
- [x] 3.2 Over the seeded simulated fights: every `parts` list sums to its total; outcomes unchanged
- [x] 3.3 `mod_parts()` sums to `mods()` for a sheet with several conditions, knockdowns and 0 stamina
- [x] 3.4 `summary` stays digit-free (the existing simulation test covers it; check it still runs over the new records)
- [x] 3.5 `uv run pytest -n auto`; `tests/test_frozen_ai.py` passes without refreezing; `tests/stress.sh` (log text in TUI tests)

## 4. Docs

- [x] 4.1 `docs/dev/narration.md`: the `*_parts` / `parts` fields and labels; `docs/dev/testing.md` if a test file's scope changed
- [x] 4.2 Manual: `docs/manual/playing.md` and `rules.md` (reading a roll in the log), `command-line.md` (the outcome fields); rerun the screenshots that show the log (`uv run python docs/manual/screenshots.py --only ...`) and `docs/manual/generate.py`
