## Context

`death-actions` (merged in PR #170) fires a fighter's `"trigger": "death"` actions at the end of the turn they die,
as an `around` area from their own cells, its attack on the action's stat and `to_hit` only, chaining. The AI is
layered (`docs/dev/ai.md`): the rules say what a move does (`R.expect()`), `worth()` prices facts into `Part`s,
`place_score()` / `exposure()` / `hazard()` price where a move ends, `choose()` is the heuristic and `suggest()` adds
playouts. The playouts resolve turns with the real rules, so blasts already happen there; the heuristic sees nothing
of them, and it is the heuristic that picks the moves the playouts try and that `choose()` (ratings) plays alone.

Area worth already exists for living actors: `area_parts()` sums `_rules_parts()` over the fighters caught, signed by
side. Hazards already have a place cost: `hazard()` / `cells_harm()` for cell effects, `shove_exposure()` for being
pushed into them.

## Goals / Non-Goals

**Goals:**
- The heuristic prices a kill's blast (good or bad) and the danger of standing near a fighter about to blow.
- No change at all in a scene without death actions (snapshots untouched).
- One source of truth for who a death action catches: the AI asks the rules' area code, never re-derives it.

**Non-Goals:**
- A fighter with a death action seeking out foes as it dies (a bomber's tactics).
- Pricing chains beyond the first blast (a blast that kills a second mech): the playouts see chains; the heuristic
  counts one blast deep.
- Pushing foes into a ripe mech's blast on purpose (the shove's place parts could, later).
- Lethality changes: an AI set to stop at "down" doesn't change its mind about killing because of a blast.

## Decisions

**Price the blast through the existing area worth, re-signed for the move's actor.** For a kill, run the death
action's area from the dying fighter's cells (the rules' death-action area helper: own cells included, catches the
living, the area's line of effect) with the AI's actor placed on the move's end cell and the dying fighter set past
the death line (as `hp_less()` already does for earlier hits). Each caught fighter's expected harm comes from the
one-target expectation of the death action with the dying fighter as its actor (`R.expect()`'s machinery, attack on
stat + `to_hit` only, as the rules play it), turned into trouble by `trouble_of()`. The sign is the move's actor's:
harm to their foes is a gain, to themselves or allies a cost, exactly as `area_parts()` signs allies against the
actor. Alternative considered: a flat penalty per death action near the actor. Rejected: it can't tell a 1d3 burst
from a 3d6 explosion or reward a kill among foes, and `docs/dev/ai.md` forbids bonuses on top of the parts.

**The chance to kill comes from the move's outcome classes.** Each `expect()` outcome class already carries its
weight and expected damage; a class whose expected damage takes the target below the death line counts its weight.
This matches how `FINISH_WORTH` judges "can finish them" (by expected damage), so a kill and its blast are priced on
the same footing. A multi-hit or area move counts the death line after its earlier hits (`lost`).

**Ripeness is a cheap estimate.** `ripe(b) = 1` for a bearer below 0 HP who loses HP each round (bleeding, a hold's
damage); else `clamp(1 - margin / reach, 0, 1)` where `margin` is HP above the death line and `reach` is the summed
`threat()` of the bearer's foes within a move of them (the same rows `exposure()` builds). Cached per suggestion on
the bearer's id, HP and cell. Alternative: simulate the round. Too slow for every cell; the playouts are where the
exact answer lives.

**Where it lives.** The kill part rides the move's worth (`_rules_parts()` / the shot and area paths, wherever a
target's death is judged), labelled "sets off <action name>". The blast cost is a term of `place_score()` next to
`hazard()`, computed only when the scene has a bearer within `size + 1 + speed` of the cell, so scenes without
bearers skip it with one cached check (no new cost for the snapshots or the budget).

**No double count.** A move that kills a bearer pays only the kill part for that bearer, not also the standing cost.

## Risks / Trade-offs

- [Two blasts in a crowd double-counted in exposure] → summed per bearer; acceptable, it only makes the AI more careful.
- [The expected-damage kill test misses lucky kills, so a small chance of a blast is ignored] → the playouts see it;
  consistent with `FINISH_WORTH`.
- [Speed: an extra area evaluation per killing move] → only for targets with a death action, cached per suggestion.
- [Fights with the shipped mech and blobling play differently; ratings shift] → expected; ratings are on demand.

## Migration Plan

None.

## Open Questions

None blocking. Constants (if any weight is needed beyond the plain expected harm) are tuned on a scratch fight of two
fighters against a siege mech and recorded in `docs/dev/ai.md`.

## What changed in practice

Gaps the artifacts left open, decided while implementing:

- **The shared area** is `R.death_area()` (cells, origin, caught), which `_death_area()` now fires with, plus
  `R.death_attack()` (the roll both use) and `R.death_opposed()`. The one-target expectation is `X.expect_death()`:
  the death action as `R.one_target()` on each one caught, banded like any attack, its `always` steps included. The
  dying fighter isn't set past the death line: `death_cells()` of a living bearer is their own cells, and
  `caught_in()` leaves the bearer out either way.
- **Where the kill part is added**: in `_rules_parts()`, after the opponent parts, with the actor on the move's cell.
  Every one-target, multi-hit, area and spread path ends there, each with the target's HP as the earlier hits leave
  it (`hp_less()`), so one hook covers them. The kill chance is relative to the classes that go on to the action, so
  `MAY_NOT` scales it like the other parts.
- **Who is signed how**: the actor and allies (`allied()`) a cost; anyone else a gain, except a foe the actor is
  already done with at their lethality (0: a blast finishing a downed foe is neither a gain nor a `DONE_PENALTY`) and
  a fixture (scenery, 0).
- **"Not paid for a bearer the move kills" became "paid for the share it survives"**. Leaving the struck bearer out
  of the standing cost entirely let any action aimed at them (a feint, a shove) walk into a ripe mech's blast for
  free; in the scratch fight two brawlers walked in and backed out for twenty turns. `BlastView.kill_share()` (the
  move's `kill_chance()`, cached per action, target and cell) scales that bearer's cost by `1 - p`.
- **The standing cost is in four places**, not only `place_score()`: a move's worth is its value plus the extra
  parts of its end cell (`exposed()`, relative to standing still, as the exposure is), so the blast is also a LATER
  part there ("later: out of the blast of Siege mech"), in the then-moves' extra, and in `rough()` (the candidate
  cells' order). LATER because the bearer dies on a later turn (theirs, or someone else's); the playouts see it when
  it happens within their depth.
- **Then-moves**: a strike that kills and then walks off is valued with the actor where they act; the blast fires at
  the end of the turn, after the walk, so `then_blast()` gives back the actor's own share between the action cell and
  the final one, at the kill chance.
- **Candidate cells out of the blast** (`BlastView.escapes()`, `BLAST_CELLS` = 2). `moves()` tries cells near the
  targets; a shooter next to a bleeding mech whose other foe was beyond a move had no candidate cell outside the
  blast to shoot from. The cheapest reachable cells are added when where they stand is in a blast.
- **Ripeness**: the stander is left out of the bearer's foes (whether the stander kills them is the stander's move,
  priced by the kill part); damage-over-time (bleeding, burning, poisoned, by `dot_share()`) counts as a round's loss
  for one above 0 HP too; a hold's damage isn't modelled apart (the holder's `threat()` counts). As the design says,
  one below 0 HP who bleeds is 1, however far from the line.
- **The potential cache**: `evaluate()` caches no potential while a bearer lives (`_bearers_in()`): a blast's reach
  and the ripeness read fighters past `potential_key()`'s radius. Scenes without bearers cache as before.
- **`explain()`** always says the blast parts ("sets off", "the blast of", "steps out of"), even outside the top four.
- **No constant was tuned**: both prices are the plain expected harm. The scratch fight (two shipped fighters,
  Pete Rammer and Zoie Ross, against the base siege mech at 20 HP on the arena, everyone at lethality dead, seeds 1 to
  6): without a ranged attack, the fighter not striking steps out of the blast once the mech is ripe and the one who
  kills it takes the blast alone; given a crossbow bolt, five seeds of six finished the mech with a bolt from outside
  the blast with nobody caught (the sixth, a fighter already next to the mech struck it in melee).
- **Fixtures**: `tests/fixtures/data/common/creatures/volatile.json` (`blast_mech`, `dud_mech`, `acid_blobling`); the
  tests put their actions on synthetic sheets (so sides and HP are the test's own).
