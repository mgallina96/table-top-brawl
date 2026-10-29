## MODIFIED Requirements

### Requirement: Leaving the fight

The system SHALL let a fighter leave only while the fight isn't over, when they are standing, not clinched with
anyone alive, and at least two others stay alive. Leaving SHALL take them off the map and end every grapple they are
in, drop any compulsion aimed at them, and remove them from the scene and the order (the next fighter is up if it was
their turn).

#### Scenario: Clinched can't leave

- **WHEN** a fighter in a clinch with a living opponent tries to leave
- **THEN** it is refused with "can't leave: clinched with <name>"

#### Scenario: Leaving from arm's reach

- **WHEN** A stands next to B, not clinched, and leaves
- **THEN** A has no cell, B is apart from A, and the fight state's `grapples` hold no relation with A

### Requirement: Repeating a move in an unchanged situation costs score

The fight screen SHALL remember, for the fight, how often each fighter has played each action in each situation (a
situation is the names, HP, cells, condition names and grapples of the fighter and their neighbourhood, ignoring
condition timers, `guarding` and `bracing`; with at most 6 fighters within the horizon, everyone), counting every real
turn, the user's included. When suggesting a move (the suggest key and auto turns)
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

#### Scenario: A distant fight does not hide a loop

- **WHEN** a fighter repeats a move in a fixed situation while fighters beyond their horizon keep acting
- **THEN** the repeats accumulate as if nobody else were acting
