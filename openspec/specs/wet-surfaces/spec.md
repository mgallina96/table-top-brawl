# wet-surfaces Specification

## Purpose
TBD - created by archiving change wet-surfaces. Update Purpose after archive.
## Requirements
### Requirement: Wet cells sent to a layers client

The server SHALL send a map node drawn for a client with ground layers a field `wet`: `{water: cells, oil: cells}`,
the cells of the window and SPILL cells round it whose tile (as the tileset picks it, `map_text()`'s lookup) has
`"wet": "water"` or `"wet": "oil"`, in the node's own cells (shifted as `liquid` is). A node for a client without
ground layers SHALL carry no `wet`. `wet` is display only: no rule, no AI and no narration SHALL read it.

#### Scenario: The grocery store's puddles on the wire

- **WHEN** a layers session shows the Grocery Store whole
- **THEN** the map node's `wet.water` holds the meltwater cells (12,3), (13,3), (12,5), (13,5) shifted into the node's
  cells and `wet.oil` the cooking oil's cells, and no cell is in both

#### Scenario: Not for an old client

- **WHEN** a session without ground layers shows the Grocery Store
- **THEN** its map node has no `wet` field and the meltwater cells show `~ `

### Requirement: The floor under a wet cell

For a client with ground layers, a cell whose tile has `wet` SHALL be drawn with the look of the floor its legend
entry names in `under`, else the tileset's `floor` tile: that tile's background, checker and variant glyph as any cell
of that tile gets there, and the FLOOR flag when nothing stands on it. Every cell of one legend entry SHALL get the
same floor, whatever its neighbours are. A client without ground layers SHALL get the wet tile's own look.

#### Scenario: A puddle on asphalt

- **WHEN** a layers session draws a map whose `~` entry is `{"tile": "puddle", "under": "asphalt"}`
- **THEN** every `~` cell has the asphalt tile's background and one of its variant glyphs, and the FLOOR flag

#### Scenario: Across two floors, one surface

- **WHEN** a puddle entry with `"under": "asphalt"` has cells next to asphalt on one side and gravel on the other
- **THEN** every one of its cells is drawn as asphalt

#### Scenario: No floor named

- **WHEN** a wet entry has no `under`
- **THEN** its cells are drawn as the tileset's `floor` tile

### Requirement: Wet surfaces drawn as a still film in the browser

The client SHALL draw the cells of the node's `wet` as one still film per liquid, a mosaic of characters as the ground
marks are (8 characters across a cell and 4 lines down it, rastered at 4 x 8 samples a character), over the cells'
own floor:

- **Shape:** the liquid's cells' occupancy interpolated between cell centres with the quintic fade, plus
  `(fbm(x * 1.3, y * 1.3) - 0.5) * 0.55`, its edge where that crosses 0.5 (softened over 0.46 to 0.54): adjacent wet
  cells make one puddle, a lone wet cell a round drop, and the edge never follows the cells' sides; seeded by the
  liquid and the position only, so the same cells have the same edge in every window and on every load.
- **Strength:** alpha `m * (0.6 + 0.4 * depth)` plus a wet rim of `0.35 * m` at the edge (`depth` 0 at the edge to 1
  inside), composited at 0.32, so the floor's glyphs and checker show through it.
- **Water:** inked from its wet tile's `fg`, the rim darker.
- **Oil:** a dark amber from its wet tile's `fg`, with still bands of thin-film colours (magenta `#b0408a`, gold
  `#c8a030`, green `#40a060`, blue `#3060b8`) mixed in by `0.3 * depth`.
- **Still:** the film SHALL never move: no loop, no clock, no repaint once drawn, until the window, the level, the
  tileset or the wet cells change.
- **Order:** over the stains on those cells and under the cells' glyphs.

#### Scenario: The floor shows through

- **WHEN** the Grocery Store's meltwater is drawn in the dark tileset
- **THEN** its cells hold the film's characters, the floor's dot glyphs are still drawn there, and the film's ink is
  composited at 0.32

#### Scenario: One puddle, not squares

- **WHEN** two horizontally adjacent cells are wet with water
- **THEN** the film is continuous across their shared side, and along the outer edge of the two cells it reaches
  past some cell sides and short of others

#### Scenario: Still

- **WHEN** a map with wet cells has been shown for three seconds with nothing else changing
- **THEN** the film has been drawn once and no frame was painted for it since

#### Scenario: Oil looks different

- **WHEN** the cooking oil and the meltwater are drawn
- **THEN** the oil's characters are amber and banded with the thin-film colours, and the water's are inked from the
  puddle's `fg`

### Requirement: Stains on a wet surface

A stain (a ground mark's shape) whose shape reaches a cell of the film SHALL be cut from the marks along the film's
edge (not the cells'), and the part of its shape on the film SHALL be drawn again, treated, under the film, and stay:

| Liquid | Treatment | Life |
|---|---|---|
| water | bloom: it grows about its cells' centre to 1.8 times its size, softens (a blur up to 0.21 of a cell), dilutes toward `#a8404a` (dark tileset) / `#d0606a` (light) for blood, `#4a4e52` / `#8a8e92` for soot, its alpha down by up to 0.45, kept inside the puddle | 3 s |
| oil | bead: it won't mix: it shrinks by 0.12 and pulls into separate drops, darkening toward `#4a0a0a` / `#5a0a0a` for blood, `#1a1814` / `#2a2620` for soot | 0.7 s |

A fresh mark (`New marks arrive animated`) SHALL be treated over its life, a step every 80 ms; then, and for a mark
there at the node's first draw, the settled treated form SHALL be drawn at once and kept as any settled mark (no
repaint). The treatment's randomness SHALL come from the mark's seed, never the clock, so the same marks give the same
result on every load. The part of a stain off the film SHALL be drawn as any mark. Wet cells SHALL get none of the
deep liquids' treatments (cloud, steam, sizzle).

#### Scenario: Blood blooms in the meltwater

- **WHEN** a fresh `pool` arrives on a meltwater cell
- **THEN** three seconds later its characters cover more of the puddle than the pool did, inked toward the diluted
  blood, none outside the puddle's film, and they are still there ten seconds later

#### Scenario: Blood beads on the oil

- **WHEN** a fresh `spray` arrives over the cooking oil
- **THEN** a second later its part on the oil is separate drops (fewer characters than the spray had there), and its
  part on the dry floor is drawn as on any floor

#### Scenario: The same after a reload

- **WHEN** a fight whose marks bloomed in a puddle is reopened in a new tab
- **THEN** the stain is drawn in its settled bloomed form at once, the same characters as before the reload

#### Scenario: Cut along the edge

- **WHEN** a `pool` straddles a puddle's edge
- **THEN** its part beyond the film's edge is drawn as the pool's own characters and its part on the film is treated,
  with no square cut along the cell's side

