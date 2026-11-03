## Context

`world-and-chronicle` gave worlds of overworld maps, a chronicle of entries (`{seq, op, by, ..., rolls}`, checked by
`why_not()` and applied by `apply()`), a half-day clock, the party as one token and fog as seen cells. `rest-and-risk`
added encounters: a painted risk rolled on a sleep or on a long turn, the cell's table picked, the party placed in the
scenario's `party_zone` (`camp_cell`), the fight as the place in progress (`current` of kind `encounter`), the rest it
owes in `pending`. Its practice notes matter here: `Chronicle.plan()` resolves a rolled command before it is written
with `next_dice()` (the seed's dice for that entry number), the entry stores the facts, and `apply()` copies them and
never rolls again; undo refuses an entry that met an encounter.

This change adds trouble that can be seen: groups that walk an overworld map, and whose touch starts their fight. It
reuses the encounter machinery whole: a group met is an encounter whose scenario is the group's.

## Goals / Non-Goals

**Goals:** authored groups per map; tokens as chronicle facts; seeded, replayable movement; a touch rule the player can
read on the map; the encounter's fight, placement and owed rest reused; a token beaten or a party driven back; both
views; the lint, the words and the editor.

**Non-Goals:** groups that cross maps or leave their home; groups that fight each other; tokens on location maps
(peaceful places have NPCs); difficulty shown on a token (`dm-tools`' danger overlay); painting a home zone on the map
(`sibling-exits-and-zone-painting`); groups that react to night beyond `when` (`night-that-matters`).

## Decided without the user

The user asked for "visible groups that move on the world map; touching one starts its fight" and approved choosing
what is closest to the existing design for the rest:

- **Authored per map, in the world file** (`maps[].groups`), like entries: a group has an `id` unique among the
  world's map, entry, place and group ids, a `scenario` resolved like an encounter entry's, and a `home` zone
  `[x1, y1, x2, y2]` typed like an entry's zone. Not a new kind of file and not painted: zones are typed today.
- **`count` makes tokens** `<id>`, `<id>_2`, ... with the same fields; each one is beaten and respawns on its own.
- **A token never leaves its home.** Chasing stops at the home's edge, so the player can escape by leaving the zone,
  and the author knows where trouble can be. A leash radius was the alternative; a zone is what the format already
  has.
- **Tokens exist from the party's first arrival on their map** (the start map: from the opening state), at `at` or
  else on the home's first free standable cells in row order (no dice: the opening is deterministic). A token on a map
  the party isn't on doesn't move: the world only moves where it is looked at, and a long absence costs nothing to
  compute.
- **One move round per party command that moves the clock** (`move`, `wait`, `sleep`), on short-turn and long-turn
  maps alike: the token's `pace` is per map turn, as the party's is. Entering, leaving, tending and peace commands
  don't move tokens.
- **The order of a command** on a map with groups:
  1. the party moves along its cheapest path and stops on the first cell (its start cell included) within one step of
     an active, unsated token (grid distance 1, 8 neighbours): that token is met;
  2. else the clock moves on, and every beaten token whose `respawn` has passed comes back (`roam_spawn`: a free
     standable home cell, not within one step of the party, `1d<cells>` in row order);
  3. else every active token moves once in file order (chase or wander, see below); the first one, in file order,
     that ends within one step of the party is met;
  4. else, on a long turn or a sleep, rest-and-risk's risk roll is made as today.

  When a group is met the risk roll isn't made: one encounter per command. The clock moves on in every case, as a
  long turn's does when it meets an encounter.
- **Chase or wander.** A token chases when `chase` is true and the party's cell is within the token's `sight` (grid
  distance, walls ignored, like seen cells): it steps along the cheapest path towards the party (the map's costs,
  blocking cells refused, cells outside its home refused) as far as its `pace` allows, stopping next to the party.
  Otherwise it wanders: the roll `roam` (`1d<n>`) picks among the home cells it can reach within its pace (its own
  cell included, row order). A token never enters a cell held by the party or another token.
- **Touch is "within one step"**, not "the same cell": the party never shares a cell with a token, and a group that
  closes in next to the camp is enough to wake it.
- **A group met is an encounter**: `current` of kind `encounter` with the group's `group` id beside the scenario, the
  party placed by `camp_cell` in its `party_zone`, the rest owed in `pending` when it interrupted a sleep or a long
  turn. Nothing new for the fight screen.
- **The outcome**: a win (as `campaign.step_result()` reads it) beats the token: `beaten` holds the clock, and it comes
  back once `clock >= beaten + 2 * respawn`; with no `respawn` it never does. Any other result, the party alive, puts
  the party back on the cell its command began on (for a wait or a sleep, where it already is) and sates the token for
  the party's next command on that map, so the next turn isn't the same fight again. The owed rest follows
  rest-and-risk's rule (a rough night after a non-win). Nobody alive: party lost, as for any encounter.
- **What the player sees**: tokens within the map's `sight` of the party's cell now (not the seen cells: a group seen
  once isn't followed through the fog), drawn with the group's glyph and its name in the info pane. Inactive tokens
  (`when`) and beaten ones aren't drawn. The DM view draws every token with its id, its home's outline and its state
  (active, asleep by day or night, beaten until day N, sated).
- **Replay and undo**: `plan()` covers every command that moves the clock on a map with groups (a short-turn move
  included, which planned nothing before); its entry gets `groups` (each token's cell and state after the command),
  `stop` (the cell a move stopped on, when it stopped short) and `met` (the token met, with the encounter as
  rest-and-risk stores it). `apply()` copies them. A map with no groups plans and logs exactly as today, so the
  chronicles spec's "A move is logged" on `town` still holds. Undo takes back an entry that met no group; one that met
  a group is an encounter and is refused as today.
- **The load check**: tokens of groups removed from the world are dropped with a warning; groups added to a map the
  party has visited get their tokens at the next load (at their start cells); a token whose cell is no longer
  standable or no longer in its home moves to the home's nearest free standable cell, with a warning.
- **Words**: "The party runs into <name>." (a move that stopped), "<name> catch up with the party." (a token that came
  to it), "<name> close in on the camp in the dark." (a sleep), "<name> won't trouble the road for a while." (beaten),
  "The party falls back." (driven back). No digits, never "turn".
- **The lint**: refuse a group whose scenario doesn't resolve, has lint errors, has no slot or no `party_zone`, or a
  `party_zone` with fewer than six free cells (the encounter checks); a `home` outside the map or with no standable
  cell; an `at` outside the home or not standable; `count`, `pace` or `respawn` below 1; `when` other than `day` or
  `night`; more tokens than free standable home cells. Warn about a home that overlaps an entry's zone (a token could
  wait at a door) and a group on a map no entry reaches.
- **Content**: Harbor County's county map gets "the wolves" (Wolves in the Park, already given a `party_zone`), two
  tokens in the woods, `when: night`, `respawn: 7`.

## Risks / Trade-offs

- [Groups that never leave home are easy to avoid] → that is the point of seeing them; an author makes a home as large
  as the road it should guard.
- [A short-turn move now rolls when its map has groups] → only on such maps; the entry format of other maps is
  unchanged, and old entries (no `groups` key) replay as they were.
- [Sated could be exploited by standing still next to a token] → it lasts one command; the next one the token can touch
  again.
- [Many tokens on a big map] → movement is a cheapest-path search inside a home zone per token, small next to a turn of
  the AI.

## Migration

None: a world without `groups` loads, plays and saves as before. Chronicles start with no tokens and get them on the
first arrival on a map with groups (or at the next load, for a map already visited).

## What changed in practice

Decided while implementing (autonomous run: the option closest to the design, recorded here).

- **The hooks, matched to the code.** The tokens are the state's `groups` ({map id: {token id: {group, cell, state,
  beaten}}}); `Chronicle.plan()` calls `plan_groups()` (engine/roam.py's `turn()`) before the rest-and-risk plan, now
  `plan_rest()`; `apply()` treats move, wait, road and sleep in one `_apply_turn()`. A group met reuses
  `_begin_encounter()` (`_begin_met()`), and `roll_encounter()`'s placement became `place_encounter()`, shared by both.
- **The entry's `met` carries the encounter** (`met.encounter`, as `roll_encounter()` gives one) instead of a top-level
  `encounter`: a short-turn move or wait that meets a group owes no rest, while a top-level `encounter` means a long
  turn's (whose result heals). `met` holds `token`, `group`, `name` (for the words), `how` (`move`, `came`, `camp`),
  `rest` (`sleep`, `turn` or none) and `back` (the cell the command began on). Undo refuses an entry with `met`.
- **Tokens are made by `apply()` on the first arrival** (enter, leave, a road; the start map in the opening state),
  with no dice, from the world as it is; "a map the party has visited" for the load check is a map in `seen`.
- **A road moves no token** (the prompt asked to decide): like enter and leave it changes the party's map; the tokens
  of the map it arrives on are made, and a party landing next to one meets it on its next move, wait or sleep.
- **Time and clock**: a command's `when` is the half of its start (a sleep's is the night); the respawn compares the
  clock after the command (a wait from 22 to 23 brings back a token beaten at 9 with `respawn: 7`).
