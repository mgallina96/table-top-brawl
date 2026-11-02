## ADDED Requirements

### Requirement: Peaceful places

A place SHALL accept `peace` (default false): the place opens in peace (`peace-mode`). The world lint SHALL refuse a
peaceful place whose scenario's map has no exit cell ("<place>: a peaceful place needs an exit to leave by"), and warn
about `once` or `done_text` on a peaceful place, which is never done.

#### Scenario: No way out

- **WHEN** a peaceful place's scenario is on a map with no exit cell
- **THEN** the world lint has the error "tavern: a peaceful place needs an exit to leave by"

#### Scenario: Once means nothing here

- **WHEN** a peaceful place has `"once": true`
- **THEN** the world lint warns that a peaceful place is never done
