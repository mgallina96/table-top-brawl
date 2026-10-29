## MODIFIED Requirements

### Requirement: Stall pressure

The fight screen SHALL keep a stall clock. Only harm makes a turn active: a living fighter lost HP, went down or out
cold, or became pinned or held, or the gap reached a new low for the fight: the smallest path distance between a
fighter on the map who can act and one of their 3 nearest live foes (by straight distance). Harm done by a fixed
creature alone (a turret's bolt, a chain's bind, a blade's cut) SHALL NOT make a turn active, nor SHALL harm done to a
fixed creature. Words SHALL NOT (a taunt's `rattled`, a compulsion); `quiet` SHALL count the full rounds of quiet turns
in a row. An idle move is one that doesn't head for or harm a foe, and also any move whose only effect on its target
is words (a taunt's `rattled`, a compulsion), whatever it is aimed at. From two quiet rounds on, every idle move's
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
- **THEN** the clock keeps counting quiet rounds, and from the second quiet round the taunts get a "stalling" part

#### Scenario: The turrets don't keep it going

- **WHEN** a turret's bolt hurts a fighter and nothing else happens in the round
- **THEN** the round is quiet

#### Scenario: A fight in progress

- **WHEN** a fighter's blow hurt someone this round
- **THEN** no move gets a stalling part

#### Scenario: Not weaker

- **WHEN** at least 150 mirror fights are played with stall pressure on against off
- **THEN** the 95% interval of the on side's win share reaches 50% or above

## ADDED Requirements

### Requirement: Out of sight is no safer than out of reach

A cell's exposure to an enemy's or fixture's ranged threat SHALL be the same whether the enemy can't see the cell or
the cell is beyond its reach: no cell SHALL get a lower exposure than a cell the threat can't reach at all, for that
threat.

#### Scenario: Behind the hoarding

- **WHEN** a turret's range covers cell X, a wall hides X from it, and cell Y is beyond the turret's range, both
  otherwise equal
- **THEN** X's and Y's exposure to the turret are equal

### Requirement: Control is a threat

The AI SHALL count, in an enemy's or fixture's threat (exposure, menace and a trap's worth), the actions that do no
damage but snare, knock down, pin or bind: each by the expected harm of its conditions (as the AI values those
conditions on its own side) times its chance to land. Breaking free of such a hold SHALL be worth the threat it ends.

#### Scenario: Next to the chains

- **WHEN** a fixture whose only actions snare and bind stands next to cell X, and cell Y is out of its reach
- **THEN** X's exposure is higher than Y's

#### Scenario: Breaking free

- **WHEN** a fighter is held by such a fixture and can break free
- **THEN** breaking free scores more than its stamina cost alone

### Requirement: A sunk repeat promotes another move

The AI SHALL play out one more move when repeats sink the others: when the repeat penalty leaves every played-out move
below the best move that wasn't played out (by the heuristic), that move is played out too and the AI chooses among
them all.

#### Scenario: Taunts all penalised

- **WHEN** the three played-out moves are taunt variants, each penalised for repeats below the heuristic score of a
  slap that wasn't played out
- **THEN** the slap is played out and is the AI's choice when its playout beats them

### Requirement: No taunt loop on The Bridge

The AI SHALL not loop on a deck with turrets and chains: AI-vs-AI fights there SHALL reach an outcome.

#### Scenario: The regression

- **WHEN** two fighters, one held by a snare-and-bind fixture and two cells from the other, play AI-vs-AI with stall
  pressure and repeats on, with a turret whose range covers a hidden cell behind them (a fixture map)
- **THEN** a blow lands or the fight ends within 30 rounds
