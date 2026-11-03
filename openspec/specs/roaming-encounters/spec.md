# roaming-encounters Specification

## Purpose
TBD - created by archiving change roaming-encounters. Update Purpose after archive.
## Requirements
### Requirement: Tokens in the chronicle

A chronicle SHALL keep, per map, each roaming token's cell and state as facts: `active`, `beaten` (with the clock it
was beaten at) and `sated` (until the party's next command on that map). A group's tokens SHALL be `<id>` and, for a
`count` above 1, `<id>_2`, `<id>_3`, ... They SHALL be made when the party first arrives on their map (on the start map,
in the opening state), at the group's `at`, else on the home's first free standable cells in row order (y then x), one
token per cell. Tokens on a map the party isn't on SHALL NOT move.

#### Scenario: Wolves in the woods

- **WHEN** a world's `county` map has a group `wolves` with `"count": 2`, `"home": [10, 2, 14, 5]` and no `at`, and the
  party arrives on `county`
- **THEN** the chronicle's state holds the tokens `wolves` and `wolves_2`, active, on the home's first two free
  standable cells in row order

#### Scenario: Only where the party is

- **WHEN** the party waits on `town` while the `county` map's wolves were last at 11,2
- **THEN** the wolves are still at 11,2

### Requirement: How tokens move

Every active, unsated token of a map SHALL move once, in the world file's order, after every command of the party
that moves the clock on that map (a `move`, a `wait`, a `sleep`), unless a group was met first. A token
whose group has `chase` (default true) and whose `sight` (default the map's) reaches the party's cell (grid distance,
walls ignored) SHALL step along the cheapest path towards the party (the map's cell costs, blocking cells refused,
cells outside its `home` refused) as far as its `pace` (default 2) allows, stopping within one step of the party.
Otherwise it SHALL wander: the roll `roam` (`1d<n>`) SHALL pick, among the home cells it can reach within its pace (its
own cell included, in row order), the cell it moves to. A token SHALL never enter the party's cell or another token's.
A token whose group's `when` is `day` or `night` SHALL be inactive, neither moving nor touching, while the clock shows
the other half.

#### Scenario: They catch the scent

- **WHEN** the party is 3 cells from a wolves token with `sight` 4 and `pace` 2, inside its home, and the party waits
- **THEN** the token moves 2 cells along the cheapest path towards the party and no `roam` is rolled for it

#### Scenario: Wandering

- **WHEN** the party is out of a token's sight, the token can reach 5 home cells within its pace, and `roam` rolls 4
- **THEN** the token moves to the fourth of those cells in row order

#### Scenario: Not past the tree line

- **WHEN** a chasing token's cheapest path towards the party leaves its home after one step
- **THEN** it moves that one step and stops at its home's edge

#### Scenario: Asleep by day

- **WHEN** a group has `"when": "night"` and the clock is 4 (a day half)
- **THEN** its tokens don't move, don't touch, and aren't drawn in the player view

### Requirement: Touching a group

A party `move` SHALL stop on the first cell of its path, its start cell included, within one step (grid distance 1,
the eight neighbours) of an active, unsated token, and that token SHALL be met. Otherwise, after the tokens move, the
first token in file order that ends within one step of the party SHALL be met. A `wait` or a `sleep` SHALL meet a token
already within one step of the party before anything moves. At most one group SHALL be met per command, and a command
that meets one SHALL NOT make rest-and-risk's encounter roll. The clock SHALL move on as for the command.

#### Scenario: Walking into them

- **WHEN** the party moves from 2,2 to 6,2 and an active token stands at 5,3
- **THEN** the party stops at 4,2, the token is met, and the entry stores `stop` [4, 2]

#### Scenario: They come to you

- **WHEN** the party waits at 8,8 and a chasing token ends its move at 7,7
- **THEN** that token is met and no `encounter` roll is made

#### Scenario: Slipping past

- **WHEN** the party moves along a path that never comes within one step of a token, and every token ends its move two
  or more cells away
- **THEN** no group is met

### Requirement: A group's fight

A group met SHALL start its scenario's fight as an encounter: the place in progress of kind `encounter` naming the
`group` token, every living party fighter on the side of the scenario's first slot, each placed in the scenario's
`party_zone` by `camp_cell` as an encounter places them, the fight ending at its outcome. A `sleep` or a long turn
interrupted by a group SHALL owe its rest (`pending`) exactly as an interrupted sleep or long turn does (`world-
encounters`).

#### Scenario: The wolves' fight

- **WHEN** the party meets a token of `wolves` whose scenario is Wolves in the Park
- **THEN** that scenario's fight opens with the party in its party zone, and the chronicle's current place is an
  encounter naming the token `wolves`

#### Scenario: Close in on the camp

- **WHEN** the party sleeps and a chasing token ends its night's move next to the camp
- **THEN** the token is met, no `encounter` roll is made, and the sleep is owed until the fight's outcome

### Requirement: After a group's fight

A win SHALL beat the token: its state becomes `beaten` with the clock, it isn't drawn, doesn't move and doesn't touch;
once the clock reaches `beaten + 2 * respawn`, at the next command that moves the clock on its map before the tokens
move, it SHALL come back on a free standable home cell not within one step of the party, picked by the roll
`roam_spawn` (`1d<cells>`, row order). A group without `respawn` SHALL never come back. Any other result with a party
fighter alive SHALL put the party back on the cell its command began on and make the token `sated` for the party's next
command on that map. The owed rest SHALL follow `world-encounters`; nobody alive SHALL end the chronicle as party lost.

#### Scenario: Beaten for a week

- **WHEN** the party beats a `wolves` token with `"respawn": 7` at clock 9
- **THEN** the token is beaten, and it comes back at the first command on its map once the clock is at least 23

#### Scenario: Driven back

- **WHEN** the party moved from 2,2, stopped at 4,2, met a token and fled the fight
- **THEN** the party stands at 2,2, the token is sated, and the party's next move can't meet it

### Requirement: Seen and unseen groups

The world screen's player view SHALL draw an active token only while its cell is within the map's `sight` of the
party's cell, with its group's name in the info pane under the cursor; beaten and inactive tokens SHALL NOT be drawn.
The DM view SHALL draw every token with its id and state (active, inactive by day or night, beaten until day N,
sated) and each group's home zone outlined.

#### Scenario: Out there in the dark

- **WHEN** the map's `sight` is 2 and an active token is 4 cells from the party
- **THEN** the player view doesn't draw it, and the DM view draws it labelled `wolves`

### Requirement: Replay and undo with groups

A command that moves the clock on a map with groups SHALL be planned with the entry's dice before it is written, and
its entry SHALL store `groups` (every token's cell and state after it), `stop` (when a move stopped short) and `met`
(the token met and the encounter, as `world-encounters` stores one), beside its rolls. Replaying SHALL copy those facts
without rolling. A command on a map without groups SHALL be logged as before. Undo SHALL take back an entry that met no
group, restoring the tokens; an entry that met one SHALL be refused as an entry that met an encounter is.

#### Scenario: The same wolves again

- **WHEN** a wait on `county` moved both wolves tokens, the player undoes it and waits again
- **THEN** the tokens are where they were before the first wait, and the second wait moves them to the same cells

#### Scenario: Replayed as it was

- **WHEN** a chronicle with three moves among the wolves is replayed after the group's `pace` was edited to 4
- **THEN** the tokens end on the cells the entries stored

### Requirement: Groups reconciled on load

The chronicle's load check SHALL drop the tokens of a group no longer in the world, give a group added to a visited map
its tokens at their start cells, and move a token whose cell isn't standable or isn't in its home any more to the
home's nearest free standable cell, each with a warning in the log.

#### Scenario: The wolves were removed

- **WHEN** a chronicle with `wolves` tokens is loaded after the group was deleted from the world
- **THEN** the tokens are gone and the log warns "groups: wolves is gone"

### Requirement: Groups are told

The chronicle's narration SHALL tell a group met on a move ("The party runs into the wolves."), a group that came to the
party, a group that closed in on the camp, a group beaten and a party driven back, with no digits and never the word
"turn". Tokens moving without touching SHALL NOT be told.

#### Scenario: The narrator's road

- **WHEN** the party runs into the wolves, wins, and moves on
- **THEN** the narration has a line naming the wolves met and a line that they won't trouble the road for a while,
  neither with a digit nor "turn"

