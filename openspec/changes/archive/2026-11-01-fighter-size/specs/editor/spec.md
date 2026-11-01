## ADDED Requirements

### Requirement: Size in the editor

The sheet and creature forms SHALL have a `size` field (a choice of small, medium, large and huge; medium removes the
key). The action form's requirements SHALL edit `self_size` and `target_size` (a min and a max, each optional) and
`target_vs_self` (a choice, empty removes it), with help on each. The scenario placer SHALL draw a big preset or wave
fighter on its whole footprint and refuse a cell where it doesn't fit, with the reason.

#### Scenario: Making a giant

- **WHEN** the user sets a creature's size to huge and saves
- **THEN** the file's creature has `"size": "huge"` and nothing else changed; setting it back to medium removes the key

#### Scenario: A stomp for the big

- **WHEN** the user sets an action's `self_size` min to large and `target_vs_self` to smaller, and saves
- **THEN** the action's `requires` has `"self_size": {"min": "large"}, "target_vs_self": "smaller"`
