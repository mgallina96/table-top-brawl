## ADDED Requirements

### Requirement: The split field

A creature template and a sheet SHALL accept an optional `split` of `{into, count, text}`: `into` a creature template
id (required), `count` an integer from 1 to 4 (default 2), `text` optional narrator words with no digits. A `split`
with an unknown key, a `count` out of range or a `text` with digits SHALL be rejected, naming the field. The balance
lint SHALL report a `split.into` that names no creature template of the setting, and a split chain that comes back to
a template already in it, naming the templates.

#### Scenario: A valid split

- **WHEN** a creature template has `"split": {"into": "droplet"}`
- **THEN** it validates, with `count` 2

#### Scenario: Too many

- **WHEN** a template has `"split": {"into": "droplet", "count": 5}`
- **THEN** it is rejected, naming `count`

#### Scenario: An unknown template

- **WHEN** the setting's templates include one with `"split": {"into": "nothing_here"}`
- **THEN** the lint reports `nothing_here` as no creature template

#### Scenario: A loop

- **WHEN** `blob` splits into `droplet` and `droplet` splits into `blob`
- **THEN** the lint reports the loop, naming both

### Requirement: A split is emitted when the fighter goes down or dies

At the end of every turn, played or skipped, the rules SHALL emit one `Split(who, into, count, text)` for each
fighter with a `split` who went down (`Down`) or died (`Died`) during that turn, once per fighter even when they did
both, in the order those events happened, after the turn's traits fire. Passing out (`PassedOut`) or wanting to yield
SHALL NOT split. The rules SHALL NOT add or remove fighters for it, and SHALL roll no dice for it.

#### Scenario: Down splits

- **WHEN** a fixture `blob` (split into two `droplet`) is hit to 0 HP
- **THEN** the outcome has a `Split` naming the blob, `droplet` and 2, after its `Down`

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

### Requirement: The children come in and the parent leaves

A host that plays turns (the fight presenter, the playout and `fights-resolve act`) SHALL act on each `Split` of a
turn before that turn's waves and objective checks: the parent SHALL leave the fight (off the map, out of every
grapple, out of the turn order, counted as split: not fled and not finished), and `count` fresh instances of `into`
SHALL join, numbered as spawned creatures are ("Droplet 1", "Droplet 2"), each with the parent's side, AI control,
lethality, attitude and goal, its own template's HP and a fresh status, its own initiative slotted into the order. The
first child SHALL stand with its top-left on the parent's top-left cell when its footprint fits there; each next child
SHALL stand on the free square nearest the parent's footprint, ties in reading order. A child with no free square
SHALL not come, and the host SHALL log it. In the fight presenter the joins SHALL be log entries, so a replay and an
undo restore the fight before and after the split.

#### Scenario: Two children where the parent was

- **WHEN** a large (2x2) blob with top-left (4,4), on side `monsters`, splits into two medium `droplet`
- **THEN** it is gone from the fight, `Droplet 1` stands on (4,4) and `Droplet 2` on a free cell next to (4,4)'s
  square, both on side `monsters` with the droplet template's HP

#### Scenario: Big into big

- **WHEN** a huge (3x3) blob splits into two large templates
- **THEN** the first stands with top-left on the blob's top-left, the second on the nearest free 2x2 square

#### Scenario: Grapples end

- **WHEN** a blob that holds a fighter in a clinch splits
- **THEN** that fighter is in no grapple and both children are in none

#### Scenario: No room

- **WHEN** a blob splits with only one free cell anywhere around it
- **THEN** one child joins and the log says the other had no room

#### Scenario: Initiative

- **WHEN** a blob splits in a fight under way
- **THEN** each child has its own initiative key and its place in the order, and the blob's place is gone

#### Scenario: Undone

- **WHEN** the turn that split a blob is undone in the fight presenter
- **THEN** the blob is back on its cells with its HP before the turn and no child is in the fight

#### Scenario: Played out

- **WHEN** a playout pits two fighters against a blob that splits
- **THEN** the children play their turns and the playout ends only when one side is beaten

#### Scenario: The CLI

- **WHEN** `fights-resolve act` plays a hit that downs a blob in a fight folder
- **THEN** the JSON outcome has the `Split` and the folder's state has the two children present and the blob gone

### Requirement: Objectives around a split

A split parent SHALL count as down for `protect`, SHALL never count as fled for `escape`, and SHALL not be finished.
Objectives SHALL be checked only after the children joined, so a side whose last standing fighter split is not
beaten while any child stands.

#### Scenario: Not won yet

- **WHEN** a `defeat` scenario's last foe is a blob that splits into two droplets
- **THEN** the outcome is not met after that turn, and is met once both droplets are out of the fight

#### Scenario: Not an escape

- **WHEN** an `escape` objective's side has a blob that splits
- **THEN** the blob does not count as escaped

### Requirement: A split in words

The narrator SHALL tell a `Split` as a line on the parent: its `text` when it has one, else words naming the parent,
the number of children in words and the template's name ("Blob 1 tears apart into two Droplets"); no digits and no
"turn". The editor SHALL keep a creature's `split` as it was when the creature is saved without touching it.

#### Scenario: The line

- **WHEN** a blob without `text` splits into two droplets
- **THEN** the log has a line naming the blob and "two", with no digits

#### Scenario: Kept by the editor

- **WHEN** a creature with a `split` is opened in the editor, its name changed and saved
- **THEN** the saved record has the same `split`
