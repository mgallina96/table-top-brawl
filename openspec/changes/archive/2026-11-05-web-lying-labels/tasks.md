## 1. Server: who lies, and to which side

- [x] 1.1 `layers.ground_layers()`: `lying` (`[col, row, key, side]`, the window and one cell round it) from the
      fighters prone (`R.has_cond(c, "prone")`), asleep, and the bodies `draw.bodies()` draws; `living` entries gain
      the fighter id as a third element; `kit.Map` and `web/tree.py` carry the field
- [x] 1.2 The side: the fight presenter (and the replay viewer) keeps `{fighter id: side}`, set when a state change
      makes a fighter lie (sign of their column minus the actor's; 1 for 0, no actor, or themselves), dropped when
      they stand; default 1
- [x] 1.3 Held back during a motion with `ground` (the motion's end patch brings it)
- [x] 1.4 Tests: "Knocked down to the left", "Dropping prone", "Still on their side after a crawl", "Asleep and dead",
      "Held back during a motion", "An old client" (tests/test_web_mapview.py, next to the ground-layer tests)

## 2. Client: a label on its side

- [x] 2.1 `web/client/src/lying.ts`: per key the angle on the client's clock (tip over / get up in `TIP_S` 0.3 s,
      ease-out with a small settle; no animation at the first draw or for a key coming back into the window), and
      whether anything still turns
- [x] 2.2 `grid.ts`: a lying cell's label bitmap drawn rotated about the cell's centre in the label pass; the map
      repaints every frame while a label turns (with `Ground.young()`); `protocol.ts` and `kit/Map.svelte` take
      `lying`
- [x] 2.3 Tests (web/client/test/lying.test.ts, on a real canvas as ground.test.ts): "Tipping over", "Getting up",
      "Already down"; a Chromium test: "A label on its side in a real browser"
- [x] 2.4 Rebuild and commit the bundle (`npm run build`)

## 3. Docs

- [x] 3.1 `docs/dev/web.md`: `lying` and the side rule next to the ground layers
- [x] 3.2 `docs/manual/map.md`: the browser paragraph (fighters on the ground lie on their side, tip over and get
      up); no screenshot recipe changes (the manual's pictures are the terminal's)

## Decisions made while implementing

- Where the side map lives: `Board.sides` (the fight screen) and `Replay.sides` (the replay viewer), worked out
  lazily by `layers.remember_sides()` whenever the map's layers are drawn. "The change shown" is the session's newest
  entry that isn't bookkeeping (`Session.last_change()`, which `marks_before()` now uses too): a fighter lying with
  no side who wasn't lying in the state before it falls away from its command's actor; with no such state in memory
  (a resumed fight) or no command (a status edit, an upkeep), the default side 1. The replay viewer clears its sides
  on a jump of more than one entry (`show()`), so stepping keeps them and a jump starts afresh, as the design says.
- A body under a living fighter (someone standing on the `died_at` cell) isn't in `lying`: the label drawn there is
  the living fighter's.
- The easing: an accelerating swing to OVERSHOOT (8 %) past the rest at PEAK (75 %) of TIP_S, then a settle back
  (`lying.tipShare()`), for tipping over and for getting up alike; ease-out would be past the rest already at
  0.15 s, where the spec wants it part way.
- `lying` is held back with `ground` (`HELD_LAYERS` in `host.py`); `living` isn't (it was never held, and a fighter
  standing up during a motion is only turned back when the held `lying` drops them).
- The client counts a key as "drawn standing" only when its `living` cell is inside the node's grid: `living` holds
  every fighter on the level's rows whatever their column, so without that a fighter who fell off-screen would tip
  over when the window panned onto them.
- The rotated label is clipped to its cell (a two-character label turned a quarter is about as wide as the cell; the
  clip keeps the in-between frames from leaving ink on the neighbours).
- "Still on their side after a crawl": the rules have no crawl, so the test moves the prone fighter with
  `Session.place()` (as a drag or a push would). "Dropping prone": `put_out` (stop, drop and roll), the self action
  that leaves its actor prone.
- The Chromium test reads the tripped fighter's cell, then has the server send the same cells with no `lying` (B
  getting up on the client) and checks the first reading is much nearer that upright drawing turned a quarter to the
  left than the upright drawing itself.
