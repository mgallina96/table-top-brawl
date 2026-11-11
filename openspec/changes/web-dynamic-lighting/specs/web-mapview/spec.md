## MODIFIED Requirements

### Requirement: The map drawn in the browser as Textual draws it

The web host SHALL send a `Map` component as a map region: its cells (two characters a cell in the detail view, one
in the overview) for the client's canvas, inside its pane's border, title and subtitle, and after any event a patch
holding only the map cells that changed. The renderer's cells for a pane holding a map SHALL equal those of Textual's
`MapView` showing the same map, cell for cell (character, colours, bold, italic, underline, strike): the detail view
with shading and the cursor, the overview, the upper level of a map with two, a held callout, and a hovered cell's
tooltip. For a session whose client draws ground layers, the detail view's cells SHALL equal Textual's drawn with no
marks, no fog and no light (no light's brightening and no dark map's unlit shade), the light being drawn by the
client (`The map's light drawn in the browser`).

#### Scenario: Shading and the cursor

- **WHEN** a pane holding the map of `alley.json` with two fighters, the actor's free move shaded and the cursor on a
  shaded cell, is drawn at 160×45 by the renderer and by Textual
- **THEN** every cell of the pane is equal

#### Scenario: The overview, a level, a callout, a tooltip

- **WHEN** the same comparison is made for the overview of `alley.json`, the mezzanine of `two_level_loft.json`, a
  held "hit" callout over a fighter, and the tooltip of a hovered fighter's cell
- **THEN** every cell is equal in each

#### Scenario: One cell moved

- **WHEN** the cursor moves one cell on a focused map in the browser
- **THEN** the patch's map part holds the two cells whose look changed, and the subtitle's row

#### Scenario: A map sized by its cells

- **WHEN** a map whose width and height are `auto` (the placement dialog's) is drawn in the browser
- **THEN** its canvas is as big as its cells, not an empty box

#### Scenario: Layers leave the marks out of the cells

- **WHEN** a fight on `alley.json` with fog of density 0.5 and a `pool` at 7,7 is drawn for a session whose hello has
  `layers: 1`
- **THEN** the map's cells equal Textual's drawing of the same map with no marks and no fog

#### Scenario: Layers leave the light out of the cells

- **WHEN** a fight on a dark map with a legend light is drawn for a session whose hello has `layers: 1`
- **THEN** the map's cells equal Textual's drawing of the same map with no marks, no fog and no light: a cell next to
  the light has its tile's own background, and a cell no light reaches isn't shaded darker

## ADDED Requirements

### Requirement: The map's light sent to the client

For a session whose client draws ground layers, the server SHALL send a fight's detail-view `Map` node (the fight
screen's, and the replay viewer's) a `light` field, in the node's own cells (the window's first cell at 0,0):

- `bounds`: `[x, y, w, h]`, the whole map and one cell round it;
- `opaque`: the opaque cells within the bounds;
- `cover`: `[x, y, cover]` for each cell with a `cover`;
- `lights`: `[x, y, N, colour, kind]` for each cell giving light. A cell gives light through its entry as the fight
  shows it, else its tile. The colour is its `light_color`, else `#ffcc66`. The kind is:
  - `fire` for a tile with flames, or a tile named `fire`, `fireplace` or `brazier`;
  - `lava` or `water` for a tile with that liquid;
  - `neon_sign` or `strobe` for a tile with that name;
  - `steady` otherwise.
- `dark`: whether the map is dark;
- `lit`: on a dark map, the rules' lit cells in the window and one cell round it; null on a map that isn't dark;
- `model`: `{reach, core, cover_pass, lit_level}`, the engine's light model numbers (`grid-movement`: Darkness).

The field SHALL keep its value while the map, its trap state and the window don't change, so a patch carries it only
when it changes. The editor's, the world placer's and the scenario forms' maps, and a session without `layers`,
SHALL get no `light`.

#### Scenario: The light's fields

- **WHEN** a fight on a dark map with a legend light `L` (`light: 3`, `light_color: "#ff8800"`) and a cover cell is
  drawn for a session with `layers: 1`
- **THEN** its map node's `light` holds the map's bounds, its opaque cells, the cover cell with its cover,
  `[x, y, 3, "#ff8800", "steady"]` for L in the node's cells, `dark: true`, the rules' lit cells round the window and
  `model` `{reach: 3.5, core: 0.6, cover_pass: {"1": 0.65, "2": 0.3}, lit_level: 0.1}`

#### Scenario: Unchanged, not resent

- **WHEN** a fighter steps one cell on that map and the window doesn't move
- **THEN** the patch holds no `light`

#### Scenario: No layers, no light

- **WHEN** the same fight is drawn for a session without `layers`, or the map editor shows that map
- **THEN** no map node carries `light`

### Requirement: The map's light drawn in the browser

When a map node has `light` and the browser offers WebGL2, the client SHALL draw the map's light over the map, the
fire effects and the fog, and under the guides, on two canvases that take no mouse events:

