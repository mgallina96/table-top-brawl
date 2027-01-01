## Context

`fall()` in `resolve.py` emits `Fell` (from, to, levels) and may land the fighter beside the cell below. `_fall()` in `draw.py` makes one frame of 0.15 s
of it, and `cardAt()` slides the card down. `falls.recorded()` sees only the states before and after, so it doesn't know of the
fall. The client gets `falls` in the `play`'s `rest`, applied in a last frame of 0 ms, and only then starts the ragdoll.

The fall's solver (`ragdoll.ts`) works in the card's plane, and every old death must keep its pose.

## Goals / Non-Goals

**Goals:** limp from the edge to the floor; the end on the rules' cell; the same pose on a reload, a replay and another screen; every fall with no drop unchanged to the bit.

**Non-Goals:** the grab mode (`drag.ts`, `hand.ts` and `Room` aren't touched); bodies that slide off an edge by themselves; a body that catches on a slab; the tactical view's frames.

## Decisions

- **The fall's solver with a time in the air, not the drag's.** *Instead of* `Rag` in free space: it starts only from a body at rest, and would land where its weight takes it, while
  the rules already chose the cell. The solver works the pose, the scene the height and the way across, both from the entry.
- **`drop` is `[columns, rows, levels]`, relative to the landing.** The engine's levels are bands of one grid and each map node has its own rows; an offset means the same in both. Rows are
  taken within a level (`y` modulo the band).
- **Recorded from the `Fell` event,** passed by `stained()` as the overkills are. Comparing levels before and after would take a stair for a fall. Only the turn's last `Fell` of that fighter counts, and only if its `to` is the
  cell they end on: one moved on afterwards lies as today.
- **Who lies at the turn's end decides, not `Fell.prone`:** the landing's own effects and the blow's damage come after the check.
- **The side and the push from the edge cell.** `push_of()` on the landing cell compares rows of two bands.
- **Eighth in the entry, the seventh null.** An entry without a drop stays as it is, so old bodies keep their identity (the clock's and the grab's `cause`) and their pose.
- **`after` takes `stood` and `drop`.** A body killed where a drop left it starts from that first fall at rest, which must be worked out with its air. The wire says `stood` true for every `after` today; a drop can start from lying.
- **The client starts the body at the drop's frame.** `play()` gets `rest` beside the frames, so it knows from the start who will lie: for a key whose coming entry has a `drop`, the motion's step between levels isn't a card's slide but the start of the fall
  on `FallClock`, and the body is built from that entry. When `rest` and the closing patch set the same entry the clock keeps its start. *Instead of* holding the card at the edge until the last frame: an actor's walk after the
  shove would leave it hanging. *Instead of* sending the ops earlier: they lay every body of the turn.
- **A motion cut short** (a key, a press) puts the body at rest or lets it go on exactly as a knockdown's does today; no new rule.
- **0.4 s a level** is a storey (1.6 cells) under the drag's approved gravity (1300 units a second squared), so the two changes will look alike. The time goes with the square root of the levels.
- **Across only in the last level,** or a body that lands beside the hole would go through the floor beside it.
- **The blood's clock starts at the landing:** `bleeding.ts` draws on the landing's floor.
- **The map's flash on the landing cell stays in its frame;** the falling body isn't tinted by it.

## Risks / Trade-offs

- [The look isn't tried yet: earlier falls were tuned with the user on a prototype] → the air's numbers stand together at the top of `ragdoll.ts`, the first task is a page to see them on, and the PR has pictures. The user judges the feel; the specs fix only what can be measured.
- [An arm may cross the slab's edge on the way down, a cell being narrower than a body] → accepted, as the card does today; the limbs are kept near the trunk in the air.
- [Landing beside a counter, the body crosses its corner] → accepted for the moment it lasts; at rest the `room` holds.
- [The air changes an old pose] → with no drop no step and no chance is added; the drop's chances come from a generator of their own. The pinned poses in the tests check it.
- [A tall drop outlasts the wait] → four levels are 0.8 s in the air and 2.2 s at most on the floor, under the 5 s the turn waits.

## What changed in practice

- **The air's numbers** are `AIR_S` and `DROP` at the top of `ragdoll.ts`. Tried on `prototype/` (`sh build.sh` makes `.scratch/drops/page.html`, with each number in a field): a lying body turned on
  by half a circle after it landed, so the floor now stops most of its turning (`settle`); the parts a kill took off hung in the air at the landing, so their throw upward is dropped there.
- **A face-down body starts in its own stance.** The turn over shows the body mirrored over its trunk's line from the first moment, which is a jump (up to a fifth of the figure's height on the
  shipped portraits) for a stance that isn't straight. Falls with a drop start turned the other way, so there is none. Falls with no drop still have it: their poses were to stay.
- **Kept off walls while it turns over.** Turned far in the air, a face-down body reached half a cell into a wall for a tenth of a second; `way()` now shifts one with a drop, only.
- **A lying body falls flat.** Its card stays level on the way down, limbs bent in its plane: trailing upward isn't something the plane can show.
- **Pushed over while lying limp,** a body starts its new fall from the card's straight lying pose, not from the one it lay in: the entry alone decides the pose, and it has no `after`.
- **The landing cell's flash** comes with its frame, so it shows before the body lands; when that is the turn's last frame it stays until the body is at rest: the last frame is held through the wait.
