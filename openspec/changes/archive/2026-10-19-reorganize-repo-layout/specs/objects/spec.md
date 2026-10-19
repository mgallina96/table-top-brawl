## MODIFIED Requirements

### Requirement: The ground pool

Objects on the ground SHALL be a shared list (`POOL`), saved as the `ground` of the open fight's state
(`fight.state`), available to anyone, each entry lying on a cell (`at: [x, y]`). Whenever a character loses a held
object (knocked down, made prone, disarmed, knocked out, killed), it SHALL join the pool on that character's cell. A
broken object SHALL be destroyed instead. Entries loaded without `at` SHALL be put on the free cells nearest the map's
centre. Resetting the fight SHALL empty the pool. Objects SHALL never block movement.

#### Scenario: Dropped on a knockdown

- **WHEN** a character at 4,4 holding a bottle goes down
- **THEN** the bottle is in the pool at 4,4 and they hold nothing

#### Scenario: Each fight its own ground

- **WHEN** a bottle is dropped in a fight in `data/logs/a/` and a fight in `data/logs/b/` is opened
- **THEN** the ground of `data/logs/b/` has no bottle

### Requirement: Common object templates

Every `.json` file under `data/common/objects/` (or the path given) SHALL hold an `objects` list of templates, validated on
load. Names SHALL be unique, ignoring case, across all files. Spawning a template SHALL add independent copies to the
pool.

#### Scenario: Two baseball bats

- **WHEN** "baseball bat" is spawned twice
- **THEN** the pool has two separate bat records
