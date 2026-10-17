## Context

`summary(e)` (`resolve.py`) builds the narrator's line from the outcome record alone: the action's name with its
narration or description, severity words, `FLAG_TEXT`, filtered by `still_matters()`. Today the grid reaches it
through one opener built from `ev["moved"]` (`{from, to, toward|away|dragging}`, set at the end of `resolve()`):
"<a> drags X along", "<a> closes in on X", "<a> backs away from X" or "<a> moves". The only place word is the
`driven_back` flag, said as "<n> is driven back against <ev['against']>" (`summary_flag()`). `flanked_by`,
`charged`, `landed`, `pushed` / `push_blocked` and `dragged` are only in `beat()`.

The maps: `maps/arena.json` (10x10) has "the wall" [wall, blocks], "the floor", "the door" [exit] at 4,9;
`maps/warehouse.json` (50x50) has "the wall" [wall, blocks], "the floor", "the loading door" [exit] at 24,0 / 25,0 and
24,49 / 25,49, "a doorway" (no tags, eight of them into the corner rooms), "a pillar" [wall, blocks] (single cells
through the hall) and "a stack of crates" [wall, blocks] (one to three cells each). `R.load_map()` keeps each cell's
`{name, tags, blocks}` but no glyph. The AI's horizon (`ai.horizon(actor, ai.FIGHT)`) is `R.THROW_RANGE` = 6 cells
(`cell_dist`, Chebyshev); `ai.SMALL` = 6 is where its crowd pruning starts.

## Goals / Non-Goals

**Goals:**

- A narrator who never saw the map can tell where everyone is and how they moved, on the arena and on the warehouse.
- Plain sentences, no coordinates, no digits, no "turn"; the map's own vocabulary.
- `summary()` stays a pure function of the outcome record: every grid fact it needs is in the record.
- Short enough for a crowd: the positions line stays readable with a dozen fighters.

**Non-Goals:**

- Distances in metres or steps; compass directions (the room has no north for the narrator).
- Bystanders in the summary (see Open Questions).
- Sharing code with `ai.describe()` (see Decision 9).

## Decisions

### 1. Feature names and articles

A **feature** is any cell whose legend entry is not the floor's: `load_map()` records `grid["floor"]` = the name of
the `.` entry ("the floor" when the legend doesn't define one), and `features(grid)` (cached per grid identity, like
`path_steps()`) lists the other cells with their name and tags, grouped into **instances**: 8-connected cells with the
same name, each identified by its first cell in reading order (its anchor). On the warehouse every pillar is its own
instance, each stack of crates one instance, and the whole outer and inner wall a single "the wall".

