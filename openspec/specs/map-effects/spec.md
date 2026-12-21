# map-effects Specification

## Purpose
TBD - created by archiving change ground-marks. Update Purpose after archive.
## Requirements
### Requirement: Marks on the ground are kept in the fight state

The system SHALL keep a fight's ground marks in `FightState.marks`.

- **What a mark is:** a tuple of records `{"at": [x, y], "kind": k, "seed": n, "round": r}`, in the order they were
  made (the newest last), plus:
  - `"dir": [dx, dy]` for a `drip`, `spray`, `lumps`, `smear`, `track`, `splash` or `smudge`;
  - `"origin": [x, y]` for an area's `scorch`;
  - the gore fields of the "Gore marks" requirement.

  The kinds are `drip`, `blood`, `spray`, `pool`, `scorch` and `singe`, and the gore kinds `lumps`, `smear`, `track`,
  `splash`, `splat`, `debris`, `charred` and `smudge`.
- **Who writes them:** the session, after every `act` and `upkeep`, through `marks.stain()`. The rules SHALL never
  read them, and the AI's views and playouts SHALL carry none.
- **Where they can't go:** a mark SHALL NOT be made on a blocking cell or off the map.
- **They stack:** a new mark SHALL be appended to the list, whatever the cell already holds. No mark SHALL replace
  another, and the list SHALL have no cap.
- **Never fading:** marks SHALL never fade or be removed by time.
- **The seed:** `seed` SHALL be `zlib.crc32` of `"{no}:{x}:{y}:{kind}"`, where `no` is the state's `turns.no`, or 0
  without turns. The k-th further mark of the same kind on the same cell in one `stain()` call (k ≥ 1) SHALL hash
  `"{no}:{x}:{y}:{kind}:{k}"` instead.
- **The round:** `round` SHALL be the state's round, `scenario["round"]` of the state after the change when it is an
  int ≥ 1, else 0. A recorded mark without `round` SHALL read as round 0.

#### Scenario: A bleeding walk

- **WHEN** A, bleeding, moves from 2,2 to 5,2 in one act
- **THEN** the state's marks end with three `drip` records at 3,2, 4,2 and 5,2, each with `"dir": [1, 0]`

#### Scenario: Standing and bleeding

- **WHEN** A, bleeding on 4,4, takes bleeding damage in two upkeeps in a row
- **THEN** the marks hold two `blood` records at 4,4, with different seeds, the second one last

#### Scenario: Not on the bar

- **WHEN** a fighter bleeding next to a blocking counter at 6,3 is hit by a crit from the far side, so the spray
  would land on 6,3
- **THEN** the `spray` record is on the fighter's own cell, and no mark is on 6,3

#### Scenario: No cap

- **WHEN** a state holding 400 marks gets one more
- **THEN** it holds 401, the first record is still first and the new one is last

#### Scenario: Smudges stack

- **WHEN** a cell holding three `smudge` records gets a fourth
- **THEN** the cell holds four, the new one last

#### Scenario: Two of a kind in one turn

- **WHEN** one `stain()` call adds two `spray` records on 4,5 in turn 7
- **THEN** the first one's seed is the crc32 of `"7:4:5:spray"` and the second one's of `"7:4:5:spray:1"`

#### Scenario: Stamped with the round

- **WHEN** a fight whose state's scenario progress holds `"round": 3` plays a turn that makes a `pool`
- **THEN** the pool carries `"round": 3`, and it still does after `fight.state` is written and read back

#### Scenario: No rounds

- **WHEN** a state with no scenario progress gets a mark
- **THEN** the mark carries `"round": 0`

#### Scenario: An older fight

- **WHEN** a `fight.state` whose marks carry no `round` is read
- **THEN** each mark reads as round 0

### Requirement: What leaves a mark

`marks.stain(before, after, outcome, command)` SHALL add these marks, in the order of the outcome's events:

