# peace-mode Specification

## Purpose
TBD - created by archiving change peace-mode. Update Purpose after archive.
## Requirements
### Requirement: A peaceful place opens in peace

Entering a place whose `peace` is true SHALL open its scenario on the fight screen in the peace state, with every
living party fighter placed as the scenario places the party (its slots on the place's side, the extra fighters on the
nearest free cells of those zones), no slot screen, no initiative and no turn order, and an `enter` entry whose
`fighters` are the whole living party. A place without `peace` SHALL play as a straight fight as before.

#### Scenario: Walking into the bar

- **WHEN** the party of two enters a peaceful fixture place `tavern` whose scenario has a passive `barman` and a
  defensive `bouncer`
- **THEN** the fight screen shows the tavern in peace with both party fighters and both presets placed, no initiative
  is rolled, and the chronicle's last entry is an `enter` naming both party fighters

#### Scenario: A straight place is unchanged

- **WHEN** the party enters a place without `peace`
- **THEN** the slot screen comes first and the fight starts with initiative, as before

### Requirement: Moving in peace

In peace the player SHALL move any party fighter who is up to any free cell reachable from where they stand, as often
as they like, in any order: no turn, no cost, no roll. A peace move SHALL be one entry of the place's fight log and no
chronicle entry. NPCs SHALL not move or act in peace.

#### Scenario: Across the room and back

- **WHEN** in peace the player moves Aida Grassi three times and Zoie Ross once
- **THEN** both stand where they were last moved, no initiative was rolled, the barman and the bouncer haven't moved,
  and the chronicle has no new entry

#### Scenario: Not through a wall

- **WHEN** the player tries to move a party fighter to a cell no path reaches
- **THEN** the move is refused and nobody moves

### Requirement: What peace offers

In peace a party fighter who is up SHALL be offered: moving; talking to a preset with a `greeting` who is up and at
striking or clinch distance; picking up an object as the rules allow it outside a turn; trying the lock of, looting
and putting into a container within reach (`unlock`, `loot`, `put_in`); and the limited recovery actions the world
map's `use` offers, played through the rules on the place's state, charges spent, with no turn ended. No opponent
action SHALL be offered except through picking a fight.

#### Scenario: A kit at the bar

- **WHEN** in peace Zoie Ross holds a first aid kit and Aida Grassi, next to her, has a knockdown
- **THEN** Zoie can use the kit on Aida, Aida has no knockdown, and no initiative is rolled

#### Scenario: No jab in peace

- **WHEN** in peace the player opens a party fighter's actions
- **THEN** no opponent action is listed

#### Scenario: The till behind the bar

- **WHEN** in peace Aida Grassi stands next to the tavern's till, which is locked, and opens her actions
- **THEN** `unlock` is offered, and after it succeeds `loot` is offered on the till's money

### Requirement: Talking

Talking to a preset SHALL show their `greeting`'s text and its choices (none: just "end"). A choice's `then` SHALL be
`end` (the talk closes), `leave` (the party leaves the place) or `fight` (a fight starts, the greeted preset counting
as aggressive for it, with no opening blow). Each talk SHALL write one `talk` entry to the chronicle naming the fighter,
the preset and the choice taken.

#### Scenario: A word with the barman

- **WHEN** Aida Grassi, next to the barman, talks to him and takes the choice "Just a beer" (`then: end`)
- **THEN** the talk shows his greeting, closes, the place is still in peace, and the chronicle has a `talk` entry for
  Aida, the barman and that choice

#### Scenario: Words turn to blows

- **WHEN** Aida talks to the bouncer and takes a choice with `then: fight`
- **THEN** initiative is rolled for everyone present and the fight starts with the bouncer aggressive

### Requirement: Picking a fight

`P` on a party fighter who is up SHALL open the actions a turn would offer them. Playing an opponent action from it
SHALL start the fight: a `brawl` entry (`how: attack`), initiative rolled for everyone present, then the action played
first as the opening blow, outside the initiative order, with its usual effects (`provoked_by` included); turns then
follow the initiative order from its top.

#### Scenario: A punch at the bar

- **WHEN** in peace Aida Grassi, next to the bouncer, picks a fight and jabs him with `{"attack": 9}`
- **THEN** the jab resolves first, the bouncer's `provoked_by` holds Aida, initiative is rolled, and the chronicle's
  last entry is a `brawl` by Aida

### Requirement: Trigger zones

A party fighter's peace move that ends inside one of the scenario's `triggers` zones SHALL start the fight (a `brawl`
entry with `how: trigger`, initiative rolled, no opening blow), and the narrator SHALL say the trigger's `text` when it
has one.

#### Scenario: Behind the counter

- **WHEN** the tavern's scenario has a trigger zone behind the counter with the text "That's staff only." and Aida is
  moved into it
- **THEN** the fight starts and the log says "That's staff only."

### Requirement: The fight in a peaceful place

A peaceful place's fight SHALL ignore the scenario's objectives and end in one of two ways, checked after every turn:
lost, when no party fighter is up (down, out cold, fled or dead); calm, when no fighter of another side who is up and
present has the attitude aggressive or defensive. At the calm the place SHALL go back to peace with everything as the
fight left it (party fighters who fled back on the exit cell they fled from), and a `calm` entry SHALL be written. A
lost fight SHALL end the visit as a place's loss does (a `place_result`).

