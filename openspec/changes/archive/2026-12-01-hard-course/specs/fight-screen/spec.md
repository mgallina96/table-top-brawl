## ADDED Requirements

### Requirement: Aiming a drop

When a jump is highlighted, the fight screen SHALL also shade the open-air cells a drop can reach from the take-off
cell. For an open-air cell under the cursor, the details SHALL say it is a drop and give the fall: the levels fallen,
the damage dice and the prone check ("drop: falls one level, 1d6, prone unless AGI against 8"), instead of the two
jump chances. Acting SHALL send that cell as the `aim`. The web front end SHALL show the same through the shared
presenter.

#### Scenario: Looking down

- **WHEN** jump is highlighted for a fighter on level 1 next to open air, and the cursor is put on the open air
- **THEN** the cell is shaded, and the details say "drop: falls one level, 1d6, prone unless AGI against 8"