- **`drip`:** on each cell of a `Moved.path` walked by someone bleeding in `before`, with `dir` the step.
- **`blood`:** on the fighter's cell (in `after`, else in `before`) for `Damaged` with cause `bleeding`.
- **`spray`:** for a `Damaged` with cause `hit` and an `amount` over 0 that is a crit's (its target had an `Attacked`
  with result `crit` in the same outcome) or has `amount * 4 >= max_hp`. A crit that does no damage SHALL leave none. It
  goes on the target's cell plus the direction away from the attacker (an area's `origin` for an area action), or on
  the target's own cell when that cell blocks or is off the map, with `dir` that direction.
- **`pool`:** on the `died_at` cell for `Died`.
- **`scorch`:** on every cell of an `AreaStruck` whose action is fiery, with `origin` the area's origin; and on the
  `to` of an `ObjectThrown` whose item inflicts `burning`. An action is fiery when its steps give `burning`, or the
  object the actor holds in `before` inflicts `burning`.
- **`singe`:** on each cell of a `Moved.path` walked by someone burning in `before`; on the fighter's cell for
  `Damaged` with cause `burning` and for `ConditionApplied` with condition `burning`; and on the `at` of a
  `TerrainEffect` whose conditions hold `burning`.

#### Scenario: A firebomb lobbed into a crowd

- **WHEN** A lobs a firebomb (`lob_firebomb`, burst of size 1) at 10,5 and it lands
- **THEN** the marks gain a `scorch` on each non-blocking cell of the burst round 10,5, each with `"origin": [10, 5]`

#### Scenario: A thrown firebomb that misses

- **WHEN** A throws a firebomb (`throw_firebomb`) at B on 8,4 and misses, and the bottle lands on 8,4
- **THEN** the marks gain a `scorch` at 8,4

#### Scenario: A crit

- **WHEN** A on 3,5 lands a crit on B on 4,5, and 5,5 is floor
- **THEN** the marks gain a `spray` at 5,5 with `"dir": [1, 0]`

#### Scenario: A crit that does no damage

- **WHEN** A, next to B, backs off from B and the back-off is a crit (no damage)
- **THEN** the marks are unchanged

#### Scenario: A death

- **WHEN** B dies on 7,7
- **THEN** the marks gain a `pool` at 7,7

#### Scenario: Walking while on fire

- **WHEN** A, burning, moves from 1,1 to 1,3
- **THEN** the marks gain a `singe` at 1,2 and 1,3

#### Scenario: Nothing happened

- **WHEN** A jabs B, the jab misses, and nobody bleeds or burns
- **THEN** the marks are unchanged

### Requirement: Marks replay with the fight

The marks SHALL be part of the state that replay, undo and forks rebuild:

- `R.replay(folder)` SHALL rebuild the same marks as `fight.state`;
- `Session.undo()` SHALL take back the marks that the undone entry made;
- a `fight.state` without `marks` SHALL read as no marks.

#### Scenario: Replayed marks

- **WHEN** a fight in which A bleeds across the map and B dies is replayed from its folder
- **THEN** the replayed state's marks equal those in `fight.state`

#### Scenario: Undoing a death

- **WHEN** the act in which B died is undone
- **THEN** the marks no longer hold B's `pool`

#### Scenario: An older fight

- **WHEN** a `fight.state` written before this change (no `marks` key) is opened
- **THEN** the fight opens with no marks

### Requirement: Marks drawn on the map

`map_text()` SHALL draw the marks it is given as a layer of each cell.

- **Which mark:** a cell SHALL show its newest mark only.
- **Not on liquids:** a cell whose tile (as the tileset picks it) has a `liquid` SHALL show no mark, neither its
  colour nor its glyph.
- **Its colour:** the mark's colour SHALL be mixed into the cell's background after the light and the unlit
  dimming and before the overlay. The share is the kind's share (blood, drip and spray 0.55, pool 0.75, scorch
  0.9, singe 0.7) times the tileset's `marks.opacity` (default 0.65).
- **Its glyph:** on a floor cell with no other content (no fighter, body, object, path mark or marker), the mark's
  glyph SHALL be drawn, picked by its seed. A body, an object, a path mark, the selection, the cursor and a fighter's
  condition marker SHALL be drawn over a mark.
- **Where it is drawn:** the fight's map pane, the expanded map and the placement screen SHALL draw the fight's
  marks. The editor's painter SHALL draw none.

