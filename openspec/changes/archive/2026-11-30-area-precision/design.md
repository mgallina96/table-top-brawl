## Context

Jumps (`resolve.py`, "jumps (obstacle-courses)") draw `jump_precision` (d10 + AGI and a terrain check's
modifiers) against `JUMP_PRECISION_BASE + JUMP_PRECISION_DC × length` and on a fail land on one of the eight
neighbours (`scatter_cells()`, `jump_scatter`). An area action (`_resolve_area()`, `_area_strike()`, `_area_hits()`)
computes its cells from the aim (`area_cells()`), catches whoever is there and rolls one attack against each
defender; a `spread` area with `hits` plays a shell per aim (multi-hit-actions). The AI values an area by the sum
over whom it catches (`area_parts()`), the expectation (`expect.py`) treats an area as the action on one defender.
A jump's expectation already spreads over its landings (`jump_landings()` / the `landings` in ai.py).

## Goals / Non-Goals

**Goals:** a distance-scaled precision check for areas aimed at a cell; one rule shared with jumps (jumps
unchanged in play); a `precision` modifier on actions and objects; the AI weighing where a shell may land; the
check visible when aiming, in the record and in words.

**Non-Goals:** precision for opponent (single-target) ranged attacks — their contest already is the accuracy; cones,
lines and arounds; drift of a thrown object other than an area's; changes to who an area catches once it has
landed.

## Decisions

**The shared distance rule.** `precision_dc(d) = 2 + 2 × min(d, 4) + max(0, d − 4) // 6` and
`spread(d) = 1 + max(0, d − 8) // 8` (Chebyshev cells from the nearest cell of the actor to the aimed cell; for a
jump its length). Jumps are at most a few cells, so their DC (2 + 2 × length) and their one-cell error stay as they
are: the jump code calls the shared functions and its tests don't move. Constants live next to the jump's
(`PRECISION_*`, `SPREAD_*`); the old `JUMP_PRECISION_*` names go. Numbers at a glance: 2 cells → DC 6, spread 1;
12 → DC 11, spread 1; 24 → DC 13, spread 3; 40 → DC 16, spread 5. A colossus (TEC 9) hits a 40-cell aim 40% of
the time; a mortar crew (TEC 5, a −1 tube) never does and spreads over 5 cells, which is the point.

**The check.** `area_precision`: d10 + the action's attack stat (its `roll.attack`; an area with no roll uses no
stat) + the action's `precision` + the held object's `precision` (the object the action needs or uses, else the
held one) — plain terms of a `Roll`, so the record shows them. Met: the area lands on the aim. Failed: `area_scatter`
picks uniformly among the cells within `spread(d)` of the aim (Chebyshev, the aim itself excluded), on the map, on
the aim's level, not blocking; none: the aim stands. The landing need not be in sight or in `aim_range`: a stray
shell can fall anywhere near. The area's cells are then computed from the landing (`area_cells()` with the landing
as its aim) and resolved as today. Dice order: `area_precision`, `area_scatter` (only on a fail with two or more
cells), then the area's own dice. Each shell of a `spread` area rolls in turn, before its own contest.

**The record.** The area's event (`AreaStruck`) gains `aim` (as aimed), `landed` (where it fell, equal to `aim` when
met) and `precision` ({roll, need, ok, parts}), as `Jumped` carries its checks; the narrator's summary says it lands
"off the mark" / "wide" when `landed != aim`, with no digits. The map's area animation draws at `landed`.

**The AI.** `area_moves()` keeps choosing aims as today; `area_parts()` values an aim as
`p × worth(aim) + (1 − p) × mean(worth(cell) for cell in sample)`, the sample being at most `PRECISION_SAMPLE` (8)
cells of the spread ring(s) spaced evenly (deterministic), the same cost bound for every distance. `p` comes from
`d10_chance()` like a jump's. A cell's worth reuses `area_parts()`'s per-aim sum (cached per aim within a
suggestion).

**Aiming on the fight screen.** The area aim prompt (TUI and web presenters share it) adds "precision NN%, spread R"
for the aimed cell, from the same functions the rules use.

**Editing.** `precision` in the action form (the area section, and on any action: an action's precision also
applies when it is a jump's) and the object form, an integer from −5 to 5, absent when 0.

## Risks / Trade-offs

- [Long-range areas become much weaker for low-TEC crews] → intended; `precision` on the weapon is the content knob.
  The shipped mortar and colossus are left at 0 unless a playtest shows otherwise.
- [AI cost: 8 extra area evaluations per aim] → the sample is bounded and cached per suggestion; the aims kept per
  action stay `AREA_AIMS`.
- [Replays of old fights] → a saved fight replays from its commands with the dice it drew; an old fight folder's
  dice log has no `area_precision`, so replaying an old area from its seed changes. Acceptable: saved fights replay
  forward from `fight.state`, and the command log's dice are by name.

## Migration Plan

None: `precision` is optional and defaults to 0. Rollback is reverting the change.

## Open Questions

None: the scope (aimed areas only), the rule (DC and spread grow), and the check (attack stat + modifiers) were
chosen before the change.

## What changed in practice

- **The frozen AI snapshots didn't move.** Their fights have no burst, so nothing there draws a precision check;
  nothing to refreeze.
- **Jumps longer than 4 cells.** The shared DC equals the old `2 + 2 x length` up to 4 cells; a jump of 5 (only an
  AGI 11+ jumper could make one) now has DC 10 instead of 12. No sheet in the data or the fixtures reaches it.
- **The held weapon is the one in hand.** The check adds the `precision` of the object held when the action is taken
  (`ctx.held`, the AI's `obj` else the held one); the "object the action needs or uses" is that one for every
  shipped burst (the bottle, the mortar tube).
- **The action form shows `precision` with a burst** (beside `aim_range`, in the Area section), or on any action that
  already has one; it changes no other action, so it isn't offered there. 0 removes the key (an `int` field with a
  `default` drops a value equal to it, in the form's codec).
- **A later shell's "finds nobody" check looks at its aim**, before any die (as before): a shell that would catch
  someone where it is aimed rolls its precision and may land where it catches nobody (it rolls its attack, catches
  no one and misses).
- **The narration**: the summary says "Aida's mortar lands wide and catches ..." / "... lands wide and hits nobody";
  the beat adds "aimed 30,10, precision 7 vs 13, lands 27,7" (or "on the mark"); the record's `area` gains `aim`,
  `landed` and `precision` for a burst.
- **The AI** values a landing that catches nobody at 0 (the cost counts with the first one caught), so a mostly
  wild shot is overvalued by its cost; the sample is not cached beyond `value()`'s own memo, the AI tests' time
  didn't move.
