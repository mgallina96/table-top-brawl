# data-validation Specification

## Purpose

Every record the engine reads (actions, objects, creature templates, fighter sheets and their status) has one
declared shape in `schema.py`, checked at the right strictness for where it is used: leniently when loading, fully
before the editor saves or the data tests pass. The common data folders are read the same way everywhere, and
errors come out as short one-line messages a person can act on. Validation never changes the data: the engine
keeps working on plain dicts.
## Requirements
### Requirement: Full action schema

The system SHALL define the full rule set for an action (action-level fields, `roll`, `requires`, the step lists,
each step type's params, allowed values and cross-field rules) in one model, used by the editor's lint
(`balance.engine_errors()`) and by the data tests. It SHALL accept only the known action fields (plus `source`, which
the engine adds when loading and which is ignored), the known `roll` and `requires` keys, the registered step types
in the lists each may go in, and the known params of each step type, nested objects included (`submission`'s `hold`
and `pass_out`, `compel`'s `resist`).

#### Scenario: A shipped action passes

- **WHEN** any action of the common pool, a creature template or a fighter sheet is checked
- **THEN** it has no errors

#### Scenario: Unknown fields are reported together

- **WHEN** an action has the extra fields `zap` and `zip`
- **THEN** the error is `unknown fields ['zap', 'zip']`

#### Scenario: Unknown nested keys name their object

- **WHEN** an action's `requires` has the unknown keys `x` and `y`
- **THEN** the error is `unknown requires keys ['x', 'y']`

#### Scenario: Unknown step type

- **WHEN** an action has `on_hit: [{"step": "zap"}]`
- **THEN** the error is `on_hit[0]: unknown step 'zap'`

#### Scenario: A step in the wrong list

- **WHEN** an action has `on_miss: [{"step": "damage", "dice": "1d4"}]`
- **THEN** the error is `on_miss[0] damage: can't go in on_miss`

### Requirement: Value rules of an action

The system SHALL reject an action whose `id` is not snake_case, whose `name` is empty or missing, whose `category`
is not one of strike, grapple, movement, defense, dirty, improvised, recovery, whose `target` is not `self` or
`opponent`, whose ranges are not apart/striking/clinch, whose `roll.attack`/`roll.defense` is not a stat or `A|B` of
stats, whose `roll.against` is not `target` or `clinchers`, whose `cost` is negative, whose `requires.self_type` /
`target_type` is empty or names an unknown creature type, and any step whose params break its model: a `damage` /
`heal` step's dice that don't look like `1d6`, a `damage` step's `stat` that is not a single stat, a `push` / `drag`
step's `cells` below 1, a `condition` step's `on` other than `target` or `self`.

#### Scenario: Bad id

- **WHEN** an action's id is `Bad Id`
- **THEN** the error reads `id must be snake_case (a-z, 0-9, _)`

#### Scenario: Negative cost

- **WHEN** an action's cost is -1
- **THEN** the error reads `cost must be an integer >= 0`

#### Scenario: Unknown stat in an attack spec

- **WHEN** an action's `roll.attack` is `STR|LCK`
- **THEN** the error reads `roll.attack must be a stat or 'A|B'`

#### Scenario: A push of no cells

- **WHEN** an action's second `on_hit` step is `{"step": "push", "cells": 0}`
- **THEN** the error reads `on_hit[1] push: cells must be an integer >= 1`

### Requirement: Condition entries

The system SHALL accept, in a `condition` step's `cond` and in a `submission` step's `hold.conditions`, a known
condition name (hold entries may also be an object `{cond, min_margin, turns}`, as today), a `condition` step's `turns` and `min_margin`
SHALL be integers (`turns` at least 1), and the system SHALL accept only known condition names in a `remove` step's
`conds`, `requires.self_has/self_not/target_has/target_not` and `requires.target_has_any` (whose entries may be lists
of conditions that must all be there).

#### Scenario: Unknown condition in a step

- **WHEN** an action's `on_hit` is `[{"step": "condition", "cond": "sleepy"}]`
- **THEN** the error is `on_hit[0] condition: unknown condition 'sleepy'`

#### Scenario: Bad step keys

- **WHEN** an `on_crit` step is `{"step": "condition", "cond": "dazed", "for": 2}`
- **THEN** the error is `on_crit[0] condition: unknown keys ['for']`

#### Scenario: Zero turns

- **WHEN** an `on_hit` step is `{"step": "condition", "cond": "dazed", "turns": 0}`
- **THEN** the error is `on_hit[0] condition: turns must be an integer >= 1`

### Requirement: Cross-field action rules

The system SHALL reject an action with a `roll` against clinchers that is not a self action with
`requires.clinched`, a self action whose `roll` is against the target, a step on an action whose `target` its type
doesn't allow (`submission`, `compel`, `break_holds`, `push`, `drag`, `disarm`, `heal`, `throw`, `clinch`,
`unclinch`, `slip_away`, `disengage`, `flee`, `close_in` and `dash` on opponent actions only; `catch_breath` and
`pick_up` on self actions only; a `condition` or `remove` step on the defender only on opponent actions), a step
type other than `condition` and `remove` appearing twice, a `flee` step on
an action whose range is not exactly `["apart"]` or without `requires.not_in_reach`, a `drag` step on an action whose
range is not exactly `["clinch"]`, a `throw` step without range exactly `["clinch"]` and a `prone` condition step, a
`clinch`, `unclinch` or `throw` step on an action usable `apart` without a `close_in` step, a `close_in` step on an
action not usable `apart`, `dash`, `disengage` or `drag` together with each other, with `push` or with `clinch`,
`unclinch`, `slip_away` or `throw`, a `break_held` step without a held `damage` step, and a `min_margin` in `before`,
`always` or `on_miss`. A submission's `pass_out.at` SHALL NOT come before its `lock_at`, and a compulsion SHALL name
a category or action ids and SHALL have a `resist` check.

#### Scenario: Flee without the gates

- **WHEN** the common `cross` is given an `on_hit` step `{"step": "flee"}`
- **THEN** the error says flee needs range [apart] and requires.not_in_reach

#### Scenario: Pass-out before the lock

- **WHEN** a `submission` step has `lock_at` 2 and `pass_out.at` 1
- **THEN** the error says `pass_out.at` can't come before `lock_at`

#### Scenario: Compulsion without a resist check

- **WHEN** an action's `on_hit` is `[{"step": "compel", "category": "strike"}]`
- **THEN** the error is `on_hit[0] compel: missing 'resist'`

#### Scenario: Two kinds of movement

- **WHEN** an action has `before: [{"step": "dash"}]` and `on_hit: [{"step": "unclinch"}]`
- **THEN** it is rejected with "dash and unclinch can't be combined"

### Requirement: Load-time action check

The system SHALL, when loading a sheet, a creature template or the common pool, convert old-format actions first and
then reject only malformed `condition` steps, malformed `submission` hold conditions, an empty or non-string
`narration`, and malformed tag requirements (`self_tags`, `target_tags`, `*_tags_any`, `*_tags_not`), reporting the
first problem; anything else the full schema would reject SHALL NOT stop loading. The check SHALL work on fragments
such as `{"requires": {...}}` without an id.

#### Scenario: Load ignores what only the editor rejects

- **WHEN** an action has an unknown field `zap` and cost -3 but valid conditions
- **THEN** loading accepts it

#### Scenario: Load rejects a bad condition

- **WHEN** a sheet's own action `test_hit` has `on_hit: ["dazzled"]` (old format)
- **THEN** loading the sheet fails with `action 'test_hit': on_hit[0] condition: unknown condition 'dazzled'`

#### Scenario: Malformed tag requirement

- **WHEN** an action's `requires.target_tags_not` is the string `undead`
- **THEN** the load check reports that `requires.target_tags_not` must be a list of snake_case words

### Requirement: Strict types

The system SHALL NOT coerce values: a string is not an integer, a boolean is not an integer, and an integer is
not a boolean.

#### Scenario: String for an integer

- **WHEN** a `condition` step has `min_margin: "2"`
- **THEN** it is rejected with `min_margin must be an integer`

#### Scenario: Boolean for an integer

- **WHEN** an action has `roll.to_hit: true`
- **THEN** the error is `roll.to_hit must be an integer`

### Requirement: Explicit null is not absent

The system SHALL treat an optional field that is absent as its default, but SHALL reject an explicit `null` for
fields whose absence and `null` would mean different things to the engine: an action's `roll` and `narration`, any
step param; a creature template's `initiative`, `hp`, `stamina`, `side` and `lethality`; a sheet's `side`,
`lethality` and (for the editor) `initiative`.

#### Scenario: Null HP on a creature

- **WHEN** a creature template has `hp: null`
- **THEN** it is rejected with `hp must be an integer`, instead of spawning a creature with no max HP

#### Scenario: Null roll

- **WHEN** an action has `roll: null`
- **THEN** it is rejected with `roll must be an object`, instead of being read as automatic

### Requirement: Objects

The system SHALL accept an object (common objects, the ground pool, `--object` JSON, held objects) with a
non-empty `name`, string `tags`, `requires` mapping stats to 1-10, `damage` dice from d4/d6/d8/d10/d12, a
`damage_stat` stat spec, a boolean `bleeds`, an `inflicts` list of condition entries and a `range_mod` mapping ranges to integers from -10 to 3, and SHALL
reject any other key.

#### Scenario: Inflicting an unknown condition

- **WHEN** an object has `inflicts: ["singed"]`
- **THEN** it is rejected with a message naming the unknown condition

#### Scenario: A die off the ladder

- **WHEN** an object has damage `1d7`
- **THEN** it is rejected with a message that damage must look like 1d8

#### Scenario: Unknown object key

- **WHEN** an object has `weight: 3`
- **THEN** the error is `unknown fields ['weight']`

### Requirement: Creature templates

The system SHALL accept a creature template with a snake_case `id`, a non-empty `name`, a known `creature_type`
(default humanoid), stats with exactly STR, AGI, END, TEC, WIT, NRV as integers 0-20, own actions with unique
string ids that pass the load-time check, `hp`/`stamina`/`speed` of at least 1, `initiative` of at least 0, a boolean
`willing_to_yield`, snake_case `tags`, a non-empty `side`, a known `lethality`, a boolean `fixed`, optional prose
`description` and `notes`, and nothing else. A fixed template SHALL have at least one own action; `speed` on a fixed
template SHALL be a lint warning (it is ignored).

#### Scenario: Missing stats

- **WHEN** a template's stats are `{"STR": 5}`
- **THEN** the error says stats must have exactly STR, AGI, END, TEC, WIT, NRV

#### Scenario: Unknown template field

- **WHEN** the wolf template gets `color: "grey"`
- **THEN** the error is `unknown fields ['color']`

#### Scenario: A trap that does nothing

- **WHEN** a template has `fixed: true` and no actions
- **THEN** the creature lint reports the error "a fixed creature needs its own actions"

### Requirement: Sheets checked at two levels

The system SHALL, when loading a sheet, require `name`, `stats`, `actions` and `starting_status`, each of the six
stats present as an integer 0-20 (extra stat keys tolerated), own actions that pass the load-time check, a known
`creature_type`, snake_case `tags`, a `pronoun` that is `he`, `she`, `it` or `they` when present, and a valid
`side`/`lethality`, while leaving prose keys free; a `current_status`
SHALL be optional. For the editor and the data tests the system SHALL additionally require exactly the six stats, a
non-empty name, unique own action ids, an integer `initiative` if present, a boolean `willing_to_yield`, statuses with
hp, max_hp, stamina, max_stamina, conditions, range, holding, pinned_by, submission_progress and low_hp_checked,
stamina between 0 and max_stamina, hp not above max_hp, only known conditions, ranges that are apart/striking/clinch, a
valid held object, and a fresh starting status (full HP, no conditions). Status keys the engine adds during a fight
(knockdowns, submission_hold, compelled, ...) SHALL be allowed. A sheet that still has a `current_status` SHALL get
the warning `current_status is left over from before fight states: only resuming an old fight reads it`, and the data
tests SHALL require that no shipped sheet has one.

#### Scenario: Load messages

- **WHEN** a sheet file is `{}`
- **THEN** loading fails with `missing 'name'`

#### Scenario: A pronoun

- **WHEN** a sheet's `pronoun` is `she`, then `xe`
- **THEN** the first loads, and the second fails naming `pronoun`

#### Scenario: Stat out of range at load

- **WHEN** a sheet's STR is 21
- **THEN** loading fails with `stat STR must be an integer 0-20, got 21`

#### Scenario: Load stays lenient

- **WHEN** a sheet has an extra stat `LCK` and an unknown condition in its starting status
- **THEN** it loads, but the editor's check reports `unknown stats ['LCK']`

#### Scenario: Not a fresh start

- **WHEN** a sheet's starting status has hp 10 of 20
- **THEN** the editor's check reports `starting_status must be fresh (full HP, no conditions)`

#### Scenario: No current status

- **WHEN** a sheet has no `current_status`
- **THEN** it loads and the editor's check reports nothing about it

#### Scenario: A leftover current status

- **WHEN** a sheet still has a `current_status` with `knockdowns` and `submission_hold`
- **THEN** the editor's check has no error and warns that the current status is left over

### Requirement: Field sets come from the models

The system SHALL derive the lists of known fields (action fields, roll fields, requires keys, step types and each step
type's params, creature template fields, status keys) from the models and the step registry, so a field is declared
once.

#### Scenario: One declaration

- **WHEN** the creature template fields are read through `resolve.CREATURE_KEYS`
- **THEN** they equal the schema's creature fields

#### Scenario: Step types from the registry

- **WHEN** the schema's step types are listed
- **THEN** they equal the registry's step kinds, and each has its params model

### Requirement: Common data folders

The system SHALL load the common actions, objects and creatures from a folder (or a single file) by reading
every `.json` file under it, subfolders included, in path order, skipping hidden files and folders. Each file
SHALL be an object holding the list (`actions`, `objects` or `creatures`) plus only `_`-prefixed notes. A file
that isn't valid JSON, lacks the list, or has another top-level key SHALL stop loading with an error naming the file.
An entry that repeats an entry (action id, object name ignoring case, creature id) already seen in the same setting's
own folder, in the same or another file, SHALL stop loading with an error naming the file or files; an entry that
repeats one of an ancestor setting SHALL replace it (settings: inheritance). Validation errors SHALL name the file the
entry came from.

#### Scenario: Duplicate across files

- **WHEN** two files under one setting's `common/actions/` both define the id `jab`
- **THEN** loading fails with `duplicate 'jab' in <first file> and <second file>`

#### Scenario: Same id in a parent

- **WHEN** base's `common/actions/` and the child setting's `common/actions/` both define the id `jab`
- **THEN** the child loads with its own `jab`, and no duplicate is reported

#### Scenario: Notes are allowed

- **WHEN** a file has `{"_doc": "...", "actions": [...]}`
- **THEN** it loads

### Requirement: Skill mirror stays equal

The system SHALL keep the brawl-character skill's `references/common_actions/` and `references/common_objects/`
identical, file for file, to the base setting's `data/settings/base/common/actions/` and
`data/settings/base/common/objects/`, and the data tests SHALL fail when they differ. Other settings' common files
SHALL not be mirrored.

#### Scenario: Editor save mirrors

- **WHEN** a common action file of the base setting is saved in the editor
- **THEN** the same file is written to the skill's mirror folder and the mirror test passes

#### Scenario: Another setting's actions

- **WHEN** a common action file of modern-city's own folder is saved in the editor
- **THEN** the mirror folder is unchanged

### Requirement: Readable messages

The system SHALL report errors as one-line messages in the project's wording: the field's dotted path followed
by what is wrong (`cost must be an integer >= 0`), a list field's name followed by a colon for a problem in one
of its entries (`on_hit: unknown condition 'x'`), `missing '<path>'` for a required field, and unknown keys
grouped per object.

#### Scenario: Missing nested field

- **WHEN** a starting status lacks `low_hp_checked`
- **THEN** the message is `missing 'starting_status.low_hp_checked'`

### Requirement: Map records

A map SHALL have a non-empty `name`, non-empty `rows` of equal length, and a `legend` mapping single-character glyphs
to `{name, tags, blocks?, cost?, opaque?, cover?, effects?, tile?, light?, light_color?}` (name non-empty, tags snake_case,
blocks a boolean, default false, cost an integer of 1 or more, opaque a boolean, tile a snake_case tile name, light an
integer from 1 to 20 (`schema.LIGHT_MAX`), light_color `#rrggbb`, cover 1 or 2); `light_color` without `light`, and a hidden entry with
a `light` or a `cover`, SHALL be rejected. Each effect SHALL have `when` in `enter`, `stay`, `shoved`, an
optional `check` `{stat, dc}` (a stat or `A|B`, an integer dc), at least one of `conditions` (entries as in a `condition` step)
and `damage` (dice), and an optional non-empty `text` without digits. Every glyph used in a row SHALL be in the legend,
except `.` (floor). At least one cell SHALL not block. Unknown keys SHALL be rejected. The shipped `data/maps/*.json` SHALL
validate (`tests/test_data.py`).

#### Scenario: Ragged rows

- **WHEN** a map has rows of length 10 and 9
- **THEN** it is rejected with "rows must all have the same length"

#### Scenario: Nowhere to stand

- **WHEN** a map's rows are all `#` and `#` blocks
- **THEN** it is rejected with "the map has no cell to stand on"

#### Scenario: A free cell

- **WHEN** a legend entry has `cost: 0`
- **THEN** it is rejected with "legend 'h': cost must be an integer >= 1"

#### Scenario: An effect that does nothing

- **WHEN** an effect has `when: enter` and neither conditions nor damage
- **THEN** it is rejected with a message naming the glyph and saying an effect needs conditions or damage

#### Scenario: Numbers in the text

- **WHEN** an effect's `text` is "takes 3 cuts"
- **THEN** it is rejected because the narrator's words carry no digits

#### Scenario: A light too far

- **WHEN** a legend entry `f` has `light: 21`
- **THEN** it is rejected with "legend 'f': light must be an integer from 1 to 20"

#### Scenario: A big light

- **WHEN** a legend entry has `light: 20`, and a tileset's tile has `light: 20`
- **THEN** both are accepted

#### Scenario: A colour with no light

- **WHEN** a legend entry `f` has `light_color: "#ff0000"` and no `light`
- **THEN** it is rejected with "legend 'f': light_color needs a light"

#### Scenario: A glowing trap

- **WHEN** a hidden entry `f` has `light: 2`
- **THEN** it is rejected with "legend 'f': a hidden entry can't give light (it would give itself away)"

#### Scenario: Cover out of range

- **WHEN** a legend entry has `"cover": 3`
- **THEN** the map is rejected, naming the entry's `cover`

#### Scenario: Hidden cover

- **WHEN** a hidden entry has `"cover": 1`
- **THEN** it is rejected with "a hidden entry must look like floor"

### Requirement: Movement fields

A `dash` step SHALL go in `before` and a `disengage` step in `on_hit`, and a `push` step's `cells` SHALL be an integer
≥ 1. A sheet's or creature template's `speed` SHALL be an integer ≥ 1. A status's `position` SHALL be a list of two
integers ≥ 0, or absent.

#### Scenario: Bad push

- **WHEN** an action has `on_hit: [{"step": "push", "cells": "far"}]`
- **THEN** it is rejected with "on_hit[0] push: cells must be an integer >= 1"

#### Scenario: A dash after the roll

- **WHEN** an action has `on_hit: [{"step": "dash"}]`
- **THEN** it is rejected with "on_hit[0] dash: can't go in on_hit"

### Requirement: Positional fields

`requires.self_near` and `requires.target_near` SHALL be non-empty lists of snake_case tags. A `drag` step's `cells`
SHALL be an integer ≥ 1 and `roll.charge` a boolean. A ground object's `at` SHALL be two integers ≥ 0, and object
templates SHALL not carry `at`. A map's optional `tags` SHALL be a list of snake_case scene tags. An object's
`range_mod` keys SHALL be range words or `far`.

#### Scenario: Bad near

- **WHEN** an action has `requires.target_near: "wall"`
- **THEN** it is rejected with "requires.target_near must be a list of tags"

#### Scenario: Template with a cell

- **WHEN** a common object template has `at`
- **THEN** it is rejected with "templates can't have 'at'"

### Requirement: Trap fields

The system SHALL accept on a cell effect `once` (a boolean) and `avoid_text` (a non-empty string without digits), and
on a legend entry `hidden` (a boolean) and `spent_name` (a non-empty string). A hidden entry SHALL be rejected unless it
doesn't block, has no cost above 1, isn't opaque and has at least one effect, with "legend '<glyph>': a hidden entry
must look like floor (no blocks, cost or opaque)", and unless its tags are the floor's (`.` entry's) tags, with "legend
'<glyph>': a hidden entry must have the floor's tags (others give it away)", since positional requirements read tags.

#### Scenario: A hidden wall

- **WHEN** a legend entry has `hidden: true` and `blocks: true`
- **THEN** the map is rejected with "legend 'p': a hidden entry must look like floor (no blocks, cost or opaque)"

#### Scenario: A tagged trap

- **WHEN** a hidden entry has `tags: ["exit"]` and the floor has none
- **THEN** the map is rejected with "legend 'p': a hidden entry must have the floor's tags (others give it away)"

#### Scenario: A hidden nothing

- **WHEN** a hidden entry has no effects
- **THEN** the map is rejected, since a hidden entry needs an effect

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

### Requirement: Tournament files are validated

The system SHALL validate tournament files with the schema (`schema.Tournament`: unknown keys rejected, a participant
or team member with both or neither of `sheet` and `creature` rejected, both or neither of `participants` and `teams`
rejected, a team with fewer than 2 members rejected, `round_limit` at least 1, `format` one of `knockout` and
`round_robin`, `playoff` one of 2, 4 and 8 and only in a round robin) and with the tournament lint
(`balance.tournament_errors()`): a knockout's entrants a power of 2 from 2 to 32 with as many rounds as log2 of the
entrants; a round robin's entrants from 3 to 16 with one round per matchday; `playoff` at most the entrants and as
many playoff rounds as log2 of it; every team the same size; team names unique and different from every fighter's
name; every sheet found and valid, every creature a known common creature, every round's and playoff round's
scenario found and eligible for the team size (its first problem otherwise). The shipped tournaments SHALL load and
lint clean.

#### Scenario: Both sheet and creature

- **WHEN** a participant gives both a `sheet` and a `creature`
- **THEN** the file is rejected with "participants 2: give a sheet or a creature, not both"

#### Scenario: An unknown creature

- **WHEN** a participant names the creature "dragon", which isn't a common creature
- **THEN** the lint reports "participants 3: unknown creature 'dragon'"

#### Scenario: A team member's creature

- **WHEN** the second member of the first team names the creature "dragon"
- **THEN** the lint reports "teams 1: members 2: unknown creature 'dragon'"

#### Scenario: A playoff in a knockout

- **WHEN** a knockout gives `playoff` 2
- **THEN** the file is rejected with "playoff: only a round robin has a playoff"

#### Scenario: Too big a playoff

- **WHEN** a round robin of three gives `playoff` 4
- **THEN** the lint reports "playoff: 4 is more than the 3 entrants"

### Requirement: Old actions migrate on read

The system SHALL convert an action written in the old format (effect fields at the top level: `attack`, `defense`,
`to_hit`, `auto`, `damage`, `damage_stat`, `on_hit` / `on_crit` entries without `step`, `on_miss_self`,
`self_conditions`, `remove_self_conditions`, `remove_target_conditions`, `set_range`, `move`, `push`, `drag`,
`charge`, `flee`, `vs_clinchers`, `heal`, `stamina_gain`, `self_damage`, `disarm`, `picks_up`, `held_damage`,
`held_after`, `submission`, `interrupt`, `compel`) into the step format whenever it loads actions: the common pool,
creature templates, fighter sheets, the editor and the character builder. The conversion SHALL be idempotent, SHALL
keep unknown keys, and SHALL give the same outcome for the same dice. `fights-migrate-actions` SHALL rewrite files
in place in the new format, keeping each file's indent, newline style and final newline, and set a sheet's
`schema_version` to 2. The character builder's copy of the conversion SHALL stay identical to the engine's, and the
data tests SHALL fail when it differs.

#### Scenario: An old sheet loads

- **WHEN** a sheet whose own action has `"on_hit": ["prone"], "set_range": "clinch"` and range `["striking"]` is
  loaded
- **THEN** the action's `on_hit` is `[{"step": "clinch"}, {"step": "condition", "cond": "prone"}]`

#### Scenario: A closing action

- **WHEN** an old action with range `["apart", "striking"]` and `set_range: "clinch"` is converted
- **THEN** it has `before: [{"step": "close_in"}]` and a `clinch` step in `on_hit`

#### Scenario: Twice is once

- **WHEN** an action already in the step format is converted
- **THEN** it is unchanged

#### Scenario: The rewrite keeps the file's format

- **WHEN** `fights-migrate-actions` rewrites a CRLF file indented by 2 spaces
- **THEN** the file is still CRLF with 2-space indent, and running it again leaves the file byte-identical

### Requirement: Old action fields map to steps

Where a requirement of another capability names an old action field, it SHALL mean the step or roll field the
conversion writes for it: `attack` / `defense` / `to_hit` are `roll.attack` / `roll.defense` / `roll.to_hit`;
`auto: true` is an action without `roll`; `vs_clinchers` is `roll.against: "clinchers"`; `charge` is
`roll.charge`; `damage` / `damage_stat` / `held_damage` are a `damage` step; `held_after: "break_if_breakable"` is a
`break_held` step and `held_after: "drop"` a `throw_held` step in `always`; `on_hit` / `on_crit` entries are
`condition` steps in those lists; `on_miss_self` entries are `condition` steps `on: self` in `on_miss`;
`self_conditions` are `condition` steps `on: self` in `on_hit`; `remove_*_conditions` are `remove` steps;
`set_range` is `clinch` (clinch), `unclinch` or `throw` (striking; `throw` for a clinch-only action that knocks
prone) or `slip_away` (apart), and a closing action has a `close_in` step in `before`; `move: "dash"` is a `dash`
step in `before` and `move: "disengage"` a `disengage` step; `push`, `drag`, `flee`, `heal`, `stamina_gain`
(`catch_breath`), `self_damage`, `disarm`, `picks_up` (`pick_up`), `submission`, `interrupt` (`break_holds`) and
`compel` are steps of those names with the same parameters.

#### Scenario: A requirement read through the mapping

- **WHEN** the grappling spec says an action with `interrupt: {range: "clinch"}` breaks a hold
- **THEN** it applies to an action with `{"step": "break_holds", "range": "clinch"}` in `on_hit`

### Requirement: Unlimited healing is warned about

The lint SHALL warn about an action with a `heal` or `mend` step that has no limit: no `charges`, no `use_held` step
(a consumable's uses), and no `requires.target_has` including `down` ("<id>: heals without limit: give it charges").
It SHALL refuse `charges` below 1.

#### Scenario: Aria's dressing

- **WHEN** a sheet has an action with a `heal` step, no `charges`, no `use_held` and no `target_has: down`
- **THEN** the lint warns "field_dressing: heals without limit: give it charges"

#### Scenario: Help is limited already

- **WHEN** the common `help` action (a `heal` step, `target_has: ["down"]`, no `charges`) is linted
- **THEN** there is no warning about it

### Requirement: An action's effect light

An action SHALL accept an optional `light`, an object with any of these keys:

- `brightness`: a number from 0 to 100;
- `color`: `#rrggbb`;
- `radius`: a number above 0 and at most 20.

An explicit null, an unknown key or a value out of range SHALL be refused, with the field's path in the message. A
`light` on an action that is never fiery (its steps give no `burning`) SHALL be accepted and SHALL draw a lint
warning that it lights nothing, since it may be fiery through a held object.

#### Scenario: A brighter breath

- **WHEN** the creature action `fire_breath` has `"light": {"brightness": 2, "color": "#ffd060"}`
- **THEN** the creature template loads

#### Scenario: Out of range

- **WHEN** an action has `"light": {"brightness": -1}`
- **THEN** it is refused with a message naming `light.brightness`

#### Scenario: Null light

- **WHEN** an action has `"light": null`
- **THEN** it is refused as an explicit null

### Requirement: The lighting file's fields

A setting's `lighting.json` SHALL accept only the following, and SHALL refuse anything else, a wrong type or a value
out of range, naming the key:

- `eye`: an object of any of
  - `key` (above 0, below 1);
  - `min` (above 0);
  - `max` (at most 100, and not below the merged `min`);
  - `open_s` and `close_s` (above 0, at most 10);
- `ambient`, `glow` and `tint`: each from 0 to 1;
- `effects`: an object with `brightness`, `color` and `radius`, as an action's `light`;
- `_`-prefixed notes.

#### Scenario: The shipped file

- **WHEN** the shipped `base` setting's `lighting.json` is read
- **THEN** it is valid, and equals the built-in defaults

#### Scenario: An unknown key

- **WHEN** a `lighting.json` has `"exposure": 2`
- **THEN** it is refused, naming `exposure`

### Requirement: JSON Schemas for text editors

The repository SHALL hold a JSON Schema for every kind of `.json` file under `data/`, generated from the data models,
and the project's VS Code settings, and the Zed ones `schemas/generate.py --zed` writes, SHALL tie each kind of file to its schema. A schema SHALL give
every field a description and list the words a field takes, and SHALL refuse unknown fields where the models do. A
schema SHALL NOT refuse what the programs accept; it MAY accept what a rule between fields or files refuses.

#### Scenario: Shipped files

- **WHEN** every `.json` file under `data/` is checked against its schema
- **THEN** each has exactly one, and none has an error

#### Scenario: A slip in an action

- **WHEN** an action has an unknown field, an unknown category, or a step with a misspelled parameter
- **THEN** the action schema reports it

#### Scenario: Never stricter

- **WHEN** a schema refuses an altered file
- **THEN** the programs refuse it too

#### Scenario: The models change

- **WHEN** a model changes and the schemas aren't regenerated, or a field has no help or a validator no known shape
- **THEN** the tests fail, or the generator stops, naming it

