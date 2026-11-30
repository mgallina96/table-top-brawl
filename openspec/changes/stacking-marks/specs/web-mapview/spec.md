## MODIFIED Requirements

### Requirement: The client draws ground layers

The client SHALL send `layers: 1` in its `hello`, and the server SHALL keep it on the session. For such a session:

- **The node's fields:** a detail-view `Map` node SHALL carry, in its own cell grid (the window's first cell at 0,0,
  the offset aside):
  - `ground`: the marks in the window and one cell round it, each `[col, row, kind, seed, dx, dy, ocol, orow,
    round, blood, gore]`, in the state's order (newest last). `round` SHALL be the mark's round (`map-effects`);
    `blood` SHALL be the mark's own colour (`map-effects`: the bleeder's sheet's) or "" for none, and the client
    SHALL draw a mark that has one with it in the place of `mark_style.blood`. An entry SHALL depend only on its mark,
    the window and the level, so a mark's entry never changes while they stay;
  - `round`: the state's round, as a mark's is stamped (`map-effects`);
  - `fresh_from`: the index in `ground` of the first entry the state change shown made (the fight's last change, its
    `say` and `turn` entries aside; the replay viewer's last step), or the length of `ground` when it made none;
  - `raised`: the window's blocking cells;
  - `living`: the cells of the living fighters on the shown level;
  - `fog`: `{density, color}` or null;
  - `liquid`: `{"water": [[col, row], …], "lava": […]}`, the cells in the window and one cell round it whose tile
    (as the tileset picks it) has a `liquid`, whatever is on them;
  - `mark_style`: `{opacity, blood, scorch}`.
- **The floor flag:** each cell whose text is its tile's own glyph on a floor cell with no content SHALL carry flag
  16 (FLOOR).
- **The liquid flags:** each cell whose text is its tile's own glyph, whose tile has `liquid`, and which has no
  content (no fighter, body, object, path mark or marker), no stair and isn't seen from a level above SHALL carry
  flag 512 (WATER) for `"liquid": "water"` or 1024 (LAVA) for `"liquid": "lava"`.
- **No fog clock:** the map's fog clock SHALL NOT run.
- **Held back during a motion:** a change of `ground` while a motion plays SHALL be held back and sent in the patch
  the motion's end brings.

A session without `layers` SHALL get none of these fields and no liquid flag, and its cells SHALL hold the marks and
the fog as `map-effects` draws them.

#### Scenario: The fields

- **WHEN** a session with `layers: 1` shows a fight whose state has a `drip` at 4,3 with `dir` [1, 0], and the window
  starts at map cell 2,1
- **THEN** the map node's `ground` holds `[2, 2, "drip", seed, 1, 0, -1, -1, 0, "", {}]`, and its cells at column 2,
  row 2 hold no mark's tint

#### Scenario: Their own colour on the wire

- **WHEN** that drip carries `"blood": "#0d5a0d"`
- **THEN** the map node's `ground` holds `[2, 2, "drip", seed, 1, 0, -1, -1, 0, "#0d5a0d", {}]`, and the client draws a
  pool with it greener than red where one without is redder than green

#### Scenario: Fresh marks

- **WHEN** a fight with a `pool` on the ground plays a turn whose blow makes two new marks in the window
- **THEN** the map node's `ground` holds the pool first and the new marks last, and `fresh_from` is the index of the
  first new one

#### Scenario: A pan is no change

- **WHEN** the window of a fight whose state has marks pans with no turn played
- **THEN** the map node's `fresh_from` is the length of its `ground`

#### Scenario: An old client

- **WHEN** a session whose hello has no `layers` shows the same fight
- **THEN** the map node has no `ground` field and its cells hold the drip's tint

#### Scenario: The walk plays first

- **WHEN** a bleeding fighter's move is played in a `layers` session
- **THEN** the patch with the `play` holds no `ground` change or `ground` op, and the patch the motion's end brings
  appends the new drips

#### Scenario: Water on the wire

- **WHEN** a session with `layers: 1` shows a map in the dark tileset whose cells 3,2 and 4,2 are a pond (`"tile":
  "water"`), a chair stands on 4,2, and the window starts at map cell 0,0
- **THEN** the cell at column 3, row 2 carries flag 512 and the one at column 4, row 2 doesn't, and the map node's
  `liquid` is `{"water": [[3, 2], [4, 2]], "lava": []}`

#### Scenario: Lava on the wire

- **WHEN** that session shows a map whose cell 6,5 is a lava fissure (`"tile": "lava"`)
- **THEN** the cell at column 6, row 5 carries flag 1024 and the node's `liquid.lava` holds `[6, 5]`

#### Scenario: Burning oil isn't liquid

- **WHEN** a cell's tile is `fire`
- **THEN** it carries neither flag and isn't in `liquid`

#### Scenario: No liquids for an old client

- **WHEN** a session whose hello has no `layers` shows the pond
- **THEN** the map node has no `liquid` field and no cell carries flag 512 or 1024

#### Scenario: The round on the wire

- **WHEN** a session with `layers: 1` shows a fight in round 4 whose `pool` was made in round 2
- **THEN** the node's `round` is 4 and the pool's entry carries 2 as its 9th element

### Requirement: New marks arrive animated

The client SHALL animate a mark only when its entry is at or past the node's `fresh_from` and the node has never
drawn it (a node remembers every mark
it has drawn, for its life in the tab):
- blood spreads, and dries from `rgb(150,14,22)` to `rgb(78,8,12)` over 7 seconds (then ages by rounds,
  `mark-ageing`);
- a pool grows over 2.4 seconds;
- a scorch with an origin flashes a glow, with sparks for up to 2.8 seconds, which also lights the fog over it.

A mark is identified by its kind and its seed (which hashes its map cell), so panning the window, a mark scrolled
out and back in, or a level shown again replays nothing, and a mark made off-screen in an earlier turn shows fully
arrived when first scrolled to. The marks present at a node's first draw SHALL show fully arrived. The animations SHALL run whatever `prefers-reduced-motion`
says.

#### Scenario: A death in the browser

- **WHEN** a patch adds a `pool` to a map's `ground`
- **THEN** the pool is drawn growing from its first paint until 2.4 seconds later

#### Scenario: A reload

- **WHEN** a tab is reloaded on a fight whose state already has a `pool`
- **THEN** the pool is drawn full and dried from the first paint

#### Scenario: Panning

- **WHEN** the window pans one cell and every mark's column shifts by one
- **THEN** no mark is animated

#### Scenario: Out and back

- **WHEN** a fresh pool arrives, leaves the window and comes back into it
- **THEN** it isn't animated again, and the map runs no repaint loop for it

#### Scenario: Made earlier, off-screen

- **WHEN** a `ground` adds a mark the node never drew before its `fresh_from`
- **THEN** it is drawn fully arrived, and a scorch's glow doesn't light the fog

#### Scenario: Reduced motion

- **WHEN** the browser reports `prefers-reduced-motion: reduce` and a patch adds a `scorch`
- **THEN** its glow and sparks play

#### Scenario: Two on one cell

- **WHEN** a patch adds a second `blood` on a cell that already holds one
- **THEN** the new one arrives animated over the old one, and the old one stays drawn under it

## ADDED Requirements

### Requirement: Marks sent by appending

When a `layers` map node's `ground` changes and its old `ground` is a prefix of the new one, the server SHALL send
`{"op": "ground", "s": screen, "id": node, "add": [entries]}` with the entries past the old length, and SHALL leave
`ground` out of the node's `set` (its `round` and `fresh_from` go in the `set` as other fields do). Any other change
of `ground` (a pan, a level shown, an undo) SHALL be sent whole in the `set`, as before. A `ground` held back during a
motion SHALL be sent at its end against the `ground` the client holds, as an op when that is a prefix. The client
SHALL append an op's entries to the node's `ground`.

#### Scenario: A turn appends

- **WHEN** a `layers` session shows a fight whose window holds 300 marks, and a turn adds a `spray` in the window
- **THEN** the patch holds a `ground` op adding one entry, and no `set` of `ground`

#### Scenario: A pan sends it whole

- **WHEN** the window pans one cell
- **THEN** the patch sets the node's `ground` whole

#### Scenario: An undo sends it whole

- **WHEN** a turn that made marks is undone
- **THEN** the patch sets the node's `ground` whole, without those marks

#### Scenario: The client's copy

- **WHEN** a client holding a node's `ground` of 300 entries applies a `ground` op adding 2
- **THEN** its `ground` holds 302 entries, the old 300 first and unchanged
