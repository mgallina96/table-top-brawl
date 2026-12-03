# spills Specification

## Purpose
TBD - created by archiving change acid-splash. Update Purpose after archive.
## Requirements
### Requirement: The spill step

The system SHALL offer an effect step `spill`, allowed only in an area action's `always` list, with the fields `kind`
(`acid`, the only kind), `turns` (an integer from 1 to 20), `check` (`{stat, dc}`; absent: `{"stat": "END", "dc":
11}`), `damage` (dice, required), `damage_type` (a damage type; absent: `acid`) and `damage_also` (extra parts as on a
cell effect). Every field SHALL carry its help text. The step SHALL coat every cell of the area the action struck,
whether anyone was hit or not, except blocking cells and open air, with one spill each:
`{at, kind, by: the actor's id, left: turns, effect}`, where `effect` is a copy of the step's check and damage. A cell
SHALL hold one spill at most: a new spill on a coated cell SHALL replace the old one. It SHALL emit one `SpillLaid`
(`by`, `kind`, `cells`, `turns`).

#### Scenario: A cone coats the floor even on a miss

- **WHEN** an actor at (5,5) uses a cone of size 2 aimed east with a `spill` step of `"turns": 3, "damage": "1d4"`,
  and its attack misses the one fighter caught
- **THEN** every floor cell of the cone holds an acid spill with `left` 3 and `by` the actor, and one `SpillLaid`
  names those cells

#### Scenario: No puddle on a wall

- **WHEN** a cone's area includes a wall cell and an open-air cell
- **THEN** neither of them holds a spill

#### Scenario: A new spill replaces the old

- **WHEN** a cell holds a spill with `left` 1 and a new splash coats it with `"turns": 3`
- **THEN** the cell holds one spill, with `left` 3 and the new step's effect

#### Scenario: Only in an area's always

- **WHEN** an action with `"target": "opponent"` has a `spill` step, or an area action has one in `on_hit`
- **THEN** the action is rejected, naming the step

#### Scenario: Defaults

- **WHEN** a `spill` step gives only `kind`, `turns` and `damage`
- **THEN** its spills check END against 11 and deal acid damage

### Requirement: Spills are kept in the fight state

`FightState` SHALL carry `spills`, a tuple of the spill records in the order laid. The rules SHALL change them only
on a working copy (a `Scene`), as for the ground and the traps. `fight.state` SHALL save them; a `fight.state` without
them SHALL load with none. Replaying a fight's commands SHALL rebuild the same spills, and an undo SHALL restore the
spills of the state it goes back to.

#### Scenario: Saved and loaded

- **WHEN** a session plays an acid splash and the folder is opened again
- **THEN** the opened state's spills equal the played state's

#### Scenario: Undo takes the puddle away

- **WHEN** a session plays an acid splash and then undoes it
- **THEN** the state has no spills

#### Scenario: An older save

- **WHEN** a `fight.state` record without `spills` is read
- **THEN** the state has no spills and loads without error

### Requirement: Entering a spill

A fighter SHALL be checked by a spill's effect, as a cell effect is (d10 named `cell_check` + the stat, with the wet
term, meeting the dc avoids it; otherwise the damage, rolled as `cell_damage`, through `hurt()`, so immunity and
resistance apply), each time they: enter a spill cell on their own move (the free move, an action's move, the move
after), every spill cell crossed checked on its own; are shoved, dragged or thrown onto a spill cell; or **start
their turn** on a spill cell (a played turn before anything else of it, and a skipped turn). A fighter SHALL be
checked at most once per spill cell per turn. A fighter of more than one cell SHALL be checked on each spill cell it
newly covers. Each check SHALL emit a `TerrainEffect` with `feature` the spill's name, `at` the cell and `when`
`enter`, `shoved` or `start`. The check SHALL be rolled whatever the fighter's defenses. A spill SHALL not stop a move
by itself.

#### Scenario: Three cells, three checks

- **WHEN** a fighter not immune to acid walks across three spill cells in one move and fails every check
- **THEN** there are three `TerrainEffect`s, one per cell, each with a `Damaged` of an acid part

