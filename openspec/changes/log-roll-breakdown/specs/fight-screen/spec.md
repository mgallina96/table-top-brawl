## ADDED Requirements

### Requirement: The log shows how each roll was made

The fight screen's log SHALL show, for every roll it reports, the total followed by its die and terms in brackets. An action's contest SHALL read `attack 9 (d10 5 + AGI 5 - 1 rattled) vs defense 7 (d10 2 + AGI 5)`, followed by a line `margin 2 -> hit, damage 3` (`-> miss`, `-> crit, damage N`). A scramble contest SHALL read `vs NAME: attack 9 (...) vs defense 10 (...) -> keeps them down` (or `-> beaten`), a check `nerve check: 6 (d10 3 + NRV 5 - 2 rattled) vs 7 -> FAILED`, and an initiative line `Aida: 10 (d10 4 + 6)`. A dry run's lines SHALL show the same.

#### Scenario: A logged jab

- **WHEN** Aida (AGI 5, rattled) jabs Zoie (AGI 5), the dice come up 5 and 2, and the jab deals 3
- **THEN** the log shows `attack 9 (d10 5 + AGI 5 - 1 rattled) vs defense 7 (d10 2 + AGI 5)` and then `margin 2 -> hit, damage 3`

#### Scenario: A flanked miss

- **WHEN** an attack with a flanking ally misses
- **THEN** its attack brackets include `+ 1 flanked by NAME` and the next line ends in `-> miss`

#### Scenario: Initiative

- **WHEN** a fight starts and Aida (initiative 6) rolls a 4
- **THEN** the log shows `Aida: 10 (d10 4 + 6)`
