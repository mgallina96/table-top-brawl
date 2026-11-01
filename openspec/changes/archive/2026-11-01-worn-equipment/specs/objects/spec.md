## MODIFIED Requirements

### Requirement: Object record

An object SHALL be `{name, tags}` plus the optional `requires` (stats needed to pick it up, 1–10 each), `damage` (dice
from d4 to d12), `damage_stat` (a stat or "A|B"), `bleeds` (true/false), `inflicts` (a list of conditions a hit gives, each a name or
`{cond, min_margin, turns}`), `range_mod` (a to-hit modifier per distance,
−10 to +3), `use` (what using it does, at least one of: `heal` dice; `stamina` a non-zero number, negative taking
stamina; `remove` a list of conditions; `gives` a list of conditions, each a name or `{cond, turns, check}`; `hurt`
the HP it costs, a number of at least 1 or `{hp, check}`; a `check` is `{stat, dc}`) and `uses` (how many times it can
be used, at least 1, absent meaning 1) and `weight` (at least 1; absent, it is derived: inventory, Weight and
capacity) and `wear` (what wearing it does: its `slot` and at least one effect, equipment, Equipment pieces). An
object with `use` SHALL carry the tag `consumable`, and the tag
`consumable` or a `uses` SHALL need a `use`. An object with `wear` SHALL carry the tag `equipment`, the tag
`equipment` SHALL need a `wear`, and an object SHALL not have both `use` and `wear`. The same record SHALL be used on
the ground, in a character's hands, in a pack, worn and in common templates, and copying an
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

#### Scenario: Worn and used

- **WHEN** an object tagged `equipment` and `consumable` has both a `wear` and a `use`
- **THEN** it is rejected, saying an object has a `use` or a `wear`, not both

## ADDED Requirements

### Requirement: Common equipment

The common objects SHALL include, each tagged `equipment`:
- `leather jacket` (body, weight 3): soak blunt 1 and sharp 1;
- `kevlar vest` (body, weight 5): soak shot 3 and sharp 1, AGI −1;
- `motorcycle helmet` (head, light, weight 2): soak blunt 2, resist dazed with an END check of dc 8;
- `gas mask` (head, light, weight 1): immune to poisoned and blinded, WIT −1;
- `work gloves` (hands, light, weight 1): attack +1 for grapples;
- `brass knuckles` (hands, light, weight 1): attack +1 for strikes;
- `steel-toe boots` (feet, weight 3): soak fall 2, resist slowed with a STR check of dc 7;
- `lucky charm` (accessory, light, weight 1): NRV +1.

#### Scenario: The common pieces

- **WHEN** the common objects are loaded
- **THEN** the eight pieces are there, each with its slot, and every one passes the object lint