#### Scenario: Blood on the floor

- **WHEN** a floor cell with background `#2a2a2a` holds a `blood` mark, drawn with the default tileset opacity
- **THEN** its background is `#2a2a2a` mixed toward `#6a0d0d` by 0.55 × 0.65, and its glyph is a blood glyph

#### Scenario: The newest on top

- **WHEN** a cell holds a `scorch` and then a `drip`
- **THEN** the cell is drawn with the drip's colour and glyph

#### Scenario: A fighter on a stain

- **WHEN** a fighter who isn't bleeding stands on a cell holding a `pool`
- **THEN** the fighter's label is drawn on the pool's tinted background

#### Scenario: A bleeding fighter keeps their marker

- **WHEN** a bleeding fighter stands on a cell holding a `blood` mark
- **THEN** the cell's background is `BLEED_BG`

#### Scenario: Opacity off

- **WHEN** the tileset sets `"marks": {"opacity": 0}`
- **THEN** a cell holding a mark is drawn exactly as without it

#### Scenario: Blood in the pond

- **WHEN** a water cell of a tileset whose `water` tile has `"liquid": "water"` holds a `pool`
- **THEN** the cell is drawn exactly as without the pool

#### Scenario: Water that isn't liquid

- **WHEN** the tileset's `water` tile has no `liquid` and the cell holds a `pool`
- **THEN** the cell's background is tinted by the pool as on any floor

### Requirement: Tilesets style the marks

A tileset SHALL be able to set `marks`: `opacity` (0 to 1), `blood` and `scorch` (colours `#rrggbb`), and `glyphs`
(a kind to a list of two-character, single-width glyphs). A key left out SHALL keep its default.
`balance.lint_tileset()` SHALL report an opacity outside 0 to 1, a colour that isn't `#rrggbb`, and a glyph that
isn't two single-width characters.

#### Scenario: A lighter stain

- **WHEN** the dark tileset sets `"marks": {"opacity": 0.4}`
- **THEN** a `blood` mark's share is 0.55 × 0.4

#### Scenario: A bad opacity

- **WHEN** a tileset sets `"marks": {"opacity": 2}`
- **THEN** `lint_tileset()` reports it, naming `marks.opacity`

### Requirement: A fighter's own blood colour

A fighter sheet and a creature template SHALL be able to set `blood`, a colour `#rrggbb`: the colour of the blood
they leave, in the place of the tileset's `marks.blood` (left out: the tileset's). A creature's SHALL go onto every
sheet spawned from it. A `drip`, `blood`, `spray` or `pool` mark of a fighter whose sheet sets it SHALL carry
`"blood": colour`, kept in `fight.state`; a scorch or a singe never carries one. The drawing SHALL tint a mark that
carries one with it, and draw its glyph in that colour made brighter (black oil stays black, green blood green). The schema SHALL refuse a `blood` that isn't `#rrggbb`. It is only drawn: no rule reads it.

#### Scenario: Their own blood

- **WHEN** B's sheet sets `"blood": "#0d5a0d"` and A crits B
- **THEN** the spray carries `"blood": "#0d5a0d"`

#### Scenario: Their own colour

- **WHEN** a cell's newest mark is a `blood` mark carrying `"blood": "#0d5a0d"`
- **THEN** its background is the floor's mixed toward #0d5a0d (not the tileset's blood) by 0.55 × the opacity

#### Scenario: A bad colour

- **WHEN** a sheet sets `"blood": "green"`
- **THEN** the schema refuses it, naming `blood`

### Requirement: Fog on maps and scenarios

The system SHALL accept `fog` on a map and on a scenario: `{"density": d, "color": "#rrggbb"}`, where `density` is
in (0, 1] and `color` is optional (default `#b8c2ca`).

- **Which fog applies:** a scenario's `fog` SHALL win over its map's, and `"fog": false` in a scenario SHALL clear
  the map's.
- **Validation:** the schema SHALL reject a density outside (0, 1] and a colour that isn't `#rrggbb`.
- **No rules:** fog SHALL change no rule, no sight (`R.sees()`), no AI decision and no narration.

#### Scenario: A foggy map

