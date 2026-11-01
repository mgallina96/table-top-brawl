## ADDED Requirements

### Requirement: Gear in the editor

The object form SHALL have a "Wear" section: `slot` (a choice, empty removes `wear`), `stats` (a bonus per stat),
`soak` (per kind), `mods` (attack and defense rows of a key and a value), `immune` (conditions) and `resist`
(condition rows with a check stat and dc), with help on each and only touched fields written. The sheet form SHALL edit
a fighter's starting `worn` as a list of equipment chosen from the common objects or kept as the sheet's own object,
and the sheet lint SHALL show `worn`'s errors.

#### Scenario: A new vest

- **WHEN** the user creates "riot vest" with tags `equipment`, slot body, soak blunt 2 and AGI −1, and saves
- **THEN** the file's object has `"wear": {"slot": "body", "soak": {"blunt": 2}, "stats": {"AGI": -1}}`

#### Scenario: Two hats on a sheet

- **WHEN** the user puts a motorcycle helmet and a gas mask in a sheet's starting `worn`
- **THEN** the lint shows the error for two pieces on the head and ctrl+s refuses
