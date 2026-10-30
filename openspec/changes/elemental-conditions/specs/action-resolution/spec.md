## MODIFIED Requirements

### Requirement: Condition modifiers

Each condition SHALL carry an attack modifier, a defense modifier and a default duration in the owner's turns, and MAY
carry a speed factor (`CONDITIONS` in `engine/vocab.py` and its speed-factor table). For example:
- dazed −2/−2 for 2 turns;
- pinned 0/−3 until removed;
- down 0/−10 until removed;
- bolstered +2/+1 for 2 turns;
- slowed 0/0, speed ×0.5, for 2 turns;
- rooted 0/0, speed ×0, for 1 turn;
- hastened 0/0, speed ×1.5, for 2 turns;
- burning 0/0 for 4 turns, poisoned 0/0 for 5 turns and wet 0/0 for 3 turns (see "Stacking conditions", "Wet and
  burning cancel each other" and "Slippery").

The modifiers of every condition on a character SHALL add up, and their speed factors SHALL multiply (see grid-movement,
"Speed"). `cornered` SHALL lower defense by 2 only against a defense that uses AGI. Each knockdown SHALL be a permanent
−1 to attack and defense, and 0 stamina SHALL be −2 to both.

#### Scenario: Cornered only against AGI defense

- **WHEN** a cornered defender defends with `STR`
- **THEN** cornered changes nothing
- **WHEN** they defend with `STR|AGI`
- **THEN** their defense is 2 lower

#### Scenario: Out of stamina

- **WHEN** a character has 0 stamina
- **THEN** their attack and defense are both 2 lower

#### Scenario: A leg kick slows

- **WHEN** `leg_kick` hits B
- **THEN** B is slowed for 2 turns, and the narrator line says B is slowed

#### Scenario: A sprint hastens

- **WHEN** A uses `sprint`
- **THEN** A is hastened for 2 turns

### Requirement: Conditions from an action

The system SHALL apply each `condition` step of a list that applies (`on_hit`, `on_crit` on a crit, `on_miss` on a
miss) to the defender, or to the actor when it has `"on": "self"`. A step SHALL be skipped when the roll's margin is
below its `min_margin`. Its `turns` SHALL override the default duration of timed conditions and be ignored by
conditions that last until removed. The `condition` steps on one side SHALL be applied together, so a condition listed
twice keeps the longest timer and each `bleeding`, `burning` or `poisoned` step is its own instance.

#### Scenario: min_margin

- **WHEN** an action has `on_hit: [{"step": "condition", "cond": "dazed", "min_margin": 3}]` and hits with margin 2
- **THEN** the defender is not dazed

#### Scenario: turns override

- **WHEN** an action has `on_hit: [{"step": "condition", "cond": "rattled", "turns": 2}]` and hits
- **THEN** the defender is rattled for 2 of their own turns

#### Scenario: Two burns in one hit

- **WHEN** an action has two `burning` steps in `on_hit` and hits
- **THEN** the defender has two burning instances of 4 turns each

#### Scenario: The price of a miss

- **WHEN** the haymaker (`on_miss: [{"step": "condition", "on": "self", "cond": "off_balance"}]`) misses
- **THEN** the actor is off balance and the defender is unchanged

## ADDED Requirements

### Requirement: Stacking conditions

The system SHALL treat `bleeding`, `burning` and `poisoned` (`vocab.STACKING`) alike: each application SHALL be a
separate instance with its own timer (the table's default, or the step's `turns`), stored as a list of remaining turns.
At the end of the bearer's own turn, kind after kind in that order, they SHALL lose 1 HP per instance through a
`Damaged` whose `cause` is the condition's name, which can down or kill them (a fighter who died of one kind takes none
of the next), and each instance's timer SHALL then tick, except the instances gained during that same turn. A skipped
turn (`upkeep`) SHALL tick them too. `burning` and `poisoned` SHALL have no attack or defense modifier and no other
effect of their own beyond what the requirements below say; `remove` SHALL take all instances of a kind off.

#### Scenario: Two burning instances

- **WHEN** a character with `burning: [2, 4]` ends their turn
- **THEN** they lose 2 HP (a `Damaged` with amount 2 and cause "burning") and have `burning: [1, 3]`

#### Scenario: Poison is bleeding under its own name

- **WHEN** a character with `poisoned: [5]` ends their turn
- **THEN** they lose 1 HP (cause "poisoned") and have `poisoned: [4]`

#### Scenario: Fire and a cut

- **WHEN** a character with one burning and one bleeding instance ends their turn
- **THEN** a `Damaged` of cause "bleeding" and one of cause "burning" are emitted, in the order of `STACKING`
  (bleeding, burning, poisoned), 1 HP each

#### Scenario: A fresh burn does not tick

- **WHEN** a character sets themselves alight during their own turn (`burning` gained, default 4 turns)
- **THEN** after that turn they have `burning: [4]` and have lost 1 HP; it ticks to 3 at the end of their next turn

#### Scenario: A downed fighter still burns

- **WHEN** `upkeep()` runs for a downed character with two burning instances
- **THEN** the events are `Skipped` (why "is down") and `Damaged` (amount 2, cause "burning")

### Requirement: Wet and burning cancel each other

