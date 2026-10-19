## ADDED Requirements

### Requirement: Every roll carries its parts

The system SHALL record, next to every d10 total in an outcome record, the terms that made it, as a list of `[label, value]` pairs whose values sum to the total: the die first (`["d10", N]`), then the stat that counted (for `STR|AGI`, the higher, by name), then each other term by name (`to hit`, each condition with its own modifier, `knocked down xN`, `out of stamina` (the −2 at 0 stamina; the `winded` condition keeps its own name), `range`, `charge`, `flanked by NAME`, `escape penalty`, `cornered`, a stance by name, `rattled`), leaving out terms of 0. An action's record SHALL carry `attack_parts` and `defense_parts` beside `attack_roll` and `defense_roll`; each `contests` entry SHALL carry its own `attack_parts` and `defense_parts`; each check (`nerve_check`, `yield_check`, `pass_out_check`, `resist_check`, a terrain record's `check`) SHALL carry `parts` beside its `roll`. Recording the parts SHALL NOT change which dice are drawn, in what order, or any total, and the `summary` SHALL stay free of numbers.

#### Scenario: A rattled jab

- **WHEN** A (AGI 5, rattled) jabs B (AGI 5) with `attack: AGI`, `defense: AGI`, and the dice come up 5 and 2
- **THEN** `attack_roll` is 9 with `attack_parts` `[["d10", 5], ["AGI", 5], ["rattled", -1]]`, `defense_roll` is 7 with `defense_parts` `[["d10", 2], ["AGI", 5]]`, and `margin` is 2

#### Scenario: The higher stat counts

- **WHEN** an action with `attack: "STR|AGI"` is used by someone with STR 4 and AGI 6
- **THEN** `attack_parts` has `["AGI", 6]` and no STR term

#### Scenario: A stance absorbs

- **WHEN** a strike hits a guarding defender
- **THEN** `defense_parts` ends with `["guarding", 3]`

#### Scenario: A nerve check

- **WHEN** a rattled fighter with NRV 5 makes a nerve check and the die comes up 3
- **THEN** `nerve_check` is `{"roll": 6, "needed": 7, "passed": false, "parts": [["d10", 3], ["NRV", 5], ["rattled", -2]]}`

#### Scenario: Parts always add up

- **WHEN** many seeded fights are simulated
- **THEN** in every record each `parts` list sums to its total, and the outcomes are the same as without the parts
