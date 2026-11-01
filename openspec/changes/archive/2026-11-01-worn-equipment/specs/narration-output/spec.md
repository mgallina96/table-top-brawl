## ADDED Requirements

### Requirement: Gear in words

The system SHALL tell `Soaked` in the beat as "the <item> takes some of it"; `Resisted` as "the <item> keeps <name>
from being <condition>" for an immunity and "<name> shrugs off the <condition>" for a passed check; `ItemWorn` as
"<name> puts on the <item>" and `ItemTakenOff` as "<name> takes off the <item>". None SHALL add a summary notice, and
the words SHALL contain no digits.

#### Scenario: The jacket in words

- **WHEN** Bruno's leather jacket soaks part of a stab
- **THEN** the beat says "the leather jacket takes some of it" and has no digit

#### Scenario: The mask in words

- **WHEN** Bruno's gas mask stops a poisoning
- **THEN** the beat says "the gas mask keeps Bruno from being poisoned"
