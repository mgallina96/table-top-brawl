## ADDED Requirements

### Requirement: Ratings in a scene

The rating SHALL accept a set of scene tags that every rated fight is played in (both fighters, every legality
check and every AI choice), defaulting to no tags. With no tags given, results SHALL be identical to the ratings
without this option.

#### Scenario: Default stays bare

- **WHEN** a character is rated without scene tags
- **THEN** the result is identical to the rating before scene tags existed

#### Scenario: Wall actions come up

- **WHEN** a character whose own actions need the `wall` tag is rated with `wall` in the scene
- **THEN** those actions appear among the actions used in the breakdown

#### Scenario: Fleeing needs an open scene

- **WHEN** a rated fight is played without the `open` tag
- **THEN** no fighter can use `flee` in it

### Requirement: Scene level next to the bare level

The rating SHALL be able to report a second level with the standard scene (`wall`, `blinding`, `open`) next to
the bare level, using the same duel seeds, and SHALL skip the second ladder when none of the character's actions
needs any of those tags.

#### Scenario: Scene-dependent character

- **WHEN** a character with scene-gated actions is rated with the scene report on
- **THEN** both a bare level and a scene level are reported

#### Scenario: Nothing to gain

- **WHEN** a character none of whose actions needs a scene tag is rated with the scene report on
- **THEN** only the bare level is computed and the report says the scene doesn't apply
