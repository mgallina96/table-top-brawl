# objects Specification

## Purpose

Things characters pick up, swing, throw, shoot and drop: the object record, the shared pool of objects on the ground,
how much damage a held object does, and the common object templates a scene can spawn.
## Requirements
### Requirement: Object record

An object SHALL be `{name, tags}` plus the optional `requires` (stats needed to pick it up, 1–10 each), `damage` (dice
from d4 to d12), `damage_stat` (a stat or "A|B"), `bleeds` (true/false), `inflicts` (a list of conditions a hit gives, each a name or
`{cond, min_margin, turns}`) and `range_mod` (a to-hit modifier per distance,
−10 to +3). The same record SHALL be used on the ground, in a character's hands and in common templates, and copying an
object SHALL copy the whole record.

#### Scenario: A torch

- **WHEN** an object is `{"name": "torch", "tags": ["light", "swingable"], "damage": "1d4", "inflicts":
  [{"cond": "burning", "min_margin": 2}]}`
- **THEN** it is accepted

#### Scenario: Invalid object

- **WHEN** an object has `damage: "1d7"`
- **THEN** it is rejected ("damage must look like 1d8 ...")

### Requirement: The ground pool

Objects on the ground SHALL be the fight state's `ground` (a tuple of entries in each state), saved as the `ground`
of the fight's `fight.state`, available to anyone, each entry lying on a cell (`at: [x, y]`). Whenever a character
loses a held object (knocked down, made prone, disarmed, knocked out, killed), it SHALL join the ground of the
resulting state on that character's cell. A broken object SHALL be destroyed instead. Entries loaded without `at`
SHALL be put on the free cells nearest the map's centre. Resetting the fight SHALL empty the ground. Objects SHALL
never block movement.

#### Scenario: Dropped on a knockdown

- **WHEN** a character at 4,4 holding a bottle goes down
- **THEN** the returned state's ground has the bottle at 4,4 and they hold nothing

#### Scenario: Each fight its own ground

- **WHEN** a bottle is dropped in a fight in `data/logs/a/` and a fight in `data/logs/b/` is opened
- **THEN** the ground of `data/logs/b/` has no bottle

### Requirement: Picking up

A pick-up action SHALL take an object: it is held by the actor (a copy), and if the command names it by its index in
the ground (not a new object, not just the same name) it SHALL be removed from the ground. A ground entry SHALL be on
the actor's cell or next to it after the turn's move, or the pick-up SHALL be refused ("bottle is out of reach"). A
new scene object SHALL leave the ground alone. Every stat in the object's `requires` SHALL be met, or the pick-up
SHALL be refused, naming the missing stats. The common `pick_up` SHALL need empty hands and no clinch.

#### Scenario: Too heavy

- **WHEN** a character with STR 3 tries to pick up a big stone requiring STR 5
- **THEN** it is refused ("can't handle big stone: needs STR 5 (has 3)")

#### Scenario: Equal objects stay separate

- **WHEN** two stones are on the ground and the one of index 1 is picked up
- **THEN** the stone of index 0 is still on the ground

#### Scenario: Walk to the bottle

- **WHEN** a bottle lies 3 cells away and the actor moves next to it and picks it up
- **THEN** they hold the bottle

### Requirement: Damage of a held object

An action whose `damage` step has `held: true` SHALL use the held object's dice instead of the step's own `dice`:

- the object's own `damage`; otherwise
- from its highest `requires` value: ≤1 1d4, ≤3 1d6, ≤5 1d8, more 1d10; otherwise
- from its tags: `heavy` 1d10, else 1d6.

The object's `damage_stat`, when set, SHALL replace the step's `stat`.

#### Scenario: From requirements

- **WHEN** a held chair requires STR 3 and has no damage
- **THEN** it hits for 1d6

### Requirement: Thrown objects

