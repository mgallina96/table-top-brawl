# creature-split Specification

## Purpose
TBD - created by archiving change creature-split. Update Purpose after archive.
## Requirements
### Requirement: The split field

A creature template and a sheet SHALL accept an optional `split` of `{into, text}`: `into` a non-empty list of pieces
`{creature, count}`, `creature` a creature template id and `count` an integer from 1 to 9 (default 1); `text` optional
narrator words with no digits. A `split` with an unknown key, an empty `into`, a `count` out of range or a `text`
with digits SHALL be rejected, naming the field. The balance lint SHALL report a piece's `creature` that names no
creature template of the setting; pieces that don't pack into the parent's footprint (packed as the split places them:
largest first, each on the first free square of the footprint in reading order); and a split chain that comes back to
a template already in it, naming the templates.

#### Scenario: A valid split

- **WHEN** a huge creature template has `"split": {"into": [{"creature": "lump"}, {"creature": "droplet", "count":
  2}]}`, `lump` being large and `droplet` medium
- **THEN** it validates with the `lump` count 1, and the lint reports nothing for it

#### Scenario: An empty split

- **WHEN** a template has `"split": {"into": []}`
- **THEN** it is rejected, naming `into`

#### Scenario: An unknown template

- **WHEN** the setting's templates include one with `"split": {"into": [{"creature": "nothing_here"}]}`
- **THEN** the lint reports `nothing_here` as no creature template

#### Scenario: Doesn't fit

- **WHEN** a large (2x2) template splits into five medium `droplet`, or a medium one into two `droplet`
- **THEN** the lint reports that the pieces don't fit in its footprint

#### Scenario: A loop

- **WHEN** `blob` splits into `droplet` and `droplet` splits into `blob`
- **THEN** the lint reports the loop, naming both

### Requirement: A split is emitted when the fighter goes down or dies

At the end of every turn, played or skipped, the rules SHALL emit one `Split(who, pieces, text)` for each fighter with
a `split` who went down (`Down`) or died (`Died`) during that turn, `pieces` the template id of each piece one by one
in placement order (largest first, then as listed), once per fighter even when they did both, in the order those
events happened, after the turn's traits fire. Passing out (`PassedOut`) or wanting to yield SHALL NOT split. The rules
SHALL NOT add or remove fighters for it, and SHALL roll no dice for it.

#### Scenario: Down splits

- **WHEN** a fixture large `blob` (split into two medium `droplet`) is hit to 0 HP
- **THEN** the outcome has a `Split` naming the blob with pieces `droplet`, `droplet`, after its `Down`

#### Scenario: Down and dead in one turn

- **WHEN** a blob at 1 HP takes damage past minus half its max HP in one hit
- **THEN** the outcome has exactly one `Split` for it

#### Scenario: Its own turn

- **WHEN** a bleeding blob at 1 HP goes down from bleeding at the end of its own turn
- **THEN** that turn's outcome has the `Split`

#### Scenario: Out cold doesn't split

- **WHEN** a blob passes out without going down
- **THEN** there is no `Split`

#### Scenario: Nothing changes without a split

- **WHEN** a seeded fight whose fighters have no `split` is played
- **THEN** it draws the same dice and reaches the same states as before this change

### Requirement: The pieces take the parent's place

A host that plays turns (the fight presenter, the playout and `fights-resolve act`) SHALL act on each `Split` of a
turn before that turn's waves and objective checks: the parent SHALL leave the fight (off the map, out of every
grapple, out of the turn order, counted as split: not fled and not finished), and each piece SHALL join as a fresh
instance of its template, numbered as spawned creatures are ("Droplet 1", "Droplet 2"), with the parent's side, AI
control, lethality, attitude and goal, its own template's HP and a fresh status, its own initiative slotted into the
order. The pieces SHALL stand only inside the parent's footprint as it was: in `pieces` order, each with its top-left
on the first square of the footprint, in reading order, whose cells no earlier piece took. A piece that finds no such
square (a sheet the lint would have refused) SHALL not come, and the host SHALL log it. In the fight presenter the
joins SHALL be log entries, so a replay and an undo restore the fight before and after the split.

#### Scenario: Two pieces where the parent was

- **WHEN** a large (2x2) blob with top-left (4,4), on side `monsters`, splits into two medium `droplet`
- **THEN** it is gone from the fight, `Droplet 1` stands on (4,4) and `Droplet 2` on (5,4), both on side `monsters`
  with the droplet template's HP

#### Scenario: Mixed sizes

- **WHEN** a huge (3x3) blob with top-left (2,2) splits into `[{"creature": "droplet", "count": 2}, {"creature":
  "lump"}]`, `lump` large
- **THEN** the lump stands with top-left (2,2), the droplets on (4,2) and (4,3)

#### Scenario: One into one

- **WHEN** a medium blob splits into one small `blobling`
- **THEN** the blobling stands on the blob's cell

#### Scenario: Grapples end

- **WHEN** a blob that holds a fighter in a clinch splits
- **THEN** that fighter is in no grapple and no piece is in one

#### Scenario: Initiative

- **WHEN** a blob splits in a fight under way
- **THEN** each piece has its own initiative key and its place in the order, and the blob's place is gone

#### Scenario: Undone

- **WHEN** the turn that split a blob is undone in the fight presenter
- **THEN** the blob is back on its cells with its HP before the turn and no piece is in the fight

#### Scenario: Played out

- **WHEN** a playout pits two fighters against a blob that splits
- **THEN** the pieces play their turns and the playout ends only when one side is beaten

#### Scenario: The CLI

- **WHEN** `fights-resolve act` plays a hit that downs a blob in a fight folder
- **THEN** the JSON outcome has the `Split` and the folder's state has the two pieces present and the blob gone

### Requirement: Objectives around a split

A split parent SHALL count as down for `protect`, SHALL never count as fled for `escape`, and SHALL not be finished.
Objectives SHALL be checked only after the pieces joined, so a side whose last standing fighter split is not beaten
while any piece stands.

#### Scenario: Not won yet

- **WHEN** a `defeat` scenario's last foe is a blob that splits into two droplets
- **THEN** the outcome is not met after that turn, and is met once both droplets are out of the fight

#### Scenario: Not an escape

- **WHEN** an `escape` objective's side has a blob that splits
- **THEN** the blob does not count as escaped

### Requirement: A split in words

The narrator SHALL tell a `Split` as a line on the parent: its `text` when it has one, else words naming the parent
and the pieces, counted in words ("Blob 1 tears apart into a Lump and two Droplets"); no digits and no "turn". The
editor SHALL keep a creature's `split` as it was when the creature is saved without touching it.

#### Scenario: The line

- **WHEN** a blob without `text` splits into a lump and two droplets
- **THEN** the log has a line naming the blob, the lump and "two" droplets, with no digits

#### Scenario: Kept by the editor

- **WHEN** a creature with a `split` is opened in the editor, its name changed and saved
- **THEN** the saved record has the same `split`

