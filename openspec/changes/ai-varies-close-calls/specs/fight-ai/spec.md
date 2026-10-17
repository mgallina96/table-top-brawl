## ADDED Requirements

### Requirement: Close calls are shuffled

The AI SHALL offer a varied pick (`pick_varied()`) for the fight screen: among the played-out moves tied with the best
or scoring within `CLOSE_MARGIN` of it, one SHALL be drawn with the caller's random generator, each weighted by
`exp((score − best) / CLOSE_TEMP)`; with a single candidate, or a forced pick, the best SHALL be taken. `suggest()`
itself SHALL stay deterministic, and ratings and duels SHALL NOT use the varied pick.

#### Scenario: Two equal strikes

- **WHEN** jab and cross are tied for the best over 100 fight-screen turns in the same situation
- **THEN** both are picked, each a substantial share of the turns

#### Scenario: A clear winner

- **WHEN** the best move leads the next by 3.0 and nothing was used recently
- **THEN** the best move is picked every time

### Requirement: Recently used actions weigh a little less

Before the varied pick, a played-out move whose action the fighter used on their last turn SHALL lose `RECENT_STEP`,
and one used the turn before that half of it, in any situation, shown as a "used last turn" part; the fighter's
recent actions SHALL be noted after each of their real turns and SHALL NOT be saved.

#### Scenario: Alternating

- **WHEN** jab leads cross by 0.5 and the fighter used jab last turn
- **THEN** cross is the best after the adjustment

#### Scenario: Still the best

- **WHEN** a choke leads everything by 4.0 and was used last turn
- **THEN** the choke is still picked

#### Scenario: A bounded cost

- **WHEN** at least 150 mirror fights are played with recency on against off
- **THEN** the 95% interval of the on side's win share reaches 45% or above, and the measured share is recorded
