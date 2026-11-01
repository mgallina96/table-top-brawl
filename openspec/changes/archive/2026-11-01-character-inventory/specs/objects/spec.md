## MODIFIED Requirements

### Requirement: Object record

An object SHALL be `{name, tags}` plus the optional `requires` (stats needed to pick it up, 1–10 each), `damage` (dice
from d4 to d12), `damage_stat` (a stat or "A|B"), `bleeds` (true/false), `inflicts` (a list of conditions a hit gives, each a name or
`{cond, min_margin, turns}`), `range_mod` (a to-hit modifier per distance,
−10 to +3), `use` (what using it does, at least one of: `heal` dice; `stamina` a non-zero number, negative taking
stamina; `remove` a list of conditions; `gives` a list of conditions, each a name or `{cond, turns, check}`; `hurt`
the HP it costs, a number of at least 1 or `{hp, check}`; a `check` is `{stat, dc}`) and `uses` (how many times it can
be used, at least 1, absent meaning 1) and `weight` (at least 1; absent, it is derived: inventory, Weight and
capacity). An object with `use` SHALL carry the tag `consumable`, and the tag
`consumable` or a `uses` SHALL need a `use`. The same record SHALL be used on the ground, in a character's hands and in common templates, and copying an
object SHALL copy the whole record, its `uses` left included.

#### Scenario: A torch

- **WHEN** an object is `{"name": "torch", "tags": ["light", "swingable"], "damage": "1d4", "inflicts":
  [{"cond": "burning", "min_margin": 2}]}`
- **THEN** it is accepted

#### Scenario: Invalid object

- **WHEN** an object has `damage: "1d7"`
- **THEN** it is rejected ("damage must look like 1d8 ...")

#### Scenario: A bandage

- **WHEN** an object is `{"name": "bandage", "tags": ["light", "consumable"], "uses": 2, "use": {"remove":
  ["bleeding"]}}`
- **THEN** it is accepted

#### Scenario: Good and bad together

- **WHEN** an object is `{"name": "moonshine", "tags": ["consumable"], "use": {"stamina": 6, "gives": [{"cond":
  "poisoned", "check": {"stat": "END", "dc": 9}}]}}`, and another is `{"name": "bitter tea", "tags": ["consumable"],
  "use": {"stamina": -2, "remove": ["poisoned"]}}`
- **THEN** both are accepted

#### Scenario: A use without the tag

- **WHEN** an object is `{"name": "pills", "tags": ["light"], "use": {"heal": "2d4"}}`
- **THEN** it is rejected, saying a `use` needs the tag `consumable`

#### Scenario: An empty use

- **WHEN** an object is `{"name": "pills", "tags": ["consumable"], "use": {}}`, and another has `"use": {"stamina": 0}`
- **THEN** both are rejected, the first saying a `use` needs at least one of heal, stamina, remove, gives or hurt

#### Scenario: A heavy sack

- **WHEN** an object is `{"name": "sack of coins", "tags": ["throwable"], "weight": 6}`, and another has `"weight": 0`
- **THEN** the first is accepted and the second rejected

### Requirement: Picking up

A pick-up action SHALL take an object: it is held by the actor (a copy), and if the command names it by its index in
the ground (not a new object, not just the same name) it SHALL be removed from the ground. A ground entry SHALL be on
the actor's cell or next to it after the turn's move, or the pick-up SHALL be refused ("bottle is out of reach"). A
new scene object SHALL leave the ground alone. Every stat in the object's `requires` SHALL be met, or the pick-up
SHALL be refused, naming the missing stats. The common `pick_up` SHALL need empty hands and no clinch. A pick-up with
`into: "pack"` SHALL put the object into the actor's pack instead of the hand, whatever they hold, refused when it
doesn't fit (inventory, Weight and capacity).

#### Scenario: Too heavy

- **WHEN** a character with STR 3 tries to pick up a big stone requiring STR 5
- **THEN** it is refused ("can't handle big stone: needs STR 5 (has 3)")

#### Scenario: Equal objects stay separate

- **WHEN** two stones are on the ground and the one of index 1 is picked up
- **THEN** the stone of index 0 is still on the ground

#### Scenario: Walk to the bottle

- **WHEN** a bottle lies 3 cells away and the actor moves next to it and picks it up
- **THEN** they hold the bottle

#### Scenario: Into the pack

- **WHEN** A holding a bat picks up a stone by its ground index with `into: "pack"`
- **THEN** A holds the bat, the stone is in A's pack, and the ground has no stone

## ADDED Requirements

### Requirement: Bulky common objects

The common objects `chair`, `bar stool`, `water bucket`, `big stone`, `pool cue` and `basketball` SHALL carry the tag
`bulky`.

#### Scenario: A bulky chair

- **WHEN** the common chair is spawned
- **THEN** its tags include `bulky`
