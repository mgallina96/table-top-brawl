## MODIFIED Requirements

### Requirement: README front page
`README.md` SHALL be the project's front page for users. It says what the project is (a dice-based brawl resolver for fiction with a grid fight screen and an editor), how to install it (`uv sync`), how to play a shipped scenario in at most two commands, and where to go next: the manual for players, the manual for creators, and a short "for developers" section of three lines linking to the tests, `docs/dev/`, `openspec/` and `CLAUDE.md`. It SHALL NOT state behaviour the apps no longer have.

#### Scenario: A new user plays a scenario from the README
- **WHEN** a reader follows the README's commands on a fresh clone
- **THEN** `uv sync` installs the dependencies and `uv run fight --scenario dogs_in_the_alley` (or `uv run fight` and the scenario picker) opens a playable fight

#### Scenario: No stale claims
- **WHEN** the README is read after this change
- **THEN** it doesn't say "there is no distance tracking", and it mentions the grid, maps and scenarios

#### Scenario: Onward links
- **WHEN** a reader reaches the end of the README
- **THEN** it links to `docs/manual/README.md` and to the manual's players and creators paths, and its developer section links to `docs/dev/`, `openspec/` and `CLAUDE.md`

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
