## MODIFIED Requirements

### Requirement: The AI reckons with gear

The AI SHALL see equipment through the rules it already asks: the roll parts in its odds, the target's resistance and
immunity by damage type in the damage it expects, and the chance a condition gets through immunity and resistance in
the harm it expects. It SHALL list `wear` for an equipment piece in its pack whose slot is free, worth the piece's
estimated value, only when no foe is within reach, and SHALL give `take_off` no worth.

#### Scenario: Not poisoning the masked

- **WHEN** an AI fighter holding a poisoned dagger faces a foe wearing a gas mask
- **THEN** the expected harm of a hit includes no poisoning

#### Scenario: Armour lowers the expected damage

- **WHEN** an AI fighter's shot with a pistol is weighed against a foe without gear and against the same foe in a
  kevlar vest
- **THEN** the expected damage against the vest is half, rounded down per roll and at least 1

#### Scenario: Gearing up

- **WHEN** an AI fighter has a motorcycle helmet in the pack, nothing on the head and no foe within reach
- **THEN** its move is `wear` of the helmet
