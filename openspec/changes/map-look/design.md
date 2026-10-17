## Context

- **`mapview.map_text()`** draws 2 characters per cell from `map_layout(grid)` (the file's glyph rows and legend; the
  engine's grid keeps no glyphs):
  - floor is `· `, other glyphs are doubled;
  - fighters are `label_of()` in `side_color()`;
  - backgrounds come from the selection layers: `SHADE_BG`, `CURSOR_BG`, `DEST_BG`, `AWAY_BG`, `ZONE_BG`;
  - objects are `OBJECT_GLYPH` in `OBJECT_COLOR`, and bodies are in `DEAD_STYLE`.
- **`legend_text()`** lists features, objects, sides and `dead`, at most 2 lines in the pane.
- **`overview_text()`** draws half blocks with `OV_*` colours.
- **The editor's `MapPainter`** draws through `map_text(..., rows=)`.
- **Tests:** `tests/frozen_arena_map.json` freezes the arena drawing (`test_viewport.py`).
- **After `add-trap-cells`:** `shown_entry(grid, cell)` is what a cell looks like (an unrevealed hidden cell is the
  floor). After `add-grid-terrain`, the legend marks "(slow N)" and "(climb N)".

## Goals / Non-Goals

**Goals:**
- A map that reads at a glance: rooms, walls, doors, furniture, the floor, objects.
- No changes needed to existing maps.
- Light and dark terminals, colour-blind players, and an exact ASCII fallback.

**Non-Goals:**
- Overlays: path, threat, sight, light (`map-overlays`).
- Animation (`map-motion`).
- Fighter graphics beyond the side palette.
- Images or sixels.

## Decisions

### 1. The cell composition

Every cell is composed in this order, each layer optional:

1. **Tile:** the 2-character glyph, its fg and its bg, from `tile_of(grid, cell)`.
2. **Texture:** a variant glyph and the checker background (floor-like tiles).
3. **Overlays:** reserved for `map-overlays` (a background tint and/or dimming). This change defines the hook,
   `overlay=` on `map_text()`, a function from cell to style, empty by default.
4. **Selection:** shade, cursor, destination, away, zone, anchor. The background wins over the tile's.
5. **Content:** an object glyph, then a body, then a fighter or a ghost/`[]`/`<>` marker. Its foreground and glyph
   win; the background stays the composed one.

`draw_cell(...) -> (text, style)` implements the order once. `map_text()` loops over the window and appends. The
painter, the pane, the expanded map and the placement screen all go through it.

### 2. Tiles and tilesets

A tileset file (`schema.Tileset`, strict):

```json
{
  "name": "dark",
  "tiles": {
    "floor":      {"glyph": "· ", "fg": "#4a5560", "variants": ["· ", "  ", "  ", " ."], "checker": "#1c2126"},
    "stone_wall": {"glyph": "██", "fg": "#8a8f98", "bg": "#2a2e33", "join": "wall"},
    "door":       {"glyph": "▯ ", "fg": "#d9a441", "bg": "#3a2a14"},
    "crate":      {"glyph": "▣ ", "fg": "#b07a3a"},
    "...": {}
  },
  "defaults": [
    {"tags": ["wall"], "tile": "stone_wall"},
    {"tags": ["exit"], "tile": "door"},
    {"blocks": true, "tile": "obstacle"},
    {"tile": "feature"}
  ],
  "floor": "floor",
  "objects": [
    {"tags": ["ranged"], "glyph": "} ", "fg": "#b0bec5"},
    {"tags": ["sharp"], "glyph": "/ ", "fg": "#cfd8dc"},
    {"tags": ["throwable", "breakable"], "glyph": "¡ ", "fg": "#81d4fa"},
    {"glyph": "∘ ", "fg": "#c9a14a"}
  ]
}
```

- **The fields:** `glyph` is exactly 2 characters, each single-width (checked with `wcwidth`; Decision 7). `fg` and
  `bg` are `#rrggbb` or `default`. `variants` is a list of 2-character strings. `checker` is a colour. `join` is a
  group name.
- **Defaults** are tried in order: an entry's `tags` must all be on the legend entry, `blocks` must match if given, and
  the first match wins. The last rule has no condition, so every feature gets a tile.
- **`tile_of(grid, cell)`:** the cell's shown entry (`shown_entry()`), then its own `tile` if named and present in
  the tileset, else the defaults; the floor uses `floor`.

### 3. Walls that join up

A tile with `join: G` draws from its 4-neighbour mask among cells whose tiles share the group G:

| Mask (N E S W) | First char | Second char |
|---|---|---|
| none | `■` | ` ` |
| E W | `═` | `═` |
| N S | `║` | ` ` |
| E S | `╔` | `═` |
| S W | `╗` | ` ` |
| N E | `╚` | `═` |
| N W | `╝` | ` ` |
| N E S | `╠` | `═` |
| N S W | `╣` | ` ` |
| E S W | `╦` | `═` |
| N E W | `╩` | `═` |
| all | `╬` | `═` |
| N or S alone | `║` | ` ` |
| E alone | `═` | `═` |
| W alone | `═` | ` ` |

The second character continues east only when the east neighbour joins, so a horizontal wall is one unbroken line.
The tile's `fg` and `bg` apply. The `ascii` tileset has no `join`. The masks are computed per window draw from the
rows, which is cheap.

### 4. Texture

- **Variants:** a tile with `variants` picks `variants[h % len]`, where h is a stable hash: `zlib.crc32(f"{map
  name}:{x},{y}")`. The same cell always looks the same, on every redraw and every run.
- **Checker:** `checker` sets the bg on cells where (x + y) is odd.
- **Readability:** variants should be mostly blank or near-blank, so the floor stays calm (the shipped tilesets are
  tuned for it, and checked by eye in task 6.2).

### 5. Sides

- **The palette:** `SIDE_COLORS` becomes an Okabe-Ito based order, distinguishable for the common colour-vision
  deficiencies: sky blue, vermilion, bluish green, orange, reddish purple, yellow, blue, then the current extras.
- **Shape cues:** the actor's highlight stays reversed. The legend's side item shows a sample label, and a side's
  index past 4 also gets an underline-dot style. Shape cues are kept small, so labels stay readable.
- **Tilesets** may override the palette (`"sides": [...]`), for the light one.

### 6. The overview

- **Colours:** blocking cells use their tile's `bg` (else `fg`), standable features their `fg`, the floor the floor
  tile's `checker` (else a dark default).
- **Braille:** when `overview_scale()` would exceed 1 (the map is bigger than the budget in half-block cells),
  `overview_text(..., mode="braille")` draws 2×4 cells per character. A dot is on for a blocking cell, and the
  character's colour comes from the most important content in it (actor > fighter > feature > wall). Half blocks
  stay for maps that fit. That gives twice the horizontal resolution and twice the vertical at the same size.

### 7. Width safety and themes

- **Single width:** every tileset glyph character must be single-width (`wcwidth() == 1`). `wcwidth` becomes a
  dependency (small, pure Python). The schema refuses others with "glyph 'X' is not single-width".
- **Which tileset:** `--tiles` takes a name from `tiles/` or a path. With none, it's `light` if
  `app.current_theme.dark` is false, else `dark`. The editor and the fight screen share `mapview.load_tileset()`,
  which is cached.
- **The ASCII tileset reproduces today's drawing exactly:** floor `· `, glyph doubled, objects `∘ ` in
  `OBJECT_COLOR`. The frozen drawing test runs with it.

### 8. The editor

- **The painter** draws with the app's tileset.
- **Each `LegendRow`** gets a tile Select: "(default: stone_wall)", then every tile name. Choosing one writes `tile`;
  choosing the default removes it.
- **The map summary** says which tile each entry resolves to.
- **The lint:** a named tile missing from the current tileset is a warning ("tile 'x' isn't in the dark tileset: drawn
  as its default").

### 9. The frame

The map pane's border title is the map's name (`#map` `border_title`). The expanded map keeps it. This costs no
height: the border is already there.

## Risks / Trade-offs

- **Fonts:** some fonts lack box-drawing or braille glyphs, or draw them at odd widths. The `ascii` tileset and the
  half-block overview are the fallbacks, and `--tiles ascii` is documented for that.
- **Colour clutter:** too many backgrounds fight the selection layers. Selection always wins, and the tilesets keep
  tile backgrounds dark and low-contrast.
- **Cost:** composing styles per cell is a little more work per draw. The window is at most 24×16 cells in the pane,
  so it's negligible. The expanded map on a 50×50 map at full size is measured in the bench task.
- **Hidden traps:** a tile that could give a hidden cell away would be a leak. `tile_of()` only sees `shown_entry()`,
  and a test checks that an unrevealed plate draws exactly as floor, variant included.

## Open Questions

None.

## Implementation notes

- **Task 0.1:** `add-trap-cells` and `add-fixed-creatures` are merged and archived
  (`openspec/changes/archive/2026-10-17-*`); the branch starts from main after them. `tile_of()` takes the cell
  through `R.shown_entry()` and the glyph through `shown_rows()`, so an unrevealed plate is the floor tile with the
  floor's variant and checker, and its neighbours' joins don't see it: `test_no_trace_before_it_is_revealed` and
  `test_an_unrevealed_plate_draws_exactly_as_floor` compare the bar with the same bar without a plate, whole
  drawings, legend and overview, with every shipped tileset.
- **No Textual in the lint:** `load_tileset()` and `tile_name()` live in a new engine module, `tilesets.py`
  (`mapview` re-exports them, so `mapview.load_tileset()` is the design's name), because `balance.lint_map()` needs
  the tileset and `mapview` imports Textual.
- **Tileset fields beyond Decision 2**, each needed for "ascii reproduces today's drawing exactly":
  - a tile's `glyph` is optional: without one the cell shows the map's glyph doubled (the ascii look, and the
    `feature` / `obstacle` fallbacks of dark and light, so an unknown feature keeps its letter);
  - `side_sample` (`label` | `square`): the legend's side item, a sample label on dark and light, today's `■` on
    ascii; `braille` (default true; false on ascii, a fallback for fonts without braille); `overview` (`floor`,
    `block`, `feature` colours that win over the tiles': ascii keeps the old `OV_*`);
  - `lines` on a joined tile (`double` default, `heavy`, `single`): the bar counter joins in its own group with
    heavy lines, so it doesn't read as one more wall. The window doesn't join (the wall stops round it as round a
    door): joined, it would have been the wall's line in another colour only.
  - `_`-prefixed keys are notes (`_doc`), as in the common data files.
- **`tileset=None` is ascii** for `map_text()`, `legend_text()` and `overview_text()` (library use, tests, the
  frozen drawing); the apps always pass theirs. `SIDE_COLORS` is the new Okabe-Ito order and the ascii tileset's
  `sides` the old palette.
- **Shipped maps:** the tags alone would draw the bar counter, the window, the fireplace, the crates and the pillars
  as stone wall (they are all tagged `wall`, and the bar's extra tags were dropped by `add-grid-terrain`), so the
  bar and the warehouse name their tiles (legend `tile`, display only); the arena is unchanged and its look comes
  from the tags. The default rules still cover `bar`, `table`, `tree`, `crate`, `pillar`, `window`, `glass` and
  `trap` tags for maps that use them.
- **Variants:** crc32 is linear, so neighbouring cells made stripes; the hash is crc32 followed by an integer mix.
  The floor has its own background as well as the checker (two close colours), so the pattern doesn't depend on
  the terminal's background.
- **Overview colours:** half blocks paint a blocking cell with its tile's background (Decision 6); a braille dot is
  a stroke, so it takes the tile's foreground (the dark tiles' backgrounds are too close to the floor to see as
  dots). A dot is on for every feature and fighter, not only blocking cells, or a fighter on the floor would not
  show. The overview's scale is an `OvScale` (an int, with `mode`, `cw`, `ch`), so the old callers and tests that
  compare it with an int keep working.
- **Shape cues (Decision 5):** the sample labels are in; the "underline-dot" style for sides past the fourth isn't:
  Rich has no dotted underline and plain underline already marks AI-played fighters.
- **The frame (Decision 9):** the title was "Map (m): <name>"; it is now the name alone, as the spec says.
- **Tests:** TUI and editor tests that assert today's glyphs (`##`, `∘`, half-block shapes) run with
  `tiles="ascii"`; new ones cover dark and light, the theme default and a theme change.
- **Cost:** the whole 50x50 warehouse drawn in 6.1 ms with dark (4.5 ms ascii, 2.0 ms on main), a 24x16 pane window
  0.9 ms, the braille overview 1.6 ms.
