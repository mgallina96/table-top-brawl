## ADDED Requirements

### Requirement: Worn gear in the fight state

Each fighter's status in `fight.state` SHALL hold its `worn` list, and the file SHALL be written one version above
`character-inventory`'s (7). A version-6 `fight.state` SHALL open with an empty `worn` for every fighter and be
written as version 7 at its next change.

#### Scenario: A version-6 fight resumed

- **WHEN** a folder's version-6 `fight.state` has Marco with a pack and no `worn`, and the fight is resumed
- **THEN** Marco keeps the pack and wears nothing, and the next write has `"version": 7`
