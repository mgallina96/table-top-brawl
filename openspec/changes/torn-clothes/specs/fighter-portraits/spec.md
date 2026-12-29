## ADDED Requirements

### Requirement: Layers from more pictures

`--layer PORTRAIT T_POSE T_POSE_BACK`, given once for each further layer from the outside in, SHALL add `layers`: the same three pictures with one garment less, in the same pose, size and light. It SHALL need `--t-pose` and `--t-pose-back`. All the pictures SHALL be cut by the first layer's figure and outlines and
share one palette. The hints' `layers` SHALL give for each its `name` and the outlines of what its garment covers, in the portrait and in the T-pose, and maybe its own `cloth` or `skin`; the hints' `shoes` SHALL give how far down the T-pose they start and their `fit`. What a closed garment hides of
the legs SHALL be taken from the next layer, not made up. The head SHALL be the first layer's in all. A layer whose figure covers less than nine tenths of the first layer's body, or hints without the outlines of a garment, SHALL be an error naming the layer, and
nothing is written. With layers the preview SHALL show each of them, front and back.

#### Scenario: Three layers

- **WHEN** a drawn figure in a blue dress over grey tights over a white swimsuit is imported with its three sets of pictures
- **THEN** the file has three layers, the first's torso blue and the others' without blue, and the upper legs under the dress are grey

#### Scenario: Shoes

- **WHEN** the first set has black shoes, the second bare feet, and the hints say where the shoes start
- **THEN** the first layer's lower legs end in black and the second's in skin

#### Scenario: Another pose

- **WHEN** a second layer's T-pose was taken with the arms hanging down
- **THEN** the command fails naming layer 2, and writes nothing

#### Scenario: Layers without a back

- **WHEN** the importer runs with `--layer` and without `--t-pose-back`
- **THEN** the command fails saying it needs it, and writes nothing

## MODIFIED Requirements

### Requirement: Portrait files
A portrait SHALL be the file `portraits/<name>.json` of the first setting along the chain that has it, read by
`portraits.load(name)`: `width` and `height` (1 to 128, the height more by `raised`), an optional `raised` (0 to 64: how many
of the rows are above the head, an arm held up; 0 when missing), `palette` (1 to 62 `#rrggbb` colours), `rows` (`height`
strings of `width` characters, each `.` for nothing or a digit naming a palette colour: `0` to `9`, then `a` to `z`, then `A` to `Z`; with at most 32 colours a capital
is read as its small letter), an optional `parts` and an
optional `source`, which the game ignores. `parts` SHALL hold `scale` (2: its pixels to one of the portrait's), `joints` (the ten points `neck`, `pelvis`,
and the left and right shoulder, elbow, hip and knee, in the parts' pixels), `stand` (each part's angle in the
portrait's pose, in degrees; one missing is 0) and `pieces`: exactly the head, the torso, the upper and lower arms and
the upper and lower legs, each its place (`x`, `y`) and its `rows` in the portrait's palette. `parts` MAY hold
`garments`, a list from the back to the front, each its place and `rows` as a piece's, `follow` (`left`, `right` or `both`: the
thighs it hangs on), and maybe `behind` (true: behind the legs) and `closed` (true: a skirt, only with `both` and not
`behind`). `parts` MAY hold `back`, the same body from behind, mirrored into the front's places: `pieces` (the ten, each its place and rows), `garments` when
the parts have them (as many, in the same order, each its place and rows) and maybe `hair` (a place and rows: what hangs from the head over the back). `parts` MAY hold `layers`, a list of 2 to 6 from the outermost to the innermost: each its own `rows` for the portrait and for every piece (in the piece's place, and its `back`'s), and, but for the innermost,
`covers` (for the portrait and for every piece, rows of `1` where the garment is) and maybe its `name`; the first's rows are the portrait's own and may be missing. With `layers` it MAY hold `shoes`: `from` (the row of the parts they start at) and `fit` (how firmly they sit, above 0; 1), and SHALL hold `pose`, the
portrait's joints with its wrists and ankles, in its own pixels. Anything else SHALL be an error naming the file and what is wrong.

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

#### Scenario: Thirty-two colours
- **WHEN** a portrait has 32 colours and a row holds `v`, and another has 63 colours
- **THEN** the first loads, `v` being its last colour, and the second is an error naming the file

