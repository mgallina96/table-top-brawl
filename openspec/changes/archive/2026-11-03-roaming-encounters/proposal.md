## Why

A world's danger today is all dice: a painted risk rolls an encounter while the party sleeps, or on every long turn,
and nothing can be seen coming. A TTRPG's road has visible trouble too: a gang that walks the docks, wolves that come
out of the woods at night. The player should see them coming, choose to slip past or to fight, and the DM should be
able to place them. Touching one starts its fight.

## What Changes

- **Roaming groups** in a world file: an overworld map gets `groups`, each with an `id`, a `name`, a `scenario` (its
  fight, placed like an encounter: the party in the scenario's `party_zone`), a `home` zone it never leaves, an
  optional start cell `at`, a `count` of tokens (default 1), a `pace` (cells per map turn, default 2), a `sight` (default
  the map's), `chase` (default true), `when` (`day`, `night`, absent: always) and `respawn` (days before a beaten token
  comes back; absent: never).
- **Tokens in the chronicle**: each token's cell and state (active, beaten since a clock, sated) are chronicle facts,
  made when the party first arrives on the token's map and kept for good; tokens move only while the party is on their
  map.
- **Moving**: after every party command on the map that moves the clock (a move, a wait, a sleep), every active token
  moves once, in file order: towards the party when the party is within its sight and it chases (the cheapest path,
  inside its home, up to its pace), else to a random cell of its home within its pace (the named roll `roam`).
- **Touching**: a party move stops on the first cell of its path next to an active token (8 neighbours), and a token
  that ends its move next to the party catches it; either way the token's fight starts, as an encounter: the party
  placed by `camp_cell` in the scenario's `party_zone`. One group per command; when a group is met, the turn's risk roll
  isn't made.
- **The outcome**: a win beats the token (gone until its `respawn` days have passed, then back on a random cell of its
  home, the roll `roam_spawn`); any other result puts the party back on the cell its command began on, and the token
  is sated: it neither moves nor touches during the party's next command on that map. A sleep or a long turn a group
  interrupts owes its rest exactly as an encounter's does.
- **Seen and unseen**: the player view draws a token only while it is within the map's `sight` of the party; the DM
  view draws every token with its id, its home zone, and its state.
- **Replay and undo**: a command on a map with groups is planned with the entry's dice, and its entry stores what came
  of it (the tokens' cells, respawns, the stop cell, the group met); replay copies those facts and never rolls again.
  Undo takes such an entry back unless it met a group.
- **Checks, words, editor**: the world lint checks groups like encounter entries; the narrator tells a group met, a
  group beaten and a party driven back (no digits, never "turn"); the editor's world form edits a map's groups, with
  the home zone typed as coordinates.
- **Content**: Harbor County's county map gets wolves that roam the woods by night.

## Capabilities

### New Capabilities

- `roaming-encounters`: groups and their tokens, moving, touching, the fight and its outcome, sleep, what each view
  shows, replay and undo, the words.

### Modified Capabilities

- `worlds`: a map's `groups` in the world file and their checks.
- `editor`: the world form's groups.

## Dependencies

`world-and-chronicle`, `rest-and-risk` (merged). Independent of `money-and-loot`, `trade` and `npcs-and-shops`. Comes
before `dm-tools`, whose DM commands can spawn, move and remove a group, and whose danger overlay can rate a group's
scenario for the party.

## Impact

- `src/fights/engine/world.py` (the tokens in the state, `plan()` for maps with groups, the touch and the outcome in
  `apply()` and the place result, the load check, `told()` words), a new `src/fights/engine/roam.py` (pure: the moves,
  the touch, the respawn, from plain dicts and a `Dice`), `src/fights/engine/dice.py` (`roam`, `roam_spawn`),
  `src/fights/engine/schema.py` (a map's `groups`), `src/fights/engine/balance.py` (the world lint).
- The world screen (tokens in both views, the DM view's homes), `src/fights/ui/editor/` (the world form's groups).
- Data: Harbor County's county map in `data/settings/modern-city/`; a fixture world with a group in
  `tests/fixtures/data/`.
- Docs: the manual's worlds page and generated world-field reference; `docs/dev/scenarios.md` (tokens as facts, the
  order of a command on a map with groups).
