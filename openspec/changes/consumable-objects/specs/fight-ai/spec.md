## ADDED Requirements

### Requirement: A consumable is worth what it does

The system SHALL value using a consumable by the effects its `use_held` step expects on the person it is used on, on
the same scale as any other move: the healing counted only up to the HP that person is missing, getting back up as
the harm of being down, stamina gained or taken as stamina, each condition ended by its harm, and each downside (a
condition given, HP lost) by its harm times the chance that person fails its check (1 without a check). Using it on a
foe SHALL count as helping the foe.

#### Scenario: Painkillers when hurt

- **WHEN** an AI fighter at 4 of 20 HP holds painkillers and no foe is within reach
- **THEN** its move is `use_item`

#### Scenario: Painkillers at full health

- **WHEN** an AI fighter at full HP holds painkillers
- **THEN** `use_item` is worth nothing to it and is not its move

#### Scenario: Moonshine for the sturdy

- **WHEN** two AI fighters out of reach of any foe, at 1 of 10 stamina, each hold moonshine (6 stamina, poisoned
  unless END meets 9), one with END 8 and one with END 1
- **THEN** the END 8 fighter's move is `use_item`, and the moonshine is worth less to the END 1 fighter than to the
  END 8 one

#### Scenario: Not for the enemy

- **WHEN** an AI fighter holds smelling salts next to an unconscious foe
- **THEN** its move is not `use_item_on` that foe
