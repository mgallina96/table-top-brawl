## Context

`resolve._resolve()` plays an opponent action as one `_contest()` (attack die, defense die, an `Attacked`) and then
`_resolve_hit()`, which is `_hit_lands()` (slots 9 to 14 on the defender, `own` the actor's slots 14 to 15) and
`close()`. Area actions (`_resolve_area()`) already run `_hit_lands()` once per defender on a
`dataclasses.replace()` copy of the `StepCtx` with fresh `conds`, `extra` and `dmg`, and play the actor's own steps once
after everyone. Multi-hit is the same loop with two differences: each hit has its own attack die (the full
one-defender `_attack_side()`, so flank, charge, range and height count), and each hit rolls its own damage.

The animation (`present/map/draw.py` `build_animation()`) flashes `ev.target` once by `ev.result`; area actions show
no per-defender flash today. The fight screen picks a second fighter for `compel: choose` through a selector part
(`turn.py` `rebuild_compel()`), the pattern the hits selector follows.

## Goals / Non-Goals

**Goals:**
- One action, N hits, each played by the current rules, readable in the log, the narration and the map.
- Deterministic and replayable: the dice are asked by purpose in a fixed order, and `Command.targets` is in the log.
- The AI uses multi-hit actions as well as it uses one-hit ones.

**Non-Goals:**
- Self actions with `hits`: refused.
- Moving between hits (no free step between blows); retargeting a lost hit.
- Per-hit costs or stamina.

## Decisions

- **Fields `hits` (int 2..6, default 1: absent means one hit) and `spread` (bool).** `spread` without `hits` ≥ 2 is a
  schema error. Alternative considered: a list of sub-actions per hit (a jab then a hook). Rejected for now: N copies of
  one action cover the common case and keep every reader (`Q`, `expect`, lint) simple; a later change can add it.
- **`Command.targets: tuple[str, ...] | None`.** Hit i goes to `targets[i]`, missing ones to `target`; `target` is
  `targets[0]` when only `targets` is given (the constructor normalises, so every reader keeps using `target`). The
  command log saves `targets` only when it differs from "all on target" (old logs replay unchanged).
- **Legality per target at command time.** `why_not()` checks the action against each distinct target in `targets`
  as it does for `target` (range, `target_*` requirements, the dead are out of reach); a non-`spread` action with a
  second distinct target is refused ("this action strikes one target"); more targets than hits is refused.
- **At hit time, a hit checks its target again** with the action's range and the dead/fled test only (not the full
  `why_not()`: the cost is already paid and the actor's own state may have changed). Fail → `HitLost(actor, target,
  hit, reason)` with reason `dead`, `fled` or `out_of_reach`, no dice. A downed or unconscious target is still a target.
- **`_resolve_multi(ctx, close)` beside `_resolve_area()`.** For each hit: emit `HitBegins(actor, target, hit, of)`,
  `_contest()` on a replaced ctx (fresh `conds`, `extra`, `dmg`, `while_out`), then on a hit `_hit_lands(one,
  own=None)` and on a miss slots 8 to 9 for that hit (`on_miss` per hit, as each hit follows the one-defender rules).
  After the last hit, `_own_steps(ctx)` once, then `close()`. `charged` applies to the first hit only (the run ended
  before it). `ev.result` is the best result over the hits; `ctx.hit` true when any landed; the actor's `on_hit` /
  `on_crit` own steps play when any hit / crit landed.
- **Dice order:** per hit `attack`, `defense`, then `damage` when it lands; so a test scripts lists, e.g.
  `{"attack": [7, 2], "defense": [3, 6], "damage": [4]}`.
- **Refused steps:** a multi-hit action (on one defender or an area) is refused with `clinch`, `unclinch`, `slip_away`, `throw`, `drag`, `submission`, `break_holds`, `compel`,
  `disarm`, `flee`, `close_in`, `dash`, `disengage`, `pick_up`, `use_held`, `catch_breath`, `throw_held` and
  `break_held` (steps that change who holds what or where the actor is, which a second blow would contradict). `push`,
  `damage`, `condition`, `remove` and `heal` stay, played per hit.
- **Events and narration.** `HitBegins` groups the following events per hit for every reader. `narration.beat()` and
  `narration_line()` make one sentence per hit (the existing one-hit wording, then a joiner: "then", "and again");
  `summary()` says "lands both", "lands two of three", "misses every blow" (number words, no digits). `HitLost` says
  "the next blow finds nobody" / "… finds B already gone".
- **Animation.** `build_animation()` splits the events at each `HitBegins`; per hit: a flash on that hit's target
  (HIT_BG / CRIT_BG and the HIT_FADE as now; a new MISS_BG, a short dim flash, for a miss), that hit's `Pushed` slides,
  then HIT_GAP before the next hit. A lost hit has no frames. A one-hit action's frames are unchanged
  (`test_draw` snapshots stay). The TUI and the web read the same frames; the web bundle needs no change unless the
  miss flash needs a new op.
- **Screen.** A `hits` selector part (like `compel`), shown for a `spread` action: one row per hit after the first,
  choices the fighters the action could be taken against (the selected target first), default the selected target.
  `logic.py` builds `Command.targets` from it. Clicking a fighter on the map while the selector is open sets the next
  unassigned row. `fights-resolve act A flurry B --targets B,C`.
- **AI and `expect()`.** `expect()` of a multi-hit action on one target is the per-hit expectation applied N times on
  the evolving target (approximation: independent hits, the target's HP lowered by the expected damage before the
  next). For `spread`, `ai.py` generates, besides "all on X" for each foe in reach, the split that sends one hit to
  each of the two foes it values most (ordered by that value); it does not enumerate every assignment (cost grows as
  foes^hits). Frozen snapshots are refrozen.
- **Lint/figures.** `balance` action figures multiply expected damage by `hits`; `balance.scenario()` needs nothing new
  (no new requirement key), but its single-target setup must give a `spread` action a second foe in reach for the
  "usable" check.

- **Area hits: `_resolve_area()` per shell.** An area action with `hits` runs, per shell, `HitBegins` (target None,
  `aim` the shell's cell) and the body of `_resolve_area()` (its `AreaStruck`, one `attack` die, a `defense` per one
  caught, the damage rolled once for that shell and dealt to each it hit, pushes from that shell's origin), factored so
  the cost, `close()` and the actor's own steps run once around the shells. Each shell's `area_damage` in `extras` is
  cleared before the next (each shell rolls its own damage). A one-shell area keeps today's events exactly.
- **`Command.aims: tuple[cell, ...] | None`**, beside `aim` as `targets` is beside `target`: shell i falls on
  `aims[i]`, the missing ones on `aim`. Without `spread`, a second distinct aim is refused ("this action strikes one
  place"). At command time each aim is checked as `aim` is today (in `aim_range`, seen, someone caught: "nobody in the
  area"). At shell time a later shell's area catching nobody (everyone there killed or pushed out by the earlier
  shells) is a lost hit (`HitLost` reason `nobody`, target None, no dice); the first shell can't be, as nothing changes
  between the command's check and it. `targets` is refused on an area action, `aims` on an opponent one.
- **Area animation per shell.** The shell's `Flew`, then a flash on every fighter its `Attacked` events name, each by
  its own result (today an area flashes only `ev.target`; the one-shell area gains the per-caught flashes too, which is
  a fix), then its pushes, then HIT_GAP. `marks.fire_areas()`/`fiery()` and `marks.bursts()` place each shell's fire
  and gore at that shell's aim and on that shell's frames (gore's `act` phase becomes "the shell's first frame").
- **Screen, area aims.** The aiming flow ("Aiming an area" in the manual) for a `spread` area asks for each shell's
  cell in turn after the first; Enter (or the confirm key) sends the rest onto the first aim. `fights-resolve act A
  barrage --aim 10,4 --aims 10,4,12,6`.
- **AI, area aims.** For a `spread` area the AI considers every shell on its best aim, and the shells split over its
  two best aims (the area aim search it already runs, taken twice).

## Risks / Trade-offs

- [The AI gets much stronger with cheap multi-hit] → only `flurry` ships, at cost 2 with −1 to hit; balance it by play.
- [A hit's ctx copy shares `extras` and `trail`] → as in area; a step that stores per-target state in `extras` must key
  by target (the implementer checks `Damage.apply()`'s `area_damage` is not reused across hits: it must not be).
- [Animation length] → per-hit frames are short; three hits stay under a second (HIT_GAP small).
- [Old logs and states] → `targets` absent means the old behaviour; no state migration (nothing new in `FightState`).

## Migration Plan

None: new optional fields; old actions, logs and states load unchanged.

## Open Questions

- Whether a later change wants different sub-actions per hit (a combination) — left for then.

## What changed in practice

- **The spec's dice and numbers.** "One lands, one misses" scripted an attack die of 7: with TEC 6 against AGI 4 and
  a defense die of 3 that is a margin of 6, a crit; the scenario now scripts 5 (a hit by 4). "The cost once" said 3
  stamina left from 5: every turn starts with +1 stamina, so it is 4. "A second target out of reach" gets the
  target's own reason with its name ("the hit on C: wrong range (apart; needs striking/clinch)"): the rules have no
  "out of reach" wording for a range.
- **`--aims` is `X,Y;X,Y`** (the spec's form), not the design's flat `10,4,12,6`.
- **`balance.scenario()` needed nothing**: a spread action is legal with every hit on the one defender, so the
  usable check passes without a second foe. `simulate()` already plays every hit (the figures count them all);
  only `builder_score()` multiplies by `hits`.
- **The blows' selectors** are five fixed parts (`hit2` to `hit6`, HIT_ROWS) shown as the selected action needs
  them; only the second blow's has a key (`y`), the others step by a click (an empty key leaves the "(key)" out of a
  selector's line). A click on a fighter on the map sends the next blow not set yet to them (else the last).
- **The animation** reads its hits with `hit_segments()`; an area's single shell now flashes each one it caught (a
  miss in MISS_BG) and slides everyone its pushes move, where it flashed nobody before. An `act` gore burst goes with
  the first frame of the hit that flashed its cell (Burst got no new field: its tuples are compared in tests).
- **The expectations**: `expect_scene()` values the first hit as `R.one_hit()` and adds each later one
  (`R.later_hit()`, valued with the target's HP lowered by the damage expected before it) to every case, tagged with
  its `blow` so `Expectation.facts()` keeps the blows apart. The AI's split moves are valued hit by hit
  (`ai.split_parts()`), and `with_splits()` adds one split per spread action and cell (the two foes its own moves
  value most; for an area, the first two aims `area_moves()` kept).
- **The fixtures' pool** has no flurry (it is a subset of base's, not a mirror): the "flurry in the pool" scenario is
  a test of the shipped data, and the multi-hit tests carry their own copy.
