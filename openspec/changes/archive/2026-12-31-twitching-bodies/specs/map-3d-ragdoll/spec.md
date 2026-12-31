## MODIFIED Requirements

### Requirement: A fall is recorded

The session SHALL keep, in the status of a fighter who lies after a turn (prone, down, unconscious, asleep or dead), `fell`. Its
`side` is written when they start lying and kept while they lie: 1 to the right, -1 to the left, away from the turn's actor by
column; 1 when they share the column, are the actor themselves or there is none. On their death it SHALL also get
`force` (by the share of their max HP that turn took: under 0.15 `light`, from 0.4 `heavy`, else `normal`), `stood`
(they were not lying before the turn), `room` (the cells free to the west, the north, the east and the south of the
one they died on, before the first that is solid, open air or off the map, on their level: 0 to 3 each) and `push`, the way from the actor to them as the signs of the columns' and the
rows' difference (`[0, 0]` with no other actor), and `share`, the share of their max HP that turn took (0 when it took none). A living fighter who stood SHALL get the same keys, and `at`, their cell, when another's turn lays
them down or they fall down, unconscious or asleep on their own; one who only goes prone on their own turn gets the side
alone. While they lie, all but the side SHALL be dropped only when they are on another cell: a blow leaves it, but that one who lay awake and is `down` or
`unconscious` after a later turn gets that turn's `share`. Killed on that
cell, their death's `fell` SHALL also have `after`: the side, the force, the push, the room and the share of the fall that downed them.
It is for the picture alone: their cell never changes. No rule and no AI decision SHALL read it. It SHALL be saved with the
fight, go with an undo, be dropped when the fighter gets up or lives again standing, and be the same when the fight's
commands are replayed. A lying fighter SHALL lie to this side on every screen that turns one.

#### Scenario: Killed standing by a heavy blow

- **WHEN** A at (4, 4) kills B, standing at (5, 4), with a blow that takes half of B's max HP
- **THEN** B's status has `fell` `{"side": 1, "force": "heavy", "stood": true, "push": [1, 0], "share": 0.5}` and its `room`

#### Scenario: Knocked down, then killed

- **WHEN** A, west of B, knocks B down, then C, south-east of B, kills them with a blow of a tenth of their max HP
- **THEN** after the first turn B's `fell` has the side 1, `stood` true, the push `[1, 0]` and `at` B's cell, and after the second it has `after`, the first fall, and the same side, `light`, `stood`
  false and the push `[-1, -1]`

#### Scenario: The room beside a wall

- **WHEN** B dies with a wall right to the east, another two cells to the north, open air three cells to the west and
  nothing within three cells to the south
- **THEN** B's `fell` has the `room` `[2, 1, 0, 3]`, also after the wall to the east is destroyed

#### Scenario: Bleeding to death on the ground

- **WHEN** a fighter lying down dies at the end of their own turn
- **THEN** their `fell` keeps its side and has the push `[0, 0]`

#### Scenario: Hit while down

- **WHEN** a fighter who was knocked down is missed by a blow, and then hurt by another that leaves them alive
- **THEN** their `fell` is unchanged after both

#### Scenario: Passing out on the ground

- **WHEN** a fighter knocked down by a blow of a tenth of their max HP is beaten unconscious there by one of half of it
- **THEN** their `fell` has the `share` 0.5, and all else in it is what the first blow left

#### Scenario: Asleep with no damage

- **WHEN** a standing fighter is put to sleep by another's action that does no damage
- **THEN** their `fell` has the `share` 0

#### Scenario: Moved while down

- **WHEN** a fighter who was knocked down is moved to another cell and still lies
- **THEN** their `fell` is the side alone, and in 3D they lie whole on their new cell

#### Scenario: Lying down with care

- **WHEN** a fighter goes prone on their own turn
- **THEN** their `fell` is the side alone, and in 3D their card tips over whole on their cell

#### Scenario: Up again

- **WHEN** a fighter who was knocked down stands up
- **THEN** their status has no `fell`

#### Scenario: Saved, undone and replayed

- **WHEN** a fight with a knockdown to the left and a death is saved and opened again, or its commands are replayed
- **THEN** both `fell` are the same and both still lie to the same sides; after an undo of the death's turn that
  fighter's `fell` is what it was before it

### Requirement: The ragdoll in 3D