#### Scenario: Spat on, then starting the turn in it

- **WHEN** a ghoul's splash coats the cell a fighter stands on, and that fighter's next turn begins
- **THEN** before the fighter's action a `TerrainEffect` with `when` "start" is emitted for that cell

#### Scenario: Out cold in acid

- **WHEN** an unconscious fighter lies on a spill cell and their turn is skipped (upkeep)
- **THEN** they are checked with `when` "start"

#### Scenario: Once per cell per turn

- **WHEN** a fighter starts their turn on a spill cell, steps off it and back onto it in the same turn
- **THEN** that cell checks them once that turn

#### Scenario: Shoved into acid

- **WHEN** a push puts a fighter onto a spill cell and they fail the check
- **THEN** a `TerrainEffect` with `when` "shoved" and an acid `Damaged` follow

#### Scenario: A met check

- **WHEN** a fighter enters a spill cell with the check scripted to meet the dc
- **THEN** the `TerrainEffect` carries the met check and no damage is rolled

#### Scenario: The ghoul in its own acid

- **WHEN** a fighter with `"immune": ["acid"]` enters a spill cell and fails the check
- **THEN** the check is rolled and no `Damaged` is emitted

#### Scenario: Nothing new without spills

- **WHEN** a fight on a map without hazards and with no spills plays a turn
- **THEN** no `cell_check` is rolled and no `TerrainEffect` is emitted

### Requirement: Spills dry

At the end of a fighter's turn, played or skipped, each spill laid by that fighter SHALL count down by 1, except the
ones laid in that same turn; a spill whose layer is dead or no longer present SHALL count down at the end of every
fighter's turn instead. A spill at 0 SHALL be removed, and the spills that dried together SHALL emit one `SpillDried`
(`kind`, `cells`, `by`) per kind and layer.

#### Scenario: Three turns of the spitter

- **WHEN** a ghoul lays a spill of `"turns": 3` and then plays three more turns while its opponent plays three
- **THEN** the spill is gone after the ghoul's third later turn, not before, and a `SpillDried` names its cells

#### Scenario: The spitter dies

- **WHEN** the ghoul that laid a spill with `left` 2 dies, and then two turns of other fighters end
- **THEN** the spill is gone

### Requirement: Dried acid etches the floor

The session SHALL turn each `SpillDried` of kind `acid` into a ground mark of the new kind `etch` on each of its
cells, as it makes every mark (`marks.stain()`), so replay and undo rebuild it. An etch SHALL carry `round` and
`seed` and no `dir`.

#### Scenario: The etch after drying

- **WHEN** an acid spill on (6,5) and (7,5) dries in a session
- **THEN** the state's marks gain an `etch` on (6,5) and one on (7,5)

#### Scenario: Replayed

- **WHEN** that fight's folder is replayed from its log
- **THEN** the replayed state has the same etch marks

### Requirement: The AI reckons with spills

The AI SHALL price a spill cell it would enter on a path or be shoved onto as a hazard: the effect's fail chance
times its expected damage after its own immunity and resistance, per cell; a fighter immune to the spill's damage type
SHALL see no cost. Starting a turn on a spill SHALL count against staying on it. The `spill` step's expectation SHALL
be the expected harm to each foe left on a coated cell. Rules that skip hazard work when the map has no hazards SHALL
not skip it when the scene has spills.

#### Scenario: Around the puddle

- **WHEN** a fighter not immune to acid can reach a foe in the same number of moves through a spill cell or around it
- **THEN** the AI's chosen path goes around

#### Scenario: Ghouls don't care

- **WHEN** a ghoul immune to acid has the same choice
- **THEN** the spill cell adds no cost to its path

#### Scenario: Spit under them

- **WHEN** a ghoul with acid splash and dirty claw faces two foes standing side by side at cone range
- **THEN** the acid splash's expected value includes the spill's harm to both foes

### Requirement: Spills in words

