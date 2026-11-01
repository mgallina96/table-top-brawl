## Context

An action is action-level fields, `requires` and step lists run in fixed slots (`docs/dev/engine.md`). The core,
`resolve._resolve()`, carries one `StepCtx` with one `target`: the move (`_approach()`), the cost, `_contest()` (one
`dice.pair(actor, target, …)`: the `attack` die then the `defense` die, one `Attacked`), then `_resolve_hit()` running
slots 9 to 19 on that target (damage rolled at 9 and dealt in `_blow_lands()`, moves at 11, the defender's conditions
flushed at 12, soft ground in `_cushion()`). `action.target` is `self` or `opponent`. The command's `to` is the free
move's destination, not an aim. Dice are asked by purpose and by fighter, so `Scripted` already answers `"defense:B"`.
The AI's `BranchDice` explores one contest as one `("pair", actor)` roll split into margin classes, and `expect.py`
turns step `expected()` facts into worths. Cover and darkness apply to what `_shot()` covers (an opponent action from
2+ cells). After `fighter-size`, a fighter covers `cells_of(c)` and distances are between nearest cells.

## Goals / Non-Goals

**Goals:**
- Four shapes, one attack, a defense per target, everyone in the area caught, with the existing steps reused per
  target.
- Same seed, same outcome for every fight without an area action (no change to `_contest()`, `_resolve_hit()` or the
  dice order of existing actions).
- The AI weighs friends and foes in the area with no new search machinery.

**Non-Goals:**
- Nothing lingers (no burning cells, no smoke clouds), no areas that move, no areas on other levels.
- No area objects beyond the molotov (no grenades yet), no "foes only" areas.
- No retargeting mid-action: who is caught is fixed when the action is made.

## Decisions

**1. `target: "area"` and an action-level `area`.** `area: {shape: burst|around|line|cone, size: int ≥ 1, aim_range:
int ≥ 1 (burst only, required there)}`. An area action has no `range`; its `roll` is required (an automatic area is a
later question). *Alternative:* `area` on an ordinary opponent action, the target as the burst's centre. Rejected:
"everyone in the area, the chosen one included" makes the chosen target meaningless and the legality of `range`
confusing; an aimed cell says what the player means.

**2. The cells (`R.area_cells(actor, a, aim, grid)`).** The origin is the aimed cell (burst) or the actor's footprint
cell nearest the aim (line, cone; every footprint cell for around). Chebyshev distance, on the origin's level only.
- burst: cells within `size` of `aim`; `aim` within `aim_range` of the actor (`fighter_dist`) and seen by the actor.
- around: cells within `size` of any footprint cell, the footprint excluded.
- line: the cells of the line of sight's walk from the origin toward `aim` (the same cell walk `sees()` uses),
  the first `size` of them, stopping before the first blocking cell; `aim` ≠ the origin.
