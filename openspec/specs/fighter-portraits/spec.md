# fighter-portraits Specification

## Purpose
A fighter's own picture as a small mosaic: the portrait file, the sheet's field that names it, the importer that makes it
from a render, and how it reaches the 3D view, which draws it on the fighter's card (web-map-3d).
## Requirements
### Requirement: Portrait files
A portrait SHALL be the file `portraits/<name>.json` of the first setting along the chain that has it, read by
`portraits.load(name)`: `width` and `height` (1 to 128), `palette` (1 to 16 `#rrggbb` colours), `rows` (`height`
strings of `width` characters, each `.` for nothing or a hex digit naming a palette colour), an optional `parts` and an
optional `source`, which the game ignores. `parts` SHALL hold `scale` (2: its pixels to one of the portrait's), `joints` (the ten points `neck`, `pelvis`,
and the left and right shoulder, elbow, hip and knee, in the parts' pixels), `stand` (each part's angle in the
portrait's pose, in degrees; one missing is 0) and `pieces`: exactly the head, the torso, the upper and lower arms and
the upper and lower legs, each its place (`x`, `y`) and its `rows` in the portrait's palette. Anything else SHALL be an error naming the file and what is wrong.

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

#### Scenario: A portrait with parts
- **WHEN** a fixture portrait has `parts` with the ten pieces and joints
- **THEN** `portraits.load()` returns them, and the same file without `parts` loads with none

#### Scenario: A piece missing
- **WHEN** a portrait's `parts` has no head, or a piece's row holds a colour outside the palette
- **THEN** loading it is an error naming the file and the piece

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
`palette`, `rows`, `parts` when it has them, never `source`), once each, and `portrait_of`, the name by fighter id, for the living and the dead.
A portrait that can't be loaded SHALL be left out, the fighter drawn as without one.

#### Scenario: Two fighters with one portrait
- **WHEN** two fighters on the map name the same portrait
- **THEN** `portraits` holds it once, without `source`, and `portrait_of` has both ids

#### Scenario: A broken file
- **WHEN** a fighter's portrait file is invalid
- **THEN** the node has no entry for it and the map is drawn

#### Scenario: Parts on the wire
- **WHEN** one fighter's portrait has parts and another's has none
- **THEN** only the first's entry has `parts`

### Requirement: The portrait importer
`fights-portrait NAME PICTURE` SHALL make a portrait from a full-body picture on a plain backdrop and write it to the
fighter's setting's `portraits/` folder, naming it in the sheet's `portrait`. The portrait SHALL be 96 rows tall,
cropped to the figure, with at most 16 colours, and the same picture and hints SHALL give the same file. `--hints FILE`
SHALL give the face's box and the cloth's outlines as fractions of the figure's box; they are kept in `source` and
used again when the fighter is imported without `--hints`. `--preview FILE` SHALL write an enlarged PNG and change
neither the portrait nor the sheet. A picture with no figure found, or a missing importer dependency, SHALL end with a
message saying so and write nothing. `--t-pose PICTURE` SHALL add `parts`, cut from a full-body picture of the same
fighter with the arms held out level, in the portrait's palette, the figure as tall as the portrait's; the hints' `t_pose` may give its face, its
cloth, its joints, its outlines and `stand`, and is kept in `source`. An import without `--t-pose` SHALL keep the
parts the portrait has when its palette comes out the same, else drop them and say so. With `--t-pose` the preview SHALL
show the parts and falls too.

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

#### Scenario: A T-pose
- **WHEN** a drawn figure and its T-pose are imported together for a fixture fighter
- **THEN** the file has `parts` with the ten pieces, all in the portrait's palette, each arm's piece to its own side of the torso's

#### Scenario: Hair over the shoulders
- **WHEN** the T-pose's dark hair falls over the pale top
- **THEN** the head's piece has the hair, the torso's piece has none of it and no hole where it was, and no arm has any

#### Scenario: Not a T-pose
- **WHEN** the second picture's arms hang down, so that an arm's piece would be empty
- **THEN** the command fails naming the piece, and writes nothing

#### Scenario: Imported again without the T-pose
- **WHEN** the same portrait picture is imported again without `--t-pose`, then another picture with other colours
- **THEN** the first keeps the parts, and the second drops them and says so

### Requirement: A face suggested, not drawn
The importer SHALL draw the face, the portrait's and the head piece's, only in skin tones taken from the picture's own light and shade: each pixel is either
face or hair, never a blend of the two, and no eye, brow or mouth is drawn.

#### Scenario: Dark eyes in a pale face
- **WHEN** the test figure has a pale face with black eyes and black hair around it
- **THEN** every pixel inside the face is a skin tone, those at the eyes at most a darker one, and none is the hair's
  colour

