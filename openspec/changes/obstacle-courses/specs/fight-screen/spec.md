## ADDED Requirements

### Requirement: Aiming a jump

When the highlighted action is a jump, the fight screen SHALL use the map cursor as its aim, as for an area action:
shade the cells the jump can reach from the take-off cell (the destination of the move before it when one is set,
else where the actor stands), and show for the cell under the cursor the distance chance and the precision chance in
the details; acting SHALL send the cursor's cell as the command's `aim`. An aim the rules refuse SHALL show the reason
and not act. The web front end SHALL show the same through the shared presenter.

#### Scenario: Aiming across the gap

- **WHEN** jump is highlighted for a fighter with AGI 6 and speed 4 at the edge of a two-cell gap and the cursor is on
  the cell beyond it (a jump of length 3)
- **THEN** the cells in jumping reach are shaded and the details show a distance chance of 50% and a precision chance
  of 90%

#### Scenario: Out of reach

- **WHEN** the cursor is 5 cells away for that fighter
- **THEN** the details give the refusal ("too far") and the act button does nothing
