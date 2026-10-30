# balance-analysis Specification

## Purpose

`balance.py` helps design actions, fighters and creatures. It lints them (errors that would break loading, the
engine or the data tests, and warnings that are only guidelines), and it measures what one use of an action does
in a given matchup, through the engine itself, so a new mechanic shows up without changes to the analysis.
## Requirements
### Requirement: Errors versus warnings

The system SHALL lint an action into errors and warnings. Errors SHALL be what the action schema rejects, a
duplicate id among its siblings, and the scope rules; the editor SHALL refuse to save while any error remains.
Warnings SHALL be guidelines that never block a save. Untouched shipped data SHALL have no errors in its own
scope.

#### Scenario: Duplicate id

- **WHEN** a common action is renamed to `jab` while the pool has a `jab`
- **THEN** the lint has the error `duplicate id 'jab'`

#### Scenario: Shipped data is clean

- **WHEN** every common action, creature action and sheet action is linted in its own scope
- **THEN** none has errors

### Requirement: Scope rules

The system SHALL report as errors: a common action not open to humanoids (`requires.self_type` without
humanoid); a creature action without a description, whose `self_type` excludes the creature's own type, or
whose id is a common action that creature type already has. A sheet or creature action that replaces a common
action the character wouldn't otherwise get SHALL only be a warning.

#### Scenario: Creature shadowing a common move

- **WHEN** a wolf's own action is named `pin`, which beasts already have
- **THEN** the lint has an error telling to pick another id

#### Scenario: Sheet shadowing

- **WHEN** a fighter's own action is named `jab`
- **THEN** the lint warns that it replaces the common action `jab` for this character

### Requirement: Tag typos

When the tags fighters and creatures carry are known, the system SHALL warn about any tag an action requires,
accepts in a `*_tags_any` group or excludes in `*_tags_not` that nobody carries.

#### Scenario: Misspelt tag

- **WHEN** an action requires the target tag `undaed` and the only known tag is `undead`
- **THEN** the lint warns `no fighter or creature is tagged undaed`

### Requirement: Guideline warnings

The system SHALL add the character builder's checks on an action as warnings (when the builder skill is
present), and SHALL warn when a condition entry has a `min_margin` where nothing is rolled (a `condition` step in `on_miss`, `before` or `always`, a
hold's conditions, a step in `on_hit` of a self action that doesn't roll against clinchers).

#### Scenario: Pointless margin

- **WHEN** a self action's `on_hit` has `{"step": "condition", "on": "self", "cond": "guarding", "min_margin": 2}`
- **THEN** the lint warns that min_margin has no effect there

### Requirement: Sheet and creature lint

The system SHALL lint a fighter sheet with the schema's editor-level sheet check as errors and, only when there
are none, warnings for: a name another sheet uses, a tier outside frail/average/fit/trained/elite or a stat sum
off that tier's budget (24/30/33/36/40), a style outside brawler/grappler/dodger/trickster/tank, stats outside
1-10, a stat without a reason, max HP/stamina other than 18 + 2×END and 10 + END, initiative more than 2 away
from (2×AGI + WIT) / 3 or different without an `initiative_reason`, more than 5 own actions, and none. A creature
template SHALL be linted with its schema check (own actions only by id) plus an id another creature has as
errors, and a missing description or stats outside 1-10 as warnings.

#### Scenario: Over budget

- **WHEN** a "fit" sheet's stats sum to 35
- **THEN** the lint warns `stats sum 35, the fit budget is 33`

### Requirement: Scenario from requirements

