## Context

A light today is a legend entry's `light: N` (and `light_color`), or a tileset tile's (display only):
- the rules: `resolve.load_map()` builds `grid["light_cells"]` ({cell: N}) from the entries, and `light.light_levels()`
  turns it into each cell's light level (falloff times `visibility()` through the grid, the light's own cell
  skipped), which `lit_cells()` reads on a `dark` map (the darkness defense, the AI, the terminal's unlit shade);
- the terminal: `draw.light_map()` brightens what each light cell sees, in its colour;
- the browser: `layers.light_field()` sends `lights` as `[x, y, N, colour, kind]`, `kind` from the tile
  (`light_kind()`: fire, lava, water, neon_sign, strobe, steady), and `light.ts` flickers each by kind and traces it
  in the shader (soft-edged since the last fix: a light is a 0.4-cell disc).

So a lamp needs a cell, and that cell is whatever its entry is: the grocery store's hanging lights are blocking `L`
cells in the aisles. The user wants lights on their own layer: purely a light, blocking nothing, in two kinds (fire
for candles and torches, lamp, optionally blinking at random for horror) with a tint. Decided with the user: a
blinking lamp counts as always on for the rules; the fixture shows only in the editor; the grocery store's `L` cells
are converted.

## Goals / Non-Goals

**Goals:**
- Lights placed anywhere on a map (any cell, wall or floor, any level) without spending the cell.
- The same light in the rules, the terminal and the browser as a legend light of that radius and colour.
- Fire and blinking looks in the browser; tint everywhere.
- Painted in the map editor like the overworld layers.

**Non-Goals:**
- Lights that change state in a fight (shot out, switched off, lit): no rules read a ceiling light beyond its light.
- A fixture drawn in a fight (a glyph, an icon) or a light cone/direction: a ceiling light shines all round.
- Replacing legend lights: they stay (a lamp post that blocks is still a legend light); only the grocery store moves.

## Decisions

**A painted layer, not a list.** `ceiling: {rows, legend}` beside `rows`, as `areas` is (`MapAreas`: rows of the
map's size, `.` for none, a legend of one-character glyphs other than `.`), each glyph a light preset:
`{kind: "fire" | "lamp", light: N (LightRadius), color?: LightColour, blink?: bool}`. A map with levels gives each
`Level` an optional `ceiling` (rows only), sharing the map's ceiling legend; a level without one has no ceiling
lights. Why rows: the editor's painter already paints `risk` and `areas` rows from a legend (`editor/layers.py`), a
preset is reused across many lamps (the grocery store's eight are one glyph), and a map file stays readable.
Alternative: `lights: [{at, level, kind, ...}]`, simpler to load but a new kind of editor tool and repetitive data.
Validation (the schema): the rows' size as `_layer_rows()` checks it (each level's too), every glyph in the ceiling
legend, `blink` only on a `lamp`, `color` a `#rrggbb`. Unknown keys rejected (Strict).

**Into the rules through `light_cells`.** `load_map()` adds each ceiling light's cell and N to
`grid["light_cells"]`; where a cell already gives light (its entry's `light`) the larger N wins (two lights on one
cell would double-count a cell that is one fixture's spot). Nothing else in the grid changes: no `blocks`, no
`opaque`, no cover, no entry. `light_levels()` and its traversal are unchanged: the light sits at the cell's centre
and its own cell is skipped, so a lamp over a wall lights both sides of it, as a lamp hanging from the ceiling there
would. A blinking lamp is in `light_cells` like any other (always on for the rules), so `lit_cells()`, the AI and
ratings stay deterministic. `load_map()` also keeps `grid["ceiling_lights"]`: `[(cell, N, colour or None, kind)]`
for the picture, `kind` `fire`, `steady` or `blink`.

**The terminal** (`draw.light_map()`) takes the ceiling lights as light cells of their N and colour (LIGHT_COLOR
without one), after the entries and the tiles, the brightest winning a cell as now. No glyph is drawn for them.

**The browser** (`layers.light_field()`) appends each ceiling light in the window's level to `lights` as
`[x, y, N, colour, kind]` (shifted as the others), `kind` `fire` (the existing fire flicker), `steady`, or `blink`.
`light.ts` gets the `blink` kind in `flicker()`: the lamp is on (`i` 1, a faint hum of ±0.02) most of the time; at
random moments it fails: dark (`i` 0.03) for a spell of 0.1 to 1.2 s, often stuttering back (one to three short
flashes) before it holds, the moments drawn from a seeded hash of the light's seed and the time in slots of 0.5 s
(a failure starting in about one slot in six), so each lamp blinks on its own rhythm, the same in every tab. The
light pass already re-renders on the flicker's step while any light flickers.

**The editor.** The map form's painter gets a fourth layer, `ceiling` (`LAYERS = (CELLS, RISK, AREAS, CEILING)`),
painting the ceiling legend's glyphs (`.` erases), on the level shown; a ceiling legend panel lists the presets and
edits one (kind, radius, colour, blink: disabled for fire), as the areas' legend panel does; a new preset takes the
first free glyph of `abc...`. While the ceiling layer is shown, the map draws each ceiling light's glyph over its cell
in its colour; in the other layers and in fights, nothing marks them. A map saved with no ceiling glyph left drops
`ceiling` (and the levels' `ceiling`), so a map that never used it keeps its file as it was.

**The grocery store.** The eight `L` cells become `.` (tiled floor); a ceiling legend `{"L": {"kind": "lamp",
"light": 6, "color": "#f4f8ff"}}` puts a lamp over each of those cells. The end-cap lights (`l`, on the shelving)
stay legend lights. The scenarios on the map are re-linted (the new floor cells only widen where fighters may stand).

## Risks / Trade-offs

- [A ceiling light over a wall lights both sides] → intended (a lamp over a partition); a map that doesn't want it
  puts the lamp elsewhere.
- [The rules count a blinking lamp as always on, so a fighter in a blinking corner is "lit" while the picture is
  dark] → chosen by the user for determinism; the blink is mostly on.
- [Many ceiling lights cost the light pass and `light_levels()` as many legend lights would] → the same budgets
  (MAX_LIGHTS, FALLOFF_FLOOR); a map with hundreds of candles is the author's choice.
- [The rows grow every map file that uses it] → only maps that use it; absent means none.

## Migration Plan

Additive: `ceiling` is optional, old maps load unchanged and old fights replay the same (their maps have no ceiling).
The grocery store's conversion changes that map's cells: a saved fight on it reloads with the new map (the `L` cells
were never stood on, so no placement breaks).

## Open Questions

None.

## What changed in practice

- **One failure per six slots, not odds of one in six per slot.** With independent odds per 0.5 s slot, about one
  lamp seed in 150 broke the spec's "Dark now and then" numbers over 30 s (under 5% dark, over 35%, or fewer than
  four spells). `flicker("blink")` now picks one failing slot in each run of six (still "about one slot in six"),
  which keeps every seed between about 8% and 31% dark with eight spells or more (checked over 6000 windows). A
  stutter's flashes are 70 ms (longer than the flicker's 50 ms step, so each is drawn); about two failures in three
  stutter; a short failure gets fewer flashes so they fit.
- **The ceiling joins the grid in `grid_of()`, not only `load_map()`.** `grid_of()` is what builds a map's grid
  (load_map() caches it; the editor and the lint use it directly), so `R.ceiling_lights()` is read there and the
  editor's and the lint's grids light alike (a dark map lit only by the ceiling gets no "no light" warning).
- **"Blink disabled for a fire" is the blink tick hidden for a fire.** The presenter's kit has no disabled tick
  box; switching a light to a fire also drops its `blink`.
- **The ceiling is pruned at save, not at the stroke.** Erasing the last ceiling glyph keeps the presets while the
  map is open (paint again without remaking them); saving a map with no ceiling glyph drops `ceiling` and the
  levels' `ceiling` (`layers.prune_ceiling()`). Resizing a map resizes its ceiling rows too.
- **The compact map file writes the ceiling's rows one per line** (`map_json_compact()`), as the map's rows, so the
  Grocery Store's file stays readable and still round-trips in the editor.
