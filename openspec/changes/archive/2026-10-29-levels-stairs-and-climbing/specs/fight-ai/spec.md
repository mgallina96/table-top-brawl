## ADDED Requirements

### Requirement: Perches as goals

The AI SHALL consider perches as goals on a map with levels: an AI fighter who can't reach an enemy this turn and
holds a throwable or ranged object, or can pick one up on its way, SHALL weigh perches beside the enemy as goals: cells on a higher level than the enemy, from
which the fighter would see the enemy within throw range (cross-level distance). A perch's goal score SHALL weigh the
path steps to reach it against the steps to close in, plus the worth of throwing from above (the "from above" bonus and
the lower exposure to an enemy below); when a perch is no farther than closing in, or only a little farther, a
fighter with something to throw SHALL head for it. A fighter with nothing to throw SHALL ignore perches.

#### Scenario: Up to throw

- **WHEN** an AI fighter holding a bottle stands on the ground four steps from the stairs, the enemy is eight steps
  away on the ground in sight of the mezzanine's edge, and the edge is within throw range of the enemy
- **THEN** the fighter's move heads for the stairs (its goal is the edge), not straight at the enemy

#### Scenario: Nothing to throw

- **WHEN** the same fighter holds nothing and no throwable lies on its way
- **THEN** it heads straight for the enemy

#### Scenario: Close enough to hit

- **WHEN** the enemy can be reached and hit this turn
- **THEN** perches don't change the choice