The system SHALL build throwaway attacker and defender sheets (from a baseline or a real sheet, with fresh
status and the sheet's tags kept, but no own actions) set up so the action is legal, by placing them at the action's
range and then letting every requirement predicate of the action and every step of the action arrange what it needs:
the attacker's stats raised to `min_stat` (noted), creature types as required, the tags the action asks for added
(the first `*_tags_any` entry) and the tags it excludes removed, conditions on either side, a pin, a held object of
the needed tag, the scene tag, a pinned bystander for a `break_holds` step, an object to pick up for a `pick_up`
step, a compulsion target for a `compel` step with `target: choose`, a run-up for `roll.charge`, and two cells between
the pair for a `close_in` step. Each assumption SHALL be listed in the report's notes. If the action still isn't
legal, the report SHALL hold the reason instead of figures. Every predicate and step type SHALL define its
arrangement or declare that it needs none.

#### Scenario: Excluded tag on a real sheet

- **WHEN** an action with `target_tags_not: ["armored"]` is analysed against a sheet tagged armored
- **THEN** the defender is untagged for the scenario and the notes say "defender untagged armored"

#### Scenario: Shipped actions can be set up

- **WHEN** any shipped action is analysed against every-stat-5 baselines
- **THEN** it isn't blocked

#### Scenario: A step type without an arrangement

- **WHEN** a step type is registered with no `arrange()` and without declaring that it needs none
- **THEN** the registry test fails naming it

### Requirement: Exact hit and crit odds

The system SHALL compute the hit and crit chance of a rolled action exactly, over the 100 pairs of d10s, with the
same fixed modifiers the engine adds (stat or better of two stats, to_hit, condition and knockdown modifiers,
escape penalty, a ranged weapon's range modifier, cornered against an AGI defense, after the turn's stamina is
paid). A hit is a margin above 0 and a crit a margin of 5 or more.

#### Scenario: Even stats

- **WHEN** a STR-vs-AGI strike is analysed between every-stat-5 fighters
- **THEN** the hit chance is 45% and the crit chance 15%

### Requirement: Everything else through the engine

The system SHALL measure damage, conditions, flags, healing, stamina, chance to down a fresh defender, uses to
down, submission uses to lock and a compulsion's chance and expected obeyed turns with a fixed-seed Monte Carlo
of the action through the engine, every run resolving the same scenario state (which it never changes). An action
the engine fails on SHALL be reported as blocked with the error, not crash.

#### Scenario: Repeatable

- **WHEN** the same action is analysed twice with the same matchup
- **THEN** the figures are identical

#### Scenario: Nothing to restore

- **WHEN** `swing_object` is analysed with 200 runs
- **THEN** the scenario's state has the same ground and statuses before and after, and no fight file is written

### Requirement: Hit grid

The system SHALL give, for a rolled action, the exact hit chance with every stat at 3, 5 and 7 for the attacker
(rows) against the defender (columns), leaving a cell empty when the attacker's level is under the action's
`min_stat`.

#### Scenario: Gated cells

- **WHEN** the grid is computed for an action needing TEC 5
- **THEN** the attacker row at level 3 is empty

### Requirement: Peers and verdicts

The system SHALL compare an action with the pool's actions of the same category and kind of target, best damage
per stamina first, and SHALL flag (as things to look at, not rules) a builder score above 4.5, a hit chance of
85% or more at even stats with damage, free damage at cost 0, damage per stamina more than 1.25 times the best
peer's, and downing a fresh defender in one use 20% of the time or more.

#### Scenario: Free damage

- **WHEN** a damaging action costs 0
- **THEN** the verdicts include "free damage: cost 0"

### Requirement: Builder score

The system SHALL compute the builder's heuristic for damaging opponent actions: (average of the `damage` step's dice +
1.5 × number of `condition` steps on the defender in `on_hit` + `roll.to_hit`) / cost (cost at least 1).

#### Scenario: Score of a 1d6 strike

- **WHEN** an action has a `1d6` damage step and one condition step on the defender in `on_hit`, no to_hit and costs 2
- **THEN** its builder score is (3.5 + 1.5) / 2 = 2.5

### Requirement: Baseline fighters

The system SHALL provide a baseline fighter with every stat at a given level, HP 18 + 2×END and stamina 10 + END,
humanoid by default, used as the default matchup (level 5) and by the strength rating.

#### Scenario: Level 5

- **WHEN** a level-5 baseline is built
- **THEN** it has every stat 5, 28 HP and 15 stamina

### Requirement: Command line table