Names are used **exactly as written** in the legend ("a pillar", "the loading door", "a stack of crates"), with one
rewrite: within one summary, a name starting with "a " or "an " that was already said is said again as "the <rest>"
("Marco backs off toward a pillar. ... Dario is driven back against the pillar."). The rule works on the name, not
the instance (simpler; two different pillars in one summary are rare and still read fine). Names starting with
anything else ("the wall", "Bar") never change. In the positions line, a second instance of an "a"/"an" name becomes
"another <rest>" ("near a pillar: Ana; near another pillar: Bo"). Capitalising a sentence start capitalises only the
first letter, as today. Alternative considered: requiring every legend name to start with "the" (rejected: "a
pillar" is the honest name of one of fourteen pillars, and the editor would need a rule users don't expect).

### 2. Where someone is: `place_of(cell, grid)` and `where()`

`place_of(cell, grid) -> {"rel", "name", "at"}` (`at` = the instance's anchor cell, `name` None for "middle" and
"open"), the first that applies:

1. **by**: the nearest feature at `cell_dist` 0 or 1 (standing on a doorway or the loading door counts);
2. **near**: the nearest feature within 3;
3. **middle**: nothing within 3 and the cell is within `max(1, min(w, h) // 10)` of a centre cell (x in
   `{(w-1)//2, w//2}`, y likewise): on the arena 4,4, 5,4, 4,5 and 5,5; on the warehouse none (its centre is ringed
   by pillars), which is the honest answer;
4. **across**: the nearest feature not tagged `wall` at any distance ("across the room from a doorway"), else the
   nearest wall-tagged one;
5. **open**: the map has no features at all (an all-floor map from the editor).

"Nearest" is `cell_dist`; ties go to a feature not tagged `wall`, then legend order. So on the arena 1,1 is "by the
wall", 2,2 "near the wall", 4,8 "by the door", 4,4 "in the middle of the room"; on the warehouse 24,1 is "by the
loading door", 16,15 "by a pillar", 17,12 "near a pillar", 8,10 "by a stack of crates", 24,24 "near a pillar" and
40,24 "across the room from a doorway". The words: "by X", "near X", "in the middle of the room", "across the room
from X", "in the open". Straight distance, not path steps: a landmark seen through a doorway is still a landmark, and
`path_steps()` per feature would cost a BFS per instance. The wall at distance 1 is "by the wall" (the older "against
the wall" is kept for pushes, where it's true).

### 3. How someone moved: `describe_move()`

`describe_move(ev, actor, target, chars, grid, start, t_start, obj)` runs at the end of `resolve()` (where `moved` is
built today), with the sheets and the grid, and writes the facts into `ev["moved"]`. It keeps today's keys (`from`,
`to`, `toward` / `away` = the target's name, `dragging`) and adds `how`, `place` (`place_of()` of the end cell) and,
per row, `feature` (a name), `ally` or `object`. The first row that applies:

| `how`      | Situation (start → end)                                                                         | Sentence                                                |
|------------|-------------------------------------------------------------------------------------------------|---------------------------------------------------------|
| `exit`     | ends on or next to an `exit`-tagged cell, nobody able to act next to the end cell               | "Marco makes for the loading door."                     |
| `charge`   | the action charged (`ev["charged"]`)                                                            | "Marco charges at Dario."                               |
| `flank`    | ends next to the target with an ally on the far side (`flank_ally()` from the end cell), wasn't flanking before | "Marco comes at Dario from the other side, opposite Lucia." |
| `cut_off`  | ends next to the target, the target within `THROW_RANGE` of an exit, the end cell closer to that exit than the target | "Marco cuts Dario off from the loading door."           |
| `close`    | ends next to the target, started farther                                                        | "Marco closes in on Dario."                             |
| `circle`   | next to the target before and after, the direction from the target turned by 90° or more (2+ of the 8 steps) | "Marco circles around Dario."                           |
| `object`   | ends on or next to a ground object it didn't start next to (or the object the action picks up)  | "Marco goes for the beer bottle."                       |
| `back_off` | ends farther from the target than it started                                                    | "Marco backs off toward the door." with a feature within 3 of the end cell that the move got closer to, else "Marco backs away from Dario." |
| `over`     | otherwise                                                                                       | "Marco moves over by a pillar." / "near a pillar" / "Marco moves into the middle of the room." / "Marco moves." (across, open) |

A drag replaces the table (`how: "drag"`): "Marco hauls Dario toward <name>" when the actor's end place is by or near
a feature, else "Marco drags Dario along" (today's sentence). Exits are found by the `exit` tag, never by name. The
order changed from the first draft: flanking and cutting off come before closing in, since they are closing in with a
point (otherwise they could only fire on someone already adjacent, which zone of control makes rare). Rows that need
a target are skipped when there is none (a pure move: `wait` with `to`). Exit is first so a run for the door reads as
one, whoever is near.

### 4. The outcome carries the facts; `summary()` only words them

Everything `summary()` says about the map comes from the record: `moved.how` and its row's keys, `moved.place`,
`dragged.place` (the actor's end place), `landed_place` (`place_of()` of the landing cell, next to `landed`),
`against` (already there), `pushed` / `push_blocked`, `flanked_by`,
`charged`. `resolve()` computes them with the grid and every sheet passed; `upkeep()` moves nobody and records
nothing new. Tools get the same facts as data (the CLI prints them), and tests can feed `summary()` a hand-written
record. Alternative: `summary(e, chars, grid)` (rejected: the summary of a past turn would depend on where people are
now, and the narrator line in the log must not change when re-built).

### 5. Sentences in slots

`summary()` assembles: **[move before]** (the table, or the drag), **head** (action, with ", with Lucia at Dario's
back" when `flanked_by`), **effects** (conditions, then "Marco drives Dario back" + " against <against>" when a push
moved them or was stopped by a wall, "Dario lands <place words>" for a throw), **flags**, **[move after]**, then the
state and distance sentences as today. The `driven_back` flag adds nothing when the push sentence already said it
(as `unconscious` is skipped after "is out cold"). The empty **[move after]** slot is for `add-act-then-move`'s
"..., then steps back out of reach": the move sentence is a slot fed by `moved`, not a hard-coded opener, so a
`moved_after` record can fill the second slot with the same table. `add-grid-terrain` adds rows (`how: "vault"`,
"vaults the bar"; a `place_of()` rel "behind" for cover, "ducks behind a stack of crates") without changing the
shape.

### 6. The positions line: `positions_prose(chars, grid, actor=None)`

One clause per listed fighter, in the order given (turn order in the TUI, file order in the CLI): "<name> is <place
words>" plus their state when they can't act (", down", ", out cold") plus relations (", locked up with Dario"
for clinch, ", pinned under Dario", ", close to Dario and Lucia" for the others within striking reach). Who is listed:
with `actor`, the living placed fighters within `R.THROW_RANGE` of the actor's cell (the AI's horizon, same
`cell_dist`), the actor included; without one (or when the actor has no cell: dead, fled), every living placed
fighter. Unplaced fighters are left out.

Up to 6 listed (`ai.SMALL`, re-declared as `R.PROSE_SMALL = 6` so the engine doesn't import `ai`): clauses joined
with "; ", "Marco is by the loading door, close to Dario; Dario is by the loading door, close to Marco; Lucia is near
a pillar." More than 6: grouped by place (the `place_of()` record: rel + name + instance), groups in order of their
first member, members in the given order: "By the loading door: Marco (locked up with Dario), Dario (locked up with
Marco) and Lucia; near a pillar: Ana; near another pillar: Bo and Cy; across the room from a doorway: Ed."
Relations go in parentheses, "close to" is dropped in groups (being in the same group says it).

### 7. Outputs

`resolve.py status FILES... --prose [--actor NAME]` prints the line instead of the JSON (exit 1 with
`{"error": "unknown actor", ...}` for a name not among the files). The fight screen: `P` toggles
`FightApp.with_positions` (off at start, not saved in `fight.settings`), the sub-title says "with positions" while on,
and `s` copies `positions_prose(chars, grid, actor=last actor)` before the summaries. The binding goes in
`KEY_GROUPS`' "Fight" group next to `s`, `show=False`, with a description (the keys test requires both).

### 8. Checking the words

The simulation's no-digits / no-"turn" check runs on every summary with the fighters' names, the action's name and
description, **and the map's feature names** removed (so a name like "the turnstile" doesn't trip it). Feature names
themselves must carry no digit: `balance.map_name_errors(data)` returns "legend '<g>': name '<n>' has a digit (the
narrator gets no numbers)" per offending entry and the map's own `name` is not checked (it never reaches a summary).
It exists on its own so `tests/test_data.py` can check the shipped maps today; `lint_map()` (`add-map-editor`) adds
its messages to its errors, so the editor refuses to save such a map. Not a schema rule: a map with "Table 2" still
loads and plays; only the narration would break, which is the lint's business. The editor spec needs no delta: its map
lint requirement doesn't list the errors.

