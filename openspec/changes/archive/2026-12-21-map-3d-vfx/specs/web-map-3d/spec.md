## MODIFIED Requirements

### Requirement: Effects in 3D

In the 3D view the motion's effects (fire, standing flames, gore, dust and cracks, acid sprays and burns, shots) SHALL
be drawn by the scene itself as mosaic particles: square specks, small cubes, flat squares on the floor and flame
tongues, sized in whole sixteenths of a cell (the mosaic's grain, `GRAIN` 16), in the colours the flat layers draw
them in. No flat effect layer's canvas SHALL be laid on a plane in the scene. Each effect's pieces SHALL come from the
plan its flat layer draws from (`fire.plan()` and `planStanding()`, `planBurst()`, `planAcid()`, the gore marks'
plans), so the same effect at the same time puts the same pieces in the same places for every viewer, and SHALL be
gone when the flat layer's effect would be gone. The motion's effects SHALL run on the motion's effect clock
(`Player.clock()`); a fresh gore mark's pieces SHALL run on the clock the floor's marks age on. A key that cuts the
motion short SHALL drop the motion's effects at once, as on the flat map. The fire SHALL light the map as it does on
the flat map (`LightLayer`'s effects).

At most `MAX_VFX` (8192) pieces SHALL show at once; past it, the later pieces in plan order are left out. The embers
keep their own cap. The pieces' buffers SHALL be made once, and a display frame SHALL allocate nothing for them.

The flat map SHALL draw the effects as it does today, by its own layers, whether or not the player ever switched to
the 3D view.

#### Scenario: A firebomb

- **WHEN** a firebomb bursts over five cells in 3D
- **THEN** flame tongues stand on those cells as the front reaches each, embers rise from them, the floor around is
  lit by the fire, and the scene holds no effect plane

#### Scenario: The same for every viewer

- **WHEN** two scenes are given the same firebomb, the same acid spray and the same fresh `spray` mark, and are asked
  for their pieces at 200 ms
- **THEN** both give the same pieces, piece for piece, in the same places, sizes and colours

#### Scenario: Ended by a key

- **WHEN** a key cuts a motion short while a firebomb burns and an acid spray flies in 3D
- **THEN** no tongue, glow, droplet or ember of them is drawn from the next display frame on

#### Scenario: Past the cap

- **WHEN** the effects of one motion would show 9000 pieces at once
- **THEN** 8192 are drawn, the first 8192 in plan order

#### Scenario: The flat map keeps its look

- **WHEN** the map is flat and a firebomb plays
- **THEN** the flat fire layer draws its flames on its canvas as before, and no 3D piece is made

## ADDED Requirements

### Requirement: Flames in 3D

In the 3D view each burning cell of a fire effect SHALL show the four tongues of its cell in `fire.plan()`, standing
on the cell at their base (the cell's centre plus the tongue's `dx`, `dy`) and turned about the vertical axis to face
the camera. A tongue's height SHALL be `TONGUE_HEIGHT` (0.7 of a cell) times the length the flat map gives it at that
moment (`len × (0.45 + 0.55 × heat) × (1 + 0.08 × flicker)`, flicker `sin(local / 45 + phase)`), and nothing while
the cell's heat is 0; its top SHALL lean `LEAN` (0.35 rad) off the vertical toward its flat direction (the cell's
angle plus the tongue's turn and its flicker's wobble). Its picture SHALL be blocks of a sixteenth of a cell (nearest
filtering) in the flat flames' colours, from the pale core (`#fff4be`) through `#ffc450` and `#f06818` to `#c82808`
at its tip, added to what is behind it. Under the tongues a burning cell SHALL glow: a square of the cell, just over the
floor, in `#f06818` at `GLOW_ALPHA` (0.35) times the cell's heat, added. No tongue or glow SHALL be drawn outside the
effect's cells. The embers SHALL rise as before (`embers.ts`).

A cell in the node's `flames` (a burning tile) SHALL show its four tongues of `planStanding()` the same way, straight
up (no lean), at `standingHeat()` on its cell's phase, for as long as the node shows it; a motion cut short SHALL leave
them burning. While only standing flames move, the scene SHALL draw again at most every `STANDING_STEP_MS` (66 ms).

#### Scenario: The front reaches a cell

- **WHEN** a firebomb bursts on (10, 5) over (10, 5), (9, 5), (11, 5), (10, 4), (10, 6), its effect starting at 0 ms
- **THEN** at 30 ms (10, 5) has four tongues and (11, 5) none; at 169 ms each tongue of (11, 5) is between 0.6 and
  1.2 cells tall; from 520 ms on (11, 5) has no tongue and no glow

#### Scenario: Only the area

- **WHEN** a fire effect's cells are (4, 4) and (5, 4), next to a wall on (6, 4)
- **THEN** at any moment every tongue's base and every glow lies within (4, 4) or (5, 4)

#### Scenario: Leaning with the breath

- **WHEN** a cone of fire from (2, 5) aimed at (8, 5) burns
- **THEN** every tongue's top lies east of its base

#### Scenario: A burning tile

- **WHEN** the node's `flames` lists (3, 7) and no fire effect burns
- **THEN** at any time (3, 7) has four upright tongues at a heat between 0.44 and 1, and they are still there after a
  key cut a motion short

### Requirement: Gore flies in 3D

In the 3D view a fresh gore mark's flying pieces SHALL fly as cubes from the struck fighter and land where, and when,
the flat map draws them settled:

- a `spray`'s cone drops (`sprayDrops()` at 1) and, with a cut, a slash's swoosh drops (`castoffPlan()`) or a stab's
  spurt drops (`stabPlan()`);
- a `lumps` mark's lumps (`lumpPlan()`), each tumbling as it flies;
- a `splash`'s ring of drops, a `splat`'s drops at its spikes' tips, a `debris`'s bits.

A piece SHALL leave at the moment and from the place the flat map's animation has it leave (a stab's spurt at its
`t`, from 0.12 of a cell ahead of the target's centre; the others at the mark's birth, from the target's centre or the
cell's), at `LAUNCH` height (0.8 of a cell; a splash's and a splat's 0.15), and SHALL land on the floor at the flat
animation's landing time: a cone's drops at 0.25 s, a swoosh drop at its sweep's time (`(k mod 2) × 0.05 + t ×
(SWOOSH_S − 0.06) + 0.05` s), a spurt at its `t` plus `SPURT_FLIGHT_S` (0.3 s), lumps at `LUMP_FLIGHT_S` (0.4 s), a
splash at 0.2 s, a splat at 0.12 s, debris at 0.25 s. Between, it SHALL move at a steady pace across the floor and on a
parabola in height (`h(k) = LAUNCH × (1 − k) + ARC × d × 4k(1 − k)`, `ARC` 0.35, `d` its distance across the floor).
A drop the flat map stops at a raised cell's edge SHALL end on that edge where the wall's splash of it is (at the
splash's height on the side, `map3d/stains.ts`), and a lump a wall stops where its splat is; on a side the scene
doesn't build, at the foot of the edge. A cube's
edge SHALL be the piece's flat diameter rounded up to whole sixteenths of a cell, its colour the mark's fresh ink (its
material's: bone's pale chips, ash at 0.55), lit by the map's light where it is.

The floor's drawing of a fresh mark in the 3D view SHALL show each flying piece only from its landing on, settled;
what doesn't fly (a cone's main splash, a slash's splats, a splat's disc, pools, smears) SHALL be drawn on the floor
as the flat map draws it. A mark that isn't fresh SHALL make no flying piece. With the gore flag off, a `spray`'s
cone drops still fly (the flat map animates them); no gore kind does.

#### Scenario: A stab's spurts

- **WHEN** a fresh `spray` with `"cut": "stab"` and dir (1, 0) is born at 0 ms in 3D
- **THEN** its spurts' drops leave 0.12 of a cell ahead of the target's centre at 0.8 up at 0, 170 and 340 ms, each
  lands 300 ms after it left, between 0.3 and 0.8 cells ahead of the target on the x axis, where the flat map draws
  it settled; the floor shows none of a spurt's drops before they land

#### Scenario: Overkill lumps

- **WHEN** a fresh `lumps` mark with `over` 1.2 whose seed gives u = −1 is born at 0 ms
- **THEN** 7 cubes leave the cell's centre, tumble, and land at 400 ms on the 7 places `lumpPlan()` gives, 0.55 to
  1.3 cells out; none is in the air after 400 ms

#### Scenario: A slash's cast-off

- **WHEN** a fresh `spray` with `"cut": "slash"` and `share` 0.25 is born at 0 ms
- **THEN** each swoosh drop lands at its sweep's time, every one by 0.24 s, on its place in `castoffPlan()`, and the
  three splats are drawn on the floor from the mark's birth, as the flat map draws them

#### Scenario: Bone, not blood

- **WHEN** a fresh `spray` with no cut whose gore material is `bone` flies
- **THEN** its cubes are bone's fresh colour, and at most nine of them fly (the chips the flat map draws)

#### Scenario: Blood against the wall

- **WHEN** a fresh `spray` on the target's own cell points at a raised cell next to it, with the gore flag on
- **THEN** the drops the flat map stops at the shared edge end on that edge at their wall splash's height (at floor
  height where the side isn't built), and no cube is ever past the edge

#### Scenario: An old mark

- **WHEN** the node's `ground` holds a `spray` before `fresh_from`
- **THEN** it makes no cube and the floor shows it whole

#### Scenario: Gore off

- **WHEN** the gore flag is off and a fresh `spray` and a `lumps` mark arrive
- **THEN** the spray's cone drops fly and land, and nothing flies for the lumps

### Requirement: Dust and cracks in 3D

In the 3D view a `dust` burst SHALL be its `planBurst()` specks: square specks of `size` sixteenths of a cell facing
the camera, in `rgba(150, 140, 124)` at `(1 − t / life) × 0.55`, each at `speckAt()`'s place across the floor and
rising from 0.05 to `DUST_RISE` (0.45) of a cell as it spreads (`0.05 + 0.4 × (1 − e^(−3t/1000))`), gone at its
`life`. Its stone chips (dust at a wall) SHALL be cubes in `#6e665c` that leave from 0.3 of a cell up at the burst's
origin and land on the floor at `speckAt()`'s place at their `life`, on the arc of gore's pieces. A `crack` SHALL be its
`planBurst()` lines drawn as the flat map draws them (white over a dark red edge, fading over `CRACK_MS`) on a square
0.6 of a cell across, 0.8 of a cell over the held fighter's cell, turned to the camera, in front of the card.

#### Scenario: Shoved into the wall

- **WHEN** a `dust` burst on (6, 2) with dir (1, 0) starts at 0 ms in 3D
- **THEN** it shows 14 specks and 4 chips; every piece moves west of where it started and every speck rises; the
  chips are on the floor at their `life`; nothing of it shows from 1200 ms on

#### Scenario: A squeeze

- **WHEN** a `crack` burst on (3, 2) starts at 0 ms in 3D
- **THEN** its lines are drawn 0.8 of a cell over (3, 2) in front of the held fighter's card, and nothing of it shows
  from 400 ms on

### Requirement: Acid in 3D

In the 3D view an acid spray's droplets (`planAcid()`) SHALL fly as specks of `size + 1` sixteenths of a cell in
`rgba(200, 240, 80, 0.95)` from their `from` at `MOUTH_HEIGHT` (0.9 of a cell) to their `to` on the floor, leaving at
`leave` and landing at `land` (ms from the spray's start), along the flat map's easing across the floor (`dropAt()`)
and on gore's arc in height, each with a trail of three fading specks where it was 14, 28 and 42 ms before. A landed
drop SHALL be a flat blot of grains on the floor where it landed, in the flat map's splat colours, fading over
`SPLAT_MS` (450 ms) after the spray's `ms`. A burn (`acid_puff`) SHALL be its specks rising from its cell: across the
floor as the flat map drifts them sideways, up by `0.1 − vy × k` cells (`k = 1 − e^(−2t/1000)`, `vy` negative), in
`rgba(206, 240, 140)` fading over their `life`, with the cell flushed green for its first 260 ms as on the flat map.
Lit by the map's light, as gore's cubes.

#### Scenario: The spray

- **WHEN** an acid spray from (2, 2) aimed at (5, 2) over (4, 2) and (5, 2) for 450 ms starts at 0 ms in 3D
- **THEN** it has 14 droplets; each shows nowhere before its `leave`, is at 0.9 up near the mouth (2.9, 2.5) as it
  leaves, and lies on the floor at its `to` from its `land`; nothing of the spray shows from 900 ms on

#### Scenario: A burn

- **WHEN** an `acid_puff` on (3, 3) starts at 0 ms in 3D
- **THEN** 14 pale green specks rise from the cell, each higher at 300 ms than at 100 ms while it lives, and none
  shows from 700 ms on

### Requirement: Shots trail in 3D

In the 3D view a shot SHALL fly `SHOT_HEIGHT` (0.7 of a cell) over the floor along the straight line between its two
cells' centres, its glyph on a sprite in its colour, from its `at` for its `ms`, with a trail of `SHOT_TRAIL` (6)
square specks in its colour spaced evenly over the `STREAK` (1.2 cells) behind it along the line, never behind the cell
it left from, fading from the head back. Nothing of it SHALL show once it has landed.

#### Scenario: A thrown knife

- **WHEN** a knife is thrown from (2, 2) to (8, 2) in a shot of 300 ms
- **THEN** its glyph flies from above (2, 2) to above (8, 2), 0.7 over the floor, in 300 ms; at 150 ms it is over
  (5.5, 2.5) and its trail's specks lie at 0.7 up between x 4.3 and 5.5 on the line; from 300 ms on nothing of it shows
