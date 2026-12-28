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
