## Context

The web client paints the map's cells on a canvas (`web/client/src/grid.ts`, `MapCanvas`): each cell's two
characters are a pre-rendered glyph bitmap (`glyph()`), drawn in the passes background, floor glyph, marks, other
glyph, light. A cell is about as wide as it is tall (two characters by one line), so a label turned 90° about the
cell's centre stays inside it. The ground layers (`web-ground-layers`) already give a `layers` session extra fields
on the map node (`ground`, `raised`, `living`, `fog`, `mark_style`, from `layers.ground_layers()`), a repaint on
every display frame while something animates (`Ground.young()`), and the rule that a thing the node has drawn never
replays its arrival (the `born` map, `New marks arrive animated`). This change follows the same pattern.

Lying, in the rules: `R.has_cond(c, "prone")` also holds for `down` and `unconscious`; a sleeper has `asleep` in
their status (`night-that-matters`, drawn with `SLEEP_GLYPH`); the dead lie on their `died_at` cell
(`draw.bodies()`). A big fighter's label is on the top-left cell of their footprint, the other cells `FOOT_GLYPH`.

## Goals / Non-Goals

**Goals:**
- A lying fighter's label drawn on its side in the browser, falling away from whoever put them down.
- An animation when a fighter goes down or gets up while the map shows, and none otherwise (first draw, scroll back,
  level switch, a resend).

**Non-Goals:**
- The terminal and a session without `layers` (unchanged).
- Rotating a big fighter's footprint blocks, a body's mark, objects or any other glyph.
- Any rule change: lying stays what the rules say; the side is display only.

## Decisions

**The wire: `lying` on the map node, `[col, row, key, side]`.** `col, row` is the label's cell in the node's own
cells (as `living`); `key` a stable string per fighter (their fighter id: the client never shows it); `side` 1 (falls
to the right, the label turned clockwise) or -1 (to the left). Only the cells in the window and one round it, like
`ground`. Keyed by fighter, not cell, so a prone fighter who crawls doesn't tip over again; a body is keyed by the
dead fighter's id too (they go from prone to dead without standing up: no animation, only their cell may change).
*Alternative:* a flag on the cell (like FLOOR): cheaper, but a crawl or a death on another cell would replay the fall.

**The side: from the turn that laid them, remembered on the screen.** When a state change makes a fighter lie who
wasn't (`lying` before and after, computed by the presenter that holds the session), their side is the sign of
their x minus the x of the turn's actor (the attacker knocked them away from them); 0 (same column), no actor, or
the fighter themselves as the actor (dropping prone): the default side, 1. The presenter keeps `{fighter id: side}`
for as long as it shows the fight, and drops a fighter's when they stand. A fight resumed, or a replay jumped to a
step, starts with no remembered sides: whoever lies then lies on the default side. *Alternative:* store the side in
`FightState` like the marks: exact across resumes, but a state field for a cosmetic detail the default covers well.

**The client: an angle per key on its clock.** A small module (`lying.ts`) keeps, per key, the angle now and the
animation in progress, like `Ground`'s `born`: a key seen lying for the first time after the node's first draw
tips over from upright to `side × 90°` (`TIP_S` 0.3 s, ease-out with a small overshoot that settles); a key that
leaves `lying` while its fighter's label is still in view turns back upright (same time), then is forgotten; a key
seen at the first draw, or coming back into the window, is lying already. The map repaints every display frame while
an angle moves (the same flag as `young()`). `paintCell` draws a lying cell's label bitmap with `rotate()` about the
cell's centre, in the label pass; everything else in the cell (background, marks, light) is unchanged.

**Standing up needs the label cell.** A fighter who stands up is no longer in `lying`; their label cell is found in
`living` (a living fighter's cell) with the same key, so `living` gains the key too: `[col, row, key]`. A fighter
leaving the window while lying, or dying, simply stops being animated.

**During a motion.** A change of `lying` while a motion plays is held back and sent with the patch the motion's end
brings, as `ground` is: the fighter tips over after the blow lands.

## Risks / Trade-offs

- [A resumed fight forgets the sides] → the default side; the next fall sets it again. Acceptable for a cosmetic.
- [Rotated text on a canvas is blurrier at odd sizes] → rotating by exactly 90° about a pixel-aligned centre keeps
  it crisp; the animation's in-between frames may blur, which is fine while moving.
- [Old clients] → `lying` is a new field an old client ignores; `living` entries get a third element an old client
  ignores (it reads the first two).

## Migration Plan

None: a display field; the bundle is rebuilt and committed.

## Open Questions

None. The implementer decides the remaining details (the exact easing, where the side map lives in the presenter)
and records them in the tasks.
