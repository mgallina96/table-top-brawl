## ADDED Requirements

### Requirement: A preset's pack

A scenario preset SHALL accept a `pack` (a list of object records) that replaces its sheet's or creature's starting
pack in that scenario, its equal stacks merged at join. The scenario lint SHALL check it as a sheet's starting pack
(over capacity, a bulky object) and SHALL warn about an object without a `value` in it ("barman: hip flask has no
value: it is not for sale").

#### Scenario: Stock behind the bar

- **WHEN** the barman's preset has `"pack": [painkillers, hip flask, money with "count": 60]`
- **THEN** he joins with those three items and not his sheet's own pack

#### Scenario: Free stock

- **WHEN** a preset's pack holds a hip flask with no `value`
- **THEN** the scenario lint warns "barman: hip flask has no value: it is not for sale"
