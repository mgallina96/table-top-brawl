## Context

A hit today is one integer (`ctx.dmg`), reduced by soft ground (`_cushion()`) and by gear's flat `wear.soak`
(`R.soak()`), then dealt by `hurt()`. Holds, cells and falls call `hurt()` too; damage over time writes HP directly in
`_damage_instances()`, 1 HP per instance. `R.hit_kind()` already classifies a hit as shot, sharp or blunt. Conditions
all pass through `R.apply()`, where worn gear can refuse them (`_gear_stop()`), and the AI reads the same through
`Step.expected()` and `condition_facts()`.

Shipped dice are small (mostly 1d4 to 1d8) against a median of about 28 HP, and ticks are 1 HP, which drives the
rounding decisions below.

## Goals / Non-Goals

**Goals:** one mitigation path for every typed source; adding a type is a table entry plus its words; untyped data and
old saves keep working; a fight whose fighters have no defenses draws the same dice as before.

**Non-Goals:** vulnerability; per-setting damage types; giving shipped creatures resistances (this change types their
damage where it is obvious, content follows); typing `self_damage` and an object's `hurt`.

## Decisions

**Data shape.** A damage step gains `type` and `also`: `{"step": "damage", "dice": "1d6", "stat": "STR", "type":
"slashing", "also": [{"dice": "1d4", "type": "fire"}]}`. Objects, a hold and a cell effect, whose `damage` is already
a bare dice field, gain `damage_type` and `damage_also` (the same list shape). One shared pydantic model validates an
extra part. With `held: true` the object's type and extras replace the step's, as its dice already do; the step's are
what a bare-handed use deals.

**Parts, not one number.** The hit carries a list of `(type, amount)`; `ctx.dmg` becomes that list's holder. The first
part is the existing roll, with the stat bonus, crit, minimum 1 and charge. Extra parts are rolled and added as they
are. Alternative considered: several `damage` steps in `on_hit`. Rejected because objects, holds and cells need the
same shape anyway, and the crit and charge would need a "which one is primary" rule regardless.

**Dice.** Extra parts draw under the source's own roll name (`damage`, `hold_damage`, `cell_damage`) after the first,
so a test scripts `{"damage": [3, 2]}`. Rolls never depend on the target's defenses, and with no extra parts the draw
is unchanged. An area action keeps each part's roll for all its targets (`extras["area_damage"]` holds the list).

**One choke point.** `hurt()` takes parts, applies immunity and resistance, deals the sum, emits one `Damaged` and
returns the amount dealt. Soft ground runs before it because only the hit and shoved paths have it; it takes off
physical parts only, in order. Same-type parts merge before halving, so rounding happens once per type. Cell effects
report what `hurt()` returned.

**Default type.** No data migration is required: a part with no type gets `hit_kind()` for a hit (renamed outputs:
piercing, slashing, blunt) and `blunt` for a hold, a cell or a fall. Saved states hold object dicts with no type, so
the fallback is needed regardless. Shipped data is annotated only where the default is wrong.

**Resistance is a set, not points.** Halving, rounded down, at least 1 when anything got through. Against 1d4 that
gives 50% of full damage where plain flooring gives 40% and zeroes a quarter of hits. Flat points were rejected by
the user in favour of D&D's rule.

**Soak is removed.** Keeping flat soak beside halving was a second layer only to preserve gear's balance. Lighter
protection uses `wear.mods.defense`, which already exists. The price is no light-versus-heavy armor within a type and
no stacking; both are accepted.

**Ticks use timer parity.** Halving 1 HP is either 0 or 1, so rounding cannot work. A resisted instance hurts when its
remaining turns are even, which halves over its life with no new state, so undo and replay need nothing. Alternative
considered: a stored half-point bank per kind, rejected as new status for the same result.

