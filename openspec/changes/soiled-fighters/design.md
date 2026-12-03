## Context

Today `layers.living` sends each fighter's HP share (`hp_share()`, rounded to `HP_STEP` 0.05) and the material
(`stain_look()`); `bloodied.ts` stains a label or icon below `HALF` (0.5), in `STEPS` (8) levels, in the material's
palette (blood, ichor, oil, bone, ash); a dead fighter's lying label is stained in full. Damage reaches HP through
`hurt()` (typed parts, after immunity and halving: `Damaged.parts`) and the damage-over-time ticks
(`_damage_instances()`, a `Damaged` with one typed part); HP comes back through `restore_hp()` (the `heal` step, a
consumable's `use`), a rest (`rest.slept()`) and a tournament's `recover()`.

Answers asked up front: the soil is **carried like HP** (in the status, through campaigns and worlds; healing and
rest clean it).

## Goals / Non-Goals

**Goals:** the look tells the fight's story by damage type; healing visibly cleans a part of it; nothing in the rules
or the dice changes.

**Non-Goals:** soil on the ground or on covers (the marks keep doing that); washing (water, rain, a `wet` condition
cleaning soil) — a later idea; the terminal (frozen); the AI (it never reads soil).

## Decisions

1. **Soil is status, written by the rules, read by no rule.** It must carry like HP, so it lives in the status, not
   in the session's marks. The rules write it at the two places HP is lost by type (`hurt()` after mitigation: what
   was actually taken, so an immune ghoul in acid stays clean; the ticks) and the one place HP comes back
   (`restore_hp()`), so every source is covered by construction. It is an optional key (absent reads clean, as
   `mended`): no `fresh_status()` default, no migration, no `STATE_VERSION` bump; `copy_status()` copies it; the steps
   golden leaves it out (`LATER_KEYS`). The AI's playouts carry it harmlessly.
2. **Looks, not types**: `SOIL_LOOKS` in `vocab.py`, from damage type to look (`blunt`, `slashing`, `piercing`,
   `bleed` → `blood`; `fire` → `burnt`; `acid` → `acid`; `poison` → `poison`); a new damage type adds an entry (the
   damage-type recipe in `docs/dev/engine.md` gains the line). The amount is HP, capped at max HP per look; the wire
   sends shares.
3. **Random cleaning without dice.** A heal takes `amount` points off, one at a time, each from a look picked with
   weight its current amount, from a `random.Random` seeded by a hash of (fighter id, the soil before, the amount):
   deterministic for replay, and seeded fights draw exactly the dice they did. A rest or `recover()` cleans the same
   way for the HP they give back; a heal to max HP (`slept()`) clears it.
4. **The client.** `bloodied.ts` keeps its machinery (glyph cache, icon masks, palettes) and draws one stain per look
   with its own blotch seed (fighter id + look), its level from that look's share: full at a share of 0.5 (so half
   the fighter's HP in one look is a full coat), `STEPS` levels, nothing below 0.05. Order bottom to top: burnt,
   poison, acid, blood. The cache key is the levels per look plus the material.
   - blood: the material palettes as now;
   - burnt: char `#1e1712` / soot `#3a332c` blotches, a few ember flecks `#8a3a12` at their edges, no runs;
   - acid: `#9ccc2c` (dark tileset) / `#6a9a10` (light) tint at low alpha with pale pocks `#d8e6a0`;
   - poison: livid `#5a2a6a` blotches with sickly `#6a8a3a` edges, vein-like short strokes.
   No look moves.
5. **The dead keep their soil.** The old full stain on death came from the HP share being 0 or less; with the story in
   the soil, a burnt corpse should look burnt. The lying entry carries the soil.

## Risks / Trade-offs

- [A fighter that starts hurt looks clean] → accepted; a scenario can't set soil (it could later: an optional
  starting `soil` on a scenario's fighter).
- [Many small heals] → each is a handful of picks; negligible.
