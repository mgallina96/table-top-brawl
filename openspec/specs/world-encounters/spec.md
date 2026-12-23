# world-encounters Specification

## Purpose
TBD - created by archiving change rest-and-risk. Update Purpose after archive.
## Requirements
### Requirement: The risk layer

An overworld map SHALL accept an optional `risk`: rows of the map's size, each character a digit `0` to `9` or `.`
(the same as `0`); a cell's chance of an encounter SHALL be ten times its digit, in percent. A map without `risk` SHALL
have a chance of 0 everywhere. Rows of another size or another character SHALL be refused, naming the row.

#### Scenario: A painted dock

- **WHEN** a city map's `risk` row 3 is `..1155..` and the party camps at 4,3
- **THEN** the camp cell's chance is 50%

#### Scenario: A wrong character

- **WHEN** a `risk` row holds an `x`
- **THEN** the map is refused with "risk row 0: 'x' is not a digit"

### Requirement: Areas and encounter tables

An overworld map SHALL accept an optional `encounters` (the default table) and optional `areas`: `rows` of the map's
size (`.` for no area) and a `legend` from each other glyph to `{name, encounters}`. A table SHALL be a list of entries
`{scenario, weight, when}`: a `scenario` resolved like `--scenario`, a `weight` of at least 1 (default 1) and an
optional `when`, `day` or `night`. The table of a cell SHALL be its area's, else the map's default.

#### Scenario: The docks' table

- **WHEN** a city map paints `d` over the docks with `{"name": "the docks", "encounters": [{"scenario": "Dock Gang"}]}`
  and its default table is `[{"scenario": "Street Thugs"}]`
- **THEN** a cell painted `d` uses the docks' table and any other cell the default

### Requirement: Rolling for an encounter

The chronicle SHALL roll `encounter` (`1d100`) when the party sleeps on a short-turn map, against the camp cell's
chance, and on every move and wait of a long-turn map, against the average chance of the cells the party stood on in
that turn (each cell entered by a move, not its starting cell; the cell of a wait), rounded half up. A roll at or under
the chance SHALL be an encounter. Nothing else on a short-turn map SHALL roll. Rolls SHALL go through the chronicle's
`Dice` with the named rolls `encounter`, `encounter_pick` and `camp_cell`.

#### Scenario: A safe camp

- **WHEN** the party sleeps on a cell of risk `0`
- **THEN** `encounter` is still rolled, there is no encounter, and the sleep is slept

#### Scenario: An unlucky night

- **WHEN** the party sleeps on a cell of risk `3` and `encounter` rolls 30
- **THEN** there is an encounter

#### Scenario: The average of the road

- **WHEN** a long-turn move enters cells of risk `0`, `0`, `5` and `2` from a cell of risk `9`
- **THEN** the chance is 18% (the average of 0, 0, 50 and 20, rounded half up)

#### Scenario: Walking the city by day

- **WHEN** the party moves and waits on a short-turn map
- **THEN** no `encounter` roll is made

### Requirement: Picking the encounter

On an encounter, the chronicle SHALL keep the cell's table's entries whose `when` is absent or matches the time of the
encounter (night for a sleep; for a long turn, the half the clock showed when the turn started) and roll
`encounter_pick` (`1d<their total weight>`) to pick one, in file order. When no entry is left, there SHALL be no
encounter. The lint SHALL warn about a table with risk on its cells and no entry for the night on a short-turn map.

#### Scenario: Weighted

- **WHEN** the table is `[{"scenario": "Rats", "weight": 3}, {"scenario": "Dock Gang", "weight": 1}]` and
  `encounter_pick` rolls 4
- **THEN** the encounter is Dock Gang

#### Scenario: Only by day

- **WHEN** a sleep's encounter finds a table whose only entry has `"when": "day"`
- **THEN** there is no encounter and the sleep is slept

### Requirement: The party in an encounter

