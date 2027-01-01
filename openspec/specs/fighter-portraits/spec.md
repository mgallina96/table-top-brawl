# fighter-portraits Specification

## Purpose
A fighter's own picture as a small mosaic: the portrait file, the sheet's field that names it, the importer that makes it
from a render, and how it reaches the 3D view, which draws it on the fighter's card (web-map-3d).
## Requirements
### Requirement: Portrait files
A portrait SHALL be the file `portraits/<name>.json` of the first setting along the chain that has it, read by
`portraits.load(name)`: `width` and `height` (1 to 128, the height more by `raised`), an optional `raised` (0 to 64: how many
of the rows are above the head, an arm held up; 0 when missing), `palette` (1 to 62 `#rrggbb` colours), `rows` (`height`
strings of `width` characters, each `.` for nothing or a digit naming a palette colour: `0` to `9`, then `a` to `z`, then `A` to `Z`; with at most 32 colours a capital
is read as its small letter), an optional `parts`, an optional `face` and an
optional `source`, which the game ignores. `face` SHALL hold exactly `palette` (1 to 24 `#rrggbb` colours), `rows` (56 strings of 56 characters, digits of that palette or `.`),
`parts` (as many, what each pixel is: `s` the face's skin, `n` the neck, `h` hair, `e` an eye, `l` a lip, `g` glasses, `c` cloth, and `.` exactly where `rows` has it), `closed` (as many, the pixels of the
face with its eyes closed that differ from `rows`, `.` for the others) and `points`: `left_eye`, `right_eye`, `nose`, `mouth` and `chin`, each `[x, y]` in the face's pixels, left and right as in the picture. `parts` SHALL hold `scale` (2: its pixels to one of the portrait's), `joints` (the ten points `neck`, `pelvis`,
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

#### Scenario: A face
- **WHEN** a fixture portrait has a `face` of 56 rows with the five points
- **THEN** `portraits.load()` returns it, and the same file without `face` loads with none

#### Scenario: A bad face
- **WHEN** a portrait's `face` has 55 rows, a digit outside its own palette, no `nose`, or a `parts` with a `.` inside the figure
- **THEN** loading it is an error naming the file, `face` and what is wrong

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
`palette`, `rows`, `raised` and `parts` when it has them, never `source` or `face`), once each, and `portrait_of`, the name by fighter id, for the living and the dead.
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

#### Scenario: No face with the map
- **WHEN** a shown fighter's portrait has a `face`
- **THEN** the map node's entry for it has no `face`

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

#### Scenario: Hair beside the neck
- **WHEN** the hints say where the skin is and two locks hang beside the neck, from the front and from behind
- **THEN** over the shoulders the torso is the neck alone, from behind no wider than from the front, and the locks are the head's

#### Scenario: A shade under the chin
- **WHEN** the shade on the neck has one of the hair's colours, inside the outline `neck` of the T-pose's hints
- **THEN** it is the neck's, in the colour of the skin beside it, and the cloth beside it keeps its own

#### Scenario: The chin's shadow
- **WHEN** the outline `neck` holds the shade right under the face
- **THEN** it stays on the neck, so that the chin ends where it does in the picture

#### Scenario: A braid behind the collar
- **WHEN** the first layer's collar hides a lock beside the neck that the next layer's picture shows
- **THEN** the next layer has it, with no gap between the hair and the shoulder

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

### Requirement: A face suggested, not drawn
The importer SHALL draw the face, the portrait's and the head piece's, only in skin tones taken from the picture's own light and shade: each pixel is either
face or hair, never a blend of the two, and no eye, brow or mouth is drawn. The picture's light
and shade SHALL stay, softly, so that a lit and a shaded side are told apart. With `face_outline` in the hints the face SHALL be
what is inside it. A share of the palette SHALL be the face's own.

