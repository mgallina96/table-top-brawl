# inventory Specification

## Purpose
TBD - created by archiving change character-inventory. Update Purpose after archive.
## Requirements
### Requirement: The pack

A fighter's status SHALL have a `pack`: a list of whole object records carried but not held, in the order they went
in, empty when a sheet's starting status has none. A command SHALL name a pack item by its index in the actor's pack
(`item`). Moving an object between the ground, the hand and the pack SHALL copy the whole record (its `uses` left
included) without `at`.

#### Scenario: A sheet starts with supplies

- **WHEN** a sheet's starting status holds a baseball bat and has `"pack": [{"name": "bandage", ...}]`
- **THEN** the fighter joins the fight holding the bat with the bandage in the pack

#### Scenario: An old sheet

- **WHEN** a sheet's starting status has no `pack`
- **THEN** the fighter joins with an empty pack

### Requirement: Weight and capacity

An object's weight SHALL be its `weight` when set, else 1 when tagged `light`, 8 when tagged `heavy`, else 1 + its
STR requirement and at least 2. A fighter's capacity SHALL be 2 × STR + 2 (the STR with the worn gear's bonuses), and
the pack's load the sum of the weights of its items and of the equipment the fighter wears (equipment, Worn gear);
the held object SHALL not count. An object tagged `bulky` SHALL never go into a pack. Putting an object in
the pack SHALL be refused when it is bulky ("chair is too bulky to stow") or when it would take the load past the
capacity ("no room for baseball bat (5): pack 7/10"). A sheet whose starting pack and worn gear together are over
capacity or whose pack holds a bulky object SHALL be a lint error.

#### Scenario: Derived weights

- **WHEN** the weights of a pocket knife (light), a dumbbell (heavy), a baseball bat (STR 4), a katana (TEC 6 only)
  and an object with `"weight": 3` are asked
- **THEN** they are 1, 8, 5, 2 and 3

#### Scenario: Room for one more

- **WHEN** a fighter with STR 4 (capacity 10) has a pack of weight 7 and stows a kitchen knife (2), then tries to stow
  a pocket knife (1) and a baseball bat (5)