In the 3D view, a fighter in `falls` whom the client had drawn standing SHALL collapse on their card when they enter
`lying`: the card tips from its lean back onto the floor about its foot while the body falls in its plane, and the body
lies where the fall leaves it, on its cell or beside it. One whom the client had drawn lying alive SHALL go limp where they lie, their card flat
throughout, when they enter `falls`. The mosaic SHALL be drawn again for each pose on the portrait's own pixel size, in the
palette's colours alone, over the black rim. The pose at rest, as its movements change it (The downed move, The last
twitches of the dead), SHALL be the body until it is taken (map-3d-drag). A body that only moves so SHALL count as at rest. One downed alive SHALL collapse the same way, keep their name tag and be clicked and targeted
on their own cell, and SHALL NOT be taken by the grab mode; hurt again they SHALL stay in
the pose they lie in, with their new stains, and killed there SHALL go on from it, flat, wherever their movements have brought it. Once out of `falls` they SHALL lie
whole on their cell, or turn up from it if they stand. A body the client had not drawn alive just before SHALL be drawn at rest at once, in the same pose: a dead one's after its last twitches, a
living one's as the fall left it; what moved a fighter between being downed and killed is lost then. A frame that comes
late SHALL draw the pose of its own time.

#### Scenario: A death seen

- **WHEN** a fighter with parts is killed standing, in 3D
- **THEN** after the motion's last frame their card's picture changes from frame to frame as it tips, then lies flat on
  the floor where the fall left it, and once its last twitches are over never changes

#### Scenario: Killed while down

- **WHEN** a fighter with parts, knocked down on an earlier turn, is killed in 3D
- **THEN** after the motion's last frame the body jolts and goes limp on the floor, never standing up or tipping again,
  and stays in the pose it ends in

#### Scenario: Opened again

- **WHEN** the page is loaded again after that death
- **THEN** the body is drawn at once in the pose it had after its last twitches, with no fall and no twitch

#### Scenario: No parts

- **WHEN** a fighter with no portrait, or a portrait with no parts, is killed standing, and another while lying
- **THEN** the first's card tips over whole and the second's stays as it lies, as before

#### Scenario: A knockdown

- **WHEN** a fighter with parts is knocked down alive, and later stands
- **THEN** their body collapses as one killed standing does, a click on it is one on their cell, and their card turns
  back up on that cell

#### Scenario: Hit while down

- **WHEN** a fighter with parts who was thrown when downed is hurt again, and then killed, with the gore flag on
- **THEN** after the first blow they lie in the same pose with the new stains, and after the second the blow shoves them on
  from there, never jumping back to their cell

#### Scenario: Only the palette

- **WHEN** a pose is drawn with no soil
- **THEN** every pixel is a palette colour, the rim's black or nothing

#### Scenario: Killed after a minute on the ground

