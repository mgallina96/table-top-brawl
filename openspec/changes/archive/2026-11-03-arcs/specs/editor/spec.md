## ADDED Requirements

### Requirement: Arcs in the world form

The editor's world form SHALL list the world's arcs and edit each one's `id`, `campaign` (chosen among the setting's
campaigns), `start` (talk, begin, a flag or a place) and `places` (one row per step of the campaign, each with a place
chosen among the world's places), with the world lint live. The campaign form SHALL edit a step's `deadline` and offer
`late` as a `next` option's result.

#### Scenario: Placing the story

- **WHEN** the creator adds an arc on the Night Shift campaign and picks a place for each of its three steps
- **THEN** saving writes the arc with its `places`, and the lint shows no error

#### Scenario: A step left out

- **WHEN** the creator leaves `mezzanine` without a place
- **THEN** the form shows "arcs: night_shift: step 'mezzanine' has no place" and refuses to save
