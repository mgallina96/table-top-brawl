## ADDED Requirements

### Requirement: Aiming an area

When the highlighted action is an area action, the fight screen SHALL use the map cursor as its aim (an `around` needs
none), shade the area's cells, mark the fighters it would catch (allies and fixtures in a warning colour) and list
them in the details with each one's chance to be hit; acting SHALL send the cursor's cell as the command's `aim`. An aim
the rules refuse SHALL show the reason and not act.

#### Scenario: Aiming the firebomb

- **WHEN** `lob_firebomb` is highlighted and the cursor is put on 5,5 with a foe on 5,5 and an ally on 6,6
- **THEN** the nine cells around 5,5 are shaded, the ally is marked as caught in the warning colour, and the details
  list both with their chances

#### Scenario: Out of reach on the map

- **WHEN** the cursor is 8 cells away for a burst with `aim_range` 6
- **THEN** the details say "too far to aim" and the act button does nothing
