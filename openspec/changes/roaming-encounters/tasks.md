## 0. Before starting

- [x] 0.1 Read the code merged since this change was written (`engine/world.py`'s `Chronicle.plan()`, `apply()`,
  `roll_encounter()`, `_begin_encounter()`, the load check; the world screen) and match this change's names to it;
  if `night-that-matters` or `sibling-exits-and-zone-painting` merged first, keep their behaviour (sight at night,
  zone painting for `home`)

## 1. Data and lint

- [x] 1.1 `schema.py`: a map's `groups` (`id`, `name`, `scenario`, `home`, `at`, `count`, `pace`, `sight`, `chase`,
  `when`, `respawn`) with field help for the manual's generated world reference
- [x] 1.2 `balance.py`: the group checks (scenario, party zone, home, at, numbers, `when`, too many tokens; the warning
  for a home over an entry's zone), ids unique with maps, entries and places
- [x] 1.3 `dice.py`: `roam` and `roam_spawn` in `ROLLS`
- [x] 1.4 Tests, one per scenario: wolves on the county, a home in the river, wolves at the door

## 2. Tokens and movement

- [x] 2.1 New `src/fights/engine/roam.py`, pure over plain dicts and a `Dice`: the tokens of a map (start cells), a
  token's move (chase along the cheapest path inside its home, else wander by `roam`), the touch (a path's first cell
  within one step; after the moves, the first token in file order), the respawn by `roam_spawn`
- [x] 2.2 The chronicle: tokens in the state per map, made on the first arrival (and in the opening state for the
  start map); `plan()` for every clock-moving command on a map with groups, in the order of the design (stop, clock,
  respawn, moves, touch, else the risk roll); the entry's `groups`, `stop`, `met`; `apply()` copying them
- [x] 2.3 Tests, one per scenario: wolves in the woods, only where the party is, they catch the scent, wandering, not
  past the tree line, asleep by day, walking into them, they come to you, slipping past

## 3. The fight and after

- [x] 3.1 A met token as an encounter: `current` of kind `encounter` with `group`, placement by `camp_cell`, the owed
  rest on a sleep or a long turn
- [x] 3.2 The outcome: a win beats the token (`beaten` with the clock, the respawn rule); any other result puts the
  party back on its command's start cell and sates the token; party lost as for any encounter
- [x] 3.3 Undo: an entry that met no group is taken back with its tokens; one that met a group is refused
- [x] 3.4 The load check: removed groups, added groups, tokens off their home
- [x] 3.5 Words in `world.TOLD` / `told()`: run into, came to the party, closed in on the camp, beaten, driven back
- [x] 3.6 Tests, one per scenario: the wolves' fight, close in on the camp, beaten for a week, driven back, the same
  wolves again, replayed as it was, the wolves were removed, the narrator's road

## 4. Screens

- [x] 4.1 The world screen: tokens in the player view within sight, the group's name under the cursor; the DM view's
  ids, states and home outlines
- [x] 4.2 The editor's world form: a map's groups (fields, New, Delete, the lint live)
- [x] 4.3 Tests (`tui_fight` / `tui_editor`): out there in the dark, a pack for the woods

## 5. Content and docs

- [x] 5.1 Harbor County's `county` map: "the wolves", two tokens in the woods on Wolves in the Park, `when: night`,
  `respawn: 7`; the setting lint clean
- [x] 5.2 A fixture world with a group in `tests/fixtures/data/` for the tests above (tests never read `data/`)
- [x] 5.3 Manual: the worlds page (groups, what the player sees, touching, beating them), the generated world-field
  reference (`uv run python docs/manual/generate.py`), the world screen screenshot if tokens show
  (`docs/manual/screenshots.py --only NAME`); `docs/dev/scenarios.md`: tokens as facts, the order of a command on a
  map with groups, why a home is a hard leash
- [x] 5.4 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
