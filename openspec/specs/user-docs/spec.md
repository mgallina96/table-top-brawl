# user-docs Specification

## Purpose
TBD - created by archiving change add-user-manual. Update Purpose after archive.
## Requirements
### Requirement: README front page
`README.md` SHALL be the project's front page for users. It says what the project is (a dice-based brawl resolver for fiction with a grid fight screen and an editor), how to install it (`uv sync`), how to play a shipped scenario in at most two commands, and where to go next: the manual for players, the manual for creators, and a short "for developers" section of three lines linking to the tests, `docs/dev/`, `openspec/` and `CLAUDE.md`. It SHALL NOT state behaviour the apps no longer have.

#### Scenario: A new user plays a scenario from the README
- **WHEN** a reader follows the README's commands on a fresh clone
- **THEN** `uv sync` installs the dependencies and `uv run fight --scenario dogs_in_the_alley` (or `uv run fight` and the start menu's "New scenario") opens a playable fight

#### Scenario: No stale claims
- **WHEN** the README is read after this change
- **THEN** it doesn't say "there is no distance tracking", and it mentions the grid, maps and scenarios

#### Scenario: Onward links
- **WHEN** a reader reaches the end of the README
- **THEN** it links to `docs/manual/README.md` and to the manual's players and creators paths, and its developer section links to `docs/dev/`, `openspec/` and `CLAUDE.md`

### Requirement: Manual layout with a path per reader
The manual SHALL live in `docs/manual/` as Markdown pages, one page per topic, with `docs/manual/README.md` as its contents page. The contents page lists the pages in two paths, "I want to play" (`getting-started.md`, `playing.md`, `fight-screen.md`, `map.md`, `ai.md`, `rules.md`, `keys.md`) and "I want to make things" (`characters.md`, `actions.md`, `objects.md`, `creatures.md`, `maps.md`, `scenarios.md`, `editor.md`, `command-line.md`, with `rules.md` and `keys.md` shared). Screenshots live in `docs/manual/images/`. The manual SHALL NOT need a site generator to read.

#### Scenario: Every page is in the contents
- **WHEN** the files `docs/manual/*.md` are listed
- **THEN** each one other than `README.md` is linked from `docs/manual/README.md`

#### Scenario: Plain Markdown
- **WHEN** a page is opened on GitHub or in the Obsidian vault
- **THEN** it renders with its headings, tables, code blocks and images, with no build step

### Requirement: Players' pages cover playing a fight end to end
The players' pages SHALL explain, in plain second person and with no internal function or constant names: installing and starting a first scenario and a first free fight; the scenario picker, filling slots, placement and the map picker; taking a turn (choosing a target, an action, a move, a dry run, acting); the fight screen's parts (roster, map pane, turn panel, details, log, the big map's log strip); the map in play (move previews, the threat and sight overlays, the overview, the big map, motion); the AI (suggestions, AI-played fighters, sides, lethality, delay, pausing and stepping); how a fight ends (yielding, down and dead, a scenario's outcome, keep going); saving and resuming (`--resume`, `--reset`); and how the rules work (rolls, damage, conditions, stances, grappling, compulsion).

#### Scenario: Resuming a fight
- **WHEN** a player reads `playing.md` to go on with yesterday's fight
- **THEN** it tells them that every fight has a folder in `data/logs/` and that `uv run fight --resume data/logs/<date>_<time>` goes on with it, and `--reset` starts it over

#### Scenario: Letting the AI play a side
- **WHEN** a player reads `ai.md`
- **THEN** it explains `i` (a suggestion), `A` (the AI plays the current fighter), `p` (pause), `.` (one step), `+`/`-` (faster, slower) and `--auto NAME --delay SECONDS` on the command line

#### Scenario: No internal names
- **WHEN** the players' pages are searched for `why_not`, `R.`, `FightApp` or `MapView`
- **THEN** none is found

### Requirement: Creators' pages cover every kind of content
The creators' pages SHALL explain how to make each kind of content and where it lives: characters (`data/fighters/*.json`: stats, tiers and their budgets, styles, the `brawl-character` skill, peculiar actions, the strength rating with `uv run fights-rating`); actions (categories, costs, rolls, `requires`, effects, overriding a common action); objects (`data/common/objects/`, tags, the ground); creatures (`data/common/creatures/`, `--creature`, fixed creatures as traps); maps (`data/maps/*.json`: terrain, traps, lights, tiles and tilesets, `--tiles dark|light|ascii|PATH`); scenarios (`data/scenarios/*.json`: slots, zones, objectives, waves); the editor (each mode, lint errors and warnings, balance figures, saving, the mirror folder); and the `uv run fights-resolve` command line for narrators (`range`, `place`, `initiative`, `options`, `act`, `status`, `reset`, `--fight`, the outcome JSON and its `summary`). `command-line.md` MAY name outcome fields and flags as they appear in the JSON.

#### Scenario: Making a scenario with waves
- **WHEN** a creator reads `scenarios.md`
- **THEN** it walks through making a scenario in the editor (map, slots, zones, an objective, a wave), using a shipped scenario such as `wolves_in_the_park` as the worked example, and says how to play it with `uv run fight --scenario NAME`

#### Scenario: Driving a fight from the command line
- **WHEN** a narrator reads `command-line.md`
- **THEN** it shows `uv run fights-resolve act data/fighters/a.json jab data/fighters/b.json --to 4,5` and explains the outcome JSON's `summary` (prose with no numbers) and its flags

### Requirement: Examples use shipped data and work
Every example in the manual SHALL use data that ships with the project (the scenarios `death_match`, `dogs_in_the_alley`, `wolves_in_the_park`; the sheets in `data/fighters/`; the maps in `data/maps/`; the common actions, objects and creatures) or say plainly that a path is a placeholder (`data/fighters/a.json`). Every procedure SHALL have been tried in the app, or in a headless session, when it is written. The check that a named file exists SHALL report a missing one as a pytest warning, not a failure, so that renaming content never breaks the build.

#### Scenario: A named scenario exists
- **WHEN** a page names a scenario, map or fighter file as something to run
- **THEN** that file exists in `data/scenarios/`, `data/maps/` or `data/fighters/`

#### Scenario: A renamed scenario
- **WHEN** `data/scenarios/dogs_in_the_alley.json` is renamed and a manual page still names it
- **THEN** `tests/test_manual.py` passes with a warning naming the page and the missing file

### Requirement: Generated reference sections
The key reference in `keys.md`, the action field and step references in `actions.md`, and the sheet and creature field references in `characters.md` and `creatures.md` SHALL be generated by `docs/manual/generate.py`, between the markers `<!-- generated: NAME -->` and `<!-- end generated -->` (NAME is `keys`, `action-fields`, `action-steps`, `sheet-fields` or `creature-fields`). Keys come from the fight screen's key table (`fight.KEY_GROUPS` through `fight.key_rows()`, by group: General, Turn, Panes, AI, Map with the map's own keys, Fight) and from the `BINDINGS` of the editor's app and screens, by screen. Field references come from the editor's form sections (`editor.SECTIONS`, `SHEET_SECTIONS`, `CREATURE_SECTIONS`): each field's label, kind and help text, by section. The step reference comes from the step registry: for each step type, what it does, the lists it may go in and each param's kind and help text. The same `action-steps` section SHALL be generated into the brawl-character skill's `references/action_schema.md`. Running the script rewrites only what lies between the markers.