**One set of names.** Types are `fire`, `poison`, `bleed`, never the condition names, so `immune` is one list holding
both and the schema can tell them apart. `vocab.DOT_DAMAGE` maps `bleeding` → `bleed`, `burning` → `fire`, `poisoned` →
`poison`; it also gives the implied immunity.

**Resistance conditions are generated.** `resist_<type>` entries in `CONDITIONS` (and their beat words and AI prices)
are built from `DAMAGE_TYPES`, three turns by default, so any existing condition source can grant one and a new type
gets its condition for free.

**Readers.** `R.immune_to(c, name)` and `R.resistant_to(c, type)` union the sheet, the worn pieces and (for resistance)
the `resist_*` conditions; each returns where it came from for the event. Immunity sits at the top of `apply()`,
before the `CANCELS` rule, so a fire-immune wet fighter stays wet. `pass_out()` checks it too, because a submission's
knockout reaches it without `apply()`. `pinned` and `compelled` are outside the rule, as gear's are.

**Reporting.** `Damaged` gains `parts`, a tuple of `(type, amount)`; every reader that sums `amount` is unaffected.
`DamageResisted(who, damage_type, prevented, immune, item)` is emitted per type for hits, holds, cells and falls, not
for ticks (a line every turn is noise). `Resisted.item` becomes optional for an immunity on the sheet.

**AI.** `Damage.expected()` convolves the parts' distributions; a `halved()` helper sits beside `shifted()`. An immune
part drops out. `cond_trouble()` scales a damage-over-time kind by 0.5 for a resistant bearer and 0 for an immune one.
`gear_worth()` swaps `GEAR_SOAK` for a value per resisted type. `HARM` prices `resist_*` as a gain.

## Risks / Trade-offs

- [Resistance is much stronger against big weapons than soak was] → only the kevlar vest ships with one, against
  piercing, and the retune is one data edit away.
- [Hot-path cost in `expected()`] → convolution runs only when a step has extras; defense lookups are set reads, and
  a fighter with no defenses short-circuits.
- [A direct `conditions[...]` write bypasses immunity] → `R.apply()` is the rule already; the implementer sweeps the
  writes in `resolve.py` (`prone` near the top of the file, `compel`) against the unstoppable list.
- [Event changes move the golden digests] → refreeze `test_steps_golden.py`, and `test_frozen_ai.py` if decisions
  moved, with no further justification (house rule).

## Migration Plan

No state migration. `soak` left on a saved worn piece is ignored. `wear.soak` in a data file is rejected by the schema,
and all shipped and fixture data is updated in this change. A fight recorded with a soaking piece stops replaying
exactly at its first soaked hit, which `R.replay()` names.

## What changed in practice

- An extra part (`also`, `damage_also`) always names its `type`: only the first part has a default, so the schema
  requires it there.
- The editor edits extra parts as text in one box (`1d4 fire, 1d6 poison`, field kind `parts`) instead of a new row
  widget in both front ends; a part with no valid type is "half typed" and writes nothing until it has one.
- `pass_out()` returns whether it knocked them out, so a target immune to `unconscious` still gets a lock's yield check.
- A `sleeper` immune to `prone` is left off the ground in `R.preset_status()`, the one direct write the sweep found
  that the rule reaches; `down`, `wounded` and `compelled` are outside it.
- `gear_worth()` adds `GEAR_TYPE_IMMUNE` for a piece immune to a damage type, beside the `GEAR_RESISTANT` the design
  names, because a damage type has no entry in `HARM`.
- Beyond the listed data typing, the crossbow bolt and the chaingun are `piercing` and the blade trap's swing
  `slashing`, whose defaults were wrong too, and the steam vent `fire`.
- Tasks 7.3 and 7.4 live in `tests/test_damage_types.py` and `tests/test_equipment.py`; "A burning blade" and "A
  resistant creature" in `tests/test_editor_damage_types.py`, since `tests/test_editor_counts.py` fixes the number of
  tests in `tests/test_editor_records.py`.
