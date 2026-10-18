## ADDED Requirements

### Requirement: Done-with enemies are not goals

The AI SHALL consider only live foes (enemies on the grid it isn't done with at its lethality for them) when it values
closing in with a dash, when it marches towards an enemy, and when it decides that no enemy is within its horizon; a
dash towards a done-with enemy SHALL get no closing-in worth.

#### Scenario: No dash to a body

- **WHEN** Zoie's only enemies within reach are down and her lethality for them is down
- **THEN** no suggestion of hers has a "closer for the next turn" part toward them

#### Scenario: A body doesn't stop the march

- **WHEN** Lola's only enemy within the horizon is down and a live enemy is 30 cells away
- **THEN** her suggestion is the advance toward the live enemy

### Requirement: Idle moves

The AI SHALL classify a move as idle when it is a self-targeted action with no move, flee, pick-up, heal or removal of
a harmful condition (an action that gains stamina only while the actor's stamina is at least half its max), or a move
whose destination isn't closer by path steps to the nearest live foe than the start; opponent actions SHALL never be
idle.

#### Scenario: Cover up variants

- **WHEN** a sheet's own self action only gives `guarding`
- **THEN** it is idle

#### Scenario: Getting up is not idle

- **WHEN** a prone fighter uses get_up
- **THEN** the move is not idle

#### Scenario: Resting when spent

- **WHEN** a fighter at a quarter of their stamina uses catch_breath
- **THEN** the move is not idle

### Requirement: Stall pressure

The fight screen SHALL keep a stall clock. Only harm makes a turn active: a living fighter lost HP, went down or out
cold, or became pinned or held, or the smallest path distance between two live enemies reached a new low for the
fight. Words SHALL NOT (a taunt's `rattled`, a compulsion); `quiet` SHALL count the full rounds of quiet turns in a row. From two quiet rounds on, every idle move's
score SHALL lose one point per quiet round beyond the first (`STALL_STEP × (quiet − QUIET_ROUNDS + 1)`), shown as a
"stalling" part, until an active turn resets the clock; duels and ratings SHALL NOT use it.

#### Scenario: A standoff breaks

- **WHEN** two lone fighters 6 cells apart both keep covering up and catching breath
- **THEN** within a few quiet rounds one of them closes in

#### Scenario: Back and forth is still quiet

- **WHEN** a fighter steps toward an enemy and back again each turn and nothing else happens
- **THEN** the clock keeps counting quiet rounds

#### Scenario: Taunts are no progress

- **WHEN** two fighters trade taunts that land and nobody is hurt
- **THEN** the clock keeps counting quiet rounds

#### Scenario: A fight in progress

- **WHEN** someone was hit this round
- **THEN** no move gets a stalling part

#### Scenario: Not weaker

- **WHEN** at least 150 mirror fights are played with stall pressure on against off
- **THEN** the 95% interval of the on side's win share reaches 50% or above
