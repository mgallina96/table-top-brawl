# compulsion Specification

## Purpose

Actions that force a defender's next choices (goading, fear, a challenge to come closer), the panic of a character who
wants to yield (the same mechanism with no compeller), and running away from a fight with `flee`.
## Requirements
### Requirement: Compel spec

An action's `compel` step SHALL say what the defender must use: `category` (one or a list of categories) and/or `actions` (
ids). Its other fields SHALL default as follows: `target` free, `turns` 1, `min_margin` 0, `fallback` free, `resist` NRV
vs 8, `broken_by_damage` none. The data validators SHALL require `resist` to be stated.

#### Scenario: Defaults

- **WHEN** an action has `on_hit: [{"step": "compel", "category": "strike", "resist": {"stat": "NRV", "dc": 8}}]`
- **THEN** the defender must use a strike on any target for 1 turn, and acts freely if they can't

### Requirement: Landing a compulsion

On a hit with margin at least `min_margin`, on a living defender, the defender SHALL get the `compelled` condition with
a timer of `turns`. Their status SHALL get a copy of the compulsion (the compeller's id as `by`, which action, the
category and action ids, the forced target's id, fallback, resist, broken_by_damage), and `<id>:compelled` SHALL be
raised. A new compulsion SHALL replace any previous one. When the forced target dies or leaves the fight, every
compulsion naming their id SHALL lose its target (`forget_target()`).

#### Scenario: Replaced

- **WHEN** a compelled character is compelled again by someone else
- **THEN** only the new compulsion applies

#### Scenario: Ids, not names

- **WHEN** "Aida Grassi" (`aida_grassi.json`) lands `compel_duel` (target `actor`) on "Zoie Ross" (`zoie_ross.json`)
- **THEN** Zoie's `compelled` has `by` and `target` `aida_grassi`, and the flags include `zoie_ross:compelled`

#### Scenario: The target flees

- **WHEN** Zoie is compelled to go after Aida and Aida flees
- **THEN** Zoie's compulsion has no target

### Requirement: Forced target

`target: free` SHALL allow any target, `actor` SHALL force the compeller, and `choose` SHALL force a character the
compeller names when acting. A `choose` action SHALL need that character to be named, and SHALL refuse the defender
themselves or a dead character.

#### Scenario: Can't send them after themselves

- **WHEN** a `choose` compulsion on B names B
- **THEN** it is refused ("the defender can't be compelled to go after themselves")

### Requirement: What a compelled character may do

While compelled, a character SHALL only use matching actions: of a listed category or id, and against the forced target,
if any. Self actions SHALL ignore the forced target. If no matching action is legal for them now, `fallback: free` SHALL
lift the restriction for that turn, and `fallback: skip` SHALL block everything: the turn is lost and callers run upkeep
instead.

#### Scenario: Only matching actions

- **WHEN** a character compelled to use a strike against A tries a grapple
- **THEN** it is refused with the reason naming the compeller and what is required

#### Scenario: Skip

- **WHEN** a character compelled with fallback skip to `back_off` from A is pinned and can't back off
- **THEN** they are stuck and their turn is skipped

### Requirement: Independent of the compeller

Once landed, a compulsion SHALL not depend on the compeller: their going down or dying SHALL change nothing. If the
forced target dies or leaves the fight, the compulsion SHALL keep the kind of action but drop the forced target.

#### Scenario: Target gone

- **WHEN** B is compelled to strike A and A dies
- **THEN** B must still use a strike, on anyone

### Requirement: Shaking it off

At the end of each of the compelled character's own turns (skipped ones included), after timers tick, the system SHALL
drop an expired compulsion (`<name> is no longer compelled`). Otherwise the character SHALL roll d10 + resist stat
against the resist dc, and a success SHALL end it with `<name>:shook_off`. The first compelled turn SHALL therefore
always be obeyed, and `turns: N` SHALL give at most N − 1 checks. No check SHALL be rolled at the end of the turn in
which the compulsion was gained.

#### Scenario: Three turns

- **WHEN** a character is compelled for 3 turns and never passes a check
- **THEN** they make 2 resist checks before it runs out

### Requirement: Broken by damage

A compulsion with `broken_by_damage` N SHALL end, with `<name>:shook_off`, when a later single hit deals N or more
damage to the compelled character. The hit that landed the compulsion SHALL not count.
A `remove` step on the defender for `compelled` SHALL also end it.

#### Scenario: Snapped out of it

- **WHEN** a character compelled with broken_by_damage 4 takes a 5-damage hit
- **THEN** they are no longer compelled

### Requirement: Wanting to yield

The system SHALL raise `<name>:wants_to_yield` when a character's nerve fails (the low-HP check or a submission's
yield check) and `willing_to_yield` isn't false. It SHALL give them a compulsion with no compeller, named "wants to yield":
only `break_free`, `back_off` or `flee`, fallback free, 3 turns, resisted with NRV vs 9. It SHALL replace any other
compulsion. Calming down, by a passed check or by the timer running out, SHALL raise `<name>:steadied` instead of
shook_off or "no longer compelled".

#### Scenario: Panic passes

- **WHEN** a character who wants to yield passes NRV vs 9 at the end of their turn
- **THEN** the compulsion ends with `<name>:steadied`

#### Scenario: Unwilling

- **WHEN** a character with `willing_to_yield: false` fails the low-HP check
- **THEN** nothing happens

### Requirement: Fleeing

The common `flee` action (movement, cost 2, AGI vs AGI) SHALL be usable only from apart distance, when nobody is within
striking or clinch distance of the actor, and with the actor on or next to a cell tagged `exit` after the turn's move.
On a hit the actor SHALL get away: apart from everyone in the scene, off the map, nobody stays compelled to go after
them, their own compulsion ends, and the outcome reports `fled` and `<name>:fled`. Removing them from the fight SHALL be
up to the caller.

#### Scenario: Nowhere to run

- **WHEN** flee is tried with no exit next to the actor
- **THEN** it is refused ("not next to an exit")

#### Scenario: Someone in reach

- **WHEN** another character is at striking distance from the actor
- **THEN** flee is refused ("actor is within reach of ...")

#### Scenario: Run for the door

- **WHEN** the actor moves next to the door, nobody in reach, and lands flee
- **THEN** they have fled and have no position

