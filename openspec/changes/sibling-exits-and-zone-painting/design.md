## Context

`world-and-chronicle` made a world's maps a strict tree: an entry leads down to a child map or to a place, `leave` goes
back up to the parent at the zone of the entry that led down, and the lint refuses a second way into a map ("reached by
two entries") or an entry back up ("which is above it"). The tree is what the load check falls back on (a map gone:
back to the start) and what the DM view shows. `rest-and-risk` added long turns (a map whose turn is longer than half a
day rolls for an encounter on every move and wait, then sleeps the nights) and painted risk and area layers.

In the editor, the scenario placer (`ScenarioPlacer`, a `FittedMap`) already marks zones by keys: `z` (a slot's zone,
a reach objective, a wave trigger or a wave fighter), `y` (the party zone), `x` (a trigger zone), each with Enter on two
opposite corners and Esc to cancel. The map painter has rectangle and line strokes, and its risk and area layers. The
world form (`ui/editor/worlds.py`) has no map at all: start cell, entry zones and arrive cells are typed.

## Goals / Non-Goals

**Goals:**
- Links between neighbour maps that aren't parent and child, in both directions, with an optional crossing time.
- Keep the tree for everything that relies on it.
- Pick every cell and zone of a world on its map in the editor, and drag zones with the mouse where zones are picked.

**Non-Goals:**
- Roads into places (a place is reached by its one entry, as today).
- One-way roads, locked roads, roads that appear with a flag (later: `arcs` or `dm-tools`).
- Mouse drag in the map painter's strokes (keys only, as today).
- Changing how scenario zones are typed or stored.

## Decisions

**Roads are a world-level list, not entries.** `roads: [{id, name, ends: [{map, zone, arrive}, {map, zone, arrive}],
turn?, risk?, encounters?}]`. An entry has one owner map and one target; a road has two equal ends, and making it an
entry would break "every map but the start map is reached by exactly one entry", which the load check and `leave`
rely on. *Alternative:* an entry whose `to` names another map's entry (a "named exit"). Rejected: it is one-way, needs
two records per road that must agree, and blurs the tree rule.

**Both ways, always.** Standing in either end's zone takes the party to the other end's `arrive`. One-way roads are a
non-goal.

**Time: a seam by default.** `turn` defaults to 0: neighbour maps of the same scale meet at a seam, and the walk is
already paid on the maps. With `turn`, the crossing advances the clock by it. *Alternative:* the turn of the map left.
Rejected: a city's half-day for crossing a seam is arbitrary, and a crossing between two region maps would cost a week
for one step.

**A long crossing is a long turn.** A road whose `turn` is above one half-day plays as a long-turn move of
`world-rest` and `world-encounters`: `encounter` is rolled against the road's `risk` (a digit, default `0`, ten times
in percent), the entry is picked from the road's `encounters`, else the destination map's default table, and the nights'
full sleep follows unless the encounter was lost. The party is at the far end's `arrive` whatever the encounter's
result (the road was travelled); a loss only skips the sleep, as on a long-turn map. A crossing of 0 or 1 half-day
never rolls.

**`road` is its own chronicle op.** `road {id}`: legal when no place is in progress, the chronicle isn't over and the
party stands in one end's zone on that end's map; it moves the party to the other end, marks the cells within the
arrival map's `sight` seen, and logs the end it left by (`from`: 0 or 1) so replay doesn't depend on the zone. A
`road` entry whose road was removed is skipped on a full replay, as an `enter` whose entry was removed is.

**`e` takes a road too.** The world screen's `e` enters the entry the party stands in, else takes the road whose end it
stands in. The lint refuses a road end whose zone overlaps an entry's zone on the same map, so `e` is never ambiguous;
two road ends overlapping each other on one map are refused the same way.

**The tree is untouched.** Roads add no parent: a map reached by a road still leaves (`x`) to its tree parent. The DM
view draws road ends like entries, labelled `<road id> → <other map id>`. The player view shows a road end once a
cell of its zone is seen, named by the road's `name`.

**Load check.** No state field names a road (the party stands on a map at a cell), so a removed road needs no fix: its
ends are simply gone. A road end whose `arrive` is no longer standable is a lint error, so a broken world refuses to
load as today.

**The zone picker is a modal screen on the map.** `MapPickScreen` (on `FittedMap`) shows a map file with the world's
entries and road ends of that map shaded and labelled, and a cursor. In cell mode, Enter or a click returns the cell;
in zone mode, Enter on two opposite corners (or a drag) returns the zone, sorted; Esc cancels and changes nothing. The
world form gets a small `pick` button beside each cell or zone input: the start cell (on the start map), an entry's
`zone` (on its own map) and `arrive` (on its target map), a road end's `zone` and `arrive` (on that end's map). The
picked value is written into the input, which stays editable.

**Dragging is two corners.** In `MapPickScreen` and `ScenarioPlacer`, a mouse-down on a cell while a zone is being
marked (or, in the picker's zone mode, at any time) sets the first corner, and the mouse-up on another cell sets the
second, exactly as Enter on each would; a mouse-up on the same cell is a click (a cell pick, or the placer's move).
Outside zone marking the placer's click keeps moving the selected entry, as today.

**Content.** Harbor County gets a second city (a small map, turn 1) under the county map, and a road `coast_road`
from the harbor city's east edge to the second city's west edge, `turn` 0.

## Decided without the user

The user approved choosing what is closest to the existing design. These were decided here:
- Roads are a world-level list with two equal ends, always both ways (not named exits on entries, not one-way).
- `turn` defaults to 0; a crossing above one half-day is a long turn with the road's own `risk` and `encounters`.
- The party arrives at the far end whatever the long crossing's encounter result.
- `e` covers roads; overlapping a road end with an entry or another road end is a lint error.
- Roads never change `leave`: the tree parent stays the way up.
- Zone picking in the world form is a modal picker; typed inputs stay.
- Mouse drag is added to the picker and the scenario placer only, not to the map painter's strokes.

## Risks / Trade-offs

- [Two ways to reach a map (its entry and a road) can confuse the DM view's tree] → the DM view labels road ends with
  the map they lead to; the tree is still the structure.
- [A long road with no table rolls into nothing] → the lint refuses a road with `risk` above `0` and a `turn` above one
  half-day when neither the road nor the destination map has a table.
- [Mouse events in tests] → Textual's pilot has `mouse_down` / `mouse_up`; the drag tests use them through
  `tests/tui.py` helpers.

## Open Questions

None.
