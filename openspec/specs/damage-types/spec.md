# damage-types Specification

## Purpose
TBD - created by archiving change damage-types. Update Purpose after archive.
## Requirements
### Requirement: Damage types

The system SHALL know the damage types `blunt`, `slashing`, `piercing`, `fire`, `poison`, `bleed` and `acid`, in the
single table `vocab.DAMAGE_TYPES`, with `blunt`, `slashing` and `piercing` physical. A type outside the table SHALL be
rejected wherever data names one.

#### Scenario: An unknown type

- **WHEN** a damage step has `"type": "sonic"`
- **THEN** it is rejected, naming the accepted types

#### Scenario: Acid is a type

- **WHEN** a damage step has `"type": "acid"` and hits a fighter with `"immune": ["acid"]`
- **THEN** the action validates and the fighter takes no damage and no `Damaged` is emitted

#### Scenario: Acid is not physical

- **WHEN** a fighter is shoved onto a soft cell whose `shoved` effect deals `"damage": "1d4", "damage_type": "acid"`
- **THEN** the acid part is not softened

### Requirement: Damage in several parts

A `damage` step SHALL accept `type` and `also`, a list of `{dice, type}` extra parts. The first part SHALL take the
stat bonus, the crit, the minimum of 1 and the charge as before; each extra part SHALL be its dice alone. The parts
SHALL be dealt together as one `Damaged` whose `amount` is their sum and whose `parts` gives each type's amount.

#### Scenario: A flaming sword

- **WHEN** a `{"step": "damage", "dice": "1d6", "stat": "STR", "type": "slashing", "also": [{"dice": "1d4", "type":
  "fire"}]}` step rolls 3 then 2 for an actor with STR 8, without a crit
- **THEN** one `Damaged` has amount 7 and parts slashing 5 and fire 2

#### Scenario: A crit favours the first part

- **WHEN** the same step crits with rolls 3 and 2
- **THEN** the parts are slashing 7 and fire 2

### Requirement: Every source of damage has a type

An object, a hold and a cell effect SHALL accept `damage_type` and `damage_also` beside their `damage`. With `held:
true`, the held object's type and extra parts SHALL replace the step's. A part with no type SHALL default: for a hit,
`piercing` with a ranged held object, `slashing` with a sharp or bleeding held object or when the action gives
`bleeding` on the hit, else `blunt`; for a hold or a cell effect, `blunt`. A fall SHALL be `blunt`. `bleeding` SHALL
deal `bleed`, `burning` `fire` and `poisoned` `poison`. A `self_damage` step and an object's `hurt` SHALL stay untyped
and SHALL ignore resistance and immunity.

#### Scenario: Untyped knife and punch

- **WHEN** an untyped kitchen knife and an untyped jab each hit
- **THEN** the knife's `Damaged` has a slashing part and the jab's a blunt one

#### Scenario: A pistol

- **WHEN** an untyped pistol hits
- **THEN** its `Damaged` has a piercing part

#### Scenario: A fire cell

- **WHEN** a fighter enters a cell whose effect has `"damage": "1d6", "damage_type": "fire"` and fails its check
- **THEN** the `Damaged` of cause "terrain" has a fire part

#### Scenario: A price is not damage

- **WHEN** an actor immune to `blunt` uses an action with `{"step": "self_damage", "hp": 2}`
- **THEN** the actor loses 2 HP

### Requirement: Defenses on sheets, creatures and gear

A sheet, a creature template and a `wear` SHALL accept `resistant`, a list of damage types, and `immune`, a list of
damage types and conditions. `down`, `wounded`, `pinned` and `compelled` SHALL be rejected in `immune`. A fighter's
defenses SHALL be the union of their sheet's, their worn pieces' and, for resistance, their `resist_*` conditions'.

#### Scenario: A condition is not a resistance

- **WHEN** a sheet has `"resistant": ["dazed"]`
- **THEN** it is rejected, naming the accepted types

#### Scenario: Immune to being pinned

- **WHEN** a creature template has `"immune": ["pinned"]`
- **THEN** it is rejected, naming `pinned`

### Requirement: Immunity to damage

A part of a type the target is immune to SHALL deal 0. A hit whose every part deals 0 SHALL emit no `Damaged`.

#### Scenario: Fire on the fireproof

- **WHEN** a target immune to `fire` takes slashing 5 and fire 2
- **THEN** one `Damaged` has amount 5 and parts slashing 5 only

### Requirement: Resistance halves

Each type's total the target is resistant to SHALL be halved, rounded down, and at least 1 when it was above 0. Being
resistant from several sources SHALL halve once. A type the target is both resistant and immune to SHALL deal 0.

#### Scenario: Halved and rounded down

- **WHEN** a target resistant to `slashing` takes slashing 5
- **THEN** it loses 2 HP

#### Scenario: A scratch still scratches

- **WHEN** a target resistant to `blunt` takes blunt 1
- **THEN** it loses 1 HP

#### Scenario: Resistance does not stack

- **WHEN** a target whose sheet and worn vest are both resistant to `piercing` takes piercing 8
- **THEN** it loses 4 HP

#### Scenario: Two parts of one type

- **WHEN** a target resistant to `fire` takes two fire parts of 1 and 2
- **THEN** it loses 1 HP (3 halved once)

### Requirement: Soft ground comes first and is physical

Soft ground SHALL reduce physical parts only, in order, before immunity and resistance.

#### Scenario: Thrown onto a mattress while burning hot

- **WHEN** a hit of slashing 5 and fire 2 lands on a target on a cell with `soft` 2
- **THEN** the parts dealt are slashing 3 and fire 2

