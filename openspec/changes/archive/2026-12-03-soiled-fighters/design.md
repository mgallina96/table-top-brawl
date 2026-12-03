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

## What changed in practice

- **`soil.py`**, a small engine module (`soil()`, `clean()`, `soil_of()`), so `resolve.py`, `rest.py` and
  `tournament.py` share one writer and one cleaner. The seed is a string (`"{id}|{sorted soil}|{amount}"`), which
  `random.Random` hashes the same on every run and platform.
- **Cleaning counts the HP really given back**, not the amount rolled: a heal of 7 on a fighter 2 HP short cleans 2
  (the spec's "Every HP a fighter gets back"); a downed fighter healed from -3 to 4 gets 7 back.
- **A short rest cleans too** (`rest.short_rest()`), as a heal of the HP it gives back; the design named only
  `slept()` and `recover()`, the proposal "a rest ... cleans in proportion".
- **A campaign's carry cleans**: `campaign.carry()` is `tournament.recover()`, so a fighter carried into the next step
  arrives cleaned by the HP recovery gave back; "Into the next fight" checks that the next fight opens with the soil
  the campaign carried (`state.status`), not the soil of the fight before. `recover()` gained an optional `who` (the
  tournament passes the fighter's id) for the seed; the campaign seeds by the soil and the amount alone.
- **The lying entry** is `[x, y, key, side, soil, material?]`: the soil after the side, the material last as before,
  so the client reads the material at index 5 of a lying entry and 4 of a living one.
- **`HP_STEP` and `hp_share()` are gone** from `layers.py` (nothing else read them); `SOIL_STEP` and `soil_shares()`
  replace them. The client's `stainLevel()`/`HALF` became `coatLevel()`/`FULL`/`LEAST`, and `Stain` is
  `{coats, look, light}` (a cover's stain is one blood coat, `bloodStain()`).
- **The acid ink by tone**: the client takes the floor's tone from the `wet` field's `light` (always sent) and uses
  `acid.ts`'s own INK, RIM and GLOW (as acid-splash shipped them: `#9ccc2c`/`#6a9a10`, rims `#4f5f12`/`#38480a`, glow
  `#c4f040`/`#8cc018`) for the tint, the brighter patches and the pits' rims; the pits are `#d8e6a0`.
- **Tuned by eye (task 2.4)**, on Chromium screenshots of the arena at 2x and 6x, dark and light tilesets, six
  fighters (blood, burnt, acid, clean, mixed, poison) and the cyclops as an icon, then a heal of a quarter of their HP,
  then full coats:
  - burnt: the first try (grey soot halo, square embers) read as mud on a light glyph. Now each patch is char
    `#1e1712` in soot `#3a332c` in a singed brown halo `#6b3a1a` at 0.5, more patches (0.8 x BLOTS at full), and
    round ember flecks `#a8461a` (the design's `#8a3a12` vanished at label size);
  - poison: with a wide sickly rim it read olive at label size; the rim is now thin (1.12x) and half the veins are a
    darker purple (`#3a1446`), so it reads livid purple first;
  - acid: the tint (0.25 to 0.65 alpha), glow patches and rimmed pale pits read at a glance on both tones as designed;
  - blood: unchanged (the material palettes).
- **A pre-existing client failure**: `ground.test.ts` "A skeleton's death" fails on main too (not touched here).
