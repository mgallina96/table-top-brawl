## ADDED Requirements

### Requirement: Distances are symmetric

The engine SHALL keep ranges symmetric: after every resolved action or skipped turn, the range each character
records toward every other character in the scene equals the range that other character records back.

#### Scenario: A clinch on both sheets

- **WHEN** an action sets the range between A and B to clinch
- **THEN** A's range to B and B's range to A are both clinch

### Requirement: Pins and holds live inside a clinch

The engine SHALL keep pins and holds inside a clinch: a character pinned by someone has the `pinned` condition and
is in a clinch with a holder who can act, and a submission hold on a character only exists while both are in a
clinch, both can act, and the submission progress is at least 1.

#### Scenario: The holder goes down

- **WHEN** a character holding someone down goes down or is knocked out
- **THEN** after cleanup the held character is no longer pinned by them and has no hold from them

### Requirement: HP, stamina and down state are consistent

The engine SHALL keep HP, stamina and the down state consistent: stamina between 0 and the maximum, HP never above
its maximum, the `down` condition exactly when HP is 0 or below, an unconscious character with HP above 0 and unable
to act, and a `wounded` character with at least one knockdown recorded or dead.

#### Scenario: Knocked to zero

- **WHEN** a hit brings a character to 0 HP
- **THEN** the character has the `down` condition and cannot act

### Requirement: Conditions are well-formed

The engine SHALL keep conditions well-formed: every condition is a known one, `bleeding` is a non-empty list of
positive turn timers, every other timer is a positive integer or empty (until removed), and a `compelled` character
carries a compulsion spec naming at least one category or action, whose compeller is a name or nobody and whose
forced target is nobody or a character in the scene.

#### Scenario: Two bleeding wounds

- **WHEN** a character gets bleeding twice
- **THEN** its bleeding condition is a list of two positive timers

### Requirement: Held objects keep the object shape

The engine SHALL keep held objects in the object shape: a name, tags, and only the known object fields.

#### Scenario: Picked up from the ground

- **WHEN** a character picks up an object from the pool
- **THEN** the object it holds has a name and tags and no unknown fields

### Requirement: Only the fight state changes

The engine SHALL change nothing of a sheet outside `current_status` when resolving actions, skipping turns and
cleaning up.

#### Scenario: A whole fight

- **WHEN** a fight is played to its end
- **THEN** every sheet's fields other than `current_status` are as they were before the first turn

### Requirement: The narrator summary stays engine-free

The engine SHALL keep every turn's summary engine-free: plain sentences ending with a period that, once character
names, the action's name and its description or narration are removed, contain no digits and never mention turns;
the outcome is serializable as JSON.

#### Scenario: A hit with damage

- **WHEN** an action deals damage and inflicts conditions
- **THEN** the summary describes it in words without any number

### Requirement: Invariants are checked by shrinking property tests

The test suite SHALL check the invariants above after every turn of property-based random fights (two to four
fighters, random stats, ranges and scene tags, moves drawn among the legal ones, dice drawn by the test framework),
including grapple-, compulsion- and pack-biased fights, so that a violation is reported as a minimal fight.

#### Scenario: A broken invariant shrinks

- **WHEN** an invariant is broken on purpose in the engine
- **THEN** the property tests fail and report a fight of only a few turns that reproduces it
