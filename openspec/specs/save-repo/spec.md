# save-repo Specification

## Purpose
TBD - created by archiving change save-repo. Update Purpose after archive.
## Requirements
### Requirement: The saves root

The system SHALL keep every play session's folders (fights, tournaments, campaigns, chronicles, the CLI's scratch
fight) under one saves root, `paths.SAVES`, the default of every program's `--logs`: `FIGHTS_SAVES` when set; else
`<FIGHTS_DATA>/logs` when `FIGHTS_DATA` is set; else the platform's per-user data folder for `fights` (roaming on
Windows: `%APPDATA%\fights\saves`) plus `saves`. `--logs DIR` SHALL still win for one run.

#### Scenario: The override

- **WHEN** `FIGHTS_SAVES` is `<tmp>/my-saves` and a fight is started from the start menu with no `--logs`
- **THEN** its folder is `<tmp>/my-saves/<date>_<time>/`, and nothing is written under the checkout's `data/logs/`

#### Scenario: The per-user default

- **WHEN** neither `FIGHTS_SAVES` nor `FIGHTS_DATA` is set
- **THEN** `paths.SAVES` is `platformdirs.user_data_dir("fights", appauthor=False, roaming=True)` plus `saves`, outside
  the checkout

#### Scenario: A data root keeps its logs

- **WHEN** `FIGHTS_DATA` is `tests/fixtures/data` and `FIGHTS_SAVES` is not set
- **THEN** `paths.SAVES` is `tests/fixtures/data/logs`

### Requirement: Portable paths in saves

