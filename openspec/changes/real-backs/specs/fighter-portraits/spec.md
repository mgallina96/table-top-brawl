## ADDED Requirements

### Requirement: The back from a second T-pose

With `--t-pose-back` the importer SHALL make `parts.back` from a picture of the same T-pose seen from behind: mirrored, as tall as the front's figure, in the portrait's palette, which SHALL then be chosen from all the
pictures given. It SHALL be cut along the front's outlines and joints, each piece moved by the few pixels (at most 7 each way) that make it cover its front best. A piece that covers less than half of its front SHALL be an error naming it, and nothing is
written. Skin and cloth SHALL be told apart by the hints' `t_pose.back` (`cloth`, `skin`, `own_skin`), and no face SHALL be looked for. With an outline `hair` in those hints, the hair inside it SHALL be a
piece of its own, and what it covered of the torso SHALL be filled in from beside it.

#### Scenario: Front and back

- **WHEN** a drawn figure with a red front and a blue back is imported with both T-poses
- **THEN** the parts are red, their back is blue, and each back piece lies within 7 pixels of its front

#### Scenario: Mirrored

- **WHEN** the figure wears one green glove, on its right hand
- **THEN** the green is on the same lower arm in the front and in the back

#### Scenario: A ponytail

- **WHEN** the figure's black hair hangs down its back over a white shirt and the hints outline it
- **THEN** `hair` holds the black, and the back's torso is white with no hole where it was

#### Scenario: Another pose

- **WHEN** the second picture has the arms hanging down
- **THEN** the command fails naming an arm's piece, and writes nothing

## MODIFIED Requirements

### Requirement: Portrait files
A portrait SHALL be the file `portraits/<name>.json` of the first setting along the chain that has it, read by
`portraits.load(name)`: `width` and `height` (1 to 128, the height more by `raised`), an optional `raised` (0 to 64: how many
of the rows are above the head, an arm held up; 0 when missing), `palette` (1 to 32 `#rrggbb` colours), `rows` (`height`
strings of `width` characters, each `.` for nothing or a digit naming a palette colour: `0` to `9`, then `a` to `v`), an optional `parts` and an
optional `source`, which the game ignores. `parts` SHALL hold `scale` (2: its pixels to one of the portrait's), `joints` (the ten points `neck`, `pelvis`,
and the left and right shoulder, elbow, hip and knee, in the parts' pixels), `stand` (each part's angle in the
portrait's pose, in degrees; one missing is 0) and `pieces`: exactly the head, the torso, the upper and lower arms and
the upper and lower legs, each its place (`x`, `y`) and its `rows` in the portrait's palette. `parts` MAY hold
`garments`, a list from the back to the front, each its place and `rows` as a piece's, `follow` (`left`, `right` or `both`: the
thighs it hangs on), and maybe `behind` (true: behind the legs) and `closed` (true: a skirt, only with `both` and not
`behind`). `parts` MAY hold `back`, the same body from behind, mirrored into the front's places: `pieces` (the ten, each its place and rows), `garments` when
the parts have them (as many, in the same order, each its place and rows) and maybe `hair` (a place and rows: what hangs from the head over the back). Anything else SHALL be an error naming the file and what is wrong.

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
- **WHEN** a portrait has 32 colours and a row holds `v`, and another has 33 colours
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

### Requirement: The portrait importer
`fights-portrait NAME PICTURE` SHALL make a portrait from a full-body picture on a plain backdrop and write it to the
fighter's setting's `portraits/` folder, naming it in the sheet's `portrait`. The portrait SHALL be 128 rows tall
from the top of the head, or of the figure when the hints give no `crown` (how far down the figure the top of the head is, for an arm
held over it), with the rows above it over those, as `raised`,
cropped to the figure, with at most 32 colours, and the same picture and hints SHALL give the same file. `--hints FILE`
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
