## ADDED Requirements

### Requirement: Area fields in the action form

The action form's `target` SHALL offer `area`; for an area action an "Area" section SHALL edit `shape` (burst,
around, line, cone), `size` and, for a burst, `aim_range`, with help on each, and hide `range`. The lint SHALL show the
steps and requirements an area action refuses.

#### Scenario: A new sweep

- **WHEN** the user sets an action's target to area, shape around and size 1, and saves
- **THEN** the action has `"target": "area", "area": {"shape": "around", "size": 1}` and no `range`

#### Scenario: A grab in an area

- **WHEN** an area action gets a `clinch` step in the form
- **THEN** the lint shows the error naming the step, and ctrl+s refuses
