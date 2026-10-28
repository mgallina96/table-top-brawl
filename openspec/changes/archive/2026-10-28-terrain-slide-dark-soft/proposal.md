## Why

The themed duels pretend to have mechanics the engine can't express: the court's polished floor is plain floor, the
gym's mat is cosmetic, and the club's and attic's lights only change how the map is drawn. Three small terrain fields
make them real and reuse the path cover took (schema, engine, AI, lint, editor, drawing, narration).

## What Changes

- **Slide**: a legend entry may be `slide: true`. A pushed fighter who ends a push step on a sliding cell keeps going
  one more cell in the same direction, cell after cell (at most 3 extra cells), until a cell that isn't sliding, a
  blocking cell (slammed into it, as a push ends today) or a fighter stops them; every cell passed runs its `shoved`
  effects as a push does today. Walking is unchanged.
- **Darkness**: a map may be `dark: true`. The engine computes which cells are lit from the legend's lights (a cell
  within a light's radius that the light can see); on a dark map, an opponent action used from 2 or more cells away (the
  same actions cover applies to) against a defender on an unlit cell gives the defender "in the dark" on the defense
  roll (+2), next to any cover. Melee is unchanged; no hiding. Unlit cells of a dark map are drawn dimmer.
- **Soft ground**: a legend entry may be `soft: 1` or `2`. A hit that throws, drags or pushes its target onto a soft
  cell, or knocks them prone on one, deals that much less damage (never below 0); a soft cell's own `shoved` effect
  damage is reduced the same way (padding). The narration names it ("lands on the mat").
- The AI scores all three: slides through the push cells (via ai-hazard-shoves' helper), darkness like cover in
  exposure and in its ranged choices, soft ground in the damage it expects from a landing.
- Lint: warnings for `slide` on a blocking cell, a dark map with no light, `soft` on a cell nothing can land on.
- Editor: the legend entry form gets "slide" and "soft"; the map form gets "dark".
- Shipped data: Rec Center Court's floor slides; Iron Gym's mat (and ring ropes as padding) is soft; Club Nocturne and
  Old Attic are dark (their existing lights now count); other maps unchanged unless a lit map wants it.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `grid-movement`: sliding pushes, darkness on the defense roll, soft ground.
- `fight-ai`: slide, darkness and soft ground in the AI's judgement.
- `editor`: the slide, soft and dark fields.

## Impact

- `src/fights/engine/schema.py` (`LegendEntry.slide`, `.soft`; `Map.dark`), `src/fights/engine/resolve.py`
  (`cell_kind`, `_cell_index`, `push()`, `lit_cells()` cached like the cover index, `_defense_side`, the damage step in
  `_resolve` and `apply_effect`), `src/fights/engine/ai.py`, `src/fights/engine/balance.py` (lint warnings),
  `src/fights/ui/mapview.py` (push preview, dim unlit cells, `light_map` reusing `lit_cells`, `terrain_mark`),
  `src/fights/ui/editor/maps.py`, narration (`summary`, `beat`: names only, no numbers).
- Depends on ai-hazard-shoves (its push-cells helper); implement after it lands.
- AI decisions change: refreeze snapshots, rerun ratings.
- Data: the four maps above. Manual: `docs/manual/maps.md` (the fields), `docs/manual/editor.md`; screenshots of a
  dark map if one exists in the manual.
