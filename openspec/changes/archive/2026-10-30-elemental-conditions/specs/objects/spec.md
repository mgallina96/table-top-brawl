## MODIFIED Requirements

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

## ADDED Requirements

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