#### Scenario: A new key appears in the manual
- **WHEN** a binding is added to a group of `fight.KEY_GROUPS` and `uv run python docs/manual/generate.py` runs
- **THEN** `keys.md` lists the new key under that group with its description, and the text outside the markers is unchanged

#### Scenario: Field help in the manual
- **WHEN** the action field reference is generated
- **THEN** its "Basics" section lists `category` with the help text "strike, grapple, movement, defense, dirty, improvised or recovery. ..." as the editor shows it

#### Scenario: A new step type appears in the manual and the skill
- **WHEN** a step type is added to the registry and `uv run python docs/manual/generate.py` runs
- **THEN** `actions.md` and the skill's `action_schema.md` list it with its lists and params, and `tests/test_manual.py` passes

### Requirement: Checks that keep the manual in step
`tests/test_manual.py` SHALL fail when:
- a generated section differs from what `docs/manual/generate.py` would write now, with a message naming the file and the command to run (`uv run python docs/manual/generate.py`);
- a relative link in `README.md` or `docs/manual/*.md` points to a missing file, or its `#anchor` to a missing heading, or an image is missing;
- a page in `docs/manual/` is not reachable from `docs/manual/README.md`;
- a `--flag` written after `fight`, `editor`, `fights-resolve`, `fights-rating` or `fights-balance` in a code block is not accepted by that program's parser (for `fights-resolve`, by the main parser or a subcommand's).

#### Scenario: Stale keys page
- **WHEN** `keys.md` was generated before a binding changed
- **THEN** the test fails with "docs/manual/keys.md is out of date: run uv run python docs/manual/generate.py"

#### Scenario: Broken link
- **WHEN** `playing.md` links to `map.md#overlays` and `map.md` has no heading "Overlays"
- **THEN** the test fails naming `playing.md` and the link

