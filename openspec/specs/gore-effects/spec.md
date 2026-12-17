# gore-effects Specification

## Purpose
The gore flag in `data/settings.json` and the gore effects the web map draws with it on: the gore marks the rules lay
down with the flag on or off, a fighter's gore material, and the motion that stays small and fits any creature.
## Requirements
### Requirement: The gore flag reaches the web map

`layers.ground_layers()` SHALL set the map's `gore` field to `settings.gore()`, and `kit.Map` and the web tree SHALL
carry it to the client. The web client SHALL draw the gore effects only when the field is true. With it false or
missing, the client SHALL draw today's kinds exactly as before this change and SHALL draw nothing for a gore kind or a
gore field. The Textual map SHALL draw no gore kind, whatever the flag, and a gore mark SHALL NOT hide an older mark
of a kind it draws.

#### Scenario: Sent with the map

- **WHEN** `settings.gore()` is true and the fight map is built for the web
- **THEN** the map's fields hold `"gore": true`

#### Scenario: Off draws today

- **WHEN** the client draws a map with `gore` false whose ground holds a `spray` with `"cut": "slash"` and a
  `lumps` mark
- **THEN** the spray is drawn as today's cone and the lumps draw nothing

#### Scenario: The Textual map

- **WHEN** a floor cell holds a `pool` and then a `charred`
- **THEN** `map_text()` draws the cell with the pool's colour and glyph

### Requirement: Gore fields on the wire

