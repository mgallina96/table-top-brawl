## MODIFIED Requirements

### Requirement: Instance sheets

Spawning SHALL turn a template into a fresh character sheet. Max HP SHALL be 18 + 2 × END and max stamina 10 + END,
unless the template sets `hp` / `stamina`. The sheet SHALL have a fresh starting status and no `current_status` (its
status in a fight lives in that fight's state). The sheet SHALL record the template id (`creature`) and copy the type,
description, `willing_to_yield` (default true), stats, actions, and when present initiative, tags, side, lethality and
notes.

#### Scenario: Wolf HP

- **WHEN** the wolf template (END 5, no `hp`) is spawned
- **THEN** the instance has 28 max HP and 15 max stamina

#### Scenario: No status in the file

- **WHEN** a wolf is spawned into a fight's folder and then bitten in that fight
- **THEN** its sheet file has no `current_status` and the fight's state records its lower hp
