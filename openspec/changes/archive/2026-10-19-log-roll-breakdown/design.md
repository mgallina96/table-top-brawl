## Context

`resolve()` in `engine/resolve.py` builds the attack total in place: `rng.randint(1, 10) + stat(actor, a["attack"]) + a.get("to_hit", 0) + mods(actor)[0]`, then `range_mod`, `+1` for a charge, `+1` for a flanking ally, `- escape_penalty`. The defense total is `rng.randint(1, 10) + stat(target, a["defense"]) + mods(target)[1]`, then `-2` if cornered on an AGI defense and `+3` for an absorbing stance. Only `attack_roll`, `defense_roll` and `margin` are kept. `mods(c)` returns two sums over the conditions (`CONDITIONS[x]`; `cornered` left out of defense), minus `knockdowns`, minus 2 each when stamina is 0. The scramble contest (`vs_clinchers`) repeats the same pattern. The checks (`resist_compulsion()`, `hurt()`'s nerve check, the pass-out and yield checks in the submission code, the terrain `check`) each compute `d10 + stat [- 2 rattled]` and keep `{roll, needed|need, passed|ok}`. `fight.py` prints `attack X vs defense Y (margin M), damage D`, the contests as `vs NAME: attack X vs defense Y (margin M) -> ...`, and the checks through `log_checks()` as `label: roll vs needed -> ...`. The initiative is logged as `NAME: d10=D + B = T`.

## Goals / Non-Goals

**Goals:**
- Every roll the log reports shows its die and its terms by name.
- The parts are facts in the outcome record, so the CLI and any tool see them too.
- Bit-identical behaviour: same draws in the same order, same totals.

**Non-Goals:**
- No change to the `summary` or the `beat`.
- No change to the damage line (damage dice aren't broken down: `damage 3` stays; possible later).
- No change to the AI, which reads odds from `hit_table()`, not from records.

## Decisions

### Parts are recorded beside the totals, as `[label, value]` pairs

A small builder, `Roll`, collects terms: `Roll().add("d10", die).add(stat_label, v)...`, `.total`, `.parts`. The attack and defense computations are rewritten as a `Roll` each, adding the same terms in the same order, and the draws happen exactly where they do now (the die is drawn first, then the terms). `attack_roll = atk.total` as before; `attack_parts = atk.parts`. A term of 0 is not added, so `to_hit: 0` or a 0 range mod doesn't show.

Pairs instead of a dict: order matters for reading (die first), and two terms can share a kind (two conditions). JSON lists of two-element lists, so the CLI's output stays plain JSON.

Alternative: recompute the parts afterwards from the sheets. Rejected: a stance is consumed during the roll and conditions can change before the record is read, so the reconstruction could disagree with the total.

### Labels

- `d10`: the die.
- The stat as the action names it, resolved: `STR`, or for `STR|AGI` the one that counted (`AGI`; on a tie the first listed).
- `to_hit`: `to hit`.
- Each condition by its name, with its own modifier (`rattled -1`), in the order of the sheet's conditions; `knockdowns` as `knocked down xN` (one term, the total); `out of stamina` for the −2 at 0 stamina (not `winded`, the condition's own name: a fighter with both reads `- 1 winded - 2 out of stamina`). `mods()` stays as it is for its other callers; a sibling, `mod_parts(c, which)`, returns the named terms and `mods()` is checked against it in a test.
- `range` (the ranged weapon's range mod), `charge`, `flanked by NAME`, `escape penalty`, `cornered`, the stance by name (`guarding`, `bracing`).
- Checks: `d10`, the stat, `rattled`.

### The log line

`attack 9 (d10 5 + AGI 5 - 1 rattled) vs defense 7 (d10 2 + AGI 5)` then `margin 2 -> hit, damage 3` (or `-> miss`, `-> crit, damage 6`). A positive term after the first is ` + VALUE LABEL`, a negative one ` - VALUE LABEL`, except the stat, which reads `+ AGI 5` (label first, as on the sheet). The die reads `d10 5`. Contests: `vs NAME: attack 9 (...) vs defense 10 (...) -> keeps them down`. Checks: `nerve check: 6 (d10 3 + NRV 5 - 2 rattled) vs 7 -> FAILED`. Initiative: `Aida: 10 (d10 4 + 6)`, matching. One formatting function in `fight.py`, `fmt_parts(parts)`, used everywhere.

Two lines for an action instead of one: the parts make the line long, and the result belongs on its own line where the eye looks for it; the expanded map's log strip shows the same lines.

### Check records keep their keys

The existing check fields stay (`roll`, `needed`/`need`, `passed`/`ok`) and gain `parts`. No renaming in this change: the CLI's consumers and the tests read them.

## Risks / Trade-offs

- [A term added to a roll later is forgotten in the parts] → a test sums `attack_parts` / `defense_parts` / each check's `parts` and compares with the total, over many seeded simulated fights (`tests/test_simulation.py`'s fights), so a missing term fails.
- [The draw order changes by accident] → the `ScriptedRNG` tests and `frozen_ai.json` (`tests/test_frozen_ai.py`) catch it.
- [Long lines in a narrow log] → the log already wraps; the parts are short words.
