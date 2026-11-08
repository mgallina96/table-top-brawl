## MODIFIED Requirements

### Requirement: Gear in the editor

The object form SHALL have a "Wear" section: `slot` (a choice, empty removes `wear`), `stats` (a bonus per stat),
`resistant` (damage types), `mods` (attack and defense rows of a key and a value), `immune` (conditions and damage
types) and `resist`
(condition rows with a check stat and dc), with help on each and only touched fields written. The sheet form SHALL edit
a fighter's starting `worn` as a list of equipment chosen from the common objects or kept as the sheet's own object,
and the sheet lint SHALL show `worn`'s errors.

#### Scenario: A new vest

- **WHEN** the user creates "riot vest" with tags `equipment`, slot body, resistant blunt and AGI −1, and saves
- **THEN** the file's object has `"wear": {"slot": "body", "resistant": ["blunt"], "stats": {"AGI": -1}}`

#### Scenario: Two hats on a sheet

- **WHEN** the user puts a motorcycle helmet and a gas mask in a sheet's starting `worn`
- **THEN** the lint shows the error for two pieces on the head and ctrl+s refuses

## ADDED Requirements

### Requirement: Damage types in the editor

The step form of a `damage` step SHALL edit `type` and `also`; the object form, a hold and a map legend's effect SHALL
edit `damage_type` and `damage_also`; the sheet form and the creature form SHALL edit `resistant` and `immune`. Each
SHALL offer only accepted values and write only touched fields.

#### Scenario: A burning blade

- **WHEN** the user sets a damage step's type to slashing, adds an extra part of 1d4 fire, and saves
- **THEN** the step has `"type": "slashing", "also": [{"dice": "1d4", "type": "fire"}]`

#### Scenario: A resistant creature

- **WHEN** the user ticks `fire` under `immune` in the creature form and saves
- **THEN** the creature's entry has `"immune": ["fire"]`
