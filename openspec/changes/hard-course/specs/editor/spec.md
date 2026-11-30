## ADDED Requirements

### Requirement: A push in the effects dialog

The legend entry's effects dialog SHALL edit each effect's `push`: a number of cells (empty for no push) and a
direction chosen among `n`, `ne`, `e`, `se`, `s`, `sw`, `w`, `nw`. The schema's messages (a push on a `shoved` effect,
an effect with nothing to do) SHALL show in the dialog and block applying it, as the dialog's other messages do. The
summary's line for the entry SHALL mention the push.

#### Scenario: A spring plate

- **WHEN** an `enter` effect is given a check of AGI against 7, push cells 2 and direction `s`, and the map is saved
- **THEN** the legend entry has `"effects": [{"when": "enter", "check": {"stat": "AGI", "dc": 7}, "push": {"cells": 2,
  "dir": "s"}}]`

#### Scenario: Not on shoved

- **WHEN** an effect's `when` is `shoved` and push cells is set to 1
- **THEN** the dialog shows the schema's message and can't be applied
