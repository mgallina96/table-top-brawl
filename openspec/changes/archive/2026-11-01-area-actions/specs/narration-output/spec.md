## ADDED Requirements

### Requirement: An area in words

The system SHALL tell an area action in one beat line naming who it catches and who gets clear ("Aida's sweep
catches Bruno and Zoie; Marco gets clear"), with ", and the molotov bursts" for a thrown object, followed by each
fighter's damage and conditions in the catch order; an area that hits nobody SHALL be told as "<actor>'s <action>
hits nobody". An `AreaStruck` event SHALL report the shape, the origin, the cells and the caught. The summary SHALL
name who was hit and contain no digits.

#### Scenario: The sweep in words

- **WHEN** Aida's sweep hits Bruno and Zoie and misses Marco
- **THEN** the beat says "Aida's sweep catches Bruno and Zoie; Marco gets clear" and the summary has no digit

#### Scenario: All clear

- **WHEN** Aida's sweep misses everyone it caught
- **THEN** the beat says "Aida's sweep hits nobody"