The system SHALL write every path it puts into a save (the `fight.commands` head and its `map` and `grid` ops,
`fight.settings`, a tournament's, campaign's or chronicle's state) as `$DATA/<path under the data root>` when it is
under the data root, `$FIGHT/<name>` when it is in the save's own folder, `$SAVES/<path under the saves root>` when
it is elsewhere under the saves root, and absolute otherwise. Reading SHALL accept those forms, relative paths as
before, and absolute paths: one that exists is used; one that doesn't SHALL be re-anchored by its segments
(`.../data/<rest>` on the data root, `.../logs/<rest>` on the saves root) and then by its uuid stem in the active
setting chain's folder of its kind. The system SHALL NOT rewrite an existing save to convert its paths.

#### Scenario: Written portable

- **WHEN** a new fight with Aida Grassi (`settings/modern-city/fighters/<uuid>.json` under the data root) on a map of
  the setting is saved
- **THEN** `fight.settings` and the `fight.commands` head name them `$DATA/settings/modern-city/...`, with no drive
  letter or user folder in them

#### Scenario: A save from another checkout resumes

- **WHEN** a fight folder whose `fight.settings` and `fight.commands` name its sheets and map as
  `C:\elsewhere\Fights\data\settings\modern-city\fighters\<uuid>.json` (a path that doesn't exist here) is resumed
  with the fixtures' data root
- **THEN** it loads with those sheets and map from this data root, and its files are byte for byte unchanged

#### Scenario: A sheet of the fight's own folder

- **WHEN** a fight with a creature whose sheet is copied into the fight's folder is saved, the folder is moved under
  another saves root, and the fight is resumed there
- **THEN** the creature's sheet is read from the moved folder

#### Scenario: Found by its uuid

- **WHEN** a saved sheet path is `D:\old\fighters\<uuid>.json` (no `data` segment) and `<uuid>.json` is in the active
  setting's fighters
- **THEN** the fight resumes with that sheet

### Requirement: The saves repo

The saves root MAY be a git repository, and the system SHALL treat it as one only when the root itself is the top of
the work tree. A folder inside another work tree (the game's checkout) SHALL never be committed to, pulled or pushed.
Without git, without a repo, or without a remote, saving SHALL work as it does without this capability, with no
error.

#### Scenario: Inside the game's checkout

- **WHEN** `fight --web --logs <checkout>/data/logs` runs and stops
- **THEN** no git command changes the checkout: its `git status` and `git log` are what they were

#### Scenario: Git missing

- **WHEN** the `git` executable can't be found and a web session starts and stops
- **THEN** the session plays and saves as usual, and the console says once that the saves aren't synced

### Requirement: Sync around a web session

When `fight --web` starts with a saves root that is a repo, the system SHALL commit whatever is uncommitted with the
message `Saves left uncommitted, found at launch`, then, when the branch has an upstream, take in the upstream's
commits and push its own, before the server takes connections. A saves root that isn't a repo, or whose branch has no
upstream, SHALL be named on the console as staying on this machine. When the server stops, it SHALL close the log
files of the fights still open, then commit what the session wrote with the
message `Play session <date> <start>–<end> on <host>` (the body naming each top-level folder touched) and, when the
branch has an upstream, take in what was pushed meanwhile and push. Nothing to commit SHALL make no commit. A failed pull or push SHALL be a warning on the
console and, for the launch, on the start menu's message line; the session SHALL go on. The console SHALL say when the
close starts to sync with the upstream, and ctrl+c while the close runs SHALL end it with a warning, what isn't pushed
left for the next session's launch. `fights-web --replay` and
`--icons` SHALL NOT sync. Every git call SHALL run with `GIT_TERMINAL_PROMPT=0` and a timeout.

#### Scenario: Leftovers committed at launch

- **WHEN** the saves repo has an uncommitted fight folder (written by `fights-resolve`) and `fight --web` starts
- **THEN** a commit `Saves left uncommitted, found at launch` holds it before the first tab connects

#### Scenario: Another machine's session arrives

- **WHEN** the remote (a bare repo in `tmp_path`) has a chronicle folder pushed from a second clone, and `fight --web`
  starts on the first
- **THEN** the chronicle is in the saves root and the start menu's Resume list shows it

#### Scenario: A session committed and pushed

- **WHEN** a web session plays a fight and the server is stopped
- **THEN** one commit `Play session ...` holds the fight's folder, and the remote's branch points at it

#### Scenario: Offline

- **WHEN** the remote can't be reached at launch and at close
- **THEN** the session plays, the close commit is made locally, the console warns twice, and the next close with the
  remote back pushes both

#### Scenario: Interrupted while it pushes

- **WHEN** a session was played, the server is stopped, and ctrl+c is pressed again while the close pushes
- **THEN** the program ends with a warning and no traceback, the session's commit is local, and the next launch pushes
  it

#### Scenario: A fight still open when the server stops

- **WHEN** the server is stopped with a fight open in a tab
- **THEN** its log file is closed before the close commit, the commit holds the whole log, and nothing is left
  uncommitted

#### Scenario: Not synced

- **WHEN** `fight --web` starts with a saves root that isn't a git repo, or one with no remote
- **THEN** the console says that these saves stay on this machine

#### Scenario: Nothing played

- **WHEN** the start menu is opened and the server stopped with no fight played
- **THEN** no commit is made

### Requirement: A save is never merged

When the local branch and its upstream have both moved on, the system SHALL merge them when no top-level save folder
changed on both sides. Otherwise (or when git can't merge them) it SHALL leave the branch as it was: the launch SHALL
warn that the two machines have diverged, naming the folders, `git -C <root> pull` and `fights-saves sync`, the
session SHALL go on with the local saves, and the close SHALL commit without pushing.

#### Scenario: Different fights on two machines

- **WHEN** the remote has a fight's folder the local repo lacks, the local repo has another one the remote lacks, and
  `fight --web` starts
- **THEN** both folders are in the saves root, and the remote's branch points at a commit that holds both

#### Scenario: The same fight on two machines

- **WHEN** the same fight's folder was changed here and on the remote, and `fight --web` starts and stops
- **THEN** no merge commit exists, the start menu's message line names the divergence, the session's commit is local
  only, and the remote's branch is unchanged

### Requirement: What the saves repo keeps out

The `.gitignore` the system writes in a saves repo SHALL exclude `chronicle.lock`, `chronicle.dm`, `*.tmp`,
`load.tmp`, the chronicles' autosave slots (`saves/auto-*/`) and the CLI's scratch fight (`/cli/`), and its
`.gitattributes` SHALL be `* -text`. Files already there SHALL NOT be overwritten.

#### Scenario: A chronicle with autosaves

- **WHEN** a chronicle folder holds `saves/auto-day3/`, `saves/quick-quick/`, `chronicle.lock` and `chronicle.dm`,
  and a session's close commit runs
- **THEN** the commit holds the chronicle's log, state and `saves/quick-quick/`, and none of the autosave slot, the
  lock or the heartbeat

#### Scenario: Bytes as written

- **WHEN** a `fight.commands` with LF line ends is committed on Windows with `core.autocrlf=true`, and cloned again
- **THEN** the clone's file is byte for byte the original

### Requirement: The fights-saves command

`uv run fights-saves` SHALL offer `where`, `init [--remote URL]`, `clone URL`, `migrate [--from DIR]` and `sync`,
each taking `--saves DIR` (default the saves root). `where` SHALL print the root, whether it is a repo, its upstream,
how far ahead and behind, and whether it is dirty. `init` SHALL make the root a repo with the ignore and attributes
files and a first commit, and with `--remote` add it and push. `clone` SHALL clone into a missing or empty root, and
refuse otherwise. `migrate` SHALL move each top-level entry of `--from` (default the checkout's `data/logs/`) into
the root, skipping and naming any entry whose name is taken, then commit when the root is a repo. `sync` SHALL run the
launch step, then the close step.

#### Scenario: A new machine

- **WHEN** `fights-saves clone <bare repo>` runs with an empty `FIGHTS_SAVES` folder
- **THEN** the folder holds the saves, and `fight --resume <root>/<chronicle>` on it loads

#### Scenario: Clone into a used folder

- **WHEN** `fights-saves clone <URL>` runs and the root already holds a fight folder
- **THEN** it exits non-zero naming the folder, and nothing is changed

#### Scenario: Migrating the old logs

- **WHEN** `fights-saves migrate --from <tmp>/old` runs with `old` holding `2026-10-15_140442/`, its `.txt`, and
  `2026-11-02_201500_chronicle/`, and the root (a repo) already holds `2026-10-15_140442/`
- **THEN** the `.txt` and the chronicle are moved in and committed, `2026-10-15_140442/` stays in `old`, and the output
  names it as skipped

#### Scenario: Where

- **WHEN** `fights-saves where` runs on a repo one commit ahead of its upstream with an uncommitted file
- **THEN** it prints the root, the upstream, `ahead 1, behind 0` and that it is dirty

### Requirement: The old saves hint

The system SHALL put `Your saves are still in data/logs: run fights-saves migrate` on the start menu's
message line when the menu opens on the default saves root, the root holds no entry, and the checkout's `data/logs/`
holds at least one.

#### Scenario: Before migrating

- **WHEN** the start menu opens with an empty saves root and a fight folder in the checkout's `data/logs/`
- **THEN** its message line is `Your saves are still in data/logs: run fights-saves migrate`

