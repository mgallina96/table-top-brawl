## MODIFIED Requirements

### Requirement: Tileset records

A tileset SHALL have a non-empty `name`, `tiles` (name → `{glyph?, fg?, bg?, variants?, checker?, join?, lines?,
light?, light_color?, liquid?, wet?, height?, inset?, face?}`, `glyph` (absent: the map's glyph doubled) and each variant exactly two single-width characters,
colours `#rrggbb` or `default`, `lines` `double`, `single` or `heavy`, `light` and `light_color` as on a legend entry,
`light_color` without `light` rejected, `liquid` `water` or `lava`, `wet` `water` or `oil` (wet-surfaces: a shallow
wet floor, display only), a tile with both `liquid` and `wet` rejected, `height` a number from 0 to 3 (cells, the 3D view's: 0 flat), `inset` a number from 0 to 0.45, `face` one of `brick`, `stone`, `plank`, `rib`, `cone`, `felt` and `plain`, `inset` or `face` without `height` rejected), `defaults` (ordered rules `{tags?, blocks?, tile}`, the last without
conditions), a `floor` tile name, `objects` (ordered rules `{tags?, glyph, fg?}`, the last without tags) and the
optional `sides` palette, `side_sample` (`label` or `square`), `braille` (a boolean) and `overview` colours (`floor`,
`block`, `feature`); every tile a rule names SHALL exist. A legend entry MAY name a
`tile`; a name the active tileset lacks SHALL be a map lint warning, not an error. A legend entry MAY name `under`
(wet-surfaces: the floor under a wet entry, a tile name); a name the active tileset lacks, `under` on an entry whose
tile has no `wet`, and `under` naming a tile that has `wet` or `liquid` SHALL be map lint warnings, not errors. The shipped tilesets SHALL validate
and every shipped map's features SHALL resolve to a tile (`tests/test_data.py`).

#### Scenario: A double-width glyph

- **WHEN** a tile's glyph is "🧱 "
- **THEN** the tileset is rejected with "glyph '🧱' is not single-width"

#### Scenario: No catch-all

- **WHEN** a tileset's last default rule has tags
- **THEN** it is rejected because some feature might get no tile

#### Scenario: A tile without a glyph

- **WHEN** a tile is `{"fg": "#888888"}`
- **THEN** the tileset is accepted and the tile draws the map's glyph doubled

#### Scenario: A liquid tile

- **WHEN** a tile is `{"glyph": "≈≈", "fg": "#5ab0e0", "bg": "#10263a", "liquid": "water"}`
- **THEN** the tileset is accepted

#### Scenario: An unknown liquid

- **WHEN** a tile's `liquid` is "oil"
- **THEN** the tileset is rejected, naming `liquid` and the values `water` and `lava`

#### Scenario: The shipped liquids

- **WHEN** the shipped `dark` and `light` tilesets are loaded
- **THEN** their `water` tile has `"liquid": "water"`, they have a `lava` tile with `"liquid": "lava"`, and Dragon's
  Lair's lava fissure and Foundry Floor's slag channel name `"tile": "lava"`

#### Scenario: A wet tile

- **WHEN** a tile is `{"glyph": "~ ", "fg": "#5a8ab0", "wet": "water"}`
- **THEN** the tileset is accepted

#### Scenario: An unknown wet surface

- **WHEN** a tile's `wet` is "lava"
- **THEN** the tileset is rejected, naming `wet` and the values `water` and `oil`

#### Scenario: Wet and liquid at once

- **WHEN** a tile has `"liquid": "water"` and `"wet": "water"`
- **THEN** the tileset is rejected

#### Scenario: The shipped wet tiles

- **WHEN** the shipped `dark` and `light` tilesets are loaded
- **THEN** their `puddle` tile has `"wet": "water"`, they have an `oil_spill` tile with `"wet": "oil"`, the Grocery
  Store's "a spill of cooking oil" names `"tile": "oil_spill"`, and every shipped legend entry whose tile is wet names
  an `under` the tileset has

#### Scenario: A floor that isn't there

- **WHEN** a puddle entry names `"under": "marble"` and the tileset has no `marble` tile
- **THEN** the map lints with a warning naming `under` and `marble`, and loads

#### Scenario: A floor under a dry entry

- **WHEN** an entry whose tile is `floor` names `"under": "asphalt"`
- **THEN** the map lints with a warning that `under` is only for a wet tile

#### Scenario: A standing tile

- **WHEN** a tile is `{"glyph": "▤▤", "fg": "#d09a5c", "bg": "#3b2814", "height": 0.5, "inset": 0.06, "face": "plank"}`
- **THEN** the tileset is accepted

#### Scenario: Too tall

- **WHEN** a tile's `height` is 4
- **THEN** the tileset is rejected, naming `height`

#### Scenario: An unknown face

- **WHEN** a tile's `face` is "marble"
- **THEN** the tileset is rejected, naming `face` and the faces it accepts

#### Scenario: A face with no height

- **WHEN** a tile has `"face": "brick"` and no `height`
- **THEN** the tileset is rejected
