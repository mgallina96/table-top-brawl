## MODIFIED Requirements

### Requirement: Landing a compulsion

On a hit with margin at least `min_margin`, on a living defender, the defender SHALL get the `compelled` condition with
a timer of `turns`. Their status SHALL get a copy of the compulsion (the compeller's id as `by`, which action, the
category and action ids, the forced target's id, fallback, resist, broken_by_damage), and `<id>:compelled` SHALL be
raised. A new compulsion SHALL replace any previous one. When the forced target dies or leaves the fight, every
compulsion naming their id SHALL lose its target (`forget_target()`).

#### Scenario: Replaced

- **WHEN** a compelled character is compelled again by someone else
- **THEN** only the new compulsion applies

#### Scenario: Ids, not names

- **WHEN** "Aida Grassi" (`aida_grassi.json`) lands `compel_duel` (target `actor`) on "Zoie Ross" (`zoie_ross.json`)
- **THEN** Zoie's `compelled` has `by` and `target` `aida_grassi`, and the flags include `zoie_ross:compelled`

#### Scenario: The target flees

- **WHEN** Zoie is compelled to go after Aida and Aida flees
- **THEN** Zoie's compulsion has no target