- **WHEN** an unconscious fighter has twitched for a minute, every limb away from where the fall left it, and is killed there
- **THEN** in the first picture of the second fall each joint is within a unit (a 96th of the figure's height) of where it was in the last one before

## ADDED Requirements

### Requirement: Twitches sent with the map

The map node of a `layers` session SHALL carry `twitches`: `[state, share]` by fighter id for each fighter in `falls`, sent and held back with it.
`state` is `dead`, `out` (alive and `down` or `unconscious`) or `awake`. `share` is as recorded; 0 for one asleep who isn't `out`; for a save
without it 0.1, 0.3 or 0.6 for a `light`, `normal` or `heavy` force. One with a fall in `after` SHALL have that fall's share third. A change of it SHALL NOT start a fall again.

#### Scenario: The three states

- **WHEN** the map shows, all with parts, one killed by a blow of 0.8 of their max HP, one knocked unconscious by 0.35 and one knocked prone by 0.1
- **THEN** `twitches` has `["dead", 0.8]`, `["out", 0.35]` and `["awake", 0.1]` for them, and no one who isn't in `falls`

#### Scenario: Killed as they lay

- **WHEN** a fighter knocked prone by 0.1 of their max HP is killed there by 0.5
- **THEN** theirs is `["dead", 0.5, 0.1]`

#### Scenario: Passing out

- **WHEN** a prone fighter in `falls` falls unconscious where they lie
- **THEN** their entry in `falls` is the same, their state goes from `awake` to `out`, and in 3D they don't fall again

#### Scenario: An older save

- **WHEN** a fight saved without `share` is opened with a body whose force is `heavy`
- **THEN** its share is 0.6

### Requirement: The spine

The trunk of a body with parts SHALL bend in the picture at three nodes between the hips and the shoulders, each by at most 17 degrees, and each shoulder turn about the chest's middle by at most 22. The
torso's picture SHALL be drawn curved, with no gap in it and its stains and rips on their places; the head and the arms go with the chest, the legs and the garments with the hips. As a
body falls from standing its spine SHALL take a curve, or an S, by the seed, up to 18 degrees in all at a share of 1 and a quarter of that at 0. The fall's own points and their end SHALL be the same as without a
spine. A body cut in half SHALL have no spine.

#### Scenario: A curved back

- **WHEN** a fighter falls by a share of 0.8
- **THEN** at rest the chest is turned against the hips, the same way each time for one seed and by no more than 18 degrees, and the drawn body is one connected shape

#### Scenario: The fall is as it was

- **WHEN** a fall with a given entry is worked out to its end
- **THEN** its points are the ones pinned before the spine existed

#### Scenario: Stains on a bent torso

- **WHEN** a body stained on the chest bends at every node
- **THEN** each stained place of the torso is the one it was with the spine straight

### Requirement: The downed move

A fighter in `falls` who is alive SHALL move by themselves where they lie, once at rest, for as long as they lie there: `out`, a jerk of one to three quick beats every 3 s at the mean; `awake`, one slow stir of about two seconds every 3.5 s.
A movement takes one or two of the forearms, upper arms, shoulders, thighs, shins and the head, and in 40% of cases the spine from the bottom up. Its bend SHALL grow
in a straight line with the share (capped at 1): from 5 degrees at 0 to 34 for `out` and 26 for `awake`, times the limb's own part. It SHALL start where the one before left the joint and end at a chance place up to its whole bend away, so the pose
changes over time. The seed, the state, the share and the time since rest alone SHALL decide them, whatever the frames drawn. No joint SHALL go past its limits, the knees no further apart than a closed garment's hem or
than the fall left them, garments SHALL go with the thighs, and no joint SHALL go past the room by more than a tenth of a cell, or than the fall left it. A change of state SHALL keep the pose.

#### Scenario: Twitching on

- **WHEN** an unconscious fighter lies for 60 s
- **THEN** they move all along, and at the end the thighs, the upper arms, a shoulder and the spine are not where the fall left them

#### Scenario: Harder hit, stronger twitches

- **WHEN** the same falls, over ten seeds, are followed for 60 s with shares of 0.1 and 0.8
- **THEN** the mean of the widest bends is over twice as large with 0.8

#### Scenario: The same twice

- **WHEN** the movements are worked out in steps of 16 ms and at once for the same time
- **THEN** both give the same pose, and another seed another

#### Scenario: Nothing jumps

- **WHEN** they are followed in steps of a 120th of a second, for both states at a share of 1
- **THEN** no joint turns by more than 6 degrees in a step, none is past its limit and every limb stays joined

#### Scenario: Awake

- **WHEN** a fighter knocked prone and one knocked unconscious, by the same share, lie side by side
- **THEN** the prone one's joints never turn faster than 75 degrees a second, and the other's do

#### Scenario: Beside a wall

- **WHEN** a downed fighter with a room of 0 to the east moves for 60 s
- **THEN** no joint is past the wall's side by more than a tenth of a cell, or than the fall left it

#### Scenario: Only lying down

- **WHEN** a fighter goes prone on their own turn, or one whose portrait has no parts is knocked down
- **THEN** they don't move by themselves

### Requirement: The last twitches of the dead

A body whose fall the client drew SHALL twitch once at rest for 5 s times its share (capped at 1), bending up to 45 degrees times the share, less and less and more and more rarely, then never move by itself again. Each twitch SHALL be as those of
the downed `out`, and the pose the last one ends in SHALL be the body's. What came off, and what hung from it, SHALL NOT twitch.

#### Scenario: Then still

- **WHEN** bodies killed by shares of 0.1, 0.35 and 0.8 are followed for 60 s
- **THEN** the last movement of each ends no later than 1.5, 3 and 5.5 s after it came to rest, later for a larger share, and none moves after

#### Scenario: A lost arm

- **WHEN** a body that lost an arm twitches
- **THEN** the arm on the floor stays where it fell and the rest of the body moves

### Requirement: What the movements cost

The 3D view SHALL redraw a moving body at most 12 times a second and at most one such body in a display frame, and SHALL neither redraw a picture nor render the scene for them between their movements, on a level that isn't drawn, or while the 3D view doesn't
show. The wait for a falling body and the auto-play SHALL NOT wait for them.

#### Scenario: Idle between twitches

- **WHEN** one unconscious fighter lies in view and nothing else moves
- **THEN** the scene renders while a twitch lasts and not between two

#### Scenario: Several at once

- **WHEN** four downed fighters move at the same time
- **THEN** no display frame redraws more than one of them, and each goes on

#### Scenario: The turn goes on

- **WHEN** a fighter is knocked unconscious in 3D while auto-play runs
- **THEN** the next turn begins once they have lain still from the fall for its moment, though they twitch
