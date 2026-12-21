# settings Specification

## Purpose
TBD - created by archiving change settings. Update Purpose after archive.
## Requirements
### Requirement: Setting folders

The system SHALL read settings from `data/settings/<id>/`, one folder each, the folder name being the setting's id.
A setting folder SHALL hold a `setting.json` with a `name`, an optional `extends` (another setting's id), an optional
`hide` (a list of strings) and an optional `currency` (`{one, many}`, two non-empty words: the money's name for one
and for many, see `money`), plus only `_`-prefixed notes, and MAY hold any of `common/actions`, `common/objects`,
`common/creatures`, `common/finishers`, `fighters`, `maps`, `tiles`, `scenarios`, `tournaments` and `campaigns`, each read as that kind's
folder is today. A data root with no `settings/` folder SHALL be one setting with the id `default`, its own folders
the root's, with no parent.

#### Scenario: Two shipped settings

- **WHEN** `data/settings/base/setting.json` is `{"name": "Base"}` and `data/settings/modern-city/setting.json` is
  `{"name": "Modern City", "extends": "base"}`
- **THEN** both settings load, and Modern City's chain is modern-city then base

#### Scenario: A flat data root

- **WHEN** `FIGHTS_DATA` names `tests/fixtures/data/`, which has no `settings/` folder
- **THEN** the active setting is `default`, and its fighters folder is `tests/fixtures/data/fighters/`

#### Scenario: An unknown key

- **WHEN** a `setting.json` has `"parent": "base"`
- **THEN** loading the settings fails, naming the file and the key `parent`

#### Scenario: A half currency

- **WHEN** a `setting.json` has `"currency": {"one": "crown"}`
- **THEN** loading the settings fails, naming the file and `currency`

### Requirement: Inheritance merges by key

A setting's library SHALL be its own items over its ancestors' merged view. One-file items (sheets, maps, tilesets,
scenarios, tournaments, campaigns) SHALL merge by file stem, wherever under the kind's folder the file sits; common
pool entries SHALL merge by their identity (action `id`, object `name` ignoring case, creature `id`). An item of the
setting SHALL replace an inherited item with the same key; an item with a new key SHALL be added.

#### Scenario: An override

- **WHEN** base has the action `jab` with cost 1 and the child setting's `common/actions/` has a `jab` with cost 2
- **THEN** in the child setting `jab` costs 2, and in base it costs 1

#### Scenario: An addition

- **WHEN** the child has a map file whose stem base doesn't have
- **THEN** the child's maps are base's maps plus that one

#### Scenario: Same stem in another subfolder

- **WHEN** base has `maps/<uuid>.json` and the child has `maps/city/<uuid>.json` with the same stem
- **THEN** the child sees only its own file for that stem

### Requirement: Hiding inherited items

`hide` entries SHALL be `"<kind>/<key>"`, the kind one of `actions`, `objects`, `creatures`, `fighters`, `maps`,
`tiles`, `scenarios`, `tournaments` and `campaigns`, the key an entry's identity or a file's stem. A hidden inherited
item SHALL be absent from the setting's library and from every descendant's, unless a descendant defines that key
itself. A hide SHALL never remove an item the setting defines itself.

#### Scenario: Hiding an action

- **WHEN** the child's `hide` is `["actions/jab"]`
- **THEN** the child's common actions have no `jab`, and a child sheet listing `jab` fails the lint with an unknown
  action

#### Scenario: A grandchild brings it back

- **WHEN** a grandchild of base extends that child and defines its own `jab`
- **THEN** the grandchild has its own `jab`

#### Scenario: Hiding a map

- **WHEN** the child hides `maps/<stem of the Alley>`
- **THEN** `--map Alley` in the child fails with the usual not-found error

### Requirement: The active setting

Every program (`fight`, `editor`, `fights-resolve`, `fights-rating`, `fights-balance`) SHALL work in one active
setting: the one `--setting NAME` names (by id or `name`, ignoring case), else the one the `FIGHTS_SETTING`
environment variable names, else `default` of `data/settings.json`, else the only setting there is; with several
settings and none of those, the program SHALL fail asking for `--setting`. An unknown setting SHALL fail naming the
known ones. A per-folder option (`--maps DIR`, `--common DIR`, `--fighters DIR`, ...) SHALL replace that kind's
folders with the one given, with nothing inherited or hidden.

#### Scenario: The default

- **WHEN** `data/settings.json` is `{"default": "modern-city"}` and `uv run fights-resolve status "Aida Grassi"` runs
  with no `--setting`
- **THEN** it finds Aida Grassi's sheet in `data/settings/modern-city/fighters/`

#### Scenario: Picked on the command line

- **WHEN** `uv run fight --setting base --creature thug --creature thug` runs
- **THEN** the fight uses base's library, and no modern-city sheet is offered

#### Scenario: An unknown setting

- **WHEN** `--setting fantasy` names no setting
- **THEN** the program exits with "unknown setting 'fantasy' (known: base, modern-city)"

#### Scenario: A folder option wins

- **WHEN** `uv run fight --setting modern-city --maps /tmp/maps` runs
- **THEN** the maps come only from `/tmp/maps`, and everything else from modern-city's chain

### Requirement: Links resolve through the layers

The system SHALL resolve a relative link in a file (a scenario's `map` and preset `sheet`, a tournament's or
campaign's sheets and scenarios) against the setting folders of the active chain, the setting's own first, and then by uuid stem
across them; a hidden item SHALL not be found. An absolute path in a save SHALL be used when the file exists, and
otherwise the file with the same uuid stem SHALL be looked for through the active chain.

#### Scenario: A child scenario on a base map

- **WHEN** a modern-city scenario says `"map": "maps/<uuid>.json"` and that file is in base
- **THEN** the scenario loads with base's map

#### Scenario: An overridden map

- **WHEN** modern-city also has `maps/<uuid>.json` with the same stem
- **THEN** the same scenario loads with modern-city's copy

#### Scenario: A save from before the split

- **WHEN** a fight folder's `fight.settings` lists `<project>/data/fighters/<uuid>.json`, and that sheet now is
  `data/settings/modern-city/fighters/<uuid>.json`
- **THEN** `uv run fight --resume <folder>` loads it with that sheet

### Requirement: Saves record their setting

A fight's `fight.settings`, a tournament's `tournament.json` and a campaign's `campaign.json` SHALL record the id of
the setting they were started in as `setting`. Resuming SHALL activate that setting; a save without `setting` SHALL
belong to the default setting; a save whose setting doesn't exist SHALL be refused naming it; `--setting` naming
another setting than the save's SHALL be refused.

#### Scenario: Resuming in its setting

- **WHEN** a fight started with `--setting base` is resumed with no `--setting` and the default is modern-city
- **THEN** it plays in base

#### Scenario: A conflicting option

- **WHEN** that fight is resumed with `--setting modern-city`
- **THEN** the program exits with "this run belongs to the setting base"

#### Scenario: An older save

- **WHEN** a `fight.settings` has no `setting`
- **THEN** it resumes in the default setting, and the next save writes `setting`

### Requirement: The setting lint

`fights-balance` and the editor SHALL check the settings: an error for a `setting.json` that is invalid, an `extends`
naming no setting, a cycle of `extends`, a `hide` entry that isn't `<kind>/<key>` with a known kind, and a
`data/settings.json` `default` naming no setting; a warning for a `hide` naming nothing inherited and for a `hide`
naming an item the setting defines itself. Each setting's merged library SHALL be linted as a single library is today.

#### Scenario: A cycle

- **WHEN** `a` extends `b` and `b` extends `a`
- **THEN** the lint has the error "settings: a extends itself through b"

#### Scenario: A hide that hides nothing

- **WHEN** modern-city hides `actions/pistol_shot` and no ancestor has `pistol_shot`
- **THEN** the lint warns "modern-city: hide 'actions/pistol_shot' names nothing inherited"

#### Scenario: An unknown kind

- **WHEN** a `hide` holds `"spells/fireball"`
- **THEN** the lint has an error naming the entry and the known kinds

### Requirement: The shipped settings

The shipped data SHALL be `data/settings/base/` (`name` "Base": the common actions, objects and creatures and the
tilesets) and `data/settings/modern-city/` (`name` "Modern City", extending base: the fighters, maps, scenarios,
tournaments and campaigns), with `data/settings.json` `{"default": "modern-city"}`; every file SHALL keep its name.
The logs SHALL live in the saves root (`paths.SAVES`, the `save-repo` capability) and the exports (`data/exports/`)
SHALL stay at the data root, both shared by every setting.

#### Scenario: Playing as before

- **WHEN** `uv run fight --scenario <a shipped scenario's name>` runs with no `--setting`
- **THEN** it opens in modern-city with the same map, fighters and common actions as before the split

#### Scenario: Every setting's fights in one saves root

- **WHEN** a fight is played with `--setting base` and another with no `--setting`, with `FIGHTS_SAVES` set
- **THEN** both fight folders are under `FIGHTS_SAVES`

### Requirement: A setting's lighting

A setting folder MAY hold a `lighting.json` next to its `setting.json`, and the system SHALL merge the lighting of a
setting key by key (nested keys too) along its chain: the setting's own value first, then its parent's, up to the
root, then the built-in defaults. The keys and their defaults are:

- `eye`: `key` 0.6, `min` 0.05, `max` 16, `open_s` 0.8, `close_s` 0.15;
- `ambient`: 0.12;
- `glow`: 0.35;
- `tint`: 0.5;
- `effects`: `brightness` 1, `color` `#ff8a30`, `radius` 2.5.

The shipped `base` setting SHALL hold a `lighting.json` with exactly these values. A setting with an invalid
`lighting.json` SHALL fail its lint as an invalid `setting.json` does, naming the file and the key.

#### Scenario: Inherited from base

- **WHEN** `base` has a `lighting.json` with `"glow": 0.35` and `modern-city` has none
- **THEN** modern-city's lighting has `glow` 0.35 and every other key at base's value

#### Scenario: One key overridden

- **WHEN** a setting extending `base` has a `lighting.json` of `{"eye": {"key": 0.6}}`
- **THEN** its lighting has `eye.key` 0.6, and `eye.max` (16), `glow` and the rest from base

#### Scenario: No file anywhere

- **WHEN** a data root with no `settings/` folder (the `default` setting) has no `lighting.json`
- **THEN** its lighting is the built-in defaults

#### Scenario: A bad value

- **WHEN** a setting's `lighting.json` has `"ambient": 2`
- **THEN** the setting's lint reports an error naming `lighting.json` and `ambient`

### Requirement: The gore flag

The data root's `settings.json` SHALL accept `"gore"`, a boolean, and `settings.gore()` SHALL return it: true only
when the key is `true`. A missing file, a missing key or any other value SHALL read as false. The shipped
`data/settings.json` SHALL set `"gore": true`. The flag SHALL change only what the web client draws. No rule, AI
decision, mark or saved state SHALL depend on it.

#### Scenario: Turned on

- **WHEN** the data root's `settings.json` is `{"default": "modern-city", "gore": true}`
- **THEN** `settings.gore()` is true

#### Scenario: Left out

- **WHEN** the data root's `settings.json` is `{"default": "modern-city"}`
- **THEN** `settings.gore()` is false

#### Scenario: Not a boolean

- **WHEN** the data root's `settings.json` has `"gore": "yes"`
- **THEN** `settings.gore()` is false

#### Scenario: The same fight either way

- **WHEN** the same fight folder is replayed once with `"gore": true` and once with `"gore": false`
- **THEN** the two replayed states, marks included, are equal

### Requirement: The 3D map flag

The data root's `settings.json` SHALL accept `"map_3d"`, a boolean, and `settings.map_3d()` SHALL return it: false
only when the key is `false`; a missing file, a missing key or any other value SHALL read as true. `settings.set_flag(key,
value)` SHALL write a boolean key into that file, keeping its other keys and creating the file when it is missing. The
flag SHALL change only which view of the map the fight screen opens with.

#### Scenario: Left out

- **WHEN** the data root's `settings.json` is `{"default": "modern-city"}`
- **THEN** `settings.map_3d()` is true

#### Scenario: Switched off

- **WHEN** the data root's `settings.json` has `"map_3d": false`
- **THEN** `settings.map_3d()` is false

#### Scenario: Written, the rest kept

- **WHEN** `settings.set_flag("map_3d", False)` is called on `{"default": "modern-city", "gore": true}`
- **THEN** the file is `{"default": "modern-city", "gore": true, "map_3d": false}` and `settings.map_3d()` is false