`uv run fights-balance` SHALL print a table of every common action (plus `--sheet` files' own actions) with category, id,
source, cost, hit, crit, average damage, damage per stamina, chance to down, and the conditions and flags it
causes, sorted by category and then damage per stamina, for `--attacker` / `--defender` given as a level or a
sheet (default 5), filtered by `--category`, with `-n` simulations per action and `--common` for another pool.
Blocked actions SHALL show their reason.

#### Scenario: One category

- **WHEN** `uv run fights-balance --category grapple` is run
- **THEN** only grapple actions are listed

### Requirement: Scenarios are placed on the arena

The scenario built for an action SHALL place the attacker and the defender on the default arena at a distance the
action can be used from (adjacent for striking and clinch, 3 cells for apart, 2 for closing actions), with the
bystander for interrupts adjacent to the defender. A dash scenario SHALL give a destination within twice the
attacker's speed, and a disengage scenario a free cell to move to.

#### Scenario: Closing action

- **WHEN** tackle is analysed
- **THEN** the defender stands 2 cells from the attacker and the action isn't blocked

#### Scenario: Shipped actions still set up

- **WHEN** any shipped action is analysed against every-stat-5 baselines on the arena
- **THEN** it isn't blocked

### Requirement: Scenarios place features and objects

The scenario for an action SHALL put the defender next to a cell with every `target_near` tag and the attacker next
to one with every `self_near` tag (the arena's walls and door, or a feature cell added to a copy of the map when the
arena lacks the tag), an object to pick up next to the attacker, a straight run-up of 2 cells for `charge` actions,
and SHALL note each assumption. The exact odds SHALL take a `flanked` option adding the flanking bonus.

#### Scenario: Wall slam

- **WHEN** wall_slam is analysed
- **THEN** the defender stands next to the arena's wall and the notes say "defender next to the wall"

#### Scenario: Bark rub

- **WHEN** bark_rub is analysed on the arena, which has no tree
- **THEN** a tree cell is added next to the attacker and the action isn't blocked

### Requirement: Reach of an action

The analysis of an opponent action SHALL report its reach: the farthest starting distance (in cells, on an empty
arena) from which the attacker can move and use it in one turn, given the attacker's speed and the action's range,
closing and movement fields.

#### Scenario: Jab with speed 3

- **WHEN** jab is analysed for an attacker with speed 3
- **THEN** the reach is 4 cells

### Requirement: Map lint

`balance.lint_map(data, others=(), asked=None, tileset=None)` SHALL return `(errors, warnings)` for a map record
without any UI code. Errors SHALL be every message `schema.Map` gives (what `R.load_map()` refuses). Warnings SHALL be:
no cell tagged `exit`; standable cells that can't be reached by walking (`R.path_steps()`) from the largest group of
standable cells, with their count and the first such cell; a legend glyph no row uses (`.` excepted); a legend entry
for `.` that blocks; terrain that can't work (a crossable cell with no way across, a `stay` effect on a blocking cell,
an `enter` effect on a cell nobody can enter, a `once` effect on `stay`); a legend `tile` the given `tileset` lacks
("legend 'D': tile 'x' isn't in the dark tileset: drawn as its default", only when `tileset` is given); a feature tag
that no `requires.self_near` / `target_near` in `asked` names and a scene tag that no `requires.env_tag` names (only
when `asked` is given); a `name` one of `others` also has. Untouched shipped maps SHALL have no errors.

#### Scenario: Sealed room

- **WHEN** a 10x10 map has a wall across row 5 from edge to edge
- **THEN** a warning says the cells beyond it can't be reached from the rest, first at the first such cell

#### Scenario: No exit

- **WHEN** the arena's `D` is painted `#`
- **THEN** a warning says the map has no exit and the errors are empty

#### Scenario: A tile the tileset lacks

- **WHEN** the arena's `D` entry names `tile: "x"` and it is linted with `tileset="dark"`
- **THEN** a warning says "legend 'D': tile 'x' isn't in the dark tileset: drawn as its default"

#### Scenario: Shipped maps

- **WHEN** `data/maps/arena.json` and `data/maps/warehouse.json` are linted
- **THEN** neither has errors

### Requirement: Feature names carry no digits

