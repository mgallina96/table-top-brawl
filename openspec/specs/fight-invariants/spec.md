# fight-invariants Specification

## Purpose
TBD - created by archiving change add-property-fight-tests. Update Purpose after archive.
## Requirements
### Requirement: Positions are the truth

The engine SHALL keep, after every resolved action or skipped turn: every living fighter on a distinct, non-blocking
cell; no stored range anywhere (no status carries `range`); every clinch relation joining two living fighters on
cells at reach distance 1, at most one per pair; a dead fighter off the map with `died_at` on a non-blocking cell, and
a living one without `died_at`; every object on the ground on a non-blocking cell.

#### Scenario: A clinch from one relation

- **WHEN** an action sets the range between A and B to clinch
- **THEN** one clinch relation joins A and B, both read clinch to the other, and A and B stand on adjacent cells

#### Scenario: Killed

- **WHEN** a fighter dies
- **THEN** they have no cell and their `died_at` is the floor cell where they fell

### Requirement: Pins and holds live inside a clinch

The engine SHALL keep pins and holds inside a clinch: every pin and hold relation has a clinch relation between its
holder and held, a pinned character's pin holder can act after cleanup, at most one pin and one hold exist per held
character, a hold's `progress` is at least 1 and its `lock` is set only once `progress` has reached the action's
`lock_at` (and then its holder can act after cleanup, and its victim too unless the pair's clinch has them in
`while_out`), and no status stores `pinned` in `conditions` or any of `pinned_by`, `submission_by`, `submission_progress`,
`submission_hold`, `let_go`.

#### Scenario: The holder goes down

- **WHEN** a character holding someone down goes down or is knocked out
- **THEN** after cleanup the held character is no longer pinned by them and has no hold from them

#### Scenario: A bear hug on someone already down

- **WHEN** A bear-hugs B, who is down and already let go, and A can act
- **THEN** after cleanup the hold is locked, B is in the clinch's `while_out`, and when A goes down the next cleanup ends the pin, the hold and the clinch

### Requirement: HP, stamina and down state are consistent

The engine SHALL keep HP, stamina and the down state consistent: stamina between 0 and the maximum, HP never above
its maximum, the `down` condition exactly when HP is 0 or below, an unconscious character with HP above 0 and unable
to act, and a `wounded` character with at least one knockdown recorded or dead.

#### Scenario: Knocked to zero

- **WHEN** a hit brings a character to 0 HP
- **THEN** the character has the `down` condition and cannot act

### Requirement: Conditions are well-formed

The engine SHALL keep conditions well-formed: every condition is a known one, each of `bleeding`, `burning` and `poisoned` is a non-empty list of
positive turn timers, every other timer is a positive integer or empty (until removed), and a `compelled` character
carries a compulsion spec naming at least one category or action, whose compeller is a fighter's id or nobody and
whose forced target is nobody or the id of a character in the scene.

#### Scenario: Wet and burning never together

- **WHEN** a character gets `wet` and `burning` by any source
- **THEN** their conditions never hold both

#### Scenario: Two bleeding wounds

- **WHEN** a character gets bleeding twice
- **THEN** its bleeding condition is a list of two positive timers

### Requirement: Held objects keep the object shape

The engine SHALL keep held objects in the object shape: a name, tags, and only the known object fields (`requires`,
`damage`, `damage_stat`, `bleeds`, `range_mod`).

#### Scenario: Picked up from the ground

- **WHEN** a character picks up an object from the ground
- **THEN** the object it holds has a name and tags and no unknown fields

### Requirement: Rolls carry parts that add up

The engine SHALL record, for every roll in an outcome (an action's or a contest's attack and defense, a check), its
parts: the d10 first (1 to 10), then named non-zero terms, summing to the roll.

#### Scenario: A flanked attack

- **WHEN** an attack is made with an ally at the target's back
- **THEN** its attack parts are the die, the stat, and a flanking term, and they sum to the attack roll

### Requirement: Traps only get spent and revealed

The engine SHALL only ever add to the spent effects and the revealed hidden cells of a fight (never make them live or
unseen again, and reveal only hidden cells); each trap record of a turn (`sprung`) spends a new effect or reveals a new
cell, and nothing is spent without a record.

#### Scenario: A plate goes off once

- **WHEN** a fighter steps on a pressure plate that springs once
- **THEN** the turn's record says it was sprung, it is spent, and it never fires again in that fight

### Requirement: Fixed creatures never move

The engine SHALL keep a fixed creature (a trap, a turret) on its cell for the whole fight unless dead, never pinned
and never in a clinch.

#### Scenario: Shoved at a blade trap

- **WHEN** a fighter tries to grapple or push a blade trap
- **THEN** the trap is still on its cell, not pinned and not in a clinch

### Requirement: Move records match where the actor ends

The engine SHALL record moves faithfully: a move before the action starts on the actor's cell, a move after the
action starts where the first move ended (or the actor's cell) and ends where the actor stands, a move before the
action alone ends where the actor stands, an actor who didn't move (and didn't flee) is where they started, and a
fled fighter has no cell, no `died_at`, and is apart from everyone.

#### Scenario: Move, strike, step away

- **WHEN** an actor moves next to a target, strikes and moves after the action
- **THEN** `moved.from` is the start, `moved_after.from` is `moved.to`, and `moved_after.to` is the actor's cell

### Requirement: Only the fight state changes

The engine SHALL change no definition (sheet, common action, object or creature, map) when resolving actions,
skipping turns and cleaning up, and SHALL change no state it is given: every change SHALL be in the state it returns.

#### Scenario: A whole fight

- **WHEN** a fight is played to its end
- **THEN** every sheet is as it was before the first turn, and after every turn the state the turn was played on is
  equal to a deep copy taken before it

### Requirement: The narrator summary stays engine-free

The engine SHALL keep every turn's summary engine-free: plain sentences ending with a period that, once character
names, the action's name, its description or narration and the map's feature names are removed, contain no digits
and never mention turns; the beat ends with a period; the outcome is serializable as JSON.

#### Scenario: A hit with damage

- **WHEN** an action deals damage and inflicts conditions
- **THEN** the summary describes it in words without any number

### Requirement: Invariants are checked after every turn of random fights

The test suite SHALL check every invariant above after every turn of random legal fights (moves before and after the
action, dashes to cells of their own, skipped turns, fleeing), on the arena and on maps with terrain, traps and fixed
creatures, including grapple-, compulsion- and pack-biased fights, and SHALL report a violation as a minimal fight
(property-based tests that shrink the moves and the dice).

#### Scenario: A broken invariant shrinks

- **WHEN** an invariant is broken on purpose in the engine
- **THEN** the property tests fail and report a fight of only a few turns that reproduces it

### Requirement: References are ids

The engine SHALL keep every reference to a fighter inside a status an id (fight-state, Fighter ids), after every
resolved action or skipped turn: each `range` key, `pinned_by`, `submission_by`, `submission_hold.by`,
`compelled.by` and `compelled.target` is null or the id of a fighter in the scene or recorded in the fight's state,
never a name that isn't also that fighter's id.

#### Scenario: Random fights with uuid-named sheets

- **WHEN** the random-fight property test runs on copies of its sheets in uuid-named files
- **THEN** every reference in every status is one of the copies' uuids

