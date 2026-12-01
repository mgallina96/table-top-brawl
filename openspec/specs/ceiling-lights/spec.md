# ceiling-lights Specification

## Purpose
TBD - created by archiving change ceiling-lights. Update Purpose after archive.
## Requirements
### Requirement: The ceiling layer in a map file

A map SHALL accept an optional `ceiling`: `{rows, legend}`, `rows` the map's size (as `rows`, `.` for no light), and
`legend` mapping a one-character glyph other than `.` to a light `{kind, light, color?, blink?}`: `kind` `fire` or
`lamp`, `light` a light radius as a legend entry's `light`, `color` a `#rrggbb` as `light_color`, `blink` a boolean
allowed only on a `lamp`. A `Level` SHALL accept an optional `ceiling` (rows only, the map's size), drawn from the
map's ceiling legend. The map SHALL be rejected when a ceiling's rows have the wrong size, name a glyph the ceiling
legend lacks, or a level has `ceiling` while the map has no ceiling legend; unknown keys SHALL be rejected. A map
without `ceiling` SHALL load as before.

#### Scenario: A lamp on the ceiling

- **WHEN** a 4 x 3 map has `ceiling: {"rows": ["....", ".a..", "...."], "legend": {"a": {"kind": "lamp", "light":
  4, "color": "#f4f8ff"}}}`
- **THEN** the map loads

#### Scenario: A blinking fire

- **WHEN** a ceiling legend entry is `{"kind": "fire", "light": 3, "blink": true}`
- **THEN** the map is rejected, naming `blink` as a lamp's only

#### Scenario: A glyph the ceiling doesn't know

- **WHEN** a ceiling row holds `b` and the ceiling legend has only `a`
- **THEN** the map is rejected, naming `b`

#### Scenario: The wrong size

- **WHEN** a ceiling has one row fewer than the map
- **THEN** the map is rejected, naming `ceiling`

#### Scenario: A light upstairs

- **WHEN** a map with a mezzanine level gives the level `ceiling` rows with `a` over one of its cells
- **THEN** the map loads and that light is on the mezzanine

### Requirement: A ceiling light is only a light

A ceiling light SHALL NOT change its cell or any other: the cell keeps its entry, its `blocks`, `cost`, `opaque` and
cover; nothing stands on, picks up, breaks or targets the light; and the light SHALL NOT stop movement, line of sight
or any other light.

#### Scenario: Walk under the lamp

- **WHEN** a ceiling lamp hangs over a floor cell
- **THEN** a fighter can move onto that cell and see through it as through any floor cell

#### Scenario: No shadow from a lamp

- **WHEN** on a dark map a legend light shines past a cell under a ceiling lamp
- **THEN** the cells beyond get the same light level as with no ceiling lamp there, plus the lamp's own

### Requirement: Ceiling lights in the rules' light

The map's light levels (`light.light_levels()`, `resolve.lit_cells()`) SHALL count each ceiling light as a light of
its `light` at its cell's centre on its own level, exactly as a legend entry's `light: N` on that cell; where a cell
has both, the larger N SHALL count, once. A blinking lamp SHALL count as always on. The results SHALL stay
deterministic for a given seed.

#### Scenario: Lit by the ceiling

- **WHEN** a dark map has a ceiling lamp of `light: 3` over cell (5, 5) and no other light
- **THEN** its lit cells are the same as the same map with `light: 3` on the entry of cell (5, 5) instead

#### Scenario: Blinking still lights

- **WHEN** that lamp has `blink: true`
- **THEN** the lit cells are the same as without `blink`

#### Scenario: On its own level

- **WHEN** a ceiling lamp is on the mezzanine
- **THEN** no ground-level cell is lit by it

### Requirement: Ceiling lights in the picture

The terminal's light map (`draw.light_map()`) SHALL brighten the cells a ceiling light sees as it does for a legend
light of the same radius, in the light's `color` (else the default light colour). The browser's light field
(`layers.light_field()`) SHALL list each ceiling light of the level shown as `[x, y, N, colour, kind]` in the node's
cells, `kind` `fire` for a fire, `blink` for a blinking lamp, `steady` for any other lamp. Neither SHALL draw a glyph
or mark for the light itself.

#### Scenario: In the browser's lights

- **WHEN** a layers session shows a map with a fire of `light: 2, color: "#ff9a3c"` over (3, 4) and a blinking lamp
  over (8, 4)
- **THEN** the map node's `light.lights` holds `[3 + dx, 4 + dy, 2, "#ff9a3c", "fire"]` and an entry for (8, 4) with
  kind `blink`, `dx, dy` the node's shift

#### Scenario: Nothing marks the fixture

- **WHEN** a fight's map has a ceiling lamp over a floor cell
- **THEN** that cell's glyph is the floor's, in the terminal and in the browser

### Requirement: A blinking lamp blinks at random

The browser SHALL flicker a `blink` light as a lamp that fails at random: on (brightness 1, within ±0.02) most of the
time; at moments drawn from its seed and the time (slots of 0.5 s, about one in six starting a failure) it goes dark
(brightness at most 0.05) for 0.1 to 1.2 s, often stuttering with one to three short flashes before it holds. The same
seed SHALL give the same blinking; two lamps SHALL blink independently.

#### Scenario: Dark now and then

- **WHEN** a `blink` light's flicker is read every 50 ms for 30 seconds
- **THEN** it is dark (at most 0.05) in between 5% and 35% of the reads, in at least four separate spells, and every
  other read is on (0.98 to 1.02): a stutter's flashes are on too

#### Scenario: Each lamp its own

- **WHEN** two `blink` lights with different seeds are read over the same 30 seconds
- **THEN** their dark reads differ, and reading one again gives the same values

### Requirement: The ceiling layer in the map editor

The map form's painter SHALL offer a `ceiling` layer beside cells, risk and areas, painting the ceiling legend's
glyphs on the level shown (`.` erasing); a ceiling legend panel SHALL list the presets and edit the selected one (kind,
radius, colour, blink; blink disabled for a fire), a new preset taking the first free glyph of `a` to `z`. While the
ceiling layer is shown, each ceiling light's glyph SHALL be drawn over its cell in its colour; in the other layers
they SHALL NOT be. A map saved with no ceiling glyph left SHALL have no `ceiling` (nor its levels).

#### Scenario: Hang a lamp

- **WHEN** the ceiling layer is picked, a new preset made (a lamp of `light: 5`) and cell (4, 2) painted with it
- **THEN** the saved map's `ceiling.rows` has its glyph at (4, 2) and its legend that lamp, and `rows` is unchanged

#### Scenario: Shown only on its layer

- **WHEN** the cells layer is picked on a map with ceiling lights
- **THEN** no ceiling glyph is drawn over the map

#### Scenario: Nothing left

- **WHEN** every ceiling glyph is erased and the map saved
- **THEN** the file has no `ceiling` key

### Requirement: The grocery store's lamps hang from the ceiling

The shipped Grocery Store SHALL have no blocking hanging lights: its eight former `L` cells SHALL be tiled floor, each
under a ceiling lamp of `light: 6` and colour `#f4f8ff`; its shelf end-cap lights (`l`) stay legend lights. Its
scenarios SHALL lint clean.

#### Scenario: The aisle is open

- **WHEN** the shipped Grocery Store is loaded
- **THEN** the cell (5, 4) is walkable floor with a ceiling lamp of `light: 6` over it, and no legend entry has the
  name "a hanging light"