#### Scenario: The bouncer goes down

- **WHEN** in the tavern's fight the bouncer goes down and the barman, passive, is still up
- **THEN** the place calms down, the screen is in peace again, the bouncer lies where he fell, and the chronicle has a
  `calm` entry

#### Scenario: Thrown out

- **WHEN** both party fighters go down in the tavern's fight
- **THEN** the visit ends with a lost `place_result` and the party is back on the town map, settled as after any place

### Requirement: Leaving a peaceful place

In peace, when a party fighter stands on an exit cell of the place's map, `L` SHALL take the whole living party back to
the overworld map, where it entered from, settled as after a place, with a `leave_place` entry. A peaceful place SHALL
never be done.

#### Scenario: Out the door

- **WHEN** Aida stands on the tavern's exit cell in peace and the player presses `L`
- **THEN** the party is back at its cell on the town map, the chronicle's last entry is `leave_place`, and entering the
  tavern again is legal

#### Scenario: Not while fighting

- **WHEN** a fight is on in the tavern
- **THEN** `L` does nothing

### Requirement: The place remembers

At every `calm`, `leave_place` and lost `place_result` of a peaceful place, the chronicle SHALL keep the place's facts:
`dead` (presets dead), `gone` (presets who fled), `hostile` (presets alive whose `provoked_by` holds a party fighter;
once hostile, always hostile) and `ground` (the ground pool as it is). On a later visit the place SHALL be set up from
its scenario, then: dead and gone presets not placed; hostile presets with the attitude aggressive; the ground replaced
by the saved one. A visit with a hostile preset present SHALL start in a fight at once (a `brawl` entry with
`how: grudge`, initiative rolled on arrival). NPCs' cells and HP SHALL not be remembered.

#### Scenario: The bouncer holds a grudge

- **WHEN** Aida jabbed the bouncer, the fight calmed with him down but alive, the party left and later enters the tavern
  again
- **THEN** the bouncer stands on his preset cell at full HP, aggressive, and the visit starts in a fight

#### Scenario: The barman ran

- **WHEN** the barman fled out of the tavern during a fight and the party comes back
- **THEN** the barman is not there

#### Scenario: A bottle on the floor

- **WHEN** a bottle was dropped on the tavern's floor at 4,3 and the party left
- **THEN** on the next visit the bottle is at 4,3

### Requirement: Encounters stay fights

An encounter (`world-encounters`) SHALL be a straight fight even when its scenario has greetings or triggers.

#### Scenario: An ambush with a greeting

- **WHEN** an encounter's scenario has a preset with a `greeting`
- **THEN** the encounter starts with initiative rolled and no peace state

### Requirement: The narrator tells the visit

The chronicle's words SHALL tell a peaceful visit from its entries only: arriving, talking, picking up, a fight
breaking out (by attack, greeting or trigger), a grudge, the calm and leaving, with no digits and never "turn". Free
moves SHALL not be told.

#### Scenario: A night at the tavern

- **WHEN** the party enters the tavern, Aida talks to the barman, picks a fight with the bouncer, the place calms down
  and the party leaves
- **THEN** the narration is "The party walks into the Tavern.", "Aida Grassi talks to the barman.", "A fight breaks out
  in the Tavern.", "Things calm down in the Tavern." and "The party leaves the Tavern.", in that order

### Requirement: The place remembers its containers

A container in a peaceful place SHALL be remembered as part of the place's `ground`: its contents, its `lock` or its
absence and its `tried`, as they were at the last `calm`, `leave_place` or lost `place_result`.

#### Scenario: The till stays empty

- **WHEN** the party emptied the tavern's till and left, and comes back
- **THEN** the till is behind the bar with no contents and no lock

### Requirement: Trading in peace

In peace a party fighter who is up SHALL be able to trade (`B`) with one of their trade partners (`trade`), the panel
listing them when there are several. A settled trade SHALL be one entry of the place's fight log and one `trade`
chronicle entry; it SHALL not end a turn, roll anything or start a fight.

#### Scenario: A round at the bar

- **WHEN** in peace Aida buys a hip flask from the barman and closes the panel
- **THEN** she has the hip flask, no initiative is rolled, and the chronicle has a `trade` entry

### Requirement: The place remembers what its people carry

The place's facts SHALL keep `packs`: for each preset present and alive at `calm`, `leave_place` or a lost
`place_result`, its held object and its pack. On a later visit each remembered preset SHALL start with that held
object and pack instead of its starting ones. The load check SHALL drop the packs of presets the scenario no longer
has.

#### Scenario: Sold out

- **WHEN** Aida bought the barman's only painkillers, the party left and comes back
- **THEN** the barman has no painkillers and has the money Aida paid

### Requirement: Talking to an NPC

In peace, an NPC with a `dialogue` SHALL be talked to like a preset with a greeting (up, at striking or clinch
distance), and the talk SHALL open its dialogue instead of a greeting. An NPC without a dialogue SHALL not be offered
to talk. Each choice taken SHALL write one `talk` entry.

#### Scenario: Two choices, two entries

- **WHEN** Aida Grassi talks to Vince, takes "Seen anything odd?" (it goes to a node), then "Thanks." (it ends)
- **THEN** the chronicle has two `talk` entries, one per choice

