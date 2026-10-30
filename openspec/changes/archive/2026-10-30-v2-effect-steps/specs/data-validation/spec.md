## ADDED Requirements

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

## MODIFIED Requirements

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

## REMOVED Requirements

### Requirement: Submission shorthand

**Reason**: `submission` is a step; `{"step": "submission"}` with every param at its default is what `submission:
true` meant, so no shorthand is needed.

**Migration**: the conversion turns `submission: true` into `{"step": "submission"}` and an object into the step with
the same params; `submission: false` was already rejected and the conversion drops it.
