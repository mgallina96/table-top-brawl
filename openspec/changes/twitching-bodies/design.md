## Context

`ragdoll.ts` works a fall out from the wire's entry in fixed steps, and its end poses are approved and pinned by tests. `Body`
(`bodies.ts`) draws a pose, and once `still` never again; `scene.ts` renders only while something moves. The prototype runs the movements on top of a
fall at rest, on the game's own `Fall` and `drawn()`: `prototype/twitch.ts.txt` (the movements), `prototype/spine.ts.txt` (the
bent pose and its nets), `prototype/check.ts.txt` (the measures), `prototype/main.ts.txt` (the page).

## Goals / Non-Goals

**Goals:** the prototype's look with the approved numbers; every fall ends as before under the movements; an idle map stays cheap.
**Non-Goals:** a spine in the fall's or the drag's solver; the living's drift kept over a reload.

## The approved numbers

| Name in the prototype | Value | What |
|---|---|---|
| `most` | 34 | an unconscious one's bend at 100% damage, degrees |
| `least` | 5 | a living one's bend at no damage |
| `every` | 3 | seconds between twitches, the mean |
| `stir`, `stirEvery` | 26, 3.5 | the same two for one awake |
| `throesMost`, `throes` | 45, 5 | a dead one's bend at the start, and seconds they go on, at 100% damage |
| `keep` | 100 | how much of a movement stays, at the most, % |
| `torso`, `torsoBend` | 40, 90 | % of the movements that take the torso, its bend in % of a limb's |
| `curve` | 18 | the curve the fall leaves in the spine at 100% damage, degrees |
| `fps` | 12 | pictures a second of one moving body |

`size`, `low`, `mid` and `high` are the page's view alone. The other constants (the limbs' weights and shares, the times of a
jerk and a stir, the spine's nodes and limits, the shoulders') are those in the two files. Don't tune any without the user.

## Decisions

- **Damage and state go beside the entry, not in it.** `FallClock` and the fall's cache tell a fall by its entry: a state in it would
  drop a prone fighter again when they pass out. So the map node gets `twitches`, `{id: [state, share]}`, for the ids in
  `falls`; with an `after`, a third value: that fall's share, for the curve it left.
- **`share` is the damage that caused the state.** `fell` keeps it when they are thrown and when they die. One who lay awake and goes down
  for good on a later turn gets that turn's: the rest of `fell` stays, as a blow leaves it. A state no damage caused has 0. A save without it takes 0.1, 0.3 or 0.6 by its `force`.
- **States.** `dead`; `out` (`down` or `unconscious`); `awake` (any other who lies). One asleep and not out is `awake` with a share of 0: weak stirs. Reading `down` as out follows `falls.LIMP`.
- **A layer over the fall.** The movements are offsets of the joints from the fall's pose at rest, worked out by a `Mover` and applied by `bent()`. The solver isn't
  touched, so no pinned pose changes. Rejected: a spine in the solver (every approved fall would change).
- **One clock per body, forward only.** A movement starts from the last one's end, so the pose at a time is the sum of all before
  it: a function of the seed, the share and the time since rest. The dead's list is finite: a body first seen dead is drawn at its end at once. A living one first seen lying starts at 0 from the fall's pose.
- **A kill goes on from the drifted pose.** The `Mover` of the first fall hands its offsets over: the second fall is drawn with them held, clamped to the joints' limits,
  and its last twitches start from there. They live in the page, as what the hand moved does: after a reload the body lies as its falls and last twitches alone leave it. Rejected: easing them out in the jolt (the body
  would visibly go back to an old pose).
- **A change of state** (`awake` to `out`) keeps the offsets and changes the next movements only.
- **The torso is one piece on a net of its own.** The prototype cuts its picture in two slices of `NET` rows. Here a net carries its rows
  and columns (the torso's: 12 x 6), read by `triangles()` and `outOfNet()`, so the piece, its stains, rips and veiled rows stay whole.
  Its picture from behind is bent the same way where a body is drawn from behind.
- **Garments follow the thighs by difference**: a point moves as far as the place it hangs from (`hang()`, a skirt's `cover()`) does between the fall's pose and the bent one. Knees at the hem's width
  hold both thighs back together. `cover()` becomes public for it.
- **`still` keeps its meaning.** A body that twitches counts as at rest: `falls` in the canvas's dataset, `limp`, the turn's wait and the camera don't know of it. The scene asks each body whether a new
  picture is due; it renders for that alone.
- **Cost.** A redraw is 4 to 6 ms in a browser. At most one twitching body is redrawn in a display frame, the one longest due first; none on a level that isn't drawn, in the flat map or in a hidden page. Between movements nothing is
  drawn nor rendered.
- **Walls.** A movement whose furthest or last pose would take a joint past the room is halved until it fits, at most four times, else left out.
- **What came off.** A lost part, and what hung from it, never moves; a body cut in half has no spine and no arms to move.

## What changed in practice

- **Walls.** Whether a movement fits is asked for the whole pose, at every widest and last moment of the joints it moves, with the solver's own gap to a solid cell (3 units). Where the
  fall itself left a joint nearer, that is its bound.
- **What came off a drifted body** starts where the drift had it (`castOf()` in `spine.ts`) and keeps that offset, or it would jump by the drift at the blow. It has no movement
  of its own, as decided.
- **The offsets are the page's, not the scene's** (`Twitches` in `twitch.ts`, lent to each scene as the hand is): they go on over the tactical view too.
- **A body killed where it lay keeps the first fall's card place exactly** (`footOf()` in `scene.ts`): the solver's foot is a hair off the card's, over a unit at the hand-over.
- **A body drawn from behind needed nothing.** Only one the hand moved is, and `dragpicture.ts` draws that from its own points, which start from the pose as drawn.
- **A blow of more than the max HP** is sent as it is and counts as 100%.

## Risks / Trade-offs

- [The hand takes a curved trunk the drag's solver has as two stiff halves] → it starts from the joints as drawn, and the
  small settling of the first steps is accepted.
- [Blood from a raw end is worked out from the fall's pose] → a few units off a shifted shoulder; accepted.
- [Browser tests that wait for the scene to go idle with someone downed] → the test hook `data-twitches` counts pictures; those tests wait on `falls`, not on `renders`.
