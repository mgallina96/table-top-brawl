## ADDED Requirements

### Requirement: Repeating a move in an unchanged situation costs score

The fight screen SHALL remember, for the fight, how often each fighter has played each action in each situation (a
situation is every fighter's name, HP, range map and condition names, ignoring condition timers, `guarding` and
`bracing`), counting every real turn, the user's included. When suggesting a move (the suggest key and auto turns)
it SHALL subtract from each played-out move that was already played `n` times in the current situation by that
fighter a penalty of `0.5 * n * (n + 1) / 2` and re-rank the played-out moves by the result, keeping the moves
`tied` with the best at the best's score and leaving the moves that weren't played out after them. With no penalty
anywhere the order SHALL be the suggestion's own. The history SHALL NOT be saved: a resumed fight starts without
it. A penalized pick's log line SHALL say the penalty.

#### Scenario: A loop breaks

- **WHEN** an auto fighter has taunted and covered up in the same situation several times and closing in is only
  slightly lower in the played-out ranking
- **THEN** a later turn picks closing in

#### Scenario: A clearly best move is kept

- **WHEN** the best move leads the next by more than its penalty
- **THEN** it is picked again

#### Scenario: Alternation counts

- **WHEN** a fighter alternates two actions without anything changing
- **THEN** both accumulate repeats

#### Scenario: Stances are not progress

- **WHEN** cover up gives `guarding` and the next turn clears it
- **THEN** the situation is still the same one

#### Scenario: Fresh history after resume

- **WHEN** a fight is resumed
- **THEN** no move is penalized on the first turn
