## Context

From the merged obstacle-courses work (`docs/dev/engine.md`, `ai.md`):
- Cell effects (`schema.py` `CellEffect`: `when`, `check`, `conditions`, `damage`, `damage_type`, `damage_also`,
  `text`, `once`, `avoid_text`) only hurt or give conditions. `apply_effect()` (resolve.py) draws the check, then
  applies conditions and damage. `enter_cell()` applies `enter` effects during a move. `terrain_effects()` applies
  `shoved` and `stay` effects at the end of `resolve()`.
- `push(target, actor, n, chars, grid, *, info, trail, frm)` moves a fighter away from `frm` (snapped to 8
  directions), stopping before walls and fighters, ending on the first open-air cell, recording `shoved_onto`. The
  caller then calls `fall()` when the map has open air (as `_hit_lands` does).
- `fall()` lands the faller and records the landing cell with `shoved_onto`, so its `shoved` effects apply. A spiked
  pit is therefore open air over ground cells with a `shoved` damage effect, and needs no new rule.
- `_jump_aim_problem()` refuses an open-air aim. `jump()` already falls when the jumper comes down in open air.
- The AI's `expect.fall_events()` prices a fall's damage, prone chance and an obstacle's `shoved` effects, but not the
  landing cell's `shoved` effects.

## Goals / Non-Goals

**Goals:**
- Push traps authored as data, pushing in a fixed direction, falls included.
- A deliberate drop off a course, priced by the fall.
- The AI handles both: it avoids or accepts push traps by their price, and drops when that is the shorter way to its
  goal.
- A hard course with three walled sections, each pit leading back up to the end of its own section.

**Non-Goals:**
- Pushes "away from where the fighter came from". The direction is fixed per legend entry: one glyph per direction.
- Moving traps (swinging blades are fixtures and exist already; not used here).
- Climbing walls or ledges; the way up is always a stair (`up`).
- Drops longer than the jump rules allow: a drop is a jump whose aim is open air.

## Decisions

**`push` on a cell effect.** `push: {cells: int ≥ 1, dir: one of eight}` (a `PushSpec`). The validator accepts an
effect with `push` and nothing else. `push` on a `shoved` effect is refused by the schema: a push onto a push cell
would chain. When an effect with `push` applies, `apply_effect()` applies its conditions and damage first, then calls
`push()` with `frm` set to the cell one step against `dir` from the fighter's cell, so the snap gives exactly `dir`.
It then calls `fall()` when the push ended in open air. The cells pushed onto are recorded with `shoved_onto`, so their
`shoved` effects apply at the end of the turn, as for any shove. A fighter bigger than one cell is pushed with their
footprint, as `push()` already does. Alternative: a direction relative to the fighter's way in. Rejected: it needs the
path in the effect code, and authors can't see it on the map.

**A push on entry ends the movement.** The fighter is no longer on their path, so the rest of the move can't be
walked. It is handled exactly as an incapacitating effect in "A fall on the way ends the turn": the move stops, an
action not yet taken is not taken (`result` "interrupted"), and a move after it is lost. The `interrupted` record gets
`during` as today and the trap's text. A `stay` push happens at the end of the turn, after the move after the action.
`upkeep()` applies it too, since `stay` effects already run there.

**A push into a fighter or a wall.** As a shove: it stops before them, and the cells not covered are reported. No
slam damage is added; a trap that should slam carries its own `damage`.

**A drop is an open-air aim.** `_jump_aim_problem()` accepts open air on the actor's level, still free of fighters;
`blocking()` treats open air as blocking, so open air is excepted before that check. Length, speed left, reach and the
line rules are unchanged. `jump()` sees an open-air aim, draws no `jump_distance` and no `jump_precision`, moves the
actor to the aim and calls `fall()`, then loses the move after it. That is the same code path as a short landing in
open air. The `Jump` event gets `drop: true`. The narration says "drops off the edge" or "jumps down", and the fall
words follow.

**Falls priced with their landing.** `expect.fall_events()` adds the landing cell's `shoved` effects to the events.
That cell is `fall_landing()`'s, which is deterministic for a given scene. This makes the AI see the spikes, and is the
one AI fix the course needs. Snapshots may move; they are refrozen.

**Push traps priced.** `expect.cells_events()` for an effect with `push`: the effect's own events, plus, weighted by
its chance to apply (1 − the check's chance), the `shoved` events along the push's way (`push_way()` from the trap
cell). That includes `fall_events()` when the way ends in open air. A hidden plate is unknown to the AI, as today.

**Drop links in the goal field.** On top of the jump links: from each standable cell next to open air on its level,
to the cell `fall_landing()` gives from that open-air cell, at a cost of `DROP_STEPS` (default 6) per level fallen.
That is a fall's 1d6 and its likely prone turn, measured in steps. The cost is tunable in one place. The AI lists drop
moves (aims on adjacent open air) only when the take-off cell's best way to the goal goes through a drop link. That
is, the drop's landing has fewer path steps to the goal than the take-off cell has by walking and jumping. `jump_parts()`
values a drop as one sure landing: the fall's events, then goal progress from the landing cell.

**The fight screen.** `board.py`'s jump shading adds the open-air cells a drop can reach. For an open-air cursor
cell, the details show "drop: falls one level (1d6, prone unless AGI against 8)" instead of the two chances. The
words come from the fall's constants. The web front end shows the same through the presenter.

**The Gauntlet's layout rules** (the implementer draws it):
- **Levels:** level 1 is the course and level 0 the pits. One start platform, then sections 1 to 3, then the finish
  stretch, laid out west to east.
- **Section 1, push plates:** a walkway one or two cells wide, with open air on both sides. Spring plates push 2 cells
  sideways into the air: `enter`, AGI against 7 to keep your feet, one glyph per direction. Some are hidden, at least
  one visible plate can be jumped, and the walkway has a dog-leg.
- **Section 2, spiked pits:** a floor with holes of open air 1 to 3 cells wide that must be jumped. The ground under
  the holes is spikes: `shoved`: 1d6 piercing; `enter`: AGI against 7 or 1d4 piercing, for walking out.
- **Section 3, pillars:** one-cell pillars (standable roof cells, each with open air on all sides), with gaps of one
  and two cells, in a zigzag. No straight line of pillars runs from the start to the end. The ground below has some
  spikes.
- **Finish stretch:** one gap of 2 that lands on a push plate, then the finish zone.
- **Pit rooms:** each section has its own pit room on level 0, walled off from the next. Its only stair (`up`) is at
  the room's east end and comes up on the platform that ends the section. The room has a spike-free walkway from
  every landing to the stair. Pit-room walls sit under course cells or course walls, never under open air, so the map
  lint has no "open air above a wall" warning.
- **Size:** about 48 by 16, two levels.
- **Tiles:** a spring plate and spikes, if the tilesets lack them; base's tiles get them.

## Risks / Trade-offs

- [A push that interrupts may surprise in brawls] → push effects exist only on maps that author them. No shipped map
  besides The Gauntlet has one.
- [Drop links make the AI jump off ledges in brawl maps (the Loft's mezzanine)] → a drop is listed only when the goal
  field's best way uses it, and only fighters with a goal have that field. Brawlers without a goal never drop on
  purpose.
- [The finish stretch's push plate after a jump could be cruel] → its check DC is 6, and the course is meant to be
  hard.

## Migration Plan

None: new optional fields and new content. Old maps load unchanged.

## Open Questions

None; the implementer decides gaps and records them under "What changed in practice".
