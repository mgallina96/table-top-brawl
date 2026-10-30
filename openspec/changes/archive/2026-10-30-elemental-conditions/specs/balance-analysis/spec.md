## ADDED Requirements

### Requirement: Scenarios arrange stacking conditions

The system SHALL have `balance.scenario()` give a character a stacking condition (`bleeding`, `burning`, `poisoned`) as
a one-instance list (`[3]`), never an integer, and SHALL arrange `self_has`/`target_has` of `burning` and `wet` and
`holding_tag: molotov` from the shipped objects, so that every shipped action is legal in its scenario.

#### Scenario: put_out is legal

- **WHEN** `scenario()` is built for `put_out`
- **THEN** the actor has `burning` as a list, is not clinched, and `why_not()` allows it

#### Scenario: smother and throw_firebomb

- **WHEN** `scenario()` is built for `smother` and for `throw_firebomb`
- **THEN** the target burns, and the actor holds a molotov, respectively, and both are legal
