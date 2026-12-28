## Context

`scene.ts`'s `collapse()` places a falling card at minus its body's middle times its tip: the solver throws the body
(a heavy blow from standing: 1.02 cells aside at the median, 1.15 at the 95th percentile) and the card pulls it back.
`falls_of()` sends no push for one who died standing, though `fell.push` holds it.

The prototype's `patch.py.txt` lists each change to the shipped `ragdoll.ts` as a replacement; `check.ts.txt` is its check.

## Decisions

- **The foot is planted, not the middle.** The card tips about the foot, `FOOT_AHEAD` south of the cell's middle, and nothing else
  moves it but the carry below. *Instead of* a smaller slide: any of it still pulls against the blow.
- **The way is split.** The sideways share, `max(0.5, |x| / length)`, throws the body in the card's plane, as today; the
  share over the rows carries the whole body (52 units a second to the north, 92 to the south, times the force), dragged like
  the rest. The floor of 0.5 is there because a body struck straight up the map otherwise ends crouched. South is faster since the tip already moves a body north.
- **The picture tips away from the viewer, always.** Struck from above, the feet are swept toward the viewer while the head
  goes back: seen and accepted.
- **`room` is recorded at the death, not worked out by the screen.** Walls can be destroyed later, and the same death must keep
  giving the same body. Four numbers, west, north, east, south: the cells free before the first one that `R.blocking()`
  says is solid, at most 3 (a body reaches under 2 cells, a piece that came off under 3).
- **Open air and the map's edge count as solid.** `R.blocking()` says so already; a body lying over a hole would float.
- **Straight lines only.** The room is looked up along the row and the column: a corner of a wall met diagonally can be
  overlapped. The prototype only tried walls right beside the cell; walls 2 and 3 cells away are new here.
- **Held in the solver, not after it.** West and east hold the points each round, never tighter than the figure stood to
  begin with; south stops the carry; to the north the body slides down the wall, its feet going out. More solver rounds instead of the slide stretched the bones and were slow.
- **Older saves:** a `fell` with no `room` has 3 on every side. Its bodies lie elsewhere than before: accepted.

## Risks / Trade-offs

- [A body lies on a neighbour's cell, under another fighter, and a click there on its ink picks its own cell] → living
  cards are drawn and clicked first; if it annoys in play, a click on a body could go to the cell under the mouse.
- [Some bodies struck from above or below rest on bent knees] → seen in the approved prototype.

## What changed in practice

- **North and south hold one killed lying too.** The prototype held only the west and the east of a lying body; its
  points are now held on all four sides, each no nearer than it was before the blow.
- **Shut to the north and to the south**, a standing body can't slide out: it slides as far as the south lets it, then
  its points are pressed under the north side too. Its bones keep their length in a corridor; they give up to 12% in a
  dead end or a cell shut on every side. The sides a blow throws to, alone, never stretch it.
- **The garments' points are held as well**: a hem went a quarter of a cell into the wall.
- **"Away from the blow" from standing** is tested with pushes that have a column in them. With one straight up or down
  the map a heavy blow always sends the head to the side; a light one (0.6 x 0.5 of a blow) may not in about 1 in 13,
  but nobody dies standing of a light blow (`docs/dev/engine.md`).
- **A body lies 0.002 of a cell lower than a living lying card**: the two can now overlap, in the same plane.
- **A big creature's `room`** is counted from its `died_at` cell, and the client takes a cell to be a person's: a body in parts
  larger than one cell could reach into a wall. No portrait with parts belongs to one today.