### 9. Narration and AI explanations stay apart

`ai.describe()` ("moves next to Dario, flanking with Lucia", shown by `explain()`) tells what a move would do, for the
player, with the AI's notions (flanking, exposure, plans); narration tells what happened, for the prose. They read
different inputs (a `Move` before it is played vs an outcome record) and may word things differently. No shared code is
required; if one later wants `place_of()`, it can call it (it's in `resolve.py`).

## Risks / Trade-offs

- [Too chatty] → at most one movement sentence before the action; nothing when the actor didn't move; the push and
  landing sentences replace the flag sentence rather than add to it.
- [Many instances of one name (fourteen pillars)] → "a pillar" says the kind of place, which is what prose needs;
  "another" in the positions line keeps groups apart; a map wanting more can name them ("the north pillar").
- ["Across the room from a doorway" for a doorway eleven cells away] → accepted: on open floor the nearest door is
  the landmark a narrator would use; "in the middle of the room" only where it's true.
- [Straight distance through walls] → a feature in the next room may be named as "near"; the warehouse's inner walls
  are themselves features at that range, so this needs a wall gap of 1-2 cells to show; accepted: the engine has no
  line of sight today, so straight distance is consistent with how everything else works. When `add-grid-terrain`
  brings line of sight, `place_of()` should only name features the cell can see (noted there).
- [Cost] → `features(grid)` and the instances are cached per grid; `place_of()` scans feature cells (about 800 on the
  warehouse) once per sentence, well under the turn's dice and AI cost. Simulations call it every turn: measure with
  `tests/bench_grid.py` and cache by cell if it shows.

## Open Questions

- Bystanders in the summary (someone blocking the door): **decided, not in this change**. The summary is about the
  actor and the target; the positions line is the way to learn where others are. A later change can add a
  `blocked_by` fact when a move or a flee is refused because of someone.