The system SHALL make `wet` and `burning` cancel each other in `R.apply()`, the one place every source of a condition
goes through (an action's `condition` steps, a held object's `inflicts`, a hold's conditions, a cell effect, a spread, a
fall). Giving `wet` to a burning character SHALL remove every burning instance and store `wet`. Giving `burning` to a
wet character SHALL remove `wet` and store no burning. Each removal SHALL emit a `ConditionRemoved` with cause
"cancel". A condition that was not stored SHALL NOT be reported as applied (no `ConditionApplied`, not in a cell effect's
`conditions`, not in the conditions that are fresh). Inside one batch of conditions the non-stacking ones SHALL apply
first and the stacking ones after, so a batch of `wet` and `burning` leaves neither.

#### Scenario: Doused

- **WHEN** a thrown `water bucket` (`inflicts: ["wet"]`) hits A, who has `burning: [3, 1]`
- **THEN** A has no burning and `wet: 3`, and the events include a `ConditionRemoved` of burning with cause "cancel"
  and a `ConditionApplied` of wet

#### Scenario: Dried instead

- **WHEN** B, with `wet: 2`, is shoved onto the Pit's brazier (shoved: 1d6 damage and `burning`) and the damage die is 3
- **THEN** B loses 3 HP, has no burning and no wet, and the events have a `ConditionRemoved` of wet with cause "cancel"
  and no `ConditionApplied` of burning

#### Scenario: A puddle puts the fire out

- **WHEN** a burning A with `burning: [2]` walks onto a cell whose enter effect gives `wet`
- **THEN** A has `wet: 3` and no burning

#### Scenario: Both in one batch

- **WHEN** an action gives the defender `wet` and `burning` in one batch
- **THEN** the defender has neither

### Requirement: Burning spreads in a clinch

The system SHALL, at the end of the turn of a burning character, after the burning damage and before the timers tick,
roll the named roll `spread` for each of their clinch partners in `clinch_partners()` order (partners who are dead or not
in the scene are skipped): d10 plus the partner's AGI against `SPREAD_DC` (9). A total below 9 SHALL give the partner
`burning` through `R.apply()` (4 turns), reported as a `ConditionApplied` with cause "spread" and `by` the burning
character; every roll SHALL be reported as a `Checked` with check "spread". With no clinch partner nothing SHALL be
rolled. A skipped turn SHALL spread too.

#### Scenario: The partner is caught

- **WHEN** A, burning, ends their turn clinched with B (AGI 5) and the `spread` die is 3
- **THEN** the total is 8, B has `burning: [4]`, and a `ConditionApplied` of burning on B has cause "spread" and `by` A

#### Scenario: The partner jumps clear

- **WHEN** the same with the `spread` die at 4
- **THEN** the total is 9, B does not burn, and the `Checked` shows needed 9 and passed

#### Scenario: Not in a clinch

- **WHEN** A, burning, ends their turn standing next to B with no clinch
- **THEN** no `spread` roll is drawn

#### Scenario: A wet partner

- **WHEN** A is burning, clinched with B who has `wet: 2`, and B's `spread` total is 8
- **THEN** B loses wet and does not burn

### Requirement: Slippery

The system SHALL make a wet fighter slippery. Against an action whose `on_hit` or `on_crit` puts the defender prone or
pushes them, the wet defender's defense roll SHALL have a part "slippery" of -1; against an action that clinches or pins
them, a part "slippery" of +1; an action that does both SHALL add no part. The AGI check of a cell effect (`cell_check`)
and of a fall (`fall_check`) of a wet fighter SHALL carry a part "wet" of -1. A dry fighter SHALL have none of these.

#### Scenario: A trip on a wet floor

- **WHEN** B, wet, defends with AGI 5 against `trip`
- **THEN** B's defense roll has the part ["slippery", -1] and totals die + 4

#### Scenario: Hard to hold

- **WHEN** B, wet, defends against `grab` (which clinches)
- **THEN** B's defense has the part ["slippery", 1]

#### Scenario: The tackle nets out

- **WHEN** B, wet, defends against `tackle` (clinch and prone)
- **THEN** B's defense has no slippery part

#### Scenario: A wet fall

- **WHEN** a wet fighter with AGI 5 falls and the `fall_check` die is 2
- **THEN** the check's parts include ["wet", -1] and its total is 6

### Requirement: Putting out the flames

The system SHALL offer two common actions against burning. `put_out` ("stop, drop and roll", recovery, a self action
costing 2 stamina, allowed while prone) SHALL require the actor to be burning and not clinched, remove every burning
instance (a `ConditionRemoved`) and make the actor prone. `smother` ("beat out the flames", recovery, an opponent
action at striking or clinch range costing 2 stamina, humanoids only) SHALL require the target to be burning, with no
roll, and remove every burning instance from the target. Neither SHALL be legal against anyone not burning.

#### Scenario: Stop, drop and roll

- **WHEN** A, with `burning: [3, 2]` and 6 stamina, uses `put_out`
- **THEN** A has no burning, is prone, has 4 stamina left, and the events include `ConditionRemoved` of burning

#### Scenario: Not while held

- **WHEN** A is burning and clinched with B
- **THEN** `why_not()` refuses `put_out`

#### Scenario: A friend beats it out

- **WHEN** C stands beside the burning A and uses `smother` on A
- **THEN** A has no burning and is not prone, and C is unchanged

#### Scenario: Nothing to put out

- **WHEN** A is not burning
- **THEN** `put_out` and `smother` against A are refused
