## ADDED Requirements

### Requirement: Grapples in the fight state file

The system SHALL save the fight state's `grapples` in `fight.state` (a list of `{kind, holder, held, ...}` relations by
fighter id, see grappling) and SHALL restore them when the fight is opened. A fighter's saved status SHALL carry no
`range`, `pinned_by`, `submission_by`, `submission_progress`, `submission_hold` or `let_go`.

#### Scenario: A pin survives a resume

- **WHEN** A pins B in a fight on `data/logs/x/` and the fight is reopened
- **THEN** the reopened state's `grapples` hold the clinch and the pin between A and B, and B is pinned

### Requirement: Older range maps and grapple keys migrate on read

The system SHALL migrate, on read, a fight state, a tournament's statuses or a sheet's `starting_status` that still
has `range`, `pinned_by`, `submission_by`, `submission_progress`, `submission_hold` or `let_go`: a clinch for each pair
either status records as clinch when both are alive, placed and at reach distance 1 on the fight's map; a pin for a
`pinned_by` inside such a clinch; a hold for a `submission_by` with progress 1 or more inside such a clinch (its lock
from `submission_hold`); a fighter whose `let_go` was true in the `while_out` of the clinches they are in. The old keys
and a stored `pinned` condition SHALL be dropped, and the first save SHALL write the new shape. A starting status
SHALL never yield a grapple.

#### Scenario: An old clinch with a pin

- **WHEN** an old `fight.state` records A at 3,4 and B at 4,4, both with range clinch to the other, and B with
  `pinned_by` A and the `pinned` condition
- **THEN** the opened state has a clinch and a pin between A and B, and neither status has `range` or `pinned_by`

#### Scenario: A clinch the cells deny

- **WHEN** an old `fight.state` records A and B in a clinch, A at 3,4 and B at 7,4
- **THEN** the opened state has no grapple between them

#### Scenario: An old sheet

- **WHEN** a sheet's `starting_status` has `"range": {}`, `"pinned_by": null` and `"submission_progress": 0`
- **THEN** it loads, and the fighter's status has none of the three keys
