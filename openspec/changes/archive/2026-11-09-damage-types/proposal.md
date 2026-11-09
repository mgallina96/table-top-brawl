## Why

Damage is one generic number, so nothing can be fireproof, poison-proof or immune to a daze except through a few gear
fields. Typed damage with D&D-style resistance and immunity lets a sword also burn, a golem ignore poison and a
creature shrug off a condition, with one rule for every source of damage.

## What Changes

- Damage has a type: `blunt`, `slashing`, `piercing`, `fire`, `poison` or `bleed`, in one table.
- A damage step, a held object, a hold and a cell effect may deal several parts of different types. The first part
  takes the stat bonus, the crit and the charge; the extra parts are plain dice.
- Burning deals `fire`, poisoned `poison`, bleeding `bleed`; a fall is `blunt`. `self_damage` and an object's `hurt`
  stay untyped costs. Data without a type keeps today's kind of hit as its default.
- `resistant` (damage types) and `immune` (damage types and conditions) on sheets, creature templates and worn gear.
- Six timed conditions grant a resistance: `resist_blunt`, `resist_slashing`, `resist_piercing`, `resist_fire`,
  `resist_poison`, `resist_bleed`.
- Resistance halves a type's damage, rounded down, at least 1. It does not stack. Immunity makes it 0.
- A resisted damage-over-time instance hurts only on turns when its remaining timer is even.
- Immunity to a condition means it is never applied. Immunity to a damage type also stops the condition that deals it
  (`fire` stops `burning`). `down`, `wounded`, `pinned` and `compelled` can't be made immune.
- **BREAKING** `wear.soak`, its kinds and the `Soaked` event are removed. The four shipped pieces with soak are retuned:
  leather jacket and motorcycle helmet get +1 defense against strikes, kevlar vest is resistant to piercing, steel-toe
  boots keep only their slowed check.
- `Damaged` keeps its total and gains a breakdown by type; a new `DamageResisted` event tells the narrator.
- The AI's expected damage and condition prices account for types, halving and immunity.

## Capabilities

### New Capabilities

- `damage-types`: damage types, typed parts on every source, resistance, immunity to damage and to conditions, the
  resistance conditions, how they are reported.

### Modified Capabilities

- `equipment`: `wear` loses `soak` and gains `resistant`; `immune` also takes damage types; soaking is removed.
- `objects`: the common equipment's retuned pieces.
- `action-resolution`: damage over time is typed and subject to resistance and immunity.
- `narration-output`: gear in words loses `Soaked`.
- `fight-ai`: the AI reckons with types, halving and immunity instead of soak.
- `editor`: the Wear section loses soak and gains resistant; `immune` lists damage types.

## Impact

- Engine: `vocab.py`, `schema.py`, `resolve.py` (`hurt()`, `apply()`, `pass_out()`, `fall()`, `end_turn()`, removal of
  the soak helpers), `steps/harm.py`, `steps/conditions.py`, `events.py`, `narration.py`, `expect.py`, `ai.py`,
  `balance.py`.
- Present and UI: editor forms (steps, objects, sheets, creatures, map effects), fight log and text.
- Data: common objects, the skill's mirror, shipped fire and spike cells, test fixtures.
- Golden step digests and possibly the frozen AI snapshots are refrozen; ratings may move.
- A recorded fight in which a soaking piece took damage stops replaying exactly at that hit; saved states still load.