An action with a `throw_held` step (in `always`) SHALL throw the object: it leaves the hand whether the throw hits or misses, and
joins the pool on the target's cell. A throw SHALL reach at most 6 cells. A thrown object SHALL do one die step less
on the ladder d4, d6, d8, d10, d12 when it has its own damage. Without its own damage it SHALL do 1d4 / 1d6 / 1d8 by
requirement (≤1 / ≤5 / more), or 1d8 heavy / 1d6 otherwise.

#### Scenario: Thrown knife

- **WHEN** an object with damage 1d8 is thrown
- **THEN** it does 1d6

#### Scenario: Too far to throw

- **WHEN** a bottle is thrown at a target 7 cells away
- **THEN** it is refused ("too far to throw")

### Requirement: Breaking

An action with a `break_held` step SHALL destroy a held object tagged `breakable` on a hit, so it doesn't
join the pool.

#### Scenario: Bottle breaks

- **WHEN** a swung beer bottle hits
- **THEN** the bottle is gone

### Requirement: Heavy and sharp objects

A held object that is heavy (tagged `heavy` or requiring STR 5 or more) and isn't ranged SHALL daze the defender on a
hit with margin 3 or more. An object tagged `sharp`, or with `bleeds: true`, SHALL make the defender bleed on a hit. Each condition an object `inflicts` SHALL be given to the defender on a hit
(an entry's `min_margin` asks for a better roll, its `turns` overrides the duration), after the action's own
conditions and together with them.

#### Scenario: A torch needs a good hit

- **WHEN** a torch hits with margin 1, and another time with margin 2
- **THEN** the defender is not burning after the first and has one burning instance after the second

#### Scenario: A thrown bucket

- **WHEN** a `water bucket` (`inflicts: ["wet"]`) is thrown and hits
- **THEN** the defender is wet for 3 turns

#### Scenario: Heavy swing

- **WHEN** an iron bar requiring STR 5 hits with margin 3
- **THEN** the defender is dazed

### Requirement: Ranged objects

An object tagged `ranged` SHALL be fired with the common `shoot` action (TEC vs AGI, cost 1, from any distance,
unlimited ammunition). Its `range_mod` for the current distance SHALL be added to the attack and reported in the
outcome, the key `far` applying from 6 cells and taking precedence over `apart`. Ranged objects SHALL never daze.

#### Scenario: Bow in a clinch

- **WHEN** a bow with `range_mod: {"clinch": -5}` is shot in a clinch
- **THEN** the attack is 5 lower

#### Scenario: Far shot

- **WHEN** a sling with `range_mod: {"far": -2}` is shot at a target 7 cells away
- **THEN** the attack is 2 lower

### Requirement: Common object templates

Every `.json` file under `data/common/objects/` (or the path given) SHALL hold an `objects` list of templates, validated on
load. Names SHALL be unique, ignoring case, across all files. Spawning a template SHALL add independent copies to the
pool.

#### Scenario: Two baseball bats

- **WHEN** "baseball bat" is spawned twice
- **THEN** the pool has two separate bat records

### Requirement: Fire, water and poison objects

The common objects SHALL include a `torch` (light, swingable, 1d4, inflicts burning on margin 2 or more), a `molotov`
(light, throwable, breakable, tagged `molotov`, 1d4, inflicts burning), a `water bucket` (throwable, swingable, requires
STR 3, 1d4, inflicts wet) and a `poisoned dagger` (light, sharp, swingable, 1d4, inflicts poisoned on margin 2 or
more). The common actions SHALL include `throw_firebomb` (a thrown attack, AGI against AGI, cost 2, range apart or
striking, humanoids holding a `molotov`) which throws the object hit or miss and uses it up on a hit.

#### Scenario: A firebomb

- **WHEN** A holding a `molotov` throws it at B and hits
- **THEN** B has one burning instance, and the molotov is gone

#### Scenario: A miss

- **WHEN** the throw misses
- **THEN** B is not burning and the molotov lies whole on B's cell

#### Scenario: A poisoned blade

- **WHEN** A stabs B with the `poisoned dagger` and hits with margin 2
- **THEN** B has one bleeding instance (the dagger is sharp) and one poisoned instance

