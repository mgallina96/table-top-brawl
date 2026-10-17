## ADDED Requirements

### Requirement: Varied AI picks in the fight screen

The fight screen SHALL use the varied pick for the suggest key and auto turns, with its own AI random generator
(seeded from the fight's seed, separate from the dice, so the dice sequence never changes), drawing once per turn so
the suggestion shown and the move played agree; the explanation SHALL say "picked among N close calls" when N > 1 and
show the recency part.

#### Scenario: Same seed, same fight

- **WHEN** the same fight is played twice with `--seed 7` and every fighter AI-played
- **THEN** both logs are identical

#### Scenario: The dice don't move

- **WHEN** a seeded fight is played with variety on and off
- **THEN** the dice drawn for the first turn are the same in both

#### Scenario: Suggest then play

- **WHEN** `i` is pressed and then the auto turn plays
- **THEN** the move played is the one suggested
