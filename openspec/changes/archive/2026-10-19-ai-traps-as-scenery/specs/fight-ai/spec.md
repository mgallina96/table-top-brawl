## ADDED Requirements

### Requirement: Fixed creatures are hazards, not goals

The AI SHALL NOT treat a fixed creature (`fixed: true`, such as `blade_trap` or `crossbow_turret`) as a goal: it SHALL leave fixtures out of the enemies a fighter walks towards (`live_foes()`, `advance()`, `idle()`), out of the enemies whose trouble and done-with state count in the evaluation, out of the targets that make up a fighter's potential, and out of the sides that decide whether a playout's fight is over. A fixture SHALL still count as a threat: the cells it hits, its shot and its own potential against the side it reaches are judged as before.

#### Scenario: Death Match

- **WHEN** Death Match is played with both slots AI-played (Red at 14,1, Blue at 15,18, blade traps at 12,9 and 17,10)
- **THEN** each fighter advances towards the other, not towards a blade, and fewer than 10% of the acts over 100 seeded fights are aimed at a fixture

#### Scenario: Not a reason to keep playing

- **WHEN** a playout reaches a point where only one side's fighters and a blade trap can act
- **THEN** the playout is over

#### Scenario: A trap far away

- **WHEN** a blade trap stands where nobody of the actor's side is in its reach, and the actor could walk up and hit it
- **THEN** hitting it is worth nothing, and the AI chooses another move

### Requirement: Breaking a trap is worth the threat it removes

The AI SHALL value harm on a fixed enemy only as the share of its threat that the blow removes: the expected share of its HP taken away times its threat to the actor's side (its threat or shot, times the number of the actor's side it can reach now) over `TRAP_TURNS` turns, plus that threat in full when the blow would break it. It SHALL NOT count the damage or conditions themselves.

#### Scenario: Next to a blade

- **WHEN** the actor stands next to a blade trap that hits them every turn, can't step out of its reach this turn, and no fighter is in reach
- **THEN** the AI attacks the blade trap

#### Scenario: A fighter beats a trap

- **WHEN** the actor is next to both a blade trap and an enemy fighter
- **THEN** the AI attacks the fighter (unless the trap's threat removed outweighs every move on the fighter)

### Requirement: A trap in the way is a goal

When no real enemy can be walked to and a fixed creature blocks every path to one, the AI SHALL treat the fixture on the shortest path as a goal to walk to and break, valued as if it threatened the actor.

#### Scenario: A corridor plugged by a trap

- **WHEN** the only way to the enemy runs through a one-cell corridor holding a blade trap
- **THEN** the actor marches to the trap and attacks it, and once it is broken walks on to the enemy