- **The darkness** (`mix-blend-mode: multiply`): at each pixel, `ambient + (1 − ambient) × lt × mix(1, hue, 0.5)`.
  The ambient is 0.12 on a dark map.
- **The glow** (`mix-blend-mode: screen`): `hue × lt × 0.35`.

`lt` and `hue` are worked out as follows:

- **The light:** at 4 × 4 samples a cell, the light reaching each sample from every light, using the model's falloff,
  sent in `model`. A light can reach well past its `N`: up to `reach × N`.
- **Shadows:** walls stop the light; cover lets `cover_pass` of it through; a living fighter's cell lets half
  through. Exactly through a corner, the clearer of the corner's two cells counts (the engine's traversal).
- **Smooth:** the samples are blended smoothly between their centres. A wall's own cell gets no light.
- **The tone:** `lt = 1 − exp(−level × 1.6 × exposure)`. `hue` is the lights' colours weighted by their share, scaled
  so its brightest channel is 1.

Lights SHALL flicker by kind:

- fire, lava and water lights vary their brightness, and fire and lava their reach, on a smooth noise;
- neon lights buzz off now and then;
- a strobe pulses three times a second;
- a steady light doesn't change.

The flicker SHALL step 20 times a second. While a fiery area burns (`Fiery areas burn across the map in the
browser`), its cells SHALL light the map as the fire reaches them, and fade after.

On a map that isn't dark, the darkness SHALL stay 1 (the map is never darkened) and its lights SHALL show as glow
only.

The light SHALL be drawn again only when something it depends on changes:

- the map's place or size;
- the living fighters' cells;
- `light`;
- the flicker's step, while a light flickers;
- a burning area;
- the exposure, while it moves.

It SHALL NOT be drawn while the tab is hidden.

#### Scenario: Light across the cave

- **WHEN** a dark map shows one light with `light: 2` and open floor all round it
- **THEN** the darkness at a cell 6 cells from the light is above the ambient and below that at a cell 2 cells from
  it

#### Scenario: A wall's shadow

- **WHEN** a dark map's only light is on one side of a wall and a floor cell is right behind the wall
- **THEN** that cell's darkness is the ambient (0.12 of white)

#### Scenario: Walls stay dark

- **WHEN** an opaque cell stands next to a light on a dark map
- **THEN** the darkness over that cell is the ambient

#### Scenario: Cover dims

- **WHEN** two floor cells are the same distance from a light, one with open floor between them and the light, the
  other behind a `cover: 2` cell
- **THEN** the covered cell's darkness is lower (darker) than the open one's

#### Scenario: Lit fog

- **WHEN** a dark, foggy map is drawn
- **THEN** the light's canvases come after the fog's canvas and before the guides' in the map's element

#### Scenario: A flickering fire

- **WHEN** a dark map shows only a light whose tile is `fire`
- **THEN** the darkness at a cell 2 cells from it differs between two frames 200 ms apart

#### Scenario: A steady light rests

- **WHEN** a dark map shows only a steady light, the eye has settled and nothing moves for a second
- **THEN** the light is drawn no more in that second

#### Scenario: A fireball lights the room

- **WHEN** a `fire` effect plays on a dark map
- **THEN** the darkness beside its cells rises while it burns, and after it has burnt out, falls back to what it was

#### Scenario: A lit map isn't darkened

- **WHEN** a map that isn't dark, with a light, is drawn
- **THEN** the darkness canvas is white everywhere, and the glow canvas is above black near the light

### Requirement: The eye adapts to the dark

On a dark map the client SHALL scale its light by an exposure that adapts to the scene:

- **The meter:** the mean light level over the samples of open cells (walls aside), shadows, flames and flashes
  included, measured at most 5 times a second.
- **The target:** `−ln(1 − 0.4) / (1.6 × mean)`, kept within 0.05 and 16.
- **The pace:** the exposure moves toward the target with a time constant of 0.8 s opening up, and of 0.15 s closing
  down (a flash shuts the eye at once, the dark comes back slowly).

On a map that isn't dark, the exposure SHALL be 1.

#### Scenario: A dim cave opens up

- **WHEN** a dark map has a single light with `light: 1` and is shown for 3 seconds
- **THEN** the exposure is above 2

#### Scenario: A flash closes it down

- **WHEN** the eye has settled on that map and a large `fire` effect plays
- **THEN** the exposure falls below its settled value while the effect burns

### Requirement: The light falls back without WebGL2

When a map node has `light` and the browser offers no WebGL2, the client SHALL fall back to a per-cell shade:

- **A dark map:** the client SHALL shade each cell of the window outside `light.lit` at the ambient level (0.12) on a
  `multiply` canvas, and draw no other light.
- **A map that isn't dark:** it SHALL draw nothing.

No error SHALL be shown.

#### Scenario: Shaded unlit cells

- **WHEN** a dark map with a light is drawn in a browser with WebGL2 turned off
- **THEN** a cell outside `lit` has a darkness of 0.12 of white, a cell inside has none, and the page shows no error
