## MODIFIED Requirements

### Requirement: Bloodied labels in the browser

Each entry of the map's `living` SHALL carry the fighter's HP share (HP ÷ max HP, rounded to 0.05) as its 4th
element, and every `living` and `lying` entry SHALL carry the fighter's material and blood colour when they are not
plain blood in the tileset's colour. With the flag on, the client SHALL stain a living fighter's label below a share
of 0.5, with blotches and short runs drawn only over the label's glyphs, more of them the lower the share, in the
look of the fighter's material: blood in their colour (dark red by default), ichor green with clots, oil dark and
glossy, bone as pale chips with no liquid, ash as grey smudges. A fighter drawn as an icon SHALL get the same stain
over the icon's shape. Nothing SHALL move. A dead fighter's lying label or icon SHALL keep a full stain.

#### Scenario: Below half

- **WHEN** a living fighter has 9 HP of 20
- **THEN** their `living` entry carries 0.45, and with the flag on their label is stained

#### Scenario: Healthy

- **WHEN** a living fighter has 14 HP of 20
- **THEN** their label is drawn as today

#### Scenario: Dead

- **WHEN** a fighter dies and their label lies on the map, no longer among the `living`
- **THEN** with the flag on their lying label is stained in full

#### Scenario: A machine leaking oil

- **WHEN** the war colossus (`gore: oil`, `blood: #1a4fd0`) is below half its HP, with the flag on
- **THEN** its `living` entry carries its material and colour, and its stain is drawn in that colour, not dark red

#### Scenario: An icon bleeds too

- **WHEN** a fighter drawn as an icon is below half their HP, with the flag on
- **THEN** the icon is stained over its shape, and the cells around it are not

## ADDED Requirements

### Requirement: Stained covers in the browser

With the flag on, the client SHALL stain the glyph of a partial-cover cell that holds `stain` marks, over the
glyph's shape only, in the look of the marks' material and colour, more for more stains (one light, three or more
full), aged as blood on the floor is. With the flag off, a cover SHALL be drawn as today.

#### Scenario: Blood on the sandbags

- **WHEN** a cover cell holds two `stain` marks of plain blood, with the flag on
- **THEN** its glyph is drawn stained, more than with one and less than with three

#### Scenario: Flag off

- **WHEN** the same cell is drawn with the flag off
- **THEN** its glyph is drawn as today
