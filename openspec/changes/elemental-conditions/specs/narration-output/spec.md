## MODIFIED Requirements

### Requirement: Flags in words

The system SHALL turn `<name>:<tag>` flags into sentences: down ("goes down"), dead ("is dead"), back_up ("is back
on their feet, weakened"), wants_to_yield ("loses their nerve and wants out"), unconscious ("passes out"),
woke_up ("comes to, groggy"), released ("is pulled free of the hold"), submission_locked ("is locked in a hold
they can't escape"), shook_off ("shakes off the compulsion"), steadied ("steadies themselves and stays in the
fight"), fled ("gets away and leaves the fight"), caught_fire ("catches fire"), doused ("is doused and the flames go
out"), dried ("is dried off by the fire") and compelled ("is compelled to use <what> against <target>").
The bleeding, burning, poison and hold-damage flags SHALL be reworded without numbers ("keeps bleeding", "keeps
burning", "suffers from the poison", "is hurt by the hold"),
any other flag containing a number SHALL be left out, and `knockdown` SHALL be left out (being on the ground is
already said). A sentence SHALL NOT be repeated. The flags SHALL be derived from the events (`narration.flags()`:
each event's legacy flag, in event order, names resolved through `names`), and each sentence SHALL come from its
event's notice template (`Down`, `Died`, `BackUp`, `WantsToYield`, `PassedOut`, `WokeUp`, `Released`, `Locked`,
`ShookOff`, `Steadied`, `Fled`, `Compelled`, `Damaged` with cause `bleeding`, `burning`, `poisoned` or `hold`,
`ConditionApplied` with cause `spread`, `ConditionRemoved` with cause `cancel`, and the plain notices of
`Dropped`, `NowhereToGo`, `CaughtBreath`, `StanceAbsorbed`, `ObjectThrown`, `ObjectBroke`, `Disarmed`,
`HoldSqueezed`, `CompulsionEnded`, `KeptDown`), not from the flag's text.

#### Scenario: Bleeding

- **WHEN** the flags include "B loses 2 HP to bleeding"
- **THEN** the summary says "B keeps bleeding"

#### Scenario: Burning and poison

- **WHEN** the flags include "B loses 1 HP to the flames" and "B loses 1 HP to poison"
- **THEN** the summary says "B keeps burning" and "B suffers from the poison"

#### Scenario: Out cold said once

- **WHEN** a blow knocks B unconscious
- **THEN** the summary says B is out cold once, not also "B passes out"

#### Scenario: The same strings as before

- **WHEN** a seeded fight's flags are compared with the golden snapshot recorded before this change
- **THEN** every turn's `flags` list is identical, in the same order

## ADDED Requirements

### Requirement: Elemental conditions in words

The system SHALL tell the new conditions without numbers: a hit or a cell that gives them says "<name> is on fire"
(`burning`), "<name> is soaked" (`wet`) and "<name> is poisoned" (`poisoned`); a `put_out` or `smother` says "<name> is no
longer on fire"; a spread says "<name> catches fire from <other>"; a `ConditionRemoved` with cause "cancel" says "<name>
is doused and the flames go out" for burning and "the fire dries <name> off instead of catching" for wet, and SHALL NOT
also be told as "no longer on fire". Someone who went down SHALL still be told as burning or poisoned (`DOWN_KEEPS`).
The record SHALL name the spread roll `spread_check`.

#### Scenario: A molotov

- **WHEN** A's thrown `molotov` hits B
- **THEN** the summary says "B is on fire" and no digit appears

#### Scenario: Catching fire from a friend in the clinch

- **WHEN** A burns, clinched with B, and B fails the spread check
- **THEN** the summary says "B catches fire from A"

#### Scenario: A bucket on a burning fighter

- **WHEN** a thrown bucket hits the burning B
- **THEN** the summary says "B is soaked" and "B is doused and the flames go out"

#### Scenario: A burning brazier on a wet fighter

- **WHEN** the wet B is shoved into the Pit's brazier
- **THEN** the summary says "the fire dries B off instead of catching" and not "B is on fire"

### Requirement: Stacking conditions in the bands

The system SHALL report in each side's state `burning_stacks` and `poisoned_stacks` beside `bleeding_stacks`, the
number of instances of each, and the condition names SHALL include `burning`, `wet` and `poisoned` while they hold.

#### Scenario: Two burns

- **WHEN** B has `burning: [3, 1]`
- **THEN** B's state has `burning_stacks` 2 and `conditions` includes "burning"
