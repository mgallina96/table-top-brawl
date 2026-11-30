## Context

A turn is a free move (`to`), the action, and a free move after it (`then`), both moves sharing the actor's speed
(`2 + AGI // 3` unless the sheet says otherwise). Movement draws no dice; cells entered on the actor's own turn apply
their `enter` effects as they are entered, and an incapacitating one ends the turn ("A fall on the way ends the
turn"). Forced movement into open air falls (map-levels "Falls"). Area actions are aimed at a cell (`aim` in
`why_not()` / `resolve()`, `Q.aims()`, the fight screen's aim cursor in `present/fight/board.py`). Checks against the
terrain are d10 + stat against a DC. Objectives live in `objectives.py`: `ScenarioState` keeps the round, who fled,
who each side started with; `check_outcome()` runs after every turn and at every round's start; `goal_for()` gives a
fighter's goal (entry, else side's first `reach`). The scenario lint wants two fighters who aren't fixed.

User decisions (2026-11-30): the jump **costs its length** out of the turn's movement (walk + jump + move after ≤
speed; AGI caps it too); **no new terrain** (gaps are open air on upper levels, plus traps and crossable obstacles);
**every fighter, every fight**; courses score a **finish order with rounds**, and must **mix well with combat**
(runners and opponents in one scenario).

## Goals / Non-Goals

**Goals:**
- A jump any fighter can make, aimed at a cell, governed by two AGI checks whose difficulty grows with length.
- Jumping over gaps, traps and low obstacles; falling short into open air, scattering onto a trap.
- The AI uses jumps (courses and brawls) and its goal march sees the way across a jumpable gap.
- A `finish` objective: runners finish, leave, are ranked by round; works alone, as a race, and next to combat.
- One shipped course and one mixed course scenario.

**Non-Goals:**
- New terrain (pits on the ground level, ledges, climbing walls). A course with gaps needs a map with levels.
- Jumping between levels (up onto a roof or down off one on purpose); a jump stays on its level, and only falls
  change level.
- Jump attacks (leaping onto someone), jumping over standing enemies.
- Big fighters jumping (larger than medium are refused; their footprints make landing and scatter a separate job).
- Timers in seconds, best times across fights, leaderboards: the finish order is per fight.

## Decisions

**A step with an aim, on a self action.** `jump` is `{"id": "jump", "target": "self", "category": "movement", "cost":
1, "before": [{"step": "jump"}]}` (cost and wording tunable). A `jump` step makes the action aimed (`Q.aims()` true),
so the CLI's `--aim`, `why_not(..., aim=)`, the AI's move records and the fight screen's aim cursor all carry the
landing cell with no new parameter. Alternative: target `"cell"` — rejected, a new target kind touches every target
switch for one action.