Each entry of the map's `ground` SHALL carry an 11th element, an object holding the mark's gore fields (`cut`,
`over`, `share`, `gore`, `left`, `tone`), and `{}` when it has none. `dx, dy` SHALL carry `dir` for every kind that has one.
A ten-element entry (an old server's) SHALL read as having no gore fields.

#### Scenario: A slash on the wire

- **WHEN** the state holds a `spray` at 5,5 with `"dir": [1, 0]`, `"cut": "slash"` and `"over": 0.3`
- **THEN** its ground entry has dx 1, dy 0 and ends with `{"cut": "slash", "over": 0.3}`

#### Scenario: A plain mark

- **WHEN** the state holds a `pool` with no gore fields
- **THEN** its ground entry ends with `{}`

### Requirement: Gore bursts play with the motion

`marks.bursts(before, outcome)` SHALL return the turn's bursts, each `(kind, cell, dir, phase)`:

- **`crack`:** for a `SubmissionProgress` or `HoldSqueezed`, at the held fighter's cell, phase `act`;
- **`dust` at a knockdown:** for a `Knockdown`, at the fighter's cell, phase `act`;
- **`dust` at a fall:** for a `Fell` or a `Landed`, at its `to`, phase `end`;
- **`dust` at a wall:** for a `Pushed` with `blocked` over 0, and for a `Slid` whose next cell blocks. It goes on the
  end cell, with `dir` toward what stopped them, phase `end`.

With the flag on, the fight presenter and the replay viewer SHALL send them with the motion, as they send its fiery
areas. With the flag off they SHALL send none. An `act` burst SHALL ride the frame that shows the blow land on its
cell, and never a frame before it:

- an action of several hits or an area: the flash (or flames) frame of the hit that flashed its cell, after its
  flight;
- an action of one hit: its flash on the target (the first frame after the flight, and after a fire hold);
- with no flash (a miss, a knockdown without a hit): the first frame of phase `act` after the flight and the fire hold,
  or the motion's last frame when there is none.

An `end` burst SHALL ride the motion's last frame. The client SHALL start each burst with the frame that carries it
and SHALL drop them when a key cuts the motion short.

- **The crack:** jagged white lines over a dark red edge on the cell, gone in 0.4 s. Nothing else on the map moves.
- **The dust:** grey mosaic specks spreading from the cell (toward `-dir` from a wall, with a few stone chips),
  gone within 1.2 s.

#### Scenario: A squeeze

- **WHEN** A's hold on B, on 3,2, makes a `HoldSqueezed`
- **THEN** `bursts()` returns `("crack", (3, 2), None, "act")`

#### Scenario: Shoved into the wall

- **WHEN** A pushes B from 3,2 toward a wall at 7,2, and B stops on 6,2 with `blocked` 1
- **THEN** `bursts()` returns `("dust", (6, 2), (1, 0), "end")`

#### Scenario: Not sent when off

- **WHEN** the flag is off and a turn knocks B down
- **THEN** the motion the client receives carries no bursts

#### Scenario: A shot's knockdown lands with the shot

- **WHEN** A shoots B four cells away and the hit knocks B down (a `Knockdown`), with web-shot-lines' `fly` on
- **THEN** the knockdown's dust rides the hit's flash frame, the one after the shot's flight frame, and its `at` in
  the `play` equals the shot effect's `at` plus its `ms`

#### Scenario: A thrown object's knockdown, cell by cell

- **WHEN** A throws a bottle at B three cells away (no `fly`: one frame of `FLY_STEP` per cell) and the hit knocks B
  down
- **THEN** the knockdown's dust rides the hit's flash frame, after the three flight frames

### Requirement: Overkill lumps drawn in the browser

With the flag on, the client SHALL draw a `lumps` mark as `n` lumps thrown away from the cell along `dir`, landing
0.55 to 1.3 cells out (past the pool's edge), each twice the prototype's size with a core big enough to keep a paler
character of its own (drawn as characters, the prototype's lumps were a few specks on the pool's rim). `n` = clamp(round(3 + 5·k + 1.5·u), 2, 10), where k = clamp01((over − 0.25) ÷ 0.75) and `u` is a
value in [−1, 1] drawn from the mark's seed. Each lump SHALL be a clot (a dark lobe, a paler core, a little blood) or
a splat (a skid along its throw, spikes, a ragged chunk), picked from the seed with even odds. A fresh `lumps` mark
SHALL show them flying out and landing within 0.4 s; one that isn't fresh SHALL be drawn landed.

#### Scenario: At the threshold

- **WHEN** a `lumps` mark has `over` 0.25 and its seed gives u = 0
- **THEN** 3 lumps are drawn

#### Scenario: Far past the death line

- **WHEN** a `lumps` mark has `over` 1.2 and its seed gives u = −1
- **THEN** 7 lumps are drawn (8 − 1.5, rounded)

#### Scenario: Lumps show beside the pool

- **WHEN** the client draws a kill's `pool` and its `lumps` (`over` 0.59) on one cell, as characters
- **THEN** they ink at least one and a half times the pool's pixels alone

#### Scenario: The same every time

- **WHEN** the same `lumps` mark is drawn twice
- **THEN** both drawings have the same lumps, in the same places and looks

### Requirement: Sprays shaped by the blow in the browser

With the flag on, the client SHALL draw a `spray` according to its gore fields:

- **`cut: slash`:** over today's cone (on a seed of its own), two short swooshes of separate drops. Each starts at
  the target's edge and bends to one side, the same side for both, picked from the seed. The drops shrink along a
  swoosh, with gaps, and sweep in over 0.2 s when fresh. Its drops and splats are twice the prototype's size: drawn
  as characters, the prototype's mostly vanished.
- **`cut: stab`:** over today's cone, a small splat on the target's cell and three spurts 0.17 s apart. Their drops
  arc up and land 0.35 to 0.7 cells ahead along `dir`, in a band no wider than 0.4 cell, twice the prototype's size.
  Settled, the spurts are the drops where they landed.
- **`over`:** today's cone (under a cut too) with its drop count and reach multiplied by 1 + min(1.6, 2.5 × over).
- **`share`:** a blow's weight, `heavy` = 1 + 2 × clamp01((share − 0.25) ÷ 1.25) (1 up to a quarter of max HP, 3 at
  one and a half times it). A `slash` gets round(2 × (heavy − 1)) more swooshes fanned wider, round(3 × (heavy − 1))
  more splats, swooshes 1 + 0.45 × (heavy − 1) times as long with 1 + 0.5 × (heavy − 1) times the drops, and drops
  √heavy times as big; a `stab` 1 + 0.6 × (heavy − 1) times the drops a spurt, carried 1 + 0.4 × (heavy − 1) times
  as far, √heavy times as big; every cone (a cut's too) its count and reach times 1 + 0.5 × (heavy − 1). At `heavy` 1 every
  shape is the one above, drop for drop.
- **At a wall:** a drop whose path from the spray's origin crosses a raised cell SHALL stop at that cell's edge,
  drawn wider along the edge, instead of being cut off.
- **Its reach:** a cone scaled past today's (by `over` or `heavy`) SHALL be drawn, and painted again while it flies,
  over a box wide enough for its farthest drop: no drop is cut at the box's edge, on a fighter's cell or anywhere else.

#### Scenario: A slash

- **WHEN** the client draws a settled `spray` with `"cut": "slash"`
- **THEN** no drop lies farther than 1.1 cells from the target's centre, and the drops form two curved runs

#### Scenario: A cut shows

- **WHEN** the client draws a settled `slash`, and a `stab`, with `share` 0.25, as characters
- **THEN** each inks at least as many pixels as a plain `spray` of the same seed

#### Scenario: A heavy blow

- **WHEN** the client draws a settled `slash` spray with `share` 1.5, and one with `share` 0.25
- **THEN** the heavy one has six swooshes, at least six more splats, more than twice the drops, reaching farther and
  bigger; the light one is the cast-off above, drop for drop; drawn, the heavy one inks more than twice the light
  one's pixels, and with `over` 0.8 more still

#### Scenario: A stab

- **WHEN** the client draws a settled `spray` with `"cut": "stab"` and dir 1,0
- **THEN** every drop lies between 0.3 and 0.8 cells ahead of the target on the x axis

#### Scenario: An overkill's cone, whole

- **WHEN** the client draws a `spray` whose cone is scaled 2.6 times or more
- **THEN** every drop lies inside the box its shape is drawn over, which reaches more than two cells past its cell

#### Scenario: Blood against the wall

- **WHEN** a `spray` on the target's own cell points at a raised cell next to it
- **THEN** with the flag on, drops lie along the shared edge; with it off, none lie within 0.05 cell of it

### Requirement: Gore floor marks drawn in the browser

With the flag on, the client SHALL draw the floor kinds as the prototype does:

- **`smear`:** five streaky strokes along `dir` from the previous cell's centre to this one's, joining a dragged or
  crawling fighter's cells into one trail;
- **`track`:** two to four small blots, shapeless, more faded the lower its `left`;
- **`splash`:** a ring of six to eight drops just outside the cell's pool, flicked out within 0.2 s when fresh;
- **`splat`:** a disc with about ten spikes all round and a drop at each tip, spreading in 0.12 s when fresh;
- **`debris`:** a dozen or more matte bits of 1 to 4 pixels, in `tone` or grey-green, never shiny or twinkling;
- **`charred`:** a black-brown patch hiding the cell's `pool`, with embers dying out over 2 s when fresh;
- **`smudge`:** the cell's `pool` and `blood` pushed outward along `dir`, as a bulge and a few streaks 0.3 to 0.55
  cell long. A smudge adds no blood where there was none.

#### Scenario: A charred body

- **WHEN** a cell holds a `pool` and a `charred`, with the flag on
- **THEN** the cell draws the charred patch and not the pool

#### Scenario: A smudge on a clean floor

- **WHEN** a cell holds a `smudge` and no `pool` or `blood`
- **THEN** nothing is drawn for it

### Requirement: Bloodied labels in the browser

Each entry of the map's `living` SHALL carry the fighter's soil as its 4th element: `{look: share}`, each look's
soil over their max HP rounded to 0.05, only the looks above 0 (`{}` when clean); every `lying` entry SHALL carry it
too; and every `living` and `lying` entry SHALL carry the fighter's material and blood colour when they are not plain
blood in the tileset's colour. With the flag on, the client SHALL stain a fighter's label with one stain per look,
drawn only over the label's glyphs, its own blotches seeded by the fighter and the look, more of them the higher that
look's share (full at 0.5), layered burnt, poison, acid, blood from the bottom: `blood` in the look of the fighter's
material (blood in their colour, dark red by default; ichor green with clots; oil dark and glossy; bone as pale chips
with no liquid; ash as grey smudges), `burnt` as charred black-brown patches with ember flecks, `acid` as a
yellow-green tint with pale pitting, `poison` as livid purple-green blotches. A fighter drawn as an icon SHALL get
the same stains over the icon's shape. Nothing SHALL move. A dead fighter's lying label or icon SHALL keep the soil
they died with.

#### Scenario: Cut and burnt

- **WHEN** a living fighter of 20 max HP has soil `{"blood": 6, "burnt": 4}`
- **THEN** their `living` entry carries `{"blood": 0.3, "burnt": 0.2}`, and with the flag on their label shows a blood
  stain and a char stain

#### Scenario: Clean

- **WHEN** a living fighter has no soil, whatever their HP
- **THEN** their `living` entry carries `{}` and their label is drawn as with the flag off

#### Scenario: Dead

- **WHEN** a fighter dies with soil `{"burnt": 12}` of 20 max HP and their label lies on the map
- **THEN** their lying entry carries `{"burnt": 0.6}` and their lying label is charred in full, with no blood stain

#### Scenario: A machine leaking oil

- **WHEN** the war colossus (`gore: oil`, `blood: #1a4fd0`) has blood soil, with the flag on
- **THEN** its `living` entry carries its material and colour, and its blood stain is drawn in that colour, not dark
  red

#### Scenario: An icon gets dirty too

- **WHEN** a fighter drawn as an icon has acid soil, with the flag on
- **THEN** the icon is tinted over its shape, and the cells around it are not

#### Scenario: Same look on every load

- **WHEN** the same living entry is drawn twice, in two sessions
- **THEN** the stains are identical

### Requirement: Heat and cold dry the blood

A tile SHALL be able to set `"cold": true`, and the map SHALL send its `cold` cells (the window's and one round it)
as it sends its `flames` cells. With the flag on, a blood mark on a cell within one cell (Chebyshev) of a flame cell
SHALL dry six times faster, toward `#240e0a`. One on a cold cell SHALL dry ten times slower. `balance.lint_tileset()`
SHALL report a `cold` that isn't a boolean.

#### Scenario: By the fire

- **WHEN** a `spray` lands one cell from a burning tile, with the flag on
- **THEN** 1.4 s after it lands it is drawn fully dried and blackened

#### Scenario: On the ice

- **WHEN** a `spray` lands on a cold cell, with the flag on
- **THEN** 7.5 s after it lands it is still within a tenth of its fresh colour

### Requirement: Pools feed clouds into water

With the flag on, a `pool` on a cell 8-adjacent to a cell whose tile is `"liquid": "water"` SHALL become a source.
Every 0.9 s it SHALL add a cloud of its blood under the water's surface, where the pool's shape meets the water. Each
cloud SHALL drift off, grow and fade within about 5.5 s, and a source SHALL have at most 6 alive. Sources SHALL keep
feeding for as long as the pool is on the map. A pool that doesn't touch water SHALL never feed clouds, and nothing
SHALL run toward water. Blood that lands on water SHALL keep today's dissolve treatment, flag on or off.

#### Scenario: A body by the water

- **WHEN** a `pool` lies on 5,2 and 6,2 is water, with the flag on
- **THEN** 10 s later the water holds clouds of that pool's blood, and it still does after 30 s

#### Scenario: Two cells away

- **WHEN** a `pool` lies on 3,4 and the nearest water is 6,4
- **THEN** no cloud comes from it

#### Scenario: Off

- **WHEN** the flag is off and a `pool` lies next to water
- **THEN** no cloud comes from it

### Requirement: Materials drawn in the browser

With the flag on, the client SHALL draw a mark carrying `gore` in its material's look:

- **`ichor`:** in `#4f8a22` unless the mark carries a `blood` colour, with green clots;
- **`oil`:** in its colour, its lumps grey bolts;
- **`bone`:** no liquid: its spray, pool and lumps pale bone chips;
- **`ash`:** a grey heap for its pool and grey drops, its lumps crumbs.

With the flag off, the client SHALL ignore `gore` and draw the mark as today, in its `blood` colour or the tileset's.

#### Scenario: A skeleton's death

- **WHEN** a `pool` carries `"gore": "bone"`, with the flag on
- **THEN** it is drawn as a heap of bone chips, in no blood colour

#### Scenario: The same skeleton, flag off

- **WHEN** the same `pool` is drawn with the flag off
- **THEN** it is drawn as today's red pool

### Requirement: Stained covers in the browser

With the flag on, the client SHALL stain the glyph of a partial-cover cell that holds `stain` marks, over the
glyph's shape only, in the look of the marks' material and colour, more for more stains (one light, three or more
full), aged as blood on the floor is. With the flag off, a cover SHALL be drawn as today.

#### Scenario: Blood on the sandbags

- **WHEN** a cover cell holds two `stain` marks of plain blood, with the flag on
- **THEN** its glyph is drawn stained, more than with one and less than with three

#### Scenario: Flag off

- **WHEN** the same cell is drawn with the flag off
- **THEN** its glyph is drawn as today

### Requirement: The overkill flag

`settings.gore_overkill()` SHALL be true only when `gore_overkill` in the data root's `settings.json` is `true` (no file,
no key or any other value: false). The map's fields SHALL carry it to the client beside `gore`, in the fight and in the
replay viewer. A missing field SHALL read as false. It SHALL change nothing when `gore` is false, and SHALL never change
a mark, a rule or a saved state.

#### Scenario: Sent beside gore

- **WHEN** `settings.json` holds `"gore": true, "gore_overkill": true` and the fight map is built for the web
- **THEN** the map's fields sent to the client hold both as true

#### Scenario: Anything but true

- **WHEN** `gore_overkill` is left out, or is `"yes"`
- **THEN** `settings.gore_overkill()` is false

#### Scenario: Gore off

- **WHEN** the client draws a map with `gore` false and the overkill flag true
- **THEN** it draws exactly what it draws with both false

### Requirement: Raised overkill caps

With both flags on, the client SHALL raise the caps of the overkill's effects, keeping their slopes:

- **lumps:** `n` = round(3 + 5·k + 1.5·u), at least 2, with k = (over − 0.25) ÷ 0.75 clamped to [0, 19/3] instead of
  [0, 1]; for k over 1, each lump's distance past 0.55 cells is multiplied by √k;
- **a spray's `over`:** 1 + min(4, 2.5 × over) instead of 1 + min(1.6, 2.5 × over);
- **a spray's `share`:** `heavy` at most 5 instead of 3, on the same slope (5 at a share of 2.75);
- **a cone's reach:** it follows the cone's scale up to 5.2, today's most, and 5.2 × ∛(scale ÷ 5.2) past it, while its
  drop count follows the whole scale.

Every mark whose `over` and `share` are within today's caps (a spray's `over` up to 0.64 and `share` up to 1.5, a lumps'
`over` up to 1) SHALL be drawn exactly the same with the flag on and off: the same drops and lumps, in the same places
and sizes. Every drop and lump SHALL lie inside the box its shape is drawn over.

#### Scenario: Under the caps nothing changes

- **WHEN** the client draws, with the flag on and with it off, a plain, a `slash` and a `stab` spray of `over` 0.64 and
  `share` 1.5, and a `lumps` mark of `over` 1, each over several seeds
- **THEN** each pair is identical, drop for drop and lump for lump

#### Scenario: Past the caps it grows

- **WHEN** the client draws, with the flag on, a spray of `over` 1.6 and `share` 2.75 and a `lumps` mark of `over` 5
- **THEN** the cone has 390 drops and the lumps are at least 33; with the flag off, 135 drops and at most 10 lumps

#### Scenario: The caps hold

- **WHEN** the flag is on and a spray has `over` 50 and `share` 4, and a `lumps` mark `over` 50
- **THEN** the cone has 390 drops, as at `over` 1.6 and `share` 2.75, and there are at most 36 lumps

#### Scenario: Nothing cut at the box

- **WHEN** the flag is on and a spray and a `lumps` mark are at their raised caps
- **THEN** every drop and every lump lies inside its shape's box

#### Scenario: Toggled

- **WHEN** a map already drawn comes again with only the overkill flag changed
- **THEN** its marks past today's caps are drawn anew, not from the cache

