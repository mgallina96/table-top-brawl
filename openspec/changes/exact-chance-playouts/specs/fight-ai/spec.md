## ADDED Requirements

### Requirement: Exact-chance playouts

The system SHALL offer, behind a profile switch (`Budget.exact`), playouts that resolve each move and each played turn
once per outcome branch instead of sampling: the attack and defense pair by margin classes (miss, hit, crit, and each
`min_margin` the action's effects use) weighted by their exact share of the 100 pairs with the turn's modifiers;
damage and heal rolls by their exact distribution, with a branch for every value that crosses a threshold (down, dead,
the nerve check, waking, breaking a compulsion) and up to three quantile bands otherwise; other checks as pass and
fail at their difficulty. Branches leading to the same scene SHALL be merged. A move's score SHALL be the
weight-averaged change of the evaluation. Beyond `MAX_BRANCHES` per move the remaining uncertainty SHALL be sampled,
and the explanation SHALL say "sampled". Everything SHALL go through `resolve()`, and the scene and ground pool SHALL
be unchanged.

#### Scenario: A single jab

- **WHEN** the exact playout of a jab at depth 0 is computed between two baselines of 5
- **THEN** its branch weights sum to 1 and its hit weight equals `balance.odds()`'s hit share

#### Scenario: Matches sampling

- **WHEN** the exact score of every shipped action's scenario is compared with the mean of 10 000 sampled runs
- **THEN** they agree within the sampling tolerance

#### Scenario: No luck

- **WHEN** the same scene is asked with different playout seeds
- **THEN** the exact scores are identical

#### Scenario: The cap

- **WHEN** a move's branches would exceed `MAX_BRANCHES`
- **THEN** the rest is sampled and the move's explanation says "sampled"