`balance.map_name_errors(data)` SHALL return one error per legend entry whose `name` contains a digit ("legend
'<glyph>': name '<name>' has a digit (the narrator gets no numbers)"), without UI code; the map's own `name` SHALL not
be checked. The map lint (`lint_map()`, from `add-map-editor`) SHALL count these messages among its errors, so the
editor refuses to save such a map. The shipped maps SHALL have none (`tests/test_data.py`).

#### Scenario: A numbered table

- **WHEN** a map's legend names `T` "table 2"
- **THEN** `map_name_errors()` returns "legend 'T': name 'table 2' has a digit (the narrator gets no numbers)"

#### Scenario: Shipped maps

- **WHEN** `data/maps/arena.json` and `data/maps/warehouse.json` are checked
- **THEN** `map_name_errors()` returns nothing for either

### Requirement: Object lint

`balance.lint_object(o, other_names=())` SHALL return `(errors, warnings)` for a common object template without any UI
code.
- Errors SHALL be:
  - the message `R.check_object(o, template=True)` gives;
  - "two objects are named 'x'" when one of `other_names` matches the name in any case.
- Warnings, given only when there are no errors, SHALL be:
  - a tag outside the known object tags (light, heavy, swingable, throwable, breakable, sharp, ranged);
  - `damage` on an object that is neither swingable nor throwable;
  - `range_mod` on an object that isn't ranged.

Every shipped object SHALL lint with no errors.

#### Scenario: Shipped objects

- **WHEN** every object of `data/common/objects/` is linted against the others' names
- **THEN** none has errors

#### Scenario: A duplicate name in another case

- **WHEN** a new object is named "Brick" and `other_names` holds "brick"
- **THEN** the errors include "two objects are named 'Brick'"

#### Scenario: A typo in a tag

- **WHEN** an object has the tags `["throwabel"]`
- **THEN** a warning names the unknown tag `throwabel`

### Requirement: Tileset lint

`balance.lint_tileset(data, others=())` SHALL return `(errors, warnings)` for a tileset record (notes, `_`-prefixed
keys, aside) without any UI code.
- Errors SHALL be every message `schema.Tileset` gives (what `tilesets.load_tileset()` refuses).
- Warnings SHALL be:
  - for each tile that one of `others` has and this tileset lacks: "tile 'x' isn't in <name>: drawn as its default
    there";
  - a default rule that can never be reached because an earlier rule matches every entry it would.

The shipped dark and light tilesets SHALL lint with no errors and no warnings against each other.

#### Scenario: Shipped tilesets

- **WHEN** `data/tiles/dark.json` is linted with light as `others`, and light with dark
- **THEN** neither has errors or warnings

#### Scenario: A tile only dark has

- **WHEN** dark gains a tile `pool_table` and light is linted with dark as `others`
- **THEN** a warning says "tile 'pool_table' isn't in light: drawn as its default there"

#### Scenario: A double-width glyph

- **WHEN** a tile's glyph is an emoji
- **THEN** the errors include the schema's message that the glyph is not single-width

### Requirement: The narrator's parenthesis stays short

The lint SHALL warn, and never error, when the text the narrator line shows in parentheses after an action's name is
longer than 100 characters. That text is the action's `narration` when set, else its `description`. The warning SHALL
name the action, the field the text came from, and its length. It applies to common actions, sheets' own actions and
creature templates' actions.

#### Scenario: A long description without narration

- **WHEN** an action has no `narration` and a 164-character `description`
- **THEN** the lint warns "red_zone_flurry: the narrator's text (description) is 164 characters; keep it to 100 or
  add a shorter narration", and the editor still saves it

#### Scenario: A short narration covers a long description

- **WHEN** an action has a 164-character `description` and a 40-character `narration`
- **THEN** there is no warning

#### Scenario: The limit itself

- **WHEN** the text is exactly 100 characters
- **THEN** there is no warning

### Requirement: Scenarios arrange stacking conditions

The system SHALL have `balance.scenario()` give a character a stacking condition (`bleeding`, `burning`, `poisoned`) as
a one-instance list (`[3]`), never an integer, and SHALL arrange `self_has`/`target_has` of `burning` and `wet` and
`holding_tag: molotov` from the shipped objects, so that every shipped action is legal in its scenario.

#### Scenario: put_out is legal

- **WHEN** `scenario()` is built for `put_out`
- **THEN** the actor has `burning` as a list, is not clinched, and `why_not()` allows it

#### Scenario: smother and throw_firebomb

- **WHEN** `scenario()` is built for `smother` and for `throw_firebomb`
- **THEN** the target burns, and the actor holds a molotov, respectively, and both are legal

