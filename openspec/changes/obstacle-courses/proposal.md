## Why

The goal-zones change taught the AI to head for a zone, but every scenario is still a fight: the lint wants two
fighters who aren't fixed, and the only way to win by getting somewhere (`reach`) ends the fight at the first fighter
who arrives. There is no way to run a course: a route over traps and gaps to a finish line, raced alone, against other
runners, or with opponents trying to stop the runners on the way. And nobody can jump: every move walks cell by
cell, so a gap between two rooftops (open air on an upper level) can only be gone round, and every trap on the way
has to be stepped on or avoided.

## What Changes

- **A jump.** A new common action, `jump` (base, every fighter, in every fight): the actor leaps in a straight line
  to an aimed cell (`aim`, as an area action is aimed). It is the turn's action and spends movement: the walk before
  it, the jump's length and the move after it share the actor's speed. Cells flown over set nothing off (traps,
  glass, open air); the landing cell is entered as usual (its `enter` effects, a fall through open air). Low
  obstacles (crossable cells: tables, crates) can be jumped over, walls can't, and neither can a standing enemy.
- **Two AGI rolls.** A distance check (d10 + AGI against 4 × length) and a precision check (d10 + AGI against
  2 + 2 × length). A failed distance check lands the actor short, one cell for every 2 points the roll missed by
  (and never less than one cell out); a failed precision check lands them on a random free neighbour of the cell they
  would have reached. A cell is in jumping reach only when the distance check can still succeed, so AGI sets how
  far a fighter can jump (AGI 6: 4 cells; AGI 2: 3 cells, on a 10) while speed limits it like any move.
- **Falling short of a ledge.** A jump that comes down in open air falls, as a push off a mezzanine does: damage per
  level, prone unless an AGI check, landing on the level below. Courses use the existing terrain: platforms on an
  upper level with open air between them, traps (`enter` effects, hidden plates), and low obstacles.
- **The AI jumps.** The AI lists jumps among its moves and values them by their expected outcome (success, short,
  off target, falls and traps on landing included); the path steps that measure progress towards a goal count a
  jump across open air the fighter can make, so a runner sees the way across a gap. In brawls too: a fighter may jump
  a table or a trap when it pays.
- **The `finish` objective.** A new objective type: `zone`, an optional `side` (none: every fighter who isn't fixed
  races) and an optional `count`. A runner who ends their own turn in the zone, able, *finishes*: the round is
  recorded, they leave the map and take no more turns. The objective is met when `count` runners have finished, or
  when every runner has finished or is out (win when one finished, lose when none did). Its outcome lists the
  finish order with each runner's round. It feeds the runners' AI goal, like `reach`.
- **Mixed scenarios.** A finished runner is not beaten: `last_side`, `defeat` and `protect` count them as standing
  and safe, `escape` doesn't count them as fled. So a scenario can send runners to a finish line while an opposing
  side tries to stop them, each side with its own objective, first met in list order.
- **One runner is enough.** The scenario lint accepts a single fighter who isn't fixed when the scenario has a
  `finish` objective.
- **Screens.** The fight screen aims a jump like an area action, shading the cells in jumping reach and showing the
  two chances for the cell under the cursor; the sub-title shows how many runners have finished. The scenario form's
  objectives take the `finish` type.
- **Content.** A modern-city map of rooftops (the street on the ground level, roofs on level 1 with gaps of open air,
  fire escapes up, loose tiles and broken skylights) and two scenarios on it: Rooftop Run (a course, no opponents,
  one to four runners) and Rooftop Chase (the runners against two security guards).

## Capabilities

### New Capabilities

- `jumping`: the jump step and action: aiming, movement it spends, what it may cross, the two checks, short and
  off-target landings, the landing's effects and falls, the jump in the outcome and in words.
- `obstacle-courses`: the `finish` objective: runners, finishing, the finish order, the outcome, finished runners
  in other objectives, the finish state across undo and resume.

### Modified Capabilities

- `scenarios`: objectives gain `finish`; the lint accepts one runner with a finish objective; a fighter's goal falls
  back on its side's `finish` zone too.
- `goal-zones`: the goal falls back on the first `reach` or `finish` objective of the fighter's side (or a sideless
  `finish`).
- `fight-ai`: jumps among the AI's moves, valued by their expected landing; goal path steps count jumps across open
  air.
- `fight-screen`: aiming a jump; the finished count in the sub-title.
- `editor`: the `finish` objective type in the scenario form.

## Impact

- `src/fights/engine/steps/place.py` (a `Jump` step), `schema.py` (the step; `aim` for a self action that jumps),
  `resolve.py` (aim legality for a jump, the jump's movement budget with `to` and `then`, landing effects, falls),
  `events.py` and `narration.py` (a `Jump` event), `dice.py` roll names (`jump_distance`, `jump_precision`,
  `jump_scatter`).
- `data/settings/base/common/actions/actions.json` (`jump`), mirrored in
  `.claude/skills/brawl-character/references/common_actions/`.
- `src/fights/engine/ai.py`, `expect.py`: jump moves and their expected value; jump links in the goal's path field.
- `src/fights/engine/objectives.py`: `finish`, `ScenarioState.finished`, finished runners in the other objectives;
  `balance.py` (scenario lint); `playout.py` and `src/fights/present/fight/` (finishing after a turn, leaving the map,
  turn order, sub-title, aiming a jump in `board.py`).
- `src/fights/present/editor/` scenario form (the objective type).
- `data/settings/modern-city/maps/` (Rooftops), `data/settings/modern-city/scenarios/` (Rooftop Run, Rooftop Chase).
- `docs/manual/` (actions, scenarios, the fight screen; generated references), `docs/dev/` (engine, ai, scenarios).
- The frozen AI snapshots will move (the AI now has a jump in every fight): refreeze.