#### Scenario: Unknown flag
- **WHEN** a code block in the manual says `uv run fight --scenario dogs_in_the_alley --fast`
- **THEN** the test fails naming `--fast` and `fight`; `--scenario`, `--auto`, `--delay`, `--tiles` and `--resume` pass

### Requirement: Generated screenshots
The manual's screenshots SHALL be SVG files in `docs/manual/images/`, written by `docs/manual/screenshots.py`, which drives the apps headless (Textual's `run_test()` and `export_screenshot()`, no extra dependency) from a list of recipes: a name, the app and its arguments, a terminal size, and steps (keys to press, a condition to wait for). Every recipe uses a fixed seed, the `dark` tileset, and motion and callouts off unless the shot shows them, and waits on what the shot shows, never on a timed pause. `--only NAME` regenerates one shot; with no option every shot is regenerated. The shots cover at least the scenario picker, the slot screen, placement, the fight screen mid-fight at 160×45, a move preview, the big map with its log strip, the overview, an overlay, an AI suggestion, the keys screen, the editor on an action with its balance figures, a fighter's strength panel, the map painter and the scenario placer. The old `docs/screenshots/` files are left as they are.

#### Scenario: Regenerating one shot
- **WHEN** `uv run python docs/manual/screenshots.py --only keys` runs
- **THEN** only `docs/manual/images/keys.svg` is rewritten

#### Scenario: Same code, same picture
- **WHEN** the script runs twice on unchanged code with the same Textual version
- **THEN** the SVGs it writes are identical

#### Scenario: Every image is used
- **WHEN** `docs/manual/images/` is listed
- **THEN** every SVG in it is referenced by at least one manual page and has a recipe

### Requirement: The screenshot script is tested
`tests/test_manual.py` SHALL run one cheap recipe of `docs/manual/screenshots.py` into `tmp_path` and check that it writes a non-empty SVG, without touching `docs/manual/images/`. The full run is offline, by hand.

#### Scenario: A broken recipe is caught
- **WHEN** a change renames a screen the tested recipe waits for
- **THEN** `uv run pytest tests/test_manual.py` fails

#### Scenario: Images untouched by tests
- **WHEN** the test suite runs
- **THEN** no file under `docs/manual/images/` is written

### Requirement: User-facing changes update the manual
`openspec/config.yaml` SHALL carry a house rule that a change altering what a player or creator sees (a key, a screen, a flag, a data field, a rule) updates the manual page that describes it, reruns `docs/manual/generate.py`, and reruns the screenshots it affects, and that its tasks name those pages and shots. CLAUDE.md's Reference section SHALL point to `docs/manual/` and its two scripts.

#### Scenario: A change adds a fight screen key
- **WHEN** a new OpenSpec change adds a key to the fight screen
- **THEN** its tasks include regenerating `keys.md`, updating the page that explains the key, and naming any screenshot to rerun

### Requirement: The manual covers tournaments

The user manual SHALL have a tournaments page: playing one (`--tournament`, the bracket screen for a knockout and for
a round robin, a match, a team match, resume, all-AI tournaments, recovery with and without `full_recovery`, dead
fighters forfeiting, the table and playoffs) and writing one (the file's fields, formats, teams, which scenarios can be
rounds and why, team-sized scenarios, the editor's Tournaments section), linked from the manual's index. The generated
references SHALL include the tournament fields and the bracket screen's keys, and the page SHALL carry screenshots of
the bracket screen of a knockout and of a round robin, and of the editor's tournament form.

#### Scenario: The fields reference

- **WHEN** `docs/manual/generate.py` runs
- **THEN** the tournaments page's generated fields block lists `name`, `seed`, `round_limit`, `format`,
  `full_recovery`, `participants` (`sheet`, `creature`, `auto`), `teams` (`name`, `members`), `rounds`, `playoff` and
  `playoff_rounds`, and `tests/test_manual.py` passes

### Requirement: The manual covers the start menu

The players' pages SHALL start from the start menu (`uv run fight`): resuming a saved fight, scenario or tournament,
and starting a new fight, scenario or tournament from it, with the command-line options as the shortcut they remain.
The page SHALL carry a screenshot of the start menu, and the generated keys reference SHALL list the start menu's keys.

#### Scenario: The start menu's keys

- **WHEN** `docs/manual/generate.py` runs
- **THEN** the keys reference has a "Start menu" group with `q` and `?`, a "Home" group with `n` and `r`, and a
  "New and Resume" group with Enter and Esc, and `tests/test_manual.py` passes