- **WHEN** `alley.json` has `"fog": {"density": 0.5}` and a fight starts on it
- **THEN** the map is drawn with fog of density 0.5 in `#b8c2ca`

#### Scenario: A clear night on a foggy map

- **WHEN** a scenario on that map has `"fog": false`
- **THEN** its fight's map has no fog

#### Scenario: Bad density

- **WHEN** a map has `"fog": {"density": 1.5}`
- **THEN** loading it fails with a message naming `fog.density`

#### Scenario: Fog doesn't hide anyone

- **WHEN** A and B stand 5 cells apart in the open on a map with fog of density 1
- **THEN** `R.sees()` gives the same answer as on the map without fog

### Requirement: Fog drawn over the map

`map_text()` SHALL draw a map's fog as the last pass of each cell, before the callouts:

- **The mix:** the cell's foreground and background SHALL be mixed toward the fog's colour by
  `density × (0.25 + 0.75 × smoothstep(noise(x + phase, y × 1.6)))`, where `noise` is fixed and deterministic.
- **Fighters:** a fighter's label SHALL take 0.35 of that share on its foreground.
- **Thick fog:** an empty floor cell whose share is over 0.55 SHALL show `░░`.
- **Above the fog:** the cursor, the destination, the away cell and the selection backgrounds SHALL be drawn above
  the fog.
- **The phase:** `phase` SHALL be 0 unless given.

#### Scenario: Veiled floor

- **WHEN** a floor cell is drawn with fog of density 0.5 at phase 0
- **THEN** its colours are mixed toward the fog colour by the share the formula gives for that cell

#### Scenario: The cursor stays clear

- **WHEN** the cursor is on a fogged cell
- **THEN** the cell's background is `CURSOR_BG`

#### Scenario: A readable fighter

- **WHEN** a fighter stands on a cell whose fog share is 0.6
- **THEN** their label's colour is mixed toward the fog by 0.21, not 0.6

### Requirement: Fog drifts

`MapState` SHALL move a showing map's fog: while the map has fog and is shown, a timer through the host's hook SHALL
add `FOG_STEP` (0.4) to the phase every `FOG_TICK_S` (1) second and redraw. A map without fog SHALL start no timer.
The drift SHALL run whatever the operating system's reduced-motion setting is.

#### Scenario: One step

- **WHEN** a fight on a foggy map is showing and its timers are stepped by one second
- **THEN** the map's fog phase is 0.4 and the pane is redrawn

#### Scenario: No fog, no timer

- **WHEN** a fight on a map without fog is showing
- **THEN** no fog timer is started

### Requirement: Gore marks

`marks.stain(before, after, outcome, command)` SHALL also add these marks, in the order of the outcome's events,
with the gore flag on or off:

- **`lumps`:** for a `Died` whose killing `Damaged` (cause `hit`) went at least `LUMP_SHARE` (0.25) of `max_hp` and
  at least `LUMP_MIN` (2) HP past the death line, −max_hp ÷ 2 (`R.dead()`), not past zero.
  - **Where:** on the `died_at` cell, with `dir` away from the attacker, as the spray's.
  - **`over`:** the HP past the death line (−max_hp ÷ 2 − HP after the hit) ÷ max_hp, rounded to 2 decimals.
- **`smear`:** on the `to` of a `Dragged`, with `dir` from the dragged fighter's cell in `before`; and on each cell
  of a `Moved.path` walked by someone `prone` in `before`, with `dir` the step.
- **`track`:** on the cells of a `Moved.path` that follow a cell holding a `pool` in `before`, at most
  `TRACK_CELLS` (4), with `dir` the step and `left` 4, 3, 2, 1 in order.
- **`splash`:** on a cell of a `Moved.path` that holds a `pool` in `before`, with `dir` the step into it.
- **`splat`:** on the `to` of a `Fell` whose `damage` is over 0.
- **`debris`:** for an `ObjectBroke`.
  - **Where:** on the aimed cell when the object was thrown in an area, on the target's cell when it was thrown at
    or hit someone, else on the actor's cell.
  - **`tone`:** the object's `debris` colour, when the object sets one.