- **Chasing** follows the cheapest path over the map (blocking cells and other tokens refused) and is cut at the first
  cell outside the home or past the pace; with no way at all towards the party the token wanders. `roam` is rolled only
  when a wandering token has more than its own cell; `roam_spawn` only with more than one free cell.
- **The group's scenario** is found like an encounter entry's (the map's folder first, `find_encounter()`), and the
  lint reuses the encounter checks with the label `maps: <map>: group <id>`. `count`, `pace`, `sight` and `respawn`
  below 1 and a bad `when` are schema errors. Not done: the warning about "a group on a map no entry reaches" (such a
  map is already an error, unless it is the start).
- **Drawing**: a token is two letters, the first of its name's last word ("WW" for the wolves), bold red; the player
  view draws one within sight even on a cell the fog still hides. The DM view draws every token (dim when the player
  wouldn't see it), shades each home (the deploy-zone background: the map widget has no outline), and lists the
  tokens under "Groups" in the Ways in pane with their cell and state; the info pane names the group under the cursor
  (the DM's with its id and state).
- **The narrator's words** come from `world.met_words()` and the place result's `told()`; the encounter's fight screen
  opens with the same line.
- **The editor**: the groups of the map shown, one at a time, in `ui/editor/world_groups.py` (a mixin of
  `WorldForm`); the scenario is written as its file stem (as a place's); home and `at` have pick buttons (the map
  picker), and the picker shows the group homes too.
- **Tests and content**: the tests' world is a county written into tmp_path (as test_roads' coast) with Road Ambush
  copied as `wolves.json`, not a fixture world in `tests/fixtures/data/` (the fixtures' Wolves in the Park has no
  party zone, and the editor and data tests list the fixtures' worlds and scenarios); the editor test gives its copy
  of Wolves in the Park a party zone. Harbor County's wolves live in the county's south-east woods (home 17,8 to
  18,9). The county's turn is 14 half-days, which keeps the half of the day, so its night wolves are out only when the
  party comes onto the county at night.