- cone: cells c with 1 ≤ dist(origin, c) ≤ `size` and the angle between c − origin and aim − origin at most 45°.
**Line of effect:** a cell is kept only when the origin `sees()` it (walls and closed cells stop an area; fighters
and objects don't). Cover and darkness are judged from the origin for each target, as for a shot, when the target's
nearest cell is 2+ from the origin; high ground the same way.

**3. Who is caught (`R.caught()`).** Every fighter in the fight but the actor whose footprint meets the cells, alive,
placed and not fled, fixtures included (a trap in the blast is hit like anyone). Order: nearest the origin first,
then by top-left cell (row, then column). That order is the order of the defense rolls, of the per-target steps and of
the events, so a seed always gives the same fight. Nobody caught: `why_not()` refuses "nobody in the area".

**4. The roll.** One `attack` die for the actor (`dice.roll("attack", actor)`), the attack side's modifiers computed
once against no particular defender (flanking and charge don't apply to an area); then for each target in order a
`defense` die (`dice.roll("defense", target)`) with that target's own defense side (conditions, stance spent, cover
and darkness from the origin). Each target gets its own `Attacked` (the shared attack `RollTotal`, its defense, its
margin, its result). A seeded `Dice` draws attack, then the defenses in order. *Alternative:* `dice.pair()` per
target. Rejected: it would roll a new attack die per target.

**5. Per target.** `_resolve_area()` replaces `_contest()` + `_resolve_hit()` for an area action: after the shared
slots (approach, cost, the attack die), for each target hit it runs a `StepCtx` copy with that `target`, its `hit`,
`crit` and `margin`, through slots 9-19 as `_resolve_hit()` does, except that the damage step rolls once: the first
target hit rolls `damage` (by its name, on that target) and the rolled value is reused for the others (each with its
own soft ground and held-object extras). Steps on the actor (`condition`/`remove` on self, `self_damage`) run once,
after the targets, in their own slots; `on_miss` runs once when nobody was hit. `throw_held` (slot 7) drops the object
on the aimed cell, hit or miss; `break_held` breaks it on any hit. `push` moves each target hit away from the origin
(the burst's cell, else the actor), nearest first, so a push never runs into a target pushed after it.

**6. What an area action refuses** (schema validation of the action, `validate()` per step with the new `in_area`
flag): steps `clinch`, `unclinch`, `slip_away`, `throw`, `drag`, `submission`, `break_holds`, `compel`, `disarm`,
`flee`, `close_in`, `dash`, `disengage`, `pick_up`, `use_held`, `catch_breath`; requires `target_*`, `not_in_reach`,
`clinched`, `target_pinned_by_self`, `range`. Self requirements stay (`self_has`, `holding_tag`, `self_size`, …).

**7. Commands and the CLI.** `Command.aim` (a cell, or None), saved in the command log; `--aim X,Y` on `act`; the
fight screen fills it from the map cursor. An `around` action takes no aim (refused when given one, so a log can't
carry a meaningless cell).

**8. Events and words.** `AreaStruck(actor, shape, origin, cells, caught)` is emitted after the attack die and before
the `Attacked`s. The beat groups the targets: "<actor>'s <action> catches <hit names>", "; <missed names> get clear"
(", and the <object> bursts" for a thrown one); each target's damage and conditions are told by their own events, in
the targets' order. The summary names who was caught by name, with no digits; nobody hit is "<actor>'s <action> hits
nobody".

**9. The AI.** Moves list one aim per candidate cell: for a burst every cell within `aim_range` that catches at least
one foe (the foes' cells and their neighbours), for a line and a cone the eight directions plus each foe's cell, for
around the single move. The worth of a move is the sum over the caught of the one-target worth of the action against
that fighter (the existing exploration of `pair` margin classes for that target, the action as if it had that one
defender), negative for allies and itself never; damage rolled once doesn't change the expected sum (linearity), so
summing is exact for the expected worth. The playouts resolve the action for real with the playout's dice. An ally in
the area therefore costs what hitting them would cost, and an AI throws a firebomb into a crowd only when the foes
outweigh the friends.

**10. Content.**
- `sweep` ("sweep the crowd"): strike, area around 1, cost 3, `roll {attack: STR, defense: AGI, to_hit: -1}`,
  humanoids, damage 1d6 STR, prone on a crit.
- `lob_firebomb` ("lob a firebomb"): improvised, area burst 1, `aim_range` 6, cost 2, `roll {attack: AGI, defense:
  AGI}`, humanoids holding a `molotov`; `always: throw_held`, on a hit damage held and `break_held`. `throw_firebomb`
  is unchanged (seeded outcomes stay).
- The `drake` creature (beast, large, a small dragon): its own `fire_breath` (area cone 3, cost 3, `roll {attack: END,
  defense: AGI}`, damage 2d4, burning on a hit, `self_has_not` winded, winded on self after).
The fixtures get `sweep` and `lob_firebomb` (the fixtures' molotov exists) and a small drake for tests.

**11. Screens.** The fight screen: when the highlighted action is an area action, the map cursor is the aim; the area
is shaded, the caught are marked (foes in the side colour, allies and fixtures in the warning colour), and the details
list who would be caught with each one's hit chance. `around` shows its area at once. The editor's action form: the
`target` select gains `area`; an "Area" section with `shape`, `size` and `aim_range` (burst only) appears for it; the
lint shows the refused steps and requires.

## Risks / Trade-offs

- [`_resolve_area()` drifts from `_resolve_hit()`] → both run the same `S.run(ctx, …)` slot calls through one shared
  helper for slots 9-19; a test resolves an area that catches one target and checks the events and the state equal
  the single-target action's with the same dice.
- [AI cost: many aims × many targets] → candidate aims are limited to cells that catch a foe; each per-target worth is
  the same cached one-target evaluation the AI already does.
- [Damage rolled on the first target hit] → its `who` is that target, so scripts name it; documented in the dice
  table.
- [A push order conflict] → nearest first, each push using the state left by the ones before it.
- [Same seed, same outcome] → only actions with `target: area` take the new path; the steps golden snapshot gains
  entries for the new fixture actions only, the frozen AI snapshots shouldn't move (nobody in them has an area
  action); refreeze if they do.

## Migration Plan

None: `target: area`, `area` and `Command.aim` are new; old actions, sheets, logs and states load unchanged.

## Open Questions

None blocking. Later: lingering areas (temporary cell effects), automatic areas (no roll: a check each), foes-only
areas.

## What changed in practice

- **No state version bump.** `Command.aim` lives in the command log (`fight.commands`), not in `fight.state`, and is
  written only when set, so older logs read unchanged and the state stays at version 7.
- **No new roll name.** Each one caught rolls `defense` as themselves, so a test scripts `"defense:B"` with the keys
  `Scripted` already had; `dice.ROLLS` only says what `attack`, `defense` and `damage` mean in an area.
- **The slots per one hit.** `_resolve_hit()` and `_resolve_area()` share `_hit_lands()` (slots 9 to 19 on one
  defender). In an area the actor's own steps (`_own_steps()`, 14 to 15) and `break_held` (9.5) run once after
  everyone hit, so the actor's conditions come after the defenders' damage there; "The same as one target" is tested
  with an action that has no step on the actor.
- **More refusals than Decision 6 lists.** Every requirement about one defender is refused (`target_type`,
  `target_tags*`, `target_near`, `target_size`, `target_vs_self` too), as are `roll.charge` (no charge in an area)
  and `throw_held` in anything but a burst. The refusal of a step comes from the step's own `targets` (`area` added to
  damage, heal, self_damage, condition, remove, push, throw_held, break_held).
- **Cover from the burst.** The scenario's "low wall between 5,5 and 6,5" can't stand between two neighbours, and
  cover next to where a shot comes from never counts (`cover_at()`); the test bursts a size 3 at 5,5 with B two cells
  behind a table.
- **"Some hit, some clear"** with the spec's dice (B's defense 3) is a crit for B (margin 5); the test uses 4.
- **The beat names the action by its `name`**: "Aida's sweep catches ..." for an action named sweep; the common one
  reads "Aida's sweep the crowd catches ...". The summary says each one hit by severity ("Bruno takes a solid hit").
  The record carries `area` (shape, origin, cells, and each one caught's id, result, margin, damage, conditions).
- **The command line's scene is the sheets it is given**: an area catches whoever is in the CLI fight, which holds only
  the sheets named on the command line, so the others come in with `--with` (or as the defender).
- **The AI** lists area moves from where the actor stands only (`area_moves()`: no walk-then-sweep), at most
  `AREA_AIMS` aims per action, one per set of fighters caught. Its one-target worths judge cover and dark from the
  actor, not the origin (the fight screen's odds use `R.area_opposed()`, which is exact). `options()` and the
  one-defender machinery never see an area action. The frozen AI snapshots didn't move.
- **The fight screen** aims with a map pick (Enter or a click) while an aimed area action is highlighted, so a
  destination for it is picked with another action highlighted first; the area's cells are tinted, foes red, allies
  and fixtures yellow (`MV.area_overlay()`). "Out of reach on the map" uses 7 cells (the test arena is 10 wide).
- **The editor** turns `target: area` into an area (around 1 first), stashes the range and gives a burst
  `aim_range` 6; the step picker offers only what an area may carry, so the refused step reaches the lint by turning
  an action with one (a grab) into an area.
- **The skill's builder** (`build_character.py`) learned `target: area` and its checks, and the random fights of
  `tests/invariants.py` aim area actions at everyone's cell; the narrator's frozen fights leave the two new common
  actions out (`AREA_ACTIONS`, as for the pack actions).
- **Not done**: the drake has no shipped scenario; `uv run fights-rating` was not rerun (no gate).
