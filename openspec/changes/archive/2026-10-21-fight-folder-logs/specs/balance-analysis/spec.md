## ADDED Requirements

### Requirement: The narrator's parenthesis stays short

The lint SHALL warn, and never error, when the text the narrator line shows in parentheses after an action's name is
longer than 100 characters. That text is the action's `narration` when set, else its `description`. The warning SHALL
name the action, the field the text came from, and its length. It applies to common actions, sheets' own actions and
creature templates' actions.

#### Scenario: A long description without narration

- **WHEN** an action has no `narration` and a 164-character `description`
- **THEN** the lint warns "red_zone_flurry: the narrator's text (description) is 164 characters; keep it to 100 or
  add a shorter narration", and the editor still saves it

#### Scenario: A short narration covers a long description

- **WHEN** an action has a 164-character `description` and a 40-character `narration`
- **THEN** there is no warning

#### Scenario: The limit itself

- **WHEN** the text is exactly 100 characters
- **THEN** there is no warning
