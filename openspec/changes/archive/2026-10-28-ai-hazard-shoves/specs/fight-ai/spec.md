## ADDED Requirements

### Requirement: Shoving into hazards is worth the harm

The AI SHALL score an action that moves its target (a `push`, a `drag`, a throw's landing) with a part for the
`shoved` effects of the cells the engine would move the target through and onto, the blocking cell a push ends against
included: for each such effect, its expected harm to the target (each condition's harm and the mean damage, times the
chance of failing its check, as for the AI's own cells), all of it times the action's chance to hit, counted through
the same lethality and done-with rules as the action's damage. The part SHALL be labelled "terrain: shoved into
<the cell's name>" (the worst cell named). A cell the AI doesn't know (hidden and not revealed) SHALL count as plain
ground. A push SHALL not count as backing off: its range part SHALL follow from the target's cell after the push, the
actor staying where they are.

#### Scenario: The stairwell behind

- **WHEN** on a map whose stairwell cell has a `shoved` effect of 2d6 and prone, a fighter can shove an enemy standing
  between them and the stairwell
- **THEN** the shove's score has a "terrain: shoved into the stairwell" part greater than zero, and the shove scores
  higher than the same shove on a copy of the map whose stairwell has no effects

#### Scenario: Not backing off

- **WHEN** a fighter in striking range shoves an enemy one cell back
- **THEN** the shove's parts have no "backing off"

#### Scenario: A hidden hazard

- **WHEN** the cell behind the enemy is a hidden, unrevealed trap with a `shoved` effect
- **THEN** the shove's score has no terrain part

#### Scenario: Done with them

- **WHEN** the enemy is down and the fighter's lethality is `down`
- **THEN** the terrain part is zero

### Requirement: The AI picks where a throw lands and a drag ends

The AI SHALL offer a throw with each landing cell the engine allows (`land`) and a drag with each end cell it allows
(`to`) when they differ in hazard worth, and SHALL keep the best of each by its score; when they don't differ, it SHALL
leave the choice to the engine as today.

#### Scenario: Thrown into the glass

- **WHEN** a fighter who can throw has two landing cells next to them, one a glass table with a `shoved` effect
- **THEN** the suggested throw lands on the glass table

#### Scenario: Plain floor all round

- **WHEN** every landing cell is plain floor
- **THEN** the throw has no `land` and lands where the engine puts it

### Requirement: Standing by a hazard is exposure

A cell's exposure SHALL include the harm of being shoved into a hazard from it: for each enemy who could shove (push)
the fighter standing there next turn, the enemy's chance to hit times the expected harm of the `shoved` effects on the
cells that push would move the fighter through and onto, the worst enemy counted.

#### Scenario: Back to the window

- **WHEN** two cells next to an enemy are otherwise equal, and from one the enemy's shove would put the fighter through
  a window with a `shoved` effect
- **THEN** that cell's exposure is higher, and the AI prefers the other
