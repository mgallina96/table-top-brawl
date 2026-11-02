## ADDED Requirements

### Requirement: A stack in the pack

A stackable object's weight SHALL be its weight (as given or derived) times `ceil(count / bundle)`. A pack's fit rule
SHALL use that weight, and a stack that doesn't fit whole SHALL go in as the largest count that fits when it is
picked up, stashed or looted (stowing and drawing move a whole object). A starting pack's equal stacks SHALL be merged
when the fighter joins.

#### Scenario: Light money

- **WHEN** the weights of money with counts 1, 100 and 101 (weight 1, bundle 100) are asked
- **THEN** they are 1, 1 and 2

#### Scenario: A purse in two pockets

- **WHEN** a sheet's starting pack holds money `"count": 20` twice
- **THEN** the fighter joins with one money entry of `"count": 40`

### Requirement: The dead drop their money

When a fighter dies, their pack's stacks SHALL drop as the rest of the pack does and merge with the same stacks on
their cell. A fighter who goes down, passes out or goes prone SHALL keep their money.

#### Scenario: Down, not dead

- **WHEN** A with money `"count": 15` in the pack goes down
- **THEN** A's pack still has the money and the ground has none
