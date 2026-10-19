## Context

A turn today is `start_turn()`, the action's cost, an optional free move (`resolve(..., to=)`: `walk()` along
`move_path()`, the cells recorded in the turn's `trail`), the action, then `close_turn()`: the cell effects
(`terrain_effects()`: the actor's `enter` cells from the trail, `shoved` cells, the `stay` cell) and `end_turn()`
(bleeding, holds, timers, the compulsion resist). Every return path of `_resolve()` (a self action, a failed
`vs_clinchers`, a miss, a hit) goes through `close_turn()`. Movement draws no dice.

Zone of control lives in `_search()` / `_bfs()`: `zone` = the cells next to an able enemy (`can_act`, not `fixed`,
not allied, not in `ignore`), `one` = the start is in the zone (one cell only, whatever its cost within the budget),
and a cell in the zone ends the move. `reach_problem()` turns a refusal into words ("can't reach X,Y: too far / next
to <name>, one step only / blocked / taken by <name> / an enemy's reach is in the way", "can't move: <move_block()>").
`why_not(..., to=)` judges the action on `fork()` copies with the actor moved to `to`.

The AI (`ai.moves()`) lists `Move`s with a `to`, scored by `value(..., to=, extra=)` where `extra` carries the
`LATER` exposure of the end cell and its terrain hazard; `play_turn()` and `lookahead()` resolve them with `to=`.
The fight screen keeps `dest` (and `away` for `w`), shades `R.reachable()`, passes `to_for(a)` to `check()` and
`do_action()`. The narration tells the move before the action from `ev["moved"]` (`describe_move()`,
`move_sentence()`), and `summary()` already has a comment marking the slot for a move after the action.

The user decided: after the action the actor may not leave the reach of an able enemy next to them (that is
`disengage`'s job); the second move happens before the end-of-turn effects; the split is free within speed.

## Goals / Non-Goals

**Goals:**
- `then`: an optional second free move after the action, same rules as the first, from the state the action left.
- Zone of control that keeps hit-and-run out: stay in reach after the action, one cell in the whole turn when caught
  at the start.
- One implementation of the rule in the engine that `why_not()`, `resolve()`, the AI and the fight screen share.
- The second move told, animated, logged and offered by the AI.

**Non-Goals:**
- No split for actions that carry their own movement (dash, disengage, drag, closing actions, slipping away, flee).
- No stamina cost, no extra roll, no attack of opportunity.
- The AI does not predict what the action does to the scene when it picks a `then` (no shove-and-follow planning);
  the playouts see the result.
- No change to `options` on the CLI, to the sheet or map schema, to saved fight state or settings.

## Decisions

### 1. Which actions split: `R.splits(a)`

True unless the action has `move`, `drag` or `flee`, is `closing()` (tackle, lunge, ram, toe_touch_kick: their step-in
is a move) or `slipping()` (a `set_range: apart` step out of reach: it is a move, and walking on after it would be a
free disengage). A refusal reads "<id> carries the whole move: no move after it" ("close_in carries the whole move: no
move after it"). Self actions split (pick_up, get_up, catch_breath, wait), so does a throw (`landing_action()` moves
the defender, not the actor).
*Alternative:* allow slipping actions a `then` once they are out of reach. Rejected: it turns every slip into a
disengage with extra ground.

### 2. Two checks: what the action can't change, then the real one after it

The second move's legality depends on the dice (a shove that hits clears the target's cell; a grab that hits clinches
the actor; a jab that drops the target frees the actor). So:
- `why_not(..., then=)` (`then_problem()`, made at the top level, before the recursion onto the copies at `to`, since
  it needs the turn's real start) refuses only what the action can't change: an action that doesn't split; the actor
  not placed or `fixed` ("can't move: fixed"); a cell off the map or one a move can't end on ("can't reach X,Y after the
  action: blocked"); a cell the speed left can't reach over the terrain with nobody on the map ("... after the action:
  too far"; the speed left is `speed(actor)` minus the cost `reachable()` gives `to`, the whole speed without `to`);
  and the caught rule (below). `then` equal to the action cell means no second move, like `to`.
- `resolve()` plays it from the post-action state: `then_cells(actor, scene, grid, sides, budget, one)` is
  `reachable()` with the speed left, restricted to the cells next to every enemy who can act and is next to the actor
  now, and to the actor's neighbours when `one`. A cell not in it is dropped: the actor stays, and
  `ev["then_blocked"]` holds `reach_problem()`'s words for it with "after the action" ("can't reach 2,4 after the
  action: next to Zoie Ross, stay in reach", "can't reach 4,4 after the action: taken by Zoie Ross", "can't move:
  clinched with Zoie Ross"). The beat says it; the summary doesn't (the narrator sees the actor stay).
*Alternative:* check the second move against the scene as it stands before the roll. Rejected: it forbids shove and
follow (the target's cell is taken before the shove), one of the uses the user named.
*Alternative:* make an illegal second move an error after the fact. Rejected: legality was granted before the roll,
and an action must never be undone.

### 3. Zone of control after the action

- Judged after the action: the enemies who can act (`enemies_adjacent()` on the post-action scene), so a target
  knocked down or out doesn't hold, a prone one does. Hit or miss doesn't matter otherwise.
- Next to one or more of them, the actor may only move to a cell next to every one of them. Every such cell is in the
  zone, so `_search()`'s existing rules already make it one step (the start is in the zone: `one`); the filter only
  removes the steps that leave someone's reach. A step onto such a cell can circle the enemy (3,2 → 4,1 round Zoie Ross
  on 4,2).
- Entering a new enemy's reach on the second move ends it (the zone rule as it is).
- Caught at the start (next to an able enemy when the turn begins): one cell in the whole turn. With a first move that
  moved, `then` is refused ("can't move after the action: next to Zoie Ross, one step only"); without one, `then` must
  be a neighbour of the action cell ("can't reach 3,6 after the action: next to Zoie Ross, one step only"), whatever
  its cost within the speed, and the post-action check passes `one`. Without this, step-act-step would be two cells of
  movement out of a zone that allows one.
*Alternative:* "a step away from the enemy you just attacked" (the proposal's draft). Rejected by the user: any able
enemy holds, attacked or not.

### 4. Where the second move happens: inside `close_turn()` (cell effects: see 9)

`_resolve()` computes the speed left and `one` after the first move and puts them, with `then`, on the trail
(`trail["then"]`). `close_turn()` starts by playing it (when the actor is still on the map and alive): `then_cells()`,
then `walk()` with the speed left (so `move_path()` gives the way and its cells go in `trail["enter"]`), recording the
index where the second segment starts and the actor's and target's cells before it (`ev["_mid"]`). The `enter`
effects of the second move apply as it goes (decision 9). Then the `shoved` effects, the `stay` effect of the final
cell and `end_turn()`. Every return path already ends in `close_turn()`, so the self action, the miss and the hit all
get it.
`ev["crossed"]` is split the same way (`crossed` for the first segment, the second's for `moved_after`).

### 5. The outcome: `moved` and `moved_after`

`resolve()` calls `describe_move()` twice: start → the cell the actor stood on when the action ended (`moved`, as
today, so a slip-away or closing step still counts there) and that cell → the final one (`moved_after`, with the
target's post-action cell, the ground after the action, no `charged`, no drag). Each gets its `path` from its part of
the trail. `summary()` fills the slot after the action's sentences with "Then " + `move_sentence(moved_after)`,
before the terrain sentences (so the walk onto broken glass is told before the bleeding it gives); `beat()` adds "then <actor> moves 3,2 -> 4,1" or "(no move after: <then_blocked>)". Both go through the same
`Namer`, so a feature named in the first move is "the" in the second.

### 6. The AI: `Move.then`, predicted cells, exposure at the final cell

- `Move` gains `then` as its last field (default None), so every existing constructor keeps working.
- `moves()` adds then-moves for opponent actions and pick-ups (`plain`, not `wait`: a wait that moves twice is a pure
  move). The candidate cells come from `R.then_cells()` on the predicted state: the actor on the action cell (`at()`),
  nobody else moved, the speed left (`speed − reach[d]`), `one` for a fighter caught at the start; computed once per
  action cell, since the prediction doesn't depend on the action. They are the cells that will be legal if the action
  changes nothing, so every then-move passes `why_not()` by construction.
- A candidate's gain is the action cell's exposure minus the final cell's (`exposure()` with the turn's `engaged`)
  minus the final cell's `hazard()`; only gains above zero count. Per (action, target, object, compel target) the
  `THEN_PER_ACTION` (2) best (move, cell) pairs, by gain then by the move's order in the list, are added as new moves
  (the moves without `then` stay). Their `extra` is the base move's with the `LATER` exposure part taken at the final
  cell, the `terrain` part the action cell's `enter` hazard plus the final cell's, and the exit part measured to the
  final cell.
- `value()` is unchanged (the action is still judged from `to`); `choose()`, `play_turn()` and `lookahead()` pass
  `then=`; `suggest()` entries carry `then`; `describe()` appends ", then moves to X,Y" (for a move with no `to`: "then
  moves to X,Y"); `explain()` shows it in brackets like the destination.
*Alternative:* try every then cell. Rejected: up to speed² cells per kept move, for value() calls that only differ in
`extra`; the cap keeps the timing benchmarks in range, and the playouts judge the few that matter.
*Alternative:* predict the action's effect (a hit's push) for the then cells. Deferred: needs a per-action model the
heuristic doesn't have; the playouts already see shove-and-follow when the AI's choose() picks it during rollouts.

### 7. The fight screen: `W`, the second destination

`FightApp.then` (None at every turn start, like `dest`/`away`). `W` (Turn group, hidden from the footer, next to `w`)
with a splitting action highlighted focuses the map in `then_mode`: the shade is `R.then_reach()` (the cells
`then_problem()` accepts: what may be asked, not what will be open after the dice), the cursor starts on the action
cell, Enter or a click sets `then`, Esc clears it. `W` on an action that doesn't split warns "W: close_in carries the
whole move". The details say "Then moves to X,Y" and, when `then_cells()` on the predicted state doesn't have it, a
yellow "only if the action clears the way (now: <reason>)"; `terrain_risks()` covers the second path. The preview
marks the second path with `∙` from the action cell (`move_path()` on copies with the actor there). `fit_dest()` drops
a `then` the selection no longer accepts (a new destination, another action). `check()` and `do_action()` pass
`then=self.then_for(a)`; the log adds "   Aida Grassi then moves 3,2 -> 4,1" or "   no move after: <reason>";
`select_pick()` sets `then` from the AI's pick; `move_key()` includes it. `build_animation()` walks `moved_after.path`
after the action's flash and the push or landing slide, before the terrain flashes.
*Alternative:* reuse `w`. Rejected: a throw has a landing cell (`w`) and may also have a second move.

### 8. The CLI

`act ... --then X,Y` (parsed like `--to`, passed to `why_not()` and `resolve()`). A refusal is the usual blocked
action (exit 1, `{"error": "action not allowed", "reason", "action"}`, nothing written). `options` is unchanged.

## Risks / Trade-offs

- [The player is told a `then` is fine and it is dropped after the roll] → the details pane warns when the move isn't
  open as the scene stands; the outcome's `then_blocked` and the log line say why; the narration doesn't lie (the
  actor simply stays).
- [Terrain gets much harsher: a failed chair check now costs the turn's action, and walking through chairs to strike
  loses] → the AI's "may not get there" part (decision 9) weighs it; measured with the batch's strength gate on the
  bar (`--map data/maps/bar.json`).
- [Every test that scripts dice through an `enter` effect before the action changes its order] → those tests are
  rewritten with the new order (`docs/dev/testing.md` updated); `frozen_ai.json` is refrozen with the batch.
- [Strength shifts toward fast, ranged and pick-up play; ratings move] → expected; the batch runs the strength gate,
  the timing benchmarks, refreezes `frozen_ai.json` and reruns the roster rating once.
- [More candidate moves per turn (up to 2 per action and target)] → measured by `tests/bench_grid.py --check` in the
  batch; `THEN_PER_ACTION` is the knob (0 turns it off for a measurement through `bench_quality.py --param`).
- [The AI never plans shove-and-follow] → accepted; it can still walk in next turn, and a human can do it.

### 9. `enter` effects on entry; a fall ends the turn

The user's rule, for today's move-then-act too. `walk()` (and every own move: the closing step-in, a slip-away, a
disengage's walk, the actor's cells of a drag) goes cell by cell: `move_to()` the cell, apply its live `enter`
effects not yet applied to the actor this turn (`apply_effect()`, its records kept on the trail in the order they
happen, its conditions added to the turn's `fresh` list so they don't tick), then `stopped(actor)`: `move_block()`
refuses them for prone, pinned or down, or `can_act()` is false. Stopped:
- on the move before the action or the step-in: `_resolve()` skips the action entirely. The record keeps the action's
  fields, `result` "interrupted", rolls null, `damage` 0, `interrupted` `{at, feature, text, during: "move"}`
  (`text` the effect's, else its conditions in words); the second move isn't played (no `then_blocked`: `interrupted`
  says why). `close_turn()` runs as usual (`shoved`, the `stay` effects of the cell they fell on, `end_turn()`).
- on a dash, a disengage's walk, a slip-away, a drag (`during` "action"): the rest is dropped (a drag's defender takes
  the cell the actor left), the action stands as rolled.
- on the second move (`during` "then"): the rest is dropped.

Stamina: the cost is subtracted once the actor stands where the action is made from (after the move and the step-in),
so an action never taken costs nothing; the turn's +1 still comes. *Alternative:* pay it anyway (the fighter committed
to the action). Rejected: the action never happened, and the AI would have to price a fall twice. `why_not()`'s
stamina check is unchanged.

Dice: an effect draws its check d10, damage dice and nerve d10 the moment the cell is entered: before the attack d10
for the move before the action, the step-in and a dash; after the action's own rolls for a slip-away, a disengage's
walk and a drag; after the action for the second move. `docs/dev/testing.md`'s draw order is rewritten.

Narration: `ev["terrain"]` records carry `during` ("move", "action", "then"; none for `shoved`/`stay`); the summary
tells each where it happened (after the move's sentence, after the action's, after the "Then" sentence, then the
end-of-turn ones). An interrupted turn has no head sentence for the action; "The <action name> never comes." follows
the fall. The beat: "<actor> stopped on X,Y by <feature>; <action name> not taken".

AI: `value(..., to=)` on a map with hazards adds "terrain: may not get there": −(stop chance × the action's own worth
from that cell, when positive), the stop chance being 1 − Π(1 − fail) over the known `enter` effects on
`R.move_path()` to `to` (the destination included) whose conditions include prone, pinned or unconscious, `fail` as
in `hazard()`. Not `LATER`: the playouts see the fall. Falls on the second move are left to the playouts (they only
cost the rest of a move). The fight screen's terrain risk lines add ", ending the turn there" / ", ending the move
there".
*Alternative:* keep effects at the end of the turn. Rejected by the user.

## Migration Plan

None: no data or saved state changes. Old outcome records have no `moved_after`; readers use `.get()`.

## Open Questions

None.

## What changed in practice

- **A stop on a cell someone stands on.** A move may pass an ally or someone down (never stand there); when a cell's
  effect stops the mover on such a cell, they end on the last free cell of the way before it (`step_back()`), else
  where they started. The design didn't say.
- **A dash's terrain records are tagged "move"**, so the summary tells them after the move's sentence as the
  narration spec asks, while the stop itself is `during` "action" (the dash was taken and paid).
- **The plate scenario.** Going prone drops what one holds (as everywhere in the engine), so Pete Rammer, tripping on
  the plate after picking up the bottle, drops it; the grid-movement delta spec's scenario now says so.
- **The AI's then-moves are scored with a memo.** The first timing run missed both bar targets (see Results):
  `choose()` in the rollouts scored each then-move's compulsion again. `value(..., memo=)` reuses the base move's
  parts; the result is exact (the frozen suggestions are the same with and without it).
- **Two tests changed for the new choices, not weakened.** `test_ai.py`'s `rank_of()` looks at the idle taunt itself
  (a taunt that then steps out of reach is not idle), and `test_fight.py`'s auto turn that walks up gives B the
  harder hits: an even pair may as well taunt from afar and step back, now a legal and sometimes better move.
- **Moves per suggestion** rise by up to 60% where there is room to step after acting; `THEN_PER_ACTION` (2) is the
  knob.

## Results (the batch's gates: add-act-then-move, add-ai-personalities, add-cover)

Measured once for the batch on the branch `changes/ai-batch-act-then-move-personalities-cover`, Windows, 10 workers,
against origin/main (37a4c18) on the same machine.

- **Tests:** `uv run pytest -n auto` green (bar the known `test_editor.py::test_strength_panel`, environmental on
  Windows); `tests/stress.sh 5` over the TUI files.
- **Strength gates** (`tests/bench_quality.py --what versus`, the new side's share with its 95% interval):
  - `THEN_PER_ACTION=0,2`, 400 mirror duels on the arena: 48.9% (44.0% .. 53.8%): passes.
  - `THEN_PER_ACTION=0,2`, 100 mirror fights 3 a side on the bar: 52.0% (42.2% .. 61.8%).
  - `COVER_SHARE=0,0.2`, 100 mirror fights 3 a side on the bar: 50.0% (40.2% .. 59.8%).
  - `_NEUTRAL_STYLES=1,0` (styles off against on), 100 mirror fights 3 a side on 20x20: 48.0% (38.2% .. 57.8%).
    Duels don't measure styles: rating duels play neutral by design.
  - The bar fights were first started at the bench's default (200 fights, 12 a side) and stopped: at about 1.5 s a
    deep pick it is a run of many hours. 3 a side is the size the stall gate uses.
- **Timing** (`tests/bench_grid.py --check`): the only miss is `camps10` 50x50 48 fighters (1485 ms against the
  250 ms target), which misses on origin/main too (1377 ms). The first run also missed both bar scenes (1309 ms and
  2383 ms against 1000 / 2000): the then-moves made `choose()` in the rollouts score every compulsion three times.
  `value(..., memo=)` (kept by `choose()` and `rank_moves()`: a then-move reuses its base move's parts) brought them
  back to 950 ms and 1712 ms (origin/main: 846 ms and 1566 ms). Moves per suggestion rise by up to 60% in the
  scenes with room to step after acting (bar 12: 115 to 185).
- **Deathmatch** (`--what deathmatch --seeds 100`): acts at a fixture 0.2% (origin/main 0.4%), first blows at a trap
  0% (1%), finished 100/100 (100/100), rounds mean 16.5 (16.7).
- **`tests/frozen_ai.json`** refrozen in the batch's last commit.
- **Roster ratings** (`uv run python -m engine.rating data/fighters/*.json --creature wolf --creature cyclops -n 30`):

  | Fighter | before | after |
  | --- | --- | --- |
  | aida_grassi | 5.5 (5.3-5.6) | 5.3 (5.2-5.5) |
  | aria_calder | 5.1 (4.5-5.3) | 5.2 (5.0-5.4) |
  | britney_rogers | 4.8 (4.6-5.0) | 5.0 (4.5-5.3) |
  | daisy_murray | 5.5 (5.3-5.7) | 5.5 (5.3-5.7) |
  | hatsumi_masane | 5.5 (5.4-5.6) | 5.5 (5.3-5.6) |
  | irina_prikhodko | 3.6 (3.5-3.8) | 3.6 (3.5-3.8) |
  | julia_hartman | 5.4 (5.3-5.5) | 5.3 (5.2-5.5) |
  | lola_corredor | 4.8 (4.6-5.5) | 4.8 (4.6-4.9) |
  | luz_avalos | 5.9 (5.7-6.2) | 5.9 (5.7-6.2) |
  | marie_claire_girardot | 3.8 (3.6-4.0) | 3.8 (3.6-4.0) |
  | pete_rammer | 8.3 (7.6-9.5) | 8.3 (7.6-9.5) |
  | zoie_ross | 5.5 (5.4-5.6) | 5.4 (5.3-5.6) |
  | zoya_mitchell | 9.6 (9.5-9.7) | 9.9 (9.7-10.1) |
  | wolf | 6.2 (6.0-6.4) | 6.2 (6.0-6.4) |
  | cyclops | 11.6 (11.2-12.0) | 11.6 (11.2-12.0) |

  Ratings duel on the arena (no terrain, no cover) and play neutral, so only the move after the action moves them:
  within 0.3 of a level, the largest for Zoya Mitchell (a shooter who can now shoot and step back).
