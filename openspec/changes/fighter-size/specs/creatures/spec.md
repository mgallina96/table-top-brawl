## ADDED Requirements

### Requirement: Shipped creature sizes

The shipped creatures SHALL carry `size`: the rat, the plague rat and the swarm bot `small`; the cyclops and the devil
`large`; every other creature medium (no `size`). An instance sheet spawned from a template SHALL take its size.

#### Scenario: Spawning the devil

- **WHEN** the devil is spawned into a fight on a free 2×2 square at 3,3
- **THEN** its sheet is large and it covers 3,3 to 4,4

#### Scenario: Nowhere to put the devil

- **WHEN** the devil is spawned on a map where no 2×2 square is free
- **THEN** it is refused with the reason that there is no room for a large creature
