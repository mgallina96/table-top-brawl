## MODIFIED Requirements

### Requirement: Auto turns play themselves

When an auto fighter's turn begins and auto-play isn't paused, the fight screen SHALL pick the AI's suggested move (the
same pick as the suggest key, including the object to pick up and the compel target) in a background worker so the
screen stays responsive, log the AI's explanation, and act it as a real turn after a short delay. A scheduled or
computing auto turn SHALL do nothing if, by the time it lands, the fight is over, auto-play is paused, the turn has
changed or the app is closing. While an AI pick is being computed Act and Dry run SHALL stay disabled.

#### Scenario: The auto fighter answers

- **WHEN** A (user-played) acts and B (auto) is next
- **THEN** B's turn is played without input, its sheet is saved and the log shows the AI's reason before the outcome

#### Scenario: Stale timer

- **WHEN** an auto turn is scheduled and the user pauses auto-play before it fires
- **THEN** no action is played when the timer fires

#### Scenario: The screen stays responsive

- **WHEN** an AI pick takes a second to compute
- **THEN** keys (map toggle, pause, quit) are handled meanwhile, and the result is applied when it is ready

#### Scenario: A stale result is dropped

- **WHEN** the user pauses auto-play while a pick is being computed
- **THEN** no action is played when it lands

### Requirement: Auto-play stops instead of looping

Auto-play SHALL pause, with a log line saying why, when every fighter still able to act is an auto fighter and they are
all allies; when the suggested move is blocked or there is no legal move; and after a fixed cap of consecutive rounds
(30) of auto turns with no user turn in between, a round being one pass through the turn order. The fight's own end
SHALL work as for user-played fights.

#### Scenario: Fight to the end

- **WHEN** two enemy auto fighters fight
- **THEN** the fight reaches its end (someone down, dead or out cold) within the cap of auto rounds

#### Scenario: Only allies left

- **WHEN** the only fighters left able to act are auto fighters on the same side
- **THEN** auto-play pauses and the log says there is nobody left to fight

#### Scenario: Nothing but waiting

- **WHEN** the auto fighters' best moves are only waiting
- **THEN** auto-play pauses at the cap instead of running forever

#### Scenario: A big fight is not cut short

- **WHEN** 30 fighters are all auto
- **THEN** auto-play runs 30 rounds (900 turns) before the cap pauses it, not 200 turns

### Requirement: Repeating a move in an unchanged situation costs score

The fight screen SHALL remember, for the fight, how often each fighter has played each action in each situation (a
situation is the names, HP, range map, cells and condition names of the fighter and their neighbourhood, ignoring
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
