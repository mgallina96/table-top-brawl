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

## What changed in practice

- **A push that covers no cell doesn't interrupt.** Only a push that moved the fighter ends their movement (they are
  off their way); a plate pushing into a wall leaves them on it, the record says the cells not covered, and the move
  and the action go on. The AI prices such a plate as harmless, as the spec's "A plate against a wall" says.
- **The record.** `TerrainEffect` gained `push` (the direction), `pushed`, `push_blocked` and `fell`; the outcome's
  `terrain` record carries `push: {dir, cells, blocked, fell}` and, when it ended in a fall, that fall (`fell["trap"]`
  keeps the summary from telling it twice). `Jump` gained `drop`, its two checks None on a drop. `Event.to_json()`
  writes every field, so the three step goldens moved by the new defaults only (checked with the fields left out,
  then refreshed with `--snapshot-update`). The frozen AI snapshots did not move.
- **The words.** A push is told after the effect's text: "is thrown south over the edge", then the fall; a push that
  covered nothing: "is jolted by a spring plate but has nowhere to go". A drop: "jumps down off the edge", then the
  fall. The move a push ended is told up to the plate (`ev.scratch["pushed_at"]`); without it the narrator said "goes
  down a service stair" for a fall. A jump's own fall that lands prone no longer also says "is on the ground" (it
  says "landing in a heap"); that double sentence was already there for short jumps.
- **A `stay` push** has no turn trail to wait in, so the `shoved` effects of the cells it puts them on apply at once
  (`shoved_now()`), at the end of the turn and in `upkeep()` alike.
- **`DROP_STEPS` is 12, not 6**, and a drop whose landing has a known `shoved` effect costs it twice. At 6 the drop's
  goal progress (3 points at `GOAL_STEP` 0.5) was below its fall (about 3.5 HP and a prone chance), so a runner who
  couldn't jump stood at the edge, the same disagreement between field and move that `JUMP_RISK_STEPS` fixed for
  jumps. 12 per level makes the drop pay for an AGI 2-3 runner and still lose to the pillar route for AGI 7-8 (task
  5.4's auto-play).
- **Drop listing** is "the take-off's path steps equal that drop's cost plus its landing's", which is "the take-off's
  best way goes through this drop" with the drop links in the field. `jump_moves()` leaves open-air aims out: a long
  leap into the air would otherwise be listed as an ordinary jump.
- **Leaping from a pillar top.** `moves()` returned early when a fighter could walk nowhere (`reachable()` of one
  cell), before the jump moves: a runner on a pillar caught its breath for forty rounds. The leaps (`_leaps()`) are now
  added there too.
- **A jump's diagonal squeeze ignores open air.** `_corner_cut()` counts open air as blocking, so every diagonal leap
  between pillar tops was refused as "a wall in the way". Jumps (`jump_problem()`, `jump_links()`, `drop_links()`) use
  `_jump_cut()`: a squeeze needs two walls. Walking and falls keep `_corner_cut()`.
- **The AI prices a push it walks past.** Beyond `fall_events()` and push effects in `cells_events()` (`push_events()`),
  `stop_chance()` counts a push as a stop, and `WayView` prices the known pushing cells a walk passes on its way (only
  on a map with pushing cells, so no other map's scores move). Without it a walk over a plate to the cell beyond was
  free, and "Round the plate" was never the jump.
- **`fall_events()`** takes the landing's soft ground off the `shoved` effects there (obstacle included), as the rules
  do.
- **The map lint's reachability** (`map_regions()`) joins the walking groups by a jump across a gap up to `LINT_JUMP`
  (4, an AGI 10 jumper's reach) and by a fall: The Gauntlet's pillar tops are reached by leaping only, and "Shipped
  and clean" asks for no warnings. It can only remove warnings, never add one.
- **The schema's message** for an effect that does nothing is "an effect needs conditions or damage (or a push)", so
  the old text (in the data-validation spec and two tests) still matches; a push on `shoved` says
  "a shoved effect can't push (pushes would chain)" (`schema.NO_CHAINED_PUSH`).
- **The editor**: the effects dialog's push row is a cells field (empty: no push) and a direction choice; the
  summary line says "pushed 2 s". `push` joined `EFFECT_ORDER`.
- **The fight screen**: the details line is `R.drop_words()`; the jump's default aim for the action list prefers a
  landing cell to open air.
- **The CLI**: `act A jump --aim X,Y,Z` drops with no change. `options` lists no jump aims today, so it lists no drop
  aims either (task 2.3's second half had nothing to extend).
- **Tiles**: base's tilesets already have `pressure_plate` and `spike_pit`; the spring plates and the spikes use them.
- **Tests**: "Round the plate" uses a plate of AGI against 9 and an AGI 6 runner: against 7, an AGI 6 runner (the one
  whose jump of 2 is 80%) never fails the plate (d10 + 6 always meets 7), and no AGI gives both a risky plate at 7 and
  an 80% jump. The fixture is `tests/fixtures/data/maps/gauntlet_bits.json` (compact, so the editor's fixture lists
  name it). "The spring plate" walks a lane with mud (cost 2) under the plate's neighbour, else the way round the
  known plate is as cheap and the walk avoids it.
- **The Gauntlet as built** (52 by 16, `35be75cb-...json`, scenario `ebb5e97e-...json`):
  - the pit floors are rubble (cost 2), so a fall or a drop costs rounds as well as damage, and the field's drop way
    through a pit is long enough for the strong runners to keep jumping;
  - section 1's visible plates are AGI against 7, the hidden ones against 9 (a plate you didn't see is harder to ride
    out); a pair of visible plates across the two-wide walkway can be jumped, and the walkway dog-legs to a one-wide
    run with another visible plate;
  - section 2 is a floor cut by a trench one wide and one two wide (three in places), with lone holes; spikes under
    every hole except along the pit's south wall, the spike-free way to the stair;
  - section 3's pillars are 35,5, 37,7, 39,5 and 40,7 (one jump of three, then jumps of two), with a southern pair
    (35,11, 37,10); spikes under some of the gaps;
  - the finish stretch is a gap of two onto spring plates (AGI against 6) that push west, back into the gap; its pit's
    stair comes up on the run-in after the gap, so a runner who can't jump three (AGI 2 can't at all) drops and
    climbs out past it, as in the sections;
  - an exit (`the way out`) on the start platform, since the lint warns about a map with none.