#### Scenario: One made before
- **WHEN** a portrait of 96 rows and 16 colours with parts and no garments is loaded
- **THEN** it loads as it did, with no garments

#### Scenario: Garments
- **WHEN** a portrait's `parts` has a closed garment that follows both legs
- **THEN** `portraits.load()` returns it and the map node's entry has it

#### Scenario: A bad garment
- **WHEN** a garment has `follow` `"arm"`, or is `closed` and follows the left leg alone
- **THEN** loading it is an error naming the file and the garment, counted from 1

#### Scenario: A back
- **WHEN** a fixture portrait's `parts` has a `back` with the ten pieces and `hair`
- **THEN** `portraits.load()` returns them, and the same file without `back` loads with none

#### Scenario: A back with a piece missing
- **WHEN** a portrait's `back` has no left lower arm, or one garment where the parts have two
- **THEN** loading it is an error naming the file, `back` and what is missing

#### Scenario: More than thirty-two
- **WHEN** a portrait has 40 colours and a row holds `A`, and one of 32 colours has a row that holds `A`
- **THEN** the first's `A` is its colour 36, and the second's its colour 10

#### Scenario: Layers
- **WHEN** a fixture portrait has three layers, each with every piece and the first two with `covers`
- **THEN** `portraits.load()` returns them, the map node's entry has them, and the same file without `layers` loads with none

#### Scenario: A layer without a piece
- **WHEN** the second layer has no torso, or the first no `covers`
- **THEN** loading it is an error naming the file, the layer, counted from 1, and what is missing

### Requirement: The portrait importer
`fights-portrait NAME PICTURE` SHALL make a portrait from a full-body picture on a plain backdrop and write it to the
fighter's setting's `portraits/` folder, naming it in the sheet's `portrait`. The portrait SHALL be 128 rows tall
from the top of the head, or of the figure when the hints give no `crown` (how far down the figure the top of the head is, for an arm
held over it), with the rows above it over those, as `raised`,
cropped to the figure, with at most 32 colours of its own (and up to 62 in the palette with layers), and the same picture and hints SHALL give the same file. `--hints FILE`
SHALL give the face's box or outline and the outlines of pale cloth or of the skin (Clothes keep their colours) as fractions of the figure's box; they are kept in `source` and
used again when the fighter is imported without `--hints`. `--preview FILE` SHALL write an enlarged PNG and change
neither the portrait nor the sheet. A picture with no figure found, or a missing importer dependency, SHALL end with a
message saying so and write nothing. `--t-pose PICTURE` SHALL add `parts`, cut from a full-body picture of the same
fighter with the arms held out level, in the portrait's palette, the figure 128 rows tall as the portrait's body; the hints' `t_pose` may give its face, its
cloth, its skin, its joints, its outlines, its garments (Garments from the T-pose) and `stand`, and is kept in `source`. An import without `--t-pose` SHALL keep the
parts the portrait has, their back included, when its palette and its height come out the same, else drop them and say so. With `--t-pose` the preview SHALL
show the parts and falls too. `--t-pose-back PICTURE` SHALL add their back (The back from a second T-pose), and without `--t-pose` SHALL end with a message saying it needs it. An import with
`--t-pose` and no `--t-pose-back` SHALL give parts with no back, and say so when there was one.

#### Scenario: A drawn figure
- **WHEN** a test picture of a figure on a grey backdrop is imported for a fixture fighter
- **THEN** a portrait 128 rows tall with at most 32 colours is written, its corner is `.`, and the sheet names it

#### Scenario: An arm over the head
- **WHEN** a figure with an arm held up is imported with the `crown` of its head
- **THEN** its head and body take the 128 rows they take without the arm, and `raised` counts the rows of the arm above them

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

#### Scenario: Parts of another size
- **WHEN** a portrait of 96 rows with parts is imported again without `--t-pose`, and comes out 128 rows tall
- **THEN** its parts are dropped and the command says so

#### Scenario: A back with no front
- **WHEN** the importer runs with `--t-pose-back` and without `--t-pose`
- **THEN** the command fails saying it needs `--t-pose`, and writes nothing

#### Scenario: Imported again without the back
- **WHEN** a portrait with a back is imported again with `--t-pose` alone
- **THEN** its parts have no back and the command says so

#### Scenario: Imported again without the layers
- **WHEN** a portrait with layers is imported again with `--t-pose` and `--t-pose-back` alone
- **THEN** it has none, and the command says so
