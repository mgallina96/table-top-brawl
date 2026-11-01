## ADDED Requirements

### Requirement: The pack is worth what it adds

The system SHALL list `draw` and `use_packed` moves per pack item and `stash` moves per ground object, and value
them on the scale of every other move: a draw as what the drawn object adds over the held one (`weapon_worth`) less a
swap price of 0.5; a stash as half what the object would be worth in hand, or half a consumable's worth to the actor
now, and nothing when it doesn't fit; a use from the pack as the consumable's worth from the hand, its higher cost
counted as stamina. A `stow` SHALL have no worth of its own.

#### Scenario: Draw the better weapon

- **WHEN** an AI fighter with STR 6 holds nothing, has a baseball bat in the pack, and a foe two cells away
- **THEN** its move is `draw` of the bat, or a move that ends holding it

#### Scenario: No swapping back

- **WHEN** an AI fighter holding a baseball bat with a kitchen knife in the pack plays three turns against a foe
- **THEN** it never draws the knife

#### Scenario: Bandage from the belt

- **WHEN** an AI fighter holding a bat, bleeding, with a bandage in the pack and no foe within reach
- **THEN** its move is `use_packed` of the bandage

#### Scenario: Nothing to stash

- **WHEN** an AI fighter with a full pack stands on a bandage
- **THEN** no `stash` of the bandage is among its moves' worths above nothing
