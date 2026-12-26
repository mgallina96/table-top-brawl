# fighter-portraits Specification

## Purpose
A fighter's own picture as a small mosaic: the portrait file, the sheet's field that names it, the importer that makes it
from a render, and how it reaches the 3D view, which draws it on the fighter's card (web-map-3d).
## Requirements
### Requirement: Portrait files
A portrait SHALL be the file `portraits/<name>.json` of the first setting along the chain that has it, read by
`portraits.load(name)`: `width` and `height` (1 to 128), `palette` (1 to 16 `#rrggbb` colours), `rows` (`height`
strings of `width` characters, each `.` for nothing or a hex digit naming a palette colour) and an optional `source`,
which the game ignores. Anything else SHALL be an error naming the file and what is wrong.

#### Scenario: A valid portrait
- **WHEN** a fixture portrait of 2 x 2 has the palette `["#101010", "#e0b0a0"]` and the rows `[".0", "1."]`
- **THEN** `portraits.load()` returns its size, its palette and its rows

#### Scenario: A colour outside the palette
- **WHEN** a portrait's palette has two colours and a row holds `2`
- **THEN** loading it is an error naming the file and the row

#### Scenario: A row too short
- **WHEN** a portrait of width 4 has a row of 3 characters
- **THEN** loading it is an error naming the file and the row

#### Scenario: From the parent setting
- **WHEN** a setting without the portrait extends one that has it
- **THEN** `portraits.load()` returns the parent's

### Requirement: Sheets can name a portrait
A fighter's sheet MAY have `portrait`, the name of a portrait, and the lint SHALL report one the setting's chain has no
valid file for, naming it. The editor SHALL offer the chain's portraits as the field's choices. The field SHALL change
nothing in the rules or on the flat map.

#### Scenario: An unknown portrait
- **WHEN** a sheet has `"portrait": "nobody"` and no setting of the chain has that file
- **THEN** the lint reports `portrait 'nobody'` and why

#### Scenario: The editor's choices
- **WHEN** the editor shows a sheet's fields in a setting with the portraits `a` and `b`
- **THEN** the `portrait` field offers both

#### Scenario: The flat map unchanged
- **WHEN** a fighter with a portrait and no icon is on the map
- **THEN** their cell holds their label and `figures` has no entry for them

### Requirement: Portraits sent with the map
The map node of a `layers` session SHALL carry `portraits`, each shown fighter's portrait by name (`width`, `height`,
`palette`, `rows`, never `source`), once each, and `portrait_of`, the name by fighter id, for the living and the dead.
A portrait that can't be loaded SHALL be left out, the fighter drawn as without one.

#### Scenario: Two fighters with one portrait
- **WHEN** two fighters on the map name the same portrait
- **THEN** `portraits` holds it once, without `source`, and `portrait_of` has both ids

#### Scenario: A broken file
- **WHEN** a fighter's portrait file is invalid
- **THEN** the node has no entry for it and the map is drawn

### Requirement: The portrait importer
`fights-portrait NAME PICTURE` SHALL make a portrait from a full-body picture on a plain backdrop and write it to the
fighter's setting's `portraits/` folder, naming it in the sheet's `portrait`. The portrait SHALL be 96 rows tall,
cropped to the figure, with at most 16 colours, and the same picture and hints SHALL give the same file. `--hints FILE`
SHALL give the face's box and the cloth's outlines as fractions of the figure's box; they are kept in `source` and
used again when the fighter is imported without `--hints`. `--preview FILE` SHALL write an enlarged PNG and change
neither the portrait nor the sheet. A picture with no figure found, or a missing importer dependency, SHALL end with a
message saying so and write nothing.

#### Scenario: A drawn figure
- **WHEN** a test picture of a figure on a grey backdrop is imported for a fixture fighter
- **THEN** a portrait 96 rows tall with at most 16 colours is written, its corner is `.`, and the sheet names it

#### Scenario: The backdrop between an arm and the body
- **WHEN** the figure's arm encloses a large area of the backdrop
- **THEN** that area is `.` in the portrait

#### Scenario: The fringe stripped
- **WHEN** the figure's skin has a thin blue edge on one side and an orange one on the other
- **THEN** no palette colour is blue or a saturated orange

#### Scenario: Twice the same
- **WHEN** the same picture is imported twice, the second time without `--hints`
- **THEN** the two files are identical

#### Scenario: Only a preview
- **WHEN** the importer runs with `--preview out.png`
- **THEN** the PNG is written and no portrait or sheet changes

#### Scenario: An empty picture
- **WHEN** the picture is one flat colour
- **THEN** the command fails saying it found no figure, and writes nothing

### Requirement: A face suggested, not drawn
The importer SHALL draw the face only in skin tones taken from the picture's own light and shade: each pixel is either
face or hair, never a blend of the two, and no eye, brow or mouth is drawn.

#### Scenario: Dark eyes in a pale face
- **WHEN** the test figure has a pale face with black eyes and black hair around it
- **THEN** every pixel inside the face is a skin tone, those at the eyes at most a darker one, and none is the hair's
  colour