- **`charred`:** on the `died_at` cell for a `Died` of someone `burning` in `before`, after the `pool`, which is
  still made.
- **`smudge`:** on the held fighter's cell for a `SubmissionProgress` or `HoldSqueezed` whose held fighter is
  bleeding in `before`, with `dir` one of the eight steps, picked by the seed.

The gore fields of the existing kinds SHALL be:

- **`cut` on a `spray`:** `"slash"` when the hit's largest physical part (`Damaged.parts`) is `slashing`;
  `"stab"` when it is `piercing` and the hit is a crit's; else none.
- **`over` on a `spray`:** made by a killing hit, the overkill share as for `lumps`; made by a later blow of the
  action on the body (multi-hit-actions), the overkill share so far, that blow's included. The `lumps` are thrown
  once the turn's events are done, for the whole overkill.
- **`share` on a `spray`:** the hit's damage over the target's max HP, at most 4, rounded to two decimals.
- **`gore` on a blood mark:** a `drip`, `blood`, `spray`, `pool`, `lumps`, `smear`, `track`, `splash`, `splat` or
  `smudge` of a fighter whose material isn't `blood` SHALL carry `"gore": material`.

#### Scenario: Crushed

- **WHEN** A on 3,5 hits B (max HP 20, 3 HP left) on 4,5 for 19, and B dies, 6 HP past the death line (−10)
- **THEN** the marks gain a `spray` with `"over": 0.3` and a `lumps` at 4,5 with `"dir": [1, 0]` and `"over": 0.3`

#### Scenario: A heavy blow's share

- **WHEN** A hits B (max HP 20) for 19
- **THEN** the spray carries `"share": 0.95`

#### Scenario: Only just dead

- **WHEN** A hits B (max HP 20, 3 HP left) for 14, and B dies, 1 HP past the death line
- **THEN** the marks gain a `pool` and no `lumps`

#### Scenario: A knockout

- **WHEN** A's hit leaves B unconscious and alive
- **THEN** the marks gain no `lumps`

#### Scenario: A slash

- **WHEN** A hits B with an untyped kitchen knife, a crit, so the spray is made
- **THEN** the spray carries `"cut": "slash"`

#### Scenario: A stab that isn't a crit

- **WHEN** an untyped pistol hits B for a quarter of B's max HP, not a crit
- **THEN** the spray carries no `cut`

#### Scenario: A stab that is a crit

- **WHEN** an untyped pistol crits B
- **THEN** the spray carries `"cut": "stab"`

#### Scenario: Dragged away

- **WHEN** A drags B from 6,2 to 5,2
- **THEN** the marks gain a `smear` at 5,2 with `"dir": [-1, 0]`

#### Scenario: Crawling

- **WHEN** A, prone, moves from 6,2 to 4,2
- **THEN** the marks gain a `smear` at 5,2 and at 4,2, each with `"dir": [-1, 0]`

#### Scenario: Through the pool

- **WHEN** a `pool` lies at 3,2 and A walks from 1,2 to 9,2
- **THEN** the marks gain a `splash` at 3,2, and `track` records at 4,2, 5,2, 6,2 and 7,2 with `left` 4, 3, 2
  and 1, and nothing at 8,2 or 9,2

#### Scenario: A hard fall

- **WHEN** A falls a level and lands on 3,2 taking 6 damage
- **THEN** the marks gain a `splat` at 3,2

#### Scenario: A bottle on the head

- **WHEN** A smashes a breakable bottle on B, who stands on 2,2
- **THEN** the marks gain a `debris` at 2,2

#### Scenario: Burnt to death

- **WHEN** B, burning, dies on 3,2
- **THEN** the marks gain a `pool` and then a `charred` at 3,2

#### Scenario: A struggle

- **WHEN** A, holding B, who is bleeding on 3,2, makes a `SubmissionProgress`
- **THEN** the marks gain a `smudge` at 3,2 whose `dir` is one of the eight steps

#### Scenario: A held fighter who isn't bleeding

- **WHEN** A squeezes B, who isn't bleeding
- **THEN** the marks gain no `smudge`

### Requirement: A fighter's gore material

