## ADDED Requirements

### Requirement: Stackable objects

An object tagged `stackable` SHALL accept `count` (at least 1, default 1) and `bundle` (at least 1, default 1); either
on an object without the tag SHALL be refused. Two records SHALL be the same stack when both are stackable and they
are equal once `count` and `at` are set aside. A record added to the ground on a cell, to a pack or to a container's
contents that already holds the same stack SHALL merge into it (counts added) instead of adding an entry. A pick-up of
a stack into the hand SHALL take all of it; into the pack, the largest count that fits, leaving the rest where it was
with its count lowered. The events of a pick-up SHALL say how many were taken.

#### Scenario: Two piles become one

- **WHEN** money with `"count": 12` lies at 4,4 and a fighter dies at 4,4 with money `"count": 30` in the pack
- **THEN** the ground at 4,4 has one money entry with `"count": 42`

#### Scenario: Not stackable

- **WHEN** an object without the tag `stackable` has `"count": 3`
- **THEN** it is rejected, saying `count` needs the tag stackable

#### Scenario: Stashed into a purse

- **WHEN** A's pack holds money `"count": 10` and A stashes money `"count": 5` from the ground
- **THEN** A's pack has one money entry with `"count": 15`

#### Scenario: Only what fits

- **WHEN** A's pack has room for 2 and a stack of 50 bolts (weight 1, bundle 10, so 5) lies within reach, and A stashes
  it
- **THEN** A's pack has 20 bolts, and 30 bolts are still on the ground

### Requirement: Containers

An object tagged `container` SHALL have `contents` (a list of object records, possibly empty), and an object with
`contents` SHALL carry the tag; a container SHALL not be `breakable` or `throwable` nor have a `use` or a `wear`. A
container SHALL lie in the ground pool like any object and SHALL never be picked up, stashed or thrown ("the till
stays where it is"). A command SHALL name a container's content by its index (`content`).

#### Scenario: A till

- **WHEN** an object is `{"name": "till", "tags": ["bulky", "container"], "contents": [{"name": "money", "tags":
  ["light", "stackable", "money"], "count": 80, "bundle": 100}]}`
- **THEN** it is accepted

#### Scenario: Not to be carried off

- **WHEN** A next to a till picks it up
- **THEN** it is refused ("the till stays where it is")

### Requirement: Locks

A container SHALL accept `lock` (`{stat, dc}`, the stat a stat or `A|B`) and `tried` (fighter ids). An `unlock` step
SHALL take a container within reach that has a `lock`: the actor rolls `lock_check` (d10 + the stat, the higher of
`A|B`); meeting the `dc` SHALL remove the `lock` from the container for good and report `Unlocked`; missing it SHALL
add the actor's id to `tried` and report `LockHeld`. The step SHALL be refused on a container with no lock ("the
locker isn't locked") and for a fighter in its `tried` ("Aida Grassi can't open this lock").

#### Scenario: Forced open

- **WHEN** A (TEC 5, STR 7) tries a locker with `"lock": {"stat": "TEC|STR", "dc": 9}` with `{"lock_check": 3}`
- **THEN** the locker has no `lock`, and the outcome has `Unlocked`

#### Scenario: It holds

- **WHEN** A (TEC 5, STR 4) tries the same locker with `{"lock_check": 2}`
- **THEN** the locker keeps its lock, its `tried` holds A, the outcome has `LockHeld`, and A trying again is refused
  with "A can't open this lock"

#### Scenario: Someone else tries

- **WHEN** A failed the locker and B (STR 8) tries it with `{"lock_check": 1}`
- **THEN** the locker has no `lock`

### Requirement: Looting and putting in

A `loot` step SHALL move the content the command names from a container within reach with no `lock` into the actor's
pack (as much of a stack as fits, merging a stack) and report `Looted`; it SHALL be refused on a locked container
("the locker is locked"), on an index that isn't one of its contents ("no such thing in the locker"), and when nothing
of it fits ("no room for ..."). A `put_in` step SHALL move the held object into the contents of a container within
reach with no `lock` (merging a stack) and report `PutIn`; containers have no capacity.

#### Scenario: Emptying the till

- **WHEN** A next to an open till holding money `"count": 80` loots content 0
- **THEN** A's pack has money `"count": 80` and the till's contents are empty

#### Scenario: Locked

- **WHEN** A loots a locker that has a `lock`
- **THEN** it is refused ("the locker is locked")

#### Scenario: Stash the bat

- **WHEN** A holding a baseball bat puts it into an open locker
- **THEN** A holds nothing and the locker's contents end with the baseball bat

### Requirement: Common containers and their actions

The common objects of `base` SHALL include `money`, `till` (a bulky container with `"lock": {"stat": "TEC|STR", "dc":
7}`) and `locker` (a bulky container with `"lock": {"stat": "TEC|STR", "dc": 9}`), both with empty contents. The
common actions SHALL include `unlock` ("try the lock"), `loot` ("take from it") and `put_in` ("put it in", holding
something), each a self action of cost 1 for humanoids, not in a clinch, needing a container within reach. The AI
SHALL give these actions and picking up money no value.

#### Scenario: The AI leaves the till alone

- **WHEN** an AI fighter in a fight stands next to an open till with money in it and money lies on its cell
- **THEN** its suggestions value neither `loot` nor picking up the money
