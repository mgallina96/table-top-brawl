## ADDED Requirements

### Requirement: Tag-gated actions are reported

Every rating SHALL report the character's own actions that can never be used against the reference opponents
because those opponents lack a tag the action requires of its defender (`target_tags` or every entry of
`target_tags_any` unmet), and the share of the character's own actions they make up.

#### Scenario: A move that needs a tagged target

- **WHEN** a character with an own action requiring `target_tags: ["female"]` is rated
- **THEN** the rating lists that action as unusable on the ladder and reports its share of the own actions

#### Scenario: Nothing gated

- **WHEN** a character none of whose own actions requires a defender tag is rated
- **THEN** the rating reports no gated actions and a share of zero

### Requirement: Tagged ladder

The rating SHALL be able to play the ladder against reference opponents carrying the tags the character's actions
ask of a defender (every `target_tags` entry and the first entry of each `target_tags_any`), never a tag that one of
the character's actions excludes with `target_tags_not`, using the same seeds as the plain ladder, and report that
level next to the plain one. Without the option, the plain ladder and its numbers SHALL be unchanged.

#### Scenario: Gated moves get used

- **WHEN** a character with a defender-tag action is rated on the tagged ladder
- **THEN** that action appears among the actions used in the breakdown

#### Scenario: Excluded tags are never given

- **WHEN** one action asks for a defender tag that another of the character's actions excludes
- **THEN** the reference opponents don't get that tag

#### Scenario: Default unchanged

- **WHEN** a character is rated without the tagged option
- **THEN** the level is identical to the rating before this change