### Requirement: Dice do not depend on defenses

Every part's dice SHALL be drawn whatever the target's defenses, in the source's own roll name (`damage`,
`hold_damage`, `cell_damage`), the first part first.

#### Scenario: Rolling against the immune

- **WHEN** a step with an extra fire part hits a target immune to `fire`, scripted `{"damage": [3, 2]}`
- **THEN** both values are drawn

### Requirement: Damage over time under resistance

An instance of a damage-over-time condition SHALL cost its 1 HP at the end of the bearer's turn only when its
remaining turns are even, if the bearer is resistant to its type. An instance of a type they are immune to SHALL cost
nothing. A kind that costs nothing this turn SHALL emit no `Damaged`, and timers SHALL tick as usual.

#### Scenario: An even timer

- **WHEN** a character resistant to `fire` with `burning: [4]` ends their turn
- **THEN** they lose 1 HP and have `burning: [3]`

#### Scenario: An odd timer

- **WHEN** a character resistant to `fire` with `burning: [3]` ends their turn
- **THEN** they lose no HP, no `Damaged` is emitted and they have `burning: [2]`

#### Scenario: Instances count apart

- **WHEN** a character resistant to `fire` with `burning: [2, 3]` ends their turn
- **THEN** they lose 1 HP

#### Scenario: Immunity gained after catching fire

- **WHEN** a character immune to `fire` through a piece put on after they caught fire ends their turn with `burning:
  [4]`
- **THEN** they lose no HP and have `burning: [3]`

### Requirement: Immunity to a condition

A condition a fighter is immune to, by name or through the damage type it deals, SHALL never be applied, from any
source: an action's steps, a held object's `inflicts`, a consumable's `gives`, a hold, a cell effect, a spread, a
submission's knockout. The refusal SHALL be reported as `Resisted`, naming the piece when it was a worn one. Immunity
SHALL be checked before the `wet` and `burning` cancel rule. Resistance to a damage type SHALL NOT stop its condition.

#### Scenario: Immune to a daze

- **WHEN** a target whose sheet has `"immune": ["dazed"]` is hit by a haymaker that dazes
- **THEN** they take the damage, are not dazed and the outcome has `Resisted` with no item

#### Scenario: Fire immunity stops burning

- **WHEN** a target immune to `fire` is hit by a molotov
- **THEN** they are not burning

#### Scenario: No spread to the fireproof

- **WHEN** a burning fighter is clinched with a partner immune to `fire`
- **THEN** the partner rolls no spread check and is not burning

#### Scenario: Resistance does not stop the burn

- **WHEN** a target resistant to `fire` is hit by a molotov
- **THEN** they are burning

#### Scenario: A choke on the unchokeable

- **WHEN** a submission's pass-out check fails against a target immune to `unconscious`
- **THEN** they are not unconscious and the outcome has `Resisted`

#### Scenario: Wet and fire-immune

- **WHEN** a wet target immune to `fire` is given `burning`
- **THEN** they are still wet and not burning

### Requirement: Conditions that grant resistance

The system SHALL have a condition `resist_<type>` for every damage type, lasting 3 of the owner's turns by default,
with no attack or defense modifier, that makes its bearer resistant to that type.

#### Scenario: A ward

- **WHEN** a character with `resist_fire` takes fire 4
- **THEN** they lose 2 HP

#### Scenario: It lapses

- **WHEN** a character given `resist_fire` for 1 turn ends that turn and then takes fire 4 on a later one
- **THEN** they lose 4 HP

#### Scenario: A new type brings its condition

- **WHEN** `CONDITIONS` is read
- **THEN** it has one `resist_<type>` entry per entry of `DAMAGE_TYPES`

### Requirement: Damage resistance in words

Resisted or nullified damage on a hit, a hold, a cell or a fall SHALL emit one `DamageResisted` per type, with the
amount prevented, whether it was an immunity, and the worn piece if that is the source; a tick SHALL emit none. The
beat SHALL say "the <word> does nothing to <name>" for an immunity and "<name> takes only part of the <word>" for a
resistance, with a word for every damage type, and SHALL contain no digits. An immunity on the sheet SHALL be told as
"<name> cannot be <condition>".

#### Scenario: Fire on the fireproof in words

- **WHEN** a hit's fire part is stopped by Bruno's immunity
- **THEN** the beat says "the fire does nothing to Bruno" and has no digit

#### Scenario: A vest in words

- **WHEN** Bruno's kevlar vest halves a bullet
- **THEN** the beat says Bruno takes only part of the piercing word, and has no digit

#### Scenario: Every type has a word

- **WHEN** the narrator's table is read
- **THEN** it has a word for every entry of `DAMAGE_TYPES`

### Requirement: The AI reckons with damage types

`Damage.expected()` SHALL give the distribution of the parts' sum after the target's immunity and resistance, and the
AI SHALL price a damage-over-time condition at half for a resistant bearer and nothing for an immune one.

#### Scenario: Halved expectation

- **WHEN** a 1d8 blunt step is weighed against a foe resistant to `blunt` and the same foe without
- **THEN** the expected damage is 2.125 against 4.5

#### Scenario: A pointless extra part

- **WHEN** a step of 1d6 slashing and 1d4 fire is weighed against a foe immune to `fire`
- **THEN** the expected damage is the 1d6's alone

#### Scenario: No poison on the immune

- **WHEN** an AI weighs a poisoned dagger against a foe whose sheet is immune to `poison`
- **THEN** the expected harm of a hit includes no poisoning

