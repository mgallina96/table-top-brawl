## ADDED Requirements

### Requirement: Unlimited healing is warned about

The lint SHALL warn about an action with a `heal` or `mend` step that has no limit: no `charges`, no `use_held` step
(a consumable's uses), and no `requires.target_has` including `down` ("<id>: heals without limit: give it charges").
It SHALL refuse `charges` below 1.

#### Scenario: Aria's dressing

- **WHEN** a sheet has an action with a `heal` step, no `charges`, no `use_held` and no `target_has: down`
- **THEN** the lint warns "field_dressing: heals without limit: give it charges"

#### Scenario: Help is limited already

- **WHEN** the common `help` action (a `heal` step, `target_has: ["down"]`, no `charges`) is linted
- **THEN** there is no warning about it
