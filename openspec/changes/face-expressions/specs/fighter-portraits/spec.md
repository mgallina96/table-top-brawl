## MODIFIED Requirements

### Requirement: Portrait files
A portrait SHALL be the file `portraits/<name>.json` of the first setting along the chain that has it, read by
`portraits.load(name)`: `width` and `height` (1 to 128, the height more by `raised`), an optional `raised` (0 to 64: how many
of the rows are above the head, an arm held up; 0 when missing), `palette` (1 to 62 `#rrggbb` colours), `rows` (`height`
strings of `width` characters, each `.` for nothing or a digit naming a palette colour: `0` to `9`, then `a` to `z`, then `A` to `Z`; with at most 32 colours a capital
is read as its small letter), an optional `parts`, an optional `face` and an
optional `source`, which the game ignores. `face` SHALL hold `palette` (1 to 32 `#rrggbb` colours), `rows` (56 strings of 56 characters, digits of that palette or `.`),
`parts` (as many, what each pixel is: `s` the face's skin, `n` the neck, `h` hair, `e` an eye, `l` a lip, `m` the inside of an open mouth, `g` glasses, `c` cloth, and `.` exactly where `rows` has it), `closed` (as many, the pixels of the
face with its eyes closed that differ from `rows`, `.` for the others) and `points`: `left_eye`, `right_eye`, `nose`, `mouth` and `chin`, each `[x, y]` in the face's pixels, left and right as in the picture, and maybe `looks`: by name, any of `limp`, `shock`, `wince`, `spent`, `scream` and `fierce`, each a patch on the face: its place (`x`, `y`) and its `rows`, `parts` and `closed`, all of one size and inside the face, `.` where the face's own (for `closed`, the look's own) pixel stays; no pixel of a patch SHALL be off the figure. `parts` SHALL hold `scale` (2: its pixels to one of the portrait's), `joints` (the ten points `neck`, `pelvis`,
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

#### Scenario: A face with looks

- **WHEN** a fixture portrait's face has `limp` and `shock` in `looks`
- **THEN** `portraits.load()` returns them, the bar's face has them, and the same file without `looks` loads with none

#### Scenario: A bad look

- **WHEN** a face's `looks` has `smile`, or a `shock` whose `parts` has a row fewer than its `rows`, or one that reaches past the face's edge
- **THEN** loading it is an error naming the file and the look
