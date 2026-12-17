## Context

Overkill is the HP past the death line (`R.dead()`: below `-max_hp / 2`) over max HP. `marks._damaged()` / `_died()`
work it out: the killing hit's, plus the same action's later blows on the body. It reaches the client as `over` on the
killing `spray` and on `lumps`; `share` is a hit's damage over max HP (recorded up to `MAX_SHARE` 4). The client then
caps: `sprayScale()` at 1 + 1.6 (over 0.64), `heavyScale()` at 3 (share 1.5), `lumpCount()` at k = 1 (over 1.0). A
cone's scale `big` = sprayScale × (1 + 0.5 × (heavy − 1)), so at most 5.2 today.

## Goals / Non-Goals

**Goals:** kills past today's caps look bigger; everything under them identical, flag on or off; a narrator that fits
the injuries to the overkill, finishers included.

**Non-Goals:** the pool (it has no cap today, so there is nothing to raise and it stays as it is), the bloodied labels,
the marks and their recorded values, `severity()`'s words in the summary, any rule.

## Decisions

1. **Higher caps, not none.** The two spray factors multiply and scale count and reach together: uncapped, a 130-damage
   hit on 20 max HP would throw blood some 170 cells. Raised caps: `sprayScale` adds at most 4 instead of 1.6 (over
   1.6), `heavyScale` at most 5 instead of 3 (share 2.75), lumps' `k` at most 19/3 instead of 1 (over 5: 33 to 36
   lumps). `big` is then at most 15. The slopes don't change, so each curve goes on from where today's stops.
2. **Reach flattens past today's maximum.** In `sprayDrops()` the count follows `big` (26 × 15 = 390 drops at most), the
   reach follows `big` up to 5.2 and 5.2 × ∛(big / 5.2) past it (at most about 7.4). `sprayReach()` (the box) is worked
   out from the reach's scale, not the count's, or the box is needlessly huge. Lumps past k = 1 land farther: the part
   of their distance past `LUMP_NEAR` times √k; a `lumps` shape then says its own `reach` so none is cut at its box.
3. **Identity under the caps is by construction:** the same expressions, the same random draws in the same order, only
   the clamp's bound changes. Each factor passes its own cap on its own: a spray whose `over` is past 0.64 may grow
   though its `share` isn't past 1.5.
4. **The flag travels beside `gore`,** as its own boolean, and is part of every cache key the gore flag is part of (a
   cluster's signature), so toggling it never shows a stale drawing. Read like `settings.gore()`: exactly `true`.
   `GoreScene` carries it; the scale functions take it (or the caps) as an argument, with today's as the default, so
   existing tests hold untouched.
5. **One place works out the overkill.** A pure function in `marks.py` over (state before, outcome) gives each victim's
   share and the killing hit's largest damage type, used by the narrator; it shares the arithmetic with the marks (the
   lumps' `over` and it can't disagree). The narrator has the state before each entry already (`outcomes()`).
6. **Not a field of `Finisher`.** `Choices.record()` writes finishers into the log with `asdict()` and `choices_of()`
   reads them back, so the overkill stays out of it: worked out with the request, every time, from the log.
7. **Words, not numbers.** The model gets a band, never a share. Bands: under 0.25 nothing is said; from 0.25 "far more
   than it took"; from 1.0 "torn open or broken apart"; from 2.5 "little is left whole". The kind of harm goes with it.
8. **A finisher always wins.** It is the player's or the setting's ask; the overkill only scales it. Above 1.0 the old
   rule "leaves them broken but still alive" still holds, for a short last moment, with the body already ruined to that
   degree. Without a finisher, from 1.0 up, the blow is the finishing act and gets a finisher's full paragraph.

## Risks / Trade-offs

- [390 drops and 36 lumps are slower to draw] → settled marks are baked; look at a crowd of such kills once in the
  browser. If it stutters, lower the raised caps (never today's).
- [The model overdoes ordinary kills] → under 0.25 it is told nothing new, and the prompt says the band is the measure.

## What changed in practice

- **The raised caps stayed as designed.** Twelve kills at the raised caps landing at once ran at a median of 60 frames
  a second on a laptop's integrated GPU, one frame in twenty over 40 ms while they landed (over 25 to 30 with the
  flag off) and the worst single frame at about 55 to 115 ms (about 35 with it off). Without a GPU (software rendering) the same crowd is slow with the flag off too
  (about 230 ms a frame, 340 with it on). One kill at a time shows no difference on the GPU.
- **`toEdge()` looks a cell up once,** when a drop's way enters it, and not at all on a map with no raised cell: the
  drops' long flights asked it thousands of times a frame. The point it gives is the same.
- **`sprayReach()` adds a little past a scale of 5.2:** a drop's streak grows with its distance, and the old formula
  would have cut the farthest one's tip.
- **The share is the mark's,** rounded to two decimals, so the bands and the lumps' `over` read the same figure.
- **A finisher is matched to its death by the victim's name,** all an older log's entry has: a fighter dies once in a
  window.
- **The harm is named as the events name it** ("slashing harm", "fire harm"), as the autopsy's list already did.