The narrator SHALL tell a `SpillLaid` as part of the action's line, a spill's `TerrainEffect` as the fighter
splashing through, burning in, or picking a way through the acid (for `start`: the acid under them), and a
`SpillDried` as a short beat; the summary SHALL have no digits and never say "turn".

#### Scenario: A burn in words

- **WHEN** a fighter fails a spill's check on entering and takes acid damage
- **THEN** the summary names the fighter and the acid, with no digits

#### Scenario: Dried in words

- **WHEN** a spill dries
- **THEN** the log has a beat that the acid fizzles away

### Requirement: Spills on the wire

The server SHALL send a map node drawn for a client with ground layers a field `spills`: `{kind: [[col, row, left,
turns], ...]}`, the spill cells of the window and SPILL cells round it in the node's own cells (as `wet` is), `turns`
being the lifetime the spill was laid with. A node for a client without ground layers SHALL carry no `spills`.

#### Scenario: A puddle on the wire

- **WHEN** a layers session shows a fight where an acid spill with `left` 2 of 3 lies on (6,5)
- **THEN** the map node's `spills.acid` holds (6,5) shifted into the node's cells with 2 and 3

#### Scenario: Not for an old client

- **WHEN** a session without ground layers shows that fight
- **THEN** its map node has no `spills` field

### Requirement: The acid spray in the browser

For a layers session, an area action with a `spill` step SHALL add a frame of SPRAY_MS to its motion, carried as the
map's `effects` as the flames are, and the client SHALL draw on the effects canvas a fan of green droplets from the
actor's cell across the area's cells (and a little past its edge), over that frame's time, seeded by the turn so it
draws alike on every load. The film of the spills it laid SHALL fade in as the spray ends. A spill's `TerrainEffect`
with damage SHALL add a short puff of pale green fizz on the fighter's cell to the frame of that move.

#### Scenario: The spray plays with the motion

- **WHEN** a layers session plays an acid splash
- **THEN** the play carries an acid effect at the motion's frame for the area, covering the cone's cells, and the
  motion waits for it

#### Scenario: No spray for the terminal

- **WHEN** a session without ground layers plays an acid splash
- **THEN** no acid effect is sent and the motion has no frame for it

### Requirement: Acid puddles drawn in the browser

The client SHALL draw the node's `spills.acid` cells as a film made as the wet surfaces' film is (one puddle over
adjacent cells, the ragged fbm edge, seeded by position), inked acid: `#9ccc2c` in the dark tileset, `#6a9a10` in the
light, its rim darker olive, composited at 0.45, its alpha times `0.5 + 0.5 * left / turns` so it thins as it dries.
It SHALL fizz: small bubbles that rise and pop, a few per cell, seeded per cell, stepped at most every 120 ms; the film
itself SHALL be cached and redrawn only when its cells, their `left`, the window or the tileset change. A cell that
leaves `spills` SHALL fade out over 800 ms.

#### Scenario: Acid looks like acid

- **WHEN** a map node with `spills.acid` on two adjacent cells is drawn in the dark tileset
- **THEN** the cells hold the film's characters in the acid ink, continuous across their shared side

#### Scenario: Thinning

- **WHEN** a spill's `left` goes from 3 to 1
- **THEN** its film is drawn fainter

#### Scenario: It fizzes, cheaply

- **WHEN** a puddle has been shown for a second with nothing else changing
- **THEN** bubble steps have been drawn no more often than every 120 ms and the film has not been rebuilt

#### Scenario: Drying fades

- **WHEN** a spill cell leaves `spills` while an `etch` arrives on it
- **THEN** the film fades out over 800 ms over the etch

### Requirement: Etch marks drawn in the browser

The client SHALL draw an `etch` mark as a pitted, bleached patch on its cell: irregular pocks of pale grey-yellow
with dark corroded rims, its shape from the mark's seed, in each tileset's own inks, and SHALL age it as scorch ages.

#### Scenario: An etch

- **WHEN** a ground entry of kind `etch` is drawn
- **THEN** its cell holds pale pocks with dark rims, the same on every load of that entry

