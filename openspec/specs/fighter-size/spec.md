# fighter-size Specification

## Purpose
TBD - created by archiving change fighter-size. Update Purpose after archive.
## Requirements
### Requirement: Size and footprint

A sheet and a creature template SHALL have a `size`: `small`, `medium` (the default when absent), `large` or `huge`,
in that order from smallest. A fighter SHALL take a square of cells from its `position`, which is the square's
top-left cell: 1 cell for small and medium, 2×2 for large, 3×3 for huge. Size SHALL change no roll, damage, reach or
speed.

#### Scenario: A cyclops takes four cells

- **WHEN** a large cyclops stands at 5,5
- **THEN** its cells are 5,5, 6,5, 5,6 and 6,6

#### Scenario: A rat is still one cell

- **WHEN** a small rat stands at 2,2
- **THEN** its only cell is 2,2, and it is smaller than a medium fighter

#### Scenario: No size given

- **WHEN** a sheet has no `size`
- **THEN** it is medium

### Requirement: Nobody moves or holds someone bigger

An action SHALL be refused against a target bigger than the actor when it would throw, push or drag them ("cyclops is
too big to throw", "... to move") or pin them or put them in a hold ("cyclops is too big to pin", "... to hold"),
whatever the action's requirements say. Clinching a bigger target SHALL stay allowed. Against a target of the same
size or smaller nothing SHALL change.

#### Scenario: Throwing a cyclops

- **WHEN** a medium fighter clinched with a large cyclops asks for the common throw on it
- **THEN** it is refused ("cyclops is too big to throw")

#### Scenario: Hanging on

- **WHEN** a medium fighter next to a large cyclops grabs it
- **THEN** the grab is legal and, on a hit, they are clinched

#### Scenario: The cyclops throws you

- **WHEN** the cyclops, clinched with a medium fighter, throws them
- **THEN** the throw is legal

### Requirement: Size in requirements

An action's `requires` SHALL accept `self_size` and `target_size`, each `{min, max}` by size name (both inclusive,
either optional), and `target_vs_self`, one of `smaller`, `not_larger`, `same`, `not_smaller` and `larger`, comparing
the target's size with the actor's. An unmet one SHALL refuse the action with a reason naming the sizes ("needs a
target smaller than you (cyclops is large)"). `balance.scenario()` SHALL set the pair's sizes so the action is legal.

#### Scenario: Holding something smaller

- **WHEN** a large cyclops with STR 10 asks for `hold_creature` on a medium thug, and on a large devil
- **THEN** the first is legal and the second is refused ("needs a target smaller than you (devil is large)")

#### Scenario: Only the huge stomp

- **WHEN** an action has `self_size: {min: "huge"}` and a large fighter asks for it
- **THEN** it is refused ("needs you huge (you are large)")

### Requirement: Size tags become size

Loading a sheet or a creature template SHALL move a `small`, `medium` or `large` tag to `size` (`medium` written as
no `size`) and remove the size words from `tags`. Loading an action SHALL rewrite size words in `self_tags`,
`self_tags_any`, `target_tags` and `target_tags_any` as size requirements, the pair `self_tags: [large]` and
`target_tags_any: [small, medium]` as `self_size: {min: large}` and `target_vs_self: smaller`. Both migrations SHALL be
idempotent, and the shipped data SHALL carry `size` and no size tags.

#### Scenario: An old creature

- **WHEN** a creature template has `"tags": ["male", "large"]`
- **THEN** it loads with `"size": "large"` and `"tags": ["male"]`

#### Scenario: The old hold_creature

- **WHEN** an action has `"self_tags": ["large"], "target_tags_any": ["small", "medium"]`
- **THEN** it loads with `"self_size": {"min": "large"}, "target_vs_self": "smaller"` and no tag requirements

#### Scenario: The shipped data

- **WHEN** every shipped sheet, creature and action is read raw
- **THEN** none has a size word in its tags or tag requirements

