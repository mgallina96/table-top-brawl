## MODIFIED Requirements

### Requirement: Repeat avoidance is part of the AI

The system SHALL provide the repeat avoidance as `ai.Repeats`: a history of (fighter, action, situation) counts, the
situation's fingerprint (the names, HP, cells, condition names and the grapples among the fighter and their
neighbourhood, ignoring timers, `guarding` and `bracing`), and a re-ranking that subtracts `0.5 * n * (n + 1) / 2`
from each played-out move already played `n` times in that situation by that fighter, keeping `tied` moves at the
best's score. The fight screen SHALL use one per fight; rating duels SHALL NOT use it.

#### Scenario: Three plays

- **WHEN** a fighter has played cover up three times in one situation in the fight screen
- **THEN** cover up loses 3.0 in that fighter's ranking

#### Scenario: A new grip is a new situation

- **WHEN** a fighter has covered up twice at striking distance and the opponent then grabs them, with nobody moving
- **THEN** the next cover up counts in a new situation, with no repeats
