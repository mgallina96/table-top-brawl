## MODIFIED Requirements

### Requirement: Map records

A map SHALL have a non-empty `name`, non-empty `rows` of equal length, and a `legend` mapping single-character glyphs
to `{name, tags, blocks?, cost?, opaque?, cover?, effects?, tile?, light?, light_color?}` (name non-empty, tags snake_case,
blocks a boolean, default false, cost an integer of 1 or more, opaque a boolean, tile a snake_case tile name, light an
integer from 1 to 8 (`schema.LIGHT_MAX`), light_color `#rrggbb`, cover 1 or 2); `light_color` without `light`, and a hidden entry with
a `light` or a `cover`, SHALL be rejected. Each effect SHALL have `when` in `enter`, `stay`, `shoved`, an
optional `check` `{stat, dc}` (a stat or `A|B`, an integer dc), at least one of `conditions` (entries as in `on_hit`)
and `damage` (dice), and an optional non-empty `text` without digits. Every glyph used in a row SHALL be in the legend,
except `.` (floor). At least one cell SHALL not block. Unknown keys SHALL be rejected. The shipped `data/maps/*.json` SHALL
validate (`tests/test_data.py`).

#### Scenario: Ragged rows

- **WHEN** a map has rows of length 10 and 9
- **THEN** it is rejected with "rows must all have the same length"

#### Scenario: Nowhere to stand

- **WHEN** a map's rows are all `#` and `#` blocks
- **THEN** it is rejected with "the map has no cell to stand on"

#### Scenario: A free cell

- **WHEN** a legend entry has `cost: 0`
- **THEN** it is rejected with "legend 'h': cost must be an integer >= 1"

#### Scenario: An effect that does nothing

- **WHEN** an effect has `when: enter` and neither conditions nor damage
- **THEN** it is rejected with a message naming the glyph and saying an effect needs conditions or damage

#### Scenario: Numbers in the text

- **WHEN** an effect's `text` is "takes 3 cuts"
- **THEN** it is rejected because the narrator's words carry no digits

#### Scenario: A light too far

- **WHEN** a legend entry `f` has `light: 9`
- **THEN** it is rejected with "legend 'f': light must be an integer from 1 to 8"

#### Scenario: A colour with no light

- **WHEN** a legend entry `f` has `light_color: "#ff0000"` and no `light`
- **THEN** it is rejected with "legend 'f': light_color needs a light"

#### Scenario: A glowing trap

- **WHEN** a hidden entry `f` has `light: 2`
- **THEN** it is rejected with "legend 'f': a hidden entry can't give light (it would give itself away)"

#### Scenario: Cover out of range

- **WHEN** a legend entry has `"cover": 3`
- **THEN** the map is rejected, naming the entry's `cover`

#### Scenario: Hidden cover

- **WHEN** a hidden entry has `"cover": 1`
- **THEN** it is rejected with "a hidden entry must look like floor"
