## ADDED Requirements

### Requirement: Levels in the map form

The map form SHALL show a level bar above the painter, one entry per level (the ground first, named by the map's
`ground_name`), and SHALL paint the level selected. The bar SHALL add a level on top (all open air, using the
legend's open-air entry, added as "open air" with a free glyph when there is none), rename a level (the ground's
rename writes `ground_name`), remove a level (after a confirmation; never the ground) and move a level up or down
(never below the ground). `<` / `>` in the painter SHALL change the level painted. Renaming a glyph, removing a legend
entry and resizing the map SHALL apply to every level. Undo and redo SHALL cover level changes, `ground_name` and
`dark`. The level painted SHALL show the level below faintly through its open-air cells (onion skin).

#### Scenario: A new level

- **WHEN** the author adds a level to a map with no open-air entry and saves
- **THEN** the file has `levels` with one level the map's size, all of a new "open air" entry with `open: true`

#### Scenario: Resizing a leveled map

- **WHEN** the author makes a two-level map one column wider
- **THEN** both levels' rows are one column wider

#### Scenario: Undo a removed level

- **WHEN** the author removes the mezzanine and presses undo
- **THEN** the mezzanine is back with its rows

#### Scenario: Onion skin

- **WHEN** the author paints the mezzanine
- **THEN** its open-air cells show the ground level's tiles faintly

### Requirement: Open air and stairs in the legend panel

The legend entry panel SHALL offer a "between levels" choice (none, open air, stair up) without adding a line to the
panel; it SHALL refuse what the map file refuses (open air with blocks, cost, effects, cover, slide, soft or hidden;
a stair up on the top level's cells), saying why.

#### Scenario: A stair

- **WHEN** the author sets the stair entry's "between levels" to "stair up" and saves
- **THEN** that entry has `"up": true`

#### Scenario: Open air with cover

- **WHEN** the author sets "open air" on an entry that has cover
- **THEN** the change is refused, saying open air can't give cover

### Requirement: Levels in the scenario placer

The scenario placer SHALL show one level at a time with `<` / `>`; an entry, slot or object placed on a level above the
ground SHALL be written with its level (`[x, y, z]`), a zone drawn there with its 5th number, and entries already on a
level SHALL show on that level.

#### Scenario: A slot upstairs

- **WHEN** the author switches the placer to the mezzanine and places the Red slot
- **THEN** the slot's `at` is `[x, y, 1]`

#### Scenario: Read back

- **WHEN** a scenario has an object at `[3, 2, 1]`
- **THEN** the placer shows it on the mezzanine, not on the ground
