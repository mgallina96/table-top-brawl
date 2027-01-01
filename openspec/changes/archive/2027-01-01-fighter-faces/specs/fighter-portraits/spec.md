## MODIFIED Requirements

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

#### Scenario: A face
- **WHEN** a fixture portrait has a `face` of 56 rows with the five points
- **THEN** `portraits.load()` returns it, and the same file without `face` loads with none

#### Scenario: A bad face
- **WHEN** a portrait's `face` has 55 rows, a digit outside its own palette, no `nose`, or a `parts` with a `.` inside the figure
- **THEN** loading it is an error naming the file, `face` and what is wrong

### Requirement: Portraits sent with the map
The map node of a `layers` session SHALL carry `portraits`, each shown fighter's portrait by name (`width`, `height`,
`palette`, `rows`, `raised` and `parts` when it has them, never `source` or `face`), once each, and `portrait_of`, the name by fighter id, for the living and the dead.
A portrait that can't be loaded SHALL be left out, the fighter drawn as without one.

#### Scenario: No face with the map
- **WHEN** a shown fighter's portrait has a `face`
- **THEN** the map node's entry for it has no `face`
