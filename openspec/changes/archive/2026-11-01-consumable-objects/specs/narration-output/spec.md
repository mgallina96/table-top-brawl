## ADDED Requirements

### Requirement: Using an object in words

The system SHALL tell an `ItemUsed` event in the beat as "<actor> uses the <item>" when the actor used it on
themselves and "<actor> uses the <item> on <person>" otherwise, adding ", the last of it" when no use is left. It SHALL
add no summary notice of its own; the healing, the getting up, the conditions it ends or gives and the HP it costs SHALL
be told by their own events. A passed `use_check` SHALL be told as "<person> shrugs off the <item>"; a failed one is
told by the condition or the damage it lets through. The words SHALL contain no digits.

#### Scenario: The last painkillers

- **WHEN** Aida uses her last painkillers on herself
- **THEN** the beat says "Aida uses the painkillers, the last of it" and has no digit

#### Scenario: Shrugging it off

- **WHEN** Bruno drinks moonshine and passes its END check
- **THEN** the beat says "Bruno uses the moonshine" and "Bruno shrugs off the moonshine", and nothing says Bruno is poisoned

#### Scenario: Bandaging a friend

- **WHEN** Aida uses a bandage with 2 uses on Bruno, who is bleeding
- **THEN** the beat says "Aida uses the bandage on Bruno" and tells that Bruno stops bleeding
