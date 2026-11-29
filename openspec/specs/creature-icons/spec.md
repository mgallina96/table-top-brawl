# creature-icons Specification

## Purpose
TBD - created by archiving change creature-icons. Update Purpose after archive.
## Requirements
### Requirement: Sheets and creatures can name an icon

A fighter sheet and a creature template SHALL accept an optional `icon`, a snake_case name of an icon of the setting;
a creature's SHALL go onto every sheet spawned from it (`resolve.creature_sheet()`). `balance.lint_sheet()` and
`lint_creature()` SHALL report an `icon` the setting's chain has no valid file for, naming the icon.

#### Scenario: A creature passes its icon on

- **WHEN** a template with `"icon": "dragon"` spawns a sheet
- **THEN** the sheet has `"icon": "dragon"`

#### Scenario: An unknown icon

- **WHEN** a sheet sets `"icon": "unicorn"` and the setting has no `icons/unicorn.svg`
- **THEN** `lint_sheet()` reports it, naming `unicorn`

### Requirement: Icon files

An icon SHALL be the file `icons/<name>.svg` of the first setting along the chain that has it. `icons.load(name)`
SHALL read it as the root `svg` with `viewBox="0 0 100 100"` and, in document order and through any `g` without a
transform, `path` (`d`), `circle` (`cx`, `cy`, `r`), `ellipse` (`cx`, `cy`, `rx`, `ry`) and `rect` (`x`, `y`,
`width`, `height`, optional `rx`) elements, each with a class of exactly one of `body`, `shade`, `line`, `cut`,
optionally followed by `dots` (`class="body dots"`: the browser draws what the shape covers in braille dots); and
return them as `(class, tag, attrs, dots)`, `dots` a bool. The root MAY carry `data-baseline`, the icon's baseline in
view box units (where its feet are), a number from 0 to 100, 100 when absent, which `icons.baseline(name)` SHALL
return. Any other element or attribute, a transform, a style or a script, a missing, unknown or extra class token, or
a `data-baseline` that isn't a number from 0 to 100 SHALL be an error naming the file (and the element).

#### Scenario: A valid icon

- **WHEN** a fixture icon holds a `body` circle and a `cut` rect
- **THEN** `icons.load()` returns `(("body", "circle", {cx, cy, r}, False), ("cut", "rect", {x, y, width, height},
  False))`

#### Scenario: A shape in dots

- **WHEN** a fixture icon holds a `path` with `class="body dots"`
- **THEN** `icons.load()` returns it as `("body", "path", {d}, True)`

#### Scenario: An icon's baseline

- **WHEN** a fixture icon's root has `data-baseline="90"`, another's none, and a third's `data-baseline="120"`
- **THEN** `icons.baseline()` returns 90 and 100 for the first two, and loading the third raises an error naming the
  file

#### Scenario: A bad class token

- **WHEN** an icon file holds a `path` with `class="body wings"`
- **THEN** `icons.load()` raises an error naming the file and `path`

#### Scenario: A script in an icon

- **WHEN** an icon file holds a `<script>` element
- **THEN** `icons.load()` raises an error naming the file and `script`

#### Scenario: A shape without a class

- **WHEN** an icon file holds a `path` with no class
- **THEN** `icons.load()` raises an error naming the file and `path`

### Requirement: The shipped icons

The base setting SHALL ship `dragon`, `drake`, `cyclops`, `siege_mech` and `war_colossus`, and its Dragon, Drake,
Cyclops, Siege mech and War colossus templates SHALL name them. The dragon's two wings (their `body`, `shade` and
`line` shapes), the cyclops's club, the siege mech's missile pod and the war colossus's missile rack SHALL be marked
`dots`. Their baselines SHALL be the bottoms of their standing feet: dragon 90, siege_mech 90, drake 85, cyclops 93,
war_colossus 94. Every shipped icon SHALL load.

#### Scenario: Shipped icons load

- **WHEN** `test_shipped_data.py` loads every icon of every setting
- **THEN** each loads, and each shipped template's `icon` is found

#### Scenario: The dragon's wings in dots

- **WHEN** the base `dragon` icon is loaded
- **THEN** exactly four of its shapes have `dots` true, and the cyclops's, the siege mech's and the war colossus's have
  one each; the five icons' baselines are 90, 90, 85, 93 and 94

