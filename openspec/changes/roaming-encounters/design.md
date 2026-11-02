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