#### Scenario: Dark eyes in a pale face
- **WHEN** the test figure has a pale face with black eyes and black hair around it
- **THEN** every pixel inside the face is a skin tone, those at the eyes at most a darker one, and none is the hair's
  colour

#### Scenario: Not flat
- **WHEN** the test figure's face is lit from one side
- **THEN** the face has at least three skin tones, the lit side's the lighter

#### Scenario: Many browns
- **WHEN** a figure's hair and coat have more browns than the palette has colours
- **THEN** the face still has at least three skin tones

### Requirement: Clothes keep their colours

With `skin` in the hints (outlines, as fractions of the figure's box), the importer SHALL take for skin only what is inside them or in
the face: everything else keeps its own colour, however near skin's, and no pixel outside them SHALL be of a colour made for the
face. Colours SHALL be evened only among like colours, never one cloth's with another's of the same lightness. The hints of the T-pose SHALL take `skin` and
`face_outline` too. Without `skin`, skin SHALL be found by colour, but for the outlines of `cloth`.
With `skin`, both pictures' hints SHALL take `own_skin` (true or false): when true, the face and the skin SHALL keep the picture's
own skin colour, a dark or a tanned one too, instead of being brought to a fair skin's tones. `own_skin` without `skin`, or neither true nor
false, SHALL be an error naming it. On a dark face the shade SHALL be drawn softer than on a fair one, and never redder than the skin.
The hints of each picture SHALL take `grey` too, outlines round what has no colour of its own: inside them the importer SHALL take the colour away
and keep the light.

#### Scenario: A tan coat
- **WHEN** a figure in a coat of skin's colour is imported with `skin` round its hands
- **THEN** the hands are in skin tones and the coat keeps its tan, in colours that aren't the face's

#### Scenario: Red beside brown
- **WHEN** a red jumper lies beside a brown coat as light as it
- **THEN** the jumper's pixels are red and the coat's brown

#### Scenario: A white sleeve
- **WHEN** a white sleeve in the picture has a faint warm tint, outside the `skin` outlines
- **THEN** its pixels are whites and greys, none a skin tone

#### Scenario: A dark skin
- **WHEN** a figure with dark brown skin is imported with `skin` round its hands and `own_skin` true
- **THEN** its face and its hands are of that brown, neither much lighter than the other

#### Scenario: A dark face in shade
- **WHEN** a dark face kept with `own_skin` is half in shade
- **THEN** the shaded half is a little darker than the other and no redder

#### Scenario: White laces
- **WHEN** the lens has tinted white laces blue and the hints have `grey` round them
- **THEN** they are whites and greys as light as they were, and nothing outside the outline changes

#### Scenario: An outline that isn't one
- **WHEN** the hints' `skin` has an outline of two points
- **THEN** the command fails naming `skin`, and writes nothing

### Requirement: Dark hair

The hints of each picture SHALL take `dark_hair`, outlines round hair nearly black in the picture: inside them, but for the face and what is lighter
than such hair, the importer SHALL bring out the sheen and the strands the picture has, near neutral, so that the hair is of more than one tone. It
SHALL NOT draw any that the picture has not. Without the hint nothing SHALL change. An outline of fewer than three points SHALL be an error naming `dark_hair`.
`sheen`, 0 to 1 (1 without it), SHALL be the share of it that is brought out.

#### Scenario: Black hair with a sheen
- **WHEN** a figure whose black hair has a sheen a little lighter is imported with `dark_hair` round it
- **THEN** the sheen is clearly lighter than the rest of the hair, and without the hint it is not

#### Scenario: Black hair with none
- **WHEN** the hair is one black
- **THEN** with `dark_hair` round it, it is still of one tone

#### Scenario: Less sheen
- **WHEN** the hints have a `sheen` of 0.5 beside `dark_hair`
- **THEN** the sheen is made lighter by half as much, and with 0 it stays as it is in the picture

### Requirement: Skin lit white

The hints of each picture SHALL take `lit_skin`, true when the outlines of its skin hold nothing white but skin: what the light leaves there without a colour SHALL be of the skin's lightest tones. Without it that SHALL be cloth, as a cuff is.

#### Scenario: Skin lit white
- **WHEN** the skin in an outline of `skin` has a patch that the light made white
- **THEN** with `lit_skin` the patch is of a light skin's colour, and without it white

### Requirement: The face's light

With `skin` in the hints, a face dimmer than a fair skin SHALL be made as light as one. `face_light`, 0 to 1, SHALL set how light instead, in each picture whose hints have it; a face that is lighter already SHALL stay as it is.

#### Scenario: A face paler than the body
- **WHEN** the hair shades the face of a tanned fighter, and the hints have a `face_light` lower than a fair skin's
- **THEN** the face is less light than without it, and a face lighter than that is unchanged

### Requirement: Shaded cloth

The hints of each picture SHALL take `shade`, outlines round cloth so bright that its folds are lost: inside each the small differences of light that the
picture has SHALL be made larger. What is far lighter or darker than the cloth SHALL stay as it is, and no fold SHALL be drawn that the picture has not.

#### Scenario: A red at its brightest
- **WHEN** a red cloth whose sides are barely darker than its middle has `shade` round it
- **THEN** the sides are clearly darker, a white edge beside them is unchanged, and a cloth of one red stays of one red

### Requirement: Plain hair

The hints of each picture SHALL take `plain_hair`, outlines round dark hair that the scalp or the backdrop shows through: inside them, but for the
face, thin light lines and what has the grey of a backdrop SHALL take the hair's own colour. Larger patches of skin SHALL stay. Without the hint nothing
SHALL change. An outline of fewer than three points SHALL be an error naming `plain_hair`.

#### Scenario: The scalp between the locks
- **WHEN** black hair with a thin line of skin and a gap of the backdrop's grey in it is imported with `plain_hair` round it
- **THEN** both are the hair's black, and the cheek beside it is still skin

### Requirement: Garments from the T-pose

The importer SHALL cut the `garments` the T-pose's hints give, each an `outline`, `follow`, and maybe `behind`, `closed` and `fill` (a box of the picture), with
`hem`, how far down the legs the cloth ends: along its outline, or, with `fill`, by filling the
outline with that box's commonest colour, darker along its bottom. It SHALL make up what the garments hide of the upper legs, from the hip to the hem, from the leg's
own colours just under it. Garments without `hem`, or one whose outline holds nothing of the figure, SHALL be an error
naming it, and nothing is written.

#### Scenario: A skirt
- **WHEN** a drawn figure in a blue skirt with bare legs is imported with its outline, `closed`, and its `hem`
- **THEN** the file has one closed garment, blue, and both upper legs reach the hip in the legs' colours, with no blue

#### Scenario: A lining
- **WHEN** a garment `behind` has a `fill` box on the coat's inside
- **THEN** its whole outline is filled with that box's commonest colour, and its bottom with a darker one

#### Scenario: No hem
- **WHEN** the hints give a garment and no `hem`
- **THEN** the command fails naming `hem`, and writes nothing

### Requirement: The back from a second T-pose

With `--t-pose-back` the importer SHALL make `parts.back` from a picture of the same T-pose seen from behind: mirrored, as tall as the front's figure, in the portrait's palette, which SHALL then be chosen from all the
pictures given. It SHALL be cut along the front's outlines and joints, each piece moved by the few pixels (at most 7 each way) that make it cover its front best. A piece that covers less than half of its front SHALL be an error naming it, and nothing is
written. Skin and cloth SHALL be told apart by the hints' `t_pose.back` (`cloth`, `skin`, `own_skin`), and no face SHALL be looked for: skin brought to a fair skin's tones SHALL take the hue it has from the front, in
the further layers too. With an outline `hair` in those hints, the hair inside it SHALL be a
piece of its own, and what it covered of the torso SHALL be filled in from beside it.

#### Scenario: Front and back

- **WHEN** a drawn figure with a red front and a blue back is imported with both T-poses
- **THEN** the parts are red, their back is blue, and each back piece lies within 7 pixels of its front

#### Scenario: Mirrored

- **WHEN** the figure wears one green glove, on its right hand
- **THEN** the green is on the same lower arm in the front and in the back

#### Scenario: The same skin

- **WHEN** a figure with bare arms is imported with both T-poses, its skin outlined
- **THEN** the skin of its back has the hue of its front's

#### Scenario: A ponytail

- **WHEN** the figure's black hair hangs down its back over a white shirt and the hints outline it
- **THEN** `hair` holds the black, and the back's torso is white with no hole where it was

#### Scenario: Another pose

- **WHEN** the second picture has the arms hanging down
- **THEN** the command fails naming an arm's piece, and writes nothing

### Requirement: Layers from more pictures

`--layer PORTRAIT T_POSE T_POSE_BACK`, given once for each further layer from the outside in, SHALL add `layers`: the same three pictures with one garment less, in the same pose, size and light. It SHALL need `--t-pose` and `--t-pose-back`. A layer's picture whose figure stands higher or lower than the first's, by up to 6% of its height (heels or thick soles are off), SHALL be moved level with it by the
head. What the figure of a layer covers SHALL be covered in the one over it too (but the first), if that covers nine tenths of it by itself. All the pictures SHALL be cut by the first layer's figure and outlines and
share one palette. The hints' `layers` SHALL give for each its `name` and the outlines of what its garment covers, in the portrait and in the T-pose, and maybe its own `cloth` or `skin`; the hints' `shoes` SHALL give how far down the T-pose they start and their `fit`. A layer between the first and the last whose pictures still have the shoes on SHALL take `shoes` too, the outlines round them in the portrait and in the T-pose (and in its `back`, if they differ there): inside them its pictures SHALL be the next layer's. What a closed garment hides of
the legs SHALL be taken from the next layer, not made up. The head SHALL be the first layer's in all, and so SHALL all of the portrait over the neck but what the garments already off covered. A layer whose figure covers less than nine tenths of the first layer's body, or hints without the outlines of a garment, SHALL be an error naming the layer, and
nothing is written. With layers the preview SHALL show each of them, front and back.

#### Scenario: Three layers

- **WHEN** a drawn figure in a blue dress over grey tights over a white swimsuit is imported with its three sets of pictures
- **THEN** the file has three layers, the first's torso blue and the others' without blue, and the upper legs under the dress are grey

#### Scenario: The sleeve of a raised arm
- **WHEN** the first layer's garment covers an arm raised over the neck in the portrait
- **THEN** the next layer's portrait has the bare arm of its own picture there, and the first's head

#### Scenario: Shoes

- **WHEN** the first set has black shoes, the second bare feet, and the hints say where the shoes start
- **THEN** the first layer's lower legs end in black and the second's in skin

#### Scenario: Shoes kept on

- **WHEN** the second set still has the first's black shoes, the third bare feet, and the second layer's hints have the outlines of its `shoes`
- **THEN** the second layer's feet are of skin, in the portrait and on both sides of the T-pose

#### Scenario: Heels off

- **WHEN** in the second and third sets the figure stands a little lower or higher in the pictures than in the first
- **THEN** the file is the one made from sets that stand level

#### Scenario: Stockings of the backdrop's colour

- **WHEN** part of the second set's legs is of the backdrop's colour, and the third's bare legs are not
- **THEN** the second layer's legs have no holes

#### Scenario: Another pose

- **WHEN** a second layer's T-pose was taken with the arms hanging down
- **THEN** the command fails naming layer 2, and writes nothing

#### Scenario: Layers without a back

- **WHEN** the importer runs with `--layer` and without `--t-pose-back`
- **THEN** the command fails saying it needs it, and writes nothing
