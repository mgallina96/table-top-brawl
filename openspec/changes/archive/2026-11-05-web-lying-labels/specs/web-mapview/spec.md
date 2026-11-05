## ADDED Requirements

### Requirement: Lying fighters drawn on their side in the browser

A `layers` session's detail-view `Map` node SHALL carry `lying`: one `[col, row, key, side]` per fighter lying down
whose label cell is in the window or one cell round it, in the node's own cells. A fighter SHALL count as lying when
they are prone (`R.has_cond(c, "prone")`, which holds for `down` and `unconscious`), asleep, or dead with a
`died_at` cell that `draw.bodies()` draws; their label cell is their position's (a big fighter's top-left), a body's
its `died_at`. `key` SHALL be the fighter's id; `side` SHALL be 1 (to the right) or -1 (to the left). The node's
`living` entries SHALL be `[col, row, key]`.

When a state change makes a fighter lie who didn't, their `side` SHALL be the sign of their column minus the turn
actor's column, and 1 when that is 0, when the turn has no actor, or when the actor is the fighter themselves; the
presenter SHALL keep it for as long as they lie, and a fighter already lying when the screen opens SHALL lie on 1.
A change of `lying` while a motion plays SHALL be held back and sent with the patch the motion's end brings.

The client SHALL draw a lying fighter's label turned `side × 90°` about its cell's centre (clockwise for 1), and
nothing else in the cell differently. A key that appears in `lying` after the node's first draw, whose fighter the
node had drawn standing, SHALL tip over from upright in 0.3 s; a key that leaves `lying` for `living` SHALL turn
back upright in 0.3 s. A key lying at the node's first draw, or coming back into the window lying, SHALL be drawn
lying with no animation. The map SHALL repaint every display frame while a label turns. A session without `layers`
SHALL get no `lying`, and the terminal SHALL draw lying fighters as before.

#### Scenario: Knocked down to the left

- **WHEN** a `layers` session shows A at 5,4 trip B at 4,4 and B is prone after it
- **THEN** the map node's `lying` holds `[col, row, "B", -1]` for B's label cell, and A is in `living` with key "A"

#### Scenario: Dropping prone

- **WHEN** B, standing, drops prone on their own turn
- **THEN** B's entry in `lying` has side 1

#### Scenario: Still on their side after a crawl

- **WHEN** B, knocked to the left, crawls one cell on their next turn
- **THEN** B's entry in `lying` keeps side -1, at the new cell

#### Scenario: Asleep and dead

- **WHEN** the state has a sleeper C and a dead D with `died_at` 7,7
- **THEN** `lying` holds C's cell with key "C" and 7,7 (in the node's cells) with key "D"

#### Scenario: Held back during a motion

- **WHEN** a trip's motion plays
- **THEN** the patches during the motion hold no `lying` change, and the one its end brings holds B's entry

#### Scenario: An old client

- **WHEN** a session whose hello has no `layers` shows a prone fighter
- **THEN** the map node has no `lying`

#### Scenario: Tipping over

- **WHEN** the client has drawn B standing and a patch puts B in `lying` with side -1
- **THEN** B's label is drawn upright at the arrival, turned part way 0.15 s later, and at -90° from 0.3 s on (the
  overshoot settled)

#### Scenario: Getting up

- **WHEN** B lies at -90° and a patch moves B from `lying` to `living`
- **THEN** B's label turns back to upright over 0.3 s

#### Scenario: Already down

- **WHEN** the client's first draw of a node has B in `lying`, or B comes back into the window lying after a pan
- **THEN** B's label is at -90° at once, and no animation plays

#### Scenario: A label on its side in a real browser

- **WHEN** a Chromium page shows a fight where a fighter is tripped
- **THEN** after the motion that fighter's label cell, read back from the canvas, differs from its upright drawing
  and matches the label turned 90°