- **THEN** the kitchen knife and the pocket knife go in (10/10) and the bat is refused ("no room for baseball bat
  (5): pack 10/10")

#### Scenario: Too bulky

- **WHEN** a fighter with STR 9 holding a chair stows it
- **THEN** it is refused ("chair is too bulky to stow")

#### Scenario: An overloaded sheet

- **WHEN** a sheet with STR 2 (capacity 6) starts with a dumbbell in its pack
- **THEN** the sheet lint has an error naming the pack's load 8 of 6

#### Scenario: The jacket weighs too

- **WHEN** a fighter with STR 4 (capacity 10) wears a leather jacket (3), has a pack of weight 6 and stows a kitchen
  knife (2)
- **THEN** it is refused ("no room for kitchen knife (2): pack 9/10")

### Requirement: Drawing and stowing

A `stow` step SHALL put the held object into the pack and empty the hand. A `draw` step SHALL take pack item `item`
into the hand and, when the actor holds something, put that into the pack in the same step; it SHALL be refused when
the held object can't go into the pack with the drawn item out of it, or when `item` is not an index of the pack
("no such item in the pack"). The common actions SHALL include `stow` ("put it away": self, cost 1, humanoids holding
something) and `draw` ("draw from the pack": self, cost 1, humanoids with something in the pack), both usable in a
clinch and neither when prone. Throwing and shooting SHALL use only the held object.

#### Scenario: Swapping weapons

- **WHEN** A holds a baseball bat (5) with a pack of a kitchen knife (2), capacity 10, and draws item 0
- **THEN** A holds the kitchen knife, the pack is the bat, and the outcome has `ItemDrawn` with `stowed` "baseball bat"

#### Scenario: No room to swap

- **WHEN** A holds a baseball bat (5) with a pack of a hip flask (1) and a big bag of weight 4, capacity 8, and draws
  the flask
- **THEN** it is refused: the bat doesn't fit with the pack at 4 of 8 plus 5

#### Scenario: Draw with an empty hand

- **WHEN** A holds nothing and draws item 1 of a pack of a bandage and a pocket knife
- **THEN** A holds the pocket knife and the pack is the bandage

### Requirement: Stashing

The common actions SHALL include `stash` ("grab and stash": self, cost 1, humanoids, not in a clinch), a pick-up with
`into: "pack"`: the object the command names goes into the actor's pack whatever they hold, with the pick-up's reach
and `requires` rules and the pack's fit rule, and leaves the ground when it was named by its ground index.

#### Scenario: Loot with a weapon in hand

- **WHEN** A holds a baseball bat and a bandage lies on A's cell, and A stashes it
- **THEN** A still holds the bat, the bandage is in the pack and no longer on the ground

#### Scenario: Can't stash a chair

- **WHEN** A stashes a chair from the ground
- **THEN** it is refused ("chair is too bulky to stow")

### Requirement: Consumables from the pack

A `use_held` step with `from: "pack"` SHALL use pack item `item` as a held consumable is used, spending its use in
the pack; an item used up SHALL leave the pack. It SHALL be refused when that item has no `use` ("nothing to use in the
pack"). The common actions SHALL include `use_packed` ("use from the pack": self, cost 2) and `use_packed_on` ("use it
on them, from the pack": an opponent action at striking or clinch distance, automatic, cost 3), both for humanoids
with something consumable in the pack, the held object untouched.

#### Scenario: A bandage from the belt

- **WHEN** A holds a baseball bat, is bleeding, has a bandage with 2 uses as pack item 0, and uses it from the pack
- **THEN** A is not bleeding, still holds the bat, the pack's bandage has `"uses": 1`, and A paid 2 stamina

#### Scenario: Not a consumable

- **WHEN** A uses pack item 0, a kitchen knife, with `use_packed`
- **THEN** it is refused ("nothing to use in the pack")

### Requirement: The pack when down and dead

Going down, passing out or going prone SHALL drop only the held object. When a fighter dies, after the held object,
every pack item SHALL drop on their cell and the pack SHALL be empty, reported by one `PackDropped` naming the items.
A fighter who flees SHALL keep the pack.

#### Scenario: Knocked down

- **WHEN** A holding a bat with a bandage in the pack goes down
- **THEN** the bat is on the ground and the bandage is still in A's pack

#### Scenario: Killed

- **WHEN** A at 4,4 holding a bat with a bandage and a kitchen knife in the pack dies
- **THEN** the ground has the bat, the bandage and the kitchen knife at 4,4, A's pack is empty, and the outcome has
  `PackDropped` with the bandage and the kitchen knife

### Requirement: A stack in the pack

A stackable object's weight SHALL be its weight (as given or derived) times `ceil(count / bundle)`. A pack's fit rule
SHALL use that weight, and a stack that doesn't fit whole SHALL go in as the largest count that fits when it is
picked up, stashed or looted (stowing and drawing move a whole object). A starting pack's equal stacks SHALL be merged
when the fighter joins.

#### Scenario: Light money

- **WHEN** the weights of money with counts 1, 100 and 101 (weight 1, bundle 100) are asked
- **THEN** they are 1, 1 and 2

#### Scenario: A purse in two pockets

- **WHEN** a sheet's starting pack holds money `"count": 20` twice
- **THEN** the fighter joins with one money entry of `"count": 40`

### Requirement: The dead drop their money

When a fighter dies, their pack's stacks SHALL drop as the rest of the pack does and merge with the same stacks on
their cell. A fighter who goes down, passes out or goes prone SHALL keep their money.

#### Scenario: Down, not dead

- **WHEN** A with money `"count": 15` in the pack goes down
- **THEN** A's pack still has the money and the ground has none

