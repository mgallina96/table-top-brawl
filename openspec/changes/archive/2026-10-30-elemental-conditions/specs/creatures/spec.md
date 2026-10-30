## ADDED Requirements

### Requirement: Shipped creatures that burn and poison

The `devil`'s `hellfire_claw` SHALL give `burning` (not bleeding) on a margin of 2 or more; the `plague_rat`'s `dirty_bite`
SHALL give `poisoned` on a margin of 2 or more, after its bleeding; the `kunoichi`'s `poison_needle` SHALL give `poisoned`
on a margin of 2 or more, after `slowed`.

#### Scenario: Hellfire

- **WHEN** the devil's `hellfire_claw` hits with margin 2
- **THEN** the defender has one burning instance and no bleeding from it

#### Scenario: The needle

- **WHEN** the kunoichi's `poison_needle` hits with margin 3
- **THEN** the defender is slowed and poisoned