A fighter sheet and a creature template SHALL be able to set `gore`, the stuff they are made of: one of `blood`
(the default), `ichor`, `oil`, `bone` and `ash` (`vocab.GORE_MATERIALS`). A creature's SHALL go onto every sheet
spawned from it. The schema SHALL refuse any other value. It is only drawn: no rule reads it. The shipped machines
SHALL be `oil`, and every other shipped creature whose kind fits SHALL set its material (a skeleton `bone`, a shade
`ash`, a giant insect `ichor`).

#### Scenario: A robot's marks

- **WHEN** a creature template sets `"gore": "oil"` and a fighter spawned from it takes a crit
- **THEN** the spray carries `"gore": "oil"`

#### Scenario: Plain blood

- **WHEN** a sheet sets no `gore` and takes a crit
- **THEN** the spray carries no `gore`

#### Scenario: A bad material

- **WHEN** a sheet sets `"gore": "slime"`
- **THEN** the schema refuses it, naming `gore` and the accepted materials

### Requirement: Blood on cover

The system SHALL add a `stain` mark on a partial-cover cell (its legend entry has `cover`) when a `spray` or `lumps`
mark is added on it or on the cell before it along the mark's `dir`, carrying the spray's `blood` and `gore` and the
round, kept in `fight.state`. A `stain` SHALL never be drawn on the floor; it SHALL only stain the
cover's glyph (gore-effects). A wall without `cover` SHALL get none.

#### Scenario: Shot behind the sandbags

- **WHEN** a fighter standing west of a sandbag cell (cover 2) takes a heavy hit that sprays east
- **THEN** a `stain` mark is added on the sandbag cell with the fighter's blood

#### Scenario: A plain wall

- **WHEN** the same spray points at a wall cell with no `cover`
- **THEN** no `stain` mark is added

### Requirement: Scuffs at a wall

`marks.stain(before, after, outcome, command)` SHALL add a `scuff` mark, whatever the gore flag, where a blocking cell
stopped a fighter's forced move:

- for a `Pushed` with `blocked` over 0, on its `to` (else the fighter's cell), with `dir` the push's direction (from
  its `frm`, else from the pusher's cell);
- for a `Slid`, on its last cell, with `dir` its last step;

and only when the cell at that cell plus `dir` blocks, or, for a diagonal `dir`, the cell one step along x or the one
step along y does. A scuff SHALL carry `dir`, `seed` and `round` as every mark, and no `blood` or gore field; it SHALL
be kept in `fight.state`, replayed and undone as every mark. It SHALL be sent in the map's `ground` as every mark, its
`dir` in `dx, dy`. `map_text()` SHALL draw nothing for it (a cell's newest mark drawn is the newest of the other
kinds), and the flat web map SHALL draw nothing for it, gore on or off: only the 3D view draws it, on the wall
(web-map-3d).

#### Scenario: Shoved into the wall

- **WHEN** A pushes B from 3,2 toward a wall at 7,2, and B stops on 6,2 with `blocked` 1
- **THEN** the marks gain a `scuff` at 6,2 with `"dir": [1, 0]`

#### Scenario: Stopped by a fighter

- **WHEN** A pushes B toward 7,2, where C stands on open floor, and B stops on 6,2 with `blocked` 1
- **THEN** the marks gain no `scuff`

#### Scenario: Slid into the bar

- **WHEN** B slides from 2,4 over 3,4 to 4,4, and 5,4 is a blocking counter
- **THEN** the marks gain a `scuff` at 4,4 with `"dir": [1, 0]`

#### Scenario: Gore off

- **WHEN** the gore flag is off and A pushes B into the wall as above
- **THEN** the marks still gain the `scuff`

#### Scenario: Not on the floor

- **WHEN** cell 6,2 holds a `pool` and then a `scuff`
- **THEN** `map_text()` draws 6,2 with the pool's colour and glyph

#### Scenario: On the wire

- **WHEN** the state holds a `scuff` at 6,2 with `"dir": [1, 0]` and the map is built for a layers client
- **THEN** its ground entry has kind `scuff`, dx 1, dy 0 and ends with `{}`

#### Scenario: Undone

- **WHEN** the push that made the scuff is undone
- **THEN** the marks no longer hold it