**Length and budget.** Length is the Chebyshev distance from the take-off cell (where `to` left the actor, else
their cell) to the aim. Legal when `1 ≤ length ≤ min(reach, speed left)`, where speed left is speed minus the cost of
the move before it (path cost, as today), and `reach` is the largest length whose distance DC is at most `10 + AGI`
(plus the check's usual modifiers). The move after (`then`) gets `speed − move cost − length`. A jump is not a
"whole move" action: `to` and `then` are both accepted. Zone of control applies as to a move: starting next to an
able enemy, the whole turn moves one cell (so at most a length-1 jump and nothing else); a landing next to an able
enemy leaves no move after it (the existing after-the-action rule, judged on the landing cell).

**What may be flown over.** The air cells are the straight walk from take-off to aim (the same line walk `line`
areas use), excluding both ends. Refused: a wall (a blocking cell without `cost`), a diagonal squeeze between two
blocking cells (the corner rule), a standing enemy, another level. Allowed: open air, crossable obstacles, effect
cells, allies, the down and the dead. The aim must be a cell a move can end on (on the map, on the actor's level,
not blocking, not open air, free). Refusals in `reach_problem()`'s style: "can't jump to 7,2: too far", "… a wall in
the way", "… taken by Zoie Ross", "… blocked", "… open air", "can't jump: prone", "too big to jump".

**The two checks and where they land.** Dice by purpose, in this order: `jump_distance` (d10), `jump_precision`
(d10), then `jump_scatter` only when precision fails and there are two or more candidates. Distance DC = `4 ×
length + 1`; precision DC = `2 + 2 × length` (constants `JUMP_DISTANCE_DC`, `JUMP_DISTANCE_BASE`,
`JUMP_PRECISION_BASE`, `JUMP_PRECISION_DC`,
`JUMP_SHORT_PER`). On a failed distance check the actor comes down `ceil(miss / 2)` cells short along the line, at
least one cell out from take-off. If that cell is taken or a crossable obstacle, they come down on the cell before it
on the line (a crossable obstacle's `shoved` effects apply, as for a fall onto one); if that is take-off, they stay.
Precision is then judged around the reached cell: on a fail, a uniform pick among its eight neighbours on the level
that are not walls, not crossable obstacles, not taken and not the take-off cell (open air and effect cells count:
that is the danger); with none, the reached cell stands. Rationale: two separate rolls keep the user's two failure
modes readable in the record; DCs scale linearly so AGI moves reach by one cell every 4 points.

**Landing.** The landing cell is entered (its `enter` effects, once per turn as today; an incapacitating one ends
the turn and loses the move after it, `interrupted.during` "action"). Open air falls (map-levels "Falls"), with the
fall's own dice after the jump's. The `stay` effects of where the turn ends apply as today.

**A Jump event.** `Jump(actor, origin, aim, landed, length, short, scattered, fell)` plus the two `Roll`s (with their
parts). Narration: a clean leap ("leaps across the gap to the far roof"), short ("comes up short"), off target
("lands off balance beside it"), the fall told by the existing fall words.

**The AI.** Jump moves are listed like other aimed moves but pruned: from the take-off cells the AI already
considers (the start and the free move's ends it keeps), aims that cross open air, a known effect cell or a crossable
obstacle, or that gain path steps over walking to the same cell. Each is valued as the expectation over its landings
(distance success/fail by how much, precision success/each scatter cell), each landing priced by the existing place
parts (terrain, fall damage via the shove-off-the-ledge part, goal progress). The goal's path-step field (and
`path_steps` used for goal progress) gets jump links: on the same level, from a standable cell across one or more
open-air or effect cells to a standable cell up to the fighter's reach away, cost = length. The field is cached per
(goal, reach). Only goal progress uses links; reach, range and zones of control stay geometric.

**Finish lives in the scenario layer.** `finish` is an objective like `reach`; `ScenarioState.finished` is a list
of `{id, round}` in finishing order, saved with the scenario state (so undo and resume restore it). After every
played turn, before the objectives are checked, the screen (and the playout) finishes the actor if they are a runner,
able, and end their own turn in the zone (`in_rect`, as `reach`): recorded, then taken off the map through the roster
the way a fighter who flees leaves (kept in the fight state's statuses, absent from the turn order), but not added to
`fled`. Alternative: keep finished runners standing in the zone — rejected: they would block the line, be attacked
after finishing and keep taking turns.

**Finished is not beaten.** In `_met_able` (`last_side`, `survive`), `_met_defeat` and `_met_protect`, a finished
fighter counts as able and safe; `escape` ignores them. This is what lets "runners vs guards" end right: the guards'
`last_side` isn't met by the runners leaving.

**When `finish` is met.** Runners: the side's fighters who aren't fixed (presets, slots, wave arrivals, `seen`),
or with no `side` every such fighter. Met when `count` (if given) runners have finished, else when every runner has
finished or can't act/fled/died: a win when one finished, a lose ("nobody made it") when none did. The outcome is
`outcome_of()`'s with a `finish` list `[{id, name, round}]` and the text followed by the order ("…: Aida Grassi in
round 4, Zoie Ross in round 6"). With no `side`, the outcome's side is the first finisher's. The sub-title shows
"Finished 1/3" for the first `finish` objective.

**Goals.** `goal_for()` falls back on the first `reach` or `finish` objective of the fighter's side, then a sideless
`finish` for a fighter who isn't fixed.

**Lint.** "a scenario needs at least two fighters who aren't fixed" is skipped when the scenario has a `finish`
objective (one runner); a `finish` without a zone, or whose zone has no standable cell, is an error.

## Risks / Trade-offs

- [AI cost: more moves per turn] → prune jumps to ones that cross something or gain steps; the budget profiles stay.
  The test budget is watched: the new tests use small fixture maps.
- [The AI jumps in brawls in odd ways] → expected value prices falls and short landings; odd play is fixed as it
  shows up (house rule). The frozen snapshots are refrozen.
- [Speed caps jumps below AGI's reach for most sheets (AGI 6: speed 4, reach 3)] → accepted by the user; AGI still
  sets the odds of every length. The constants are tunable in one place.
- [Lone-runner fights: one fighter means every turn wraps the round] → rounds count per turn then, which is right for
  a lone runner's score.

## Migration Plan

No data migration: a scenario without `finish` and a fight without jumps behave as before (apart from the AI's new
option). Old fight folders lack `finished` in the scenario state: read as empty.

## Open Questions

None; the implementer decides gaps the design leaves and records them under "What changed in practice".

## What changed in practice

- The distance DC was retuned to 4 × length + 1 at the user's request (2026-11-30), so AGI 2 jumps 2 cells
  (`JUMP_DISTANCE_BASE`).
