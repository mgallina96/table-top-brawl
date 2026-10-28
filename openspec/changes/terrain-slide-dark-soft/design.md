## Context

From a survey of the engine (main at 58c04fb): the map is static; a legend entry becomes `cell_kind()` (resolve.py
~958-984) with `name, tags, blocks, cost, cross, opaque, effects, hidden, spent_name, cover, tile, light`; per-cell rules
are `CellEffect`s on `enter` / `stay` / `shoved`. Cover (archived change add-cover) is the model for a new terrain
field: schema, `cell_kind`, the grid index (`_cell_index` ~1028), a resolve hook, the AI, a balance warning, the
editor, `terrain_mark`, narration.

- Push: `push()` (~2475-2513) steps straight away, stops before a blocking cell (shoved onto it) or a fighter.
- Damage: `_damage()` (~4609-4633); in `_resolve`, `_hit_moves()` (~4913: landing, drag, push) runs before `ev["damage"]
  = dmg` (~4934), so the target's final cell is known there. `apply_effect()` (~3972, damage ~4012-4015) applies a
  cell's effect damage. No damage reduction exists anywhere.
- Light: `light` / `light_color` are display only (schema comment ~751); `mapview.light_map()` (ui/mapview.py ~594-630)
  brightens cells a legend light sees within its radius (it also reads tile lights; no shipped tileset has any).
- Defense: `_defense_side()` (~4525-4540) adds cover via `shot_cover()`; the AI mirrors cover in `_engage()` and
  exposure (`COVER_SHARE`).

## Goals / Non-Goals

**Goals:** `slide`, `soft`, `dark` with engine rules, AI, lint, editor, drawing, narration; the four themed maps use
them.

**Non-Goals:** cheaper movement (fractional costs break the bucket search); hiding / ambush in the dark; levels and
falls (explored separately); `wall_slam` running a wall's `shoved` effects.

## Decisions

### Slide lives in `push()`

After `push()`'s own steps, while the target's cell is sliding and `slid < SLIDE_MAX` (3), try the next cell in the
same direction with the same stop rules; record `ev["slid"]` (the cells) for narration and the fight screen's motion.
The ai-hazard-shoves helper (`shove_cells()`) must share this stepping so the AI and the preview see the slide; this is
why this change lands after that one. `mapview.push_cells()` previews the slide.

### Lit cells in the engine

`lit_cells(grid) -> frozenset`: for each legend cell with `light` > 0 (and not spent/hidden in a way that hides the
light: follow `shown_entry`), every cell within Chebyshev radius `light` that `sees()` from the light's cell, plus the
light's own cell. Cached per map like the cover index. `mapview.light_map()` uses it for which cells are lit (keeping
its falloff for brightness) and dims unlit cells on a dark map by a fixed share; tile lights stay drawing-only.
`_defense_side()` adds `("in the dark", DARK_DEFENSE=2)` when the map is dark, the action is one `shot_cover` applies
to, and the defender's cell is not lit. The record gets `dark: true`. The AI: `_engage()` and exposure treat it as
cover of 2 (same formula, its own label "in the dark").

### Soft after the hit moves

In `_resolve`, after `_hit_target` and before `ev["damage"] = dmg`: if the action moved the target (landing, drag,
push/slide) or the hit added `prone`, and `position(target)` is soft, `dmg = max(0, dmg - soft)` and `ev["cushioned"]
= name`. In `apply_effect`, a `shoved` effect from a soft cell lowers its damage the same way. The minimum-1 rule of
`_damage()` stays for unsoftened hits. The AI's `_harm_damage` takes the landing cell (`shove_cells()`'s last cell) into
account for throw / push / drag actions and for actions with `prone` on hit.

### Narration

`summary()` / `beat`: "skids across the polished court", "lands on the mat, which takes the sting out", "hard to make
out in the dark" for a ranged miss helped by darkness (only when it mattered: the defense part decided the roll, as
cover does if it does). Names only, no numbers.

### Data

Rec Center Court: the floor `.` gets `slide: true` (benches, carts, stanchions stop slides). Iron Gym: the mat `m`
`soft: 2`, the ring ropes `soft: 1`. Club Nocturne and Old Attic: `dark: true`; check their lights leave both slots
and the centre partly lit and mirror-symmetric (the symmetry script in `.scratch/duels/` can be extended). Recheck
lint and a short AI-vs-AI smoke run per map.

## Risks / Trade-offs

- [Slides make shoves much stronger on the court] → cap 3, and the court has benches to stop on; watch play.
- [Darkness +2 is big for ranged builds] → it only affects 2+ cell actions on dark maps; tune the constant if needed.
- [Lighting as a rule depends on drawing data] → only legend lights count, never tilesets.
- [Snapshots and ratings move] → refreeze, rerun, record.

## Migration Plan

None: all fields default off.