An encounter SHALL start its scenario's fight from the chronicle with every living party fighter, as they are, on the
side of the scenario's first slot, without the slot screen. In party order, each fighter SHALL be placed on a free
standable cell of the scenario's `party_zone` chosen by `camp_cell` (`1d<free cells>`, the cells in row order, y then
x). The fight SHALL end at its outcome.

#### Scenario: Placed at random

- **WHEN** an encounter's scenario has `"party_zone": [2, 2, 4, 3]` (six free cells), the party is Aida Grassi and a
  thug, and `camp_cell` rolls 5 then 1
- **THEN** Aida Grassi stands at 3,3 and the thug at 2,2, both awake, with their HP as they were

### Requirement: An interrupted sleep

While an encounter's fight is unresolved, the chronicle SHALL keep the rest it owes (`pending`) through a save and a
resume. At the fight's outcome, a win (as `campaign.step_result()` reads it) SHALL apply the sleep it interrupted (the
clock to the next day's day half for a sleep; the nights' sleep of a long turn); any other result SHALL be a rough
night: for a sleep, the clock goes to the next day's day half with no healing and the short rest as it was; for a long
turn, no sleep. When no party fighter is left alive, the chronicle SHALL end as party lost. The party SHALL stay on the
cell where it slept or that it reached.

#### Scenario: Ambushed and won

- **WHEN** the party sleeps at night (clock 5), an encounter starts, and the party wins it with Aida Grassi (max 28)
  at 4 HP
- **THEN** she is at 28 HP, the short rest is ready and the clock is at 6

#### Scenario: Driven off

- **WHEN** the party sleeps with the short rest not ready, is ambushed, and every party fighter flees the fight
- **THEN** their HP is as the fight left them, the short rest is still not ready, and the clock is at the next day's
  day half

#### Scenario: Resumed mid-ambush

- **WHEN** the player quits during an ambush's fight and resumes the chronicle
- **THEN** the fight reopens, and winning it applies the sleep

### Requirement: Encounter checks

The world lint SHALL refuse a cell with a chance above 0 whose table is empty, an entry whose scenario doesn't resolve,
has lint errors, has no slot or has no `party_zone`, and a `party_zone` with fewer than six free standable cells; it
SHALL refuse an `areas` glyph with no legend entry. It SHALL warn about an area legend entry painted on no cell.

#### Scenario: Risk with nothing to meet

- **WHEN** a map has `risk` `5` on cell 2,2 and no default table nor area there
- **THEN** the lint has the error "cell 2,2: risk but no encounter table"

#### Scenario: A zone too small

- **WHEN** an entry's scenario has a `party_zone` of four cells
- **THEN** the lint has an error naming the scenario and "party_zone has 4 free cells, a party can be six"

### Requirement: Rest and encounters are told

The chronicle's narration SHALL tell a wait, a short rest, a sleep, an ambush while sleeping, an encounter on a long
turn (with the area's name when there is one) and a rough night, with no digits and never the word "turn".

#### Scenario: The narrator's night

- **WHEN** the party sleeps, is ambushed, and wins
- **THEN** the chronicle's narration has an ambush line and then a sleep line, neither with a digit nor "turn"

### Requirement: The DM sees the risk

The world screen's DM view SHALL draw the risk layer as a heat overlay (no colour for `0`, warmer for higher digits)
and show the cursor cell's area name and chance; the player view SHALL show neither.

#### Scenario: The docks glow

- **WHEN** the DM view is on over a city map with risk `5` on the docks
- **THEN** the docks' cells are tinted, and the cursor on one of them shows "the docks, 50%"

### Requirement: The DM's overlays cycle

In the DM view, ctrl+k and `o` SHALL cycle the overlay between none, the risk heat (as the DM view draws it today) and the danger
overlay (`dm-tools`); the DM view SHALL open on the risk heat. The cursor's line SHALL show what the current overlay
shows: the area and its chance for risk, the band and its range for danger.

#### Scenario: Cycling

- **WHEN** the DM view is on and the DM presses ctrl+k and `o`, twice
- **THEN** the overlay goes from risk to danger, then to none

