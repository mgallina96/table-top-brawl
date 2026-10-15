## MODIFIED Requirements

### Requirement: The move is told

When a turn moved the actor, the summary SHALL open with one sentence about it, before the action, chosen from the
relative positions and the map's named features in this order: making for an exit, charging, closing in, circling,
stepping in behind (flanking), cutting someone off from an exit, going for an object, backing off toward a feature,
moving over by a feature. It SHALL contain no coordinates and no digits. The outcome SHALL report `moved` with the
start and end cells.

#### Scenario: Closing in

- **WHEN** A moves from 3 cells away, not in a straight line, to the cell next to B and jabs
- **THEN** the summary starts with "Marco closes in on Dario."

#### Scenario: Backing off toward the bar

- **WHEN** A moves away from B and ends next to "the bar"
- **THEN** the summary starts with "Marco backs off toward the bar."

#### Scenario: Standing still

- **WHEN** A doesn't move
- **THEN** the summary has no movement sentence

## ADDED Requirements

### Requirement: Pushes, drags, throws and flanking in words

The summary SHALL tell a push as the defender driven back, adding "against <feature>" when it was stopped by a wall
feature; a drag as the defender hauled toward the feature the actor ended next to; a throw's landing with `where()`;
and a flanked attack with "with <ally> at <defender>'s back".

#### Scenario: Against the bar

- **WHEN** A shoves B into "the bar"
- **THEN** the summary says "drives Dario back against the bar"

### Requirement: Where everyone is

The system SHALL describe each living fighter's place in one clause: "by" a named feature next to them, else "near"
one within 3 cells, else "in the middle of the room", plus who they are close to, locked up with or pinned under,
with no digits.

#### Scenario: Positions line

- **WHEN** Marco stands next to the bar and next to Dario, and Lucia is 2 cells from the door
- **THEN** the line reads "Marco is by the bar, close to Dario; Dario is by the bar, close to Marco; Lucia is near
  the door."
