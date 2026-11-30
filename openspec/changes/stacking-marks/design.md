## Context

`marks.stain()` adds a turn's marks to `FightState.marks` through `merged()`. That drops a same-kind mark on the
cell, keeps a cell's newest three smudges and cuts the list to `MARKS_MAX` (400). The cap's only reason (the
ground-marks design's risks) was `fight.state` growing. The list's real costs are:

- **Engine:** small. A turn's `merged()` is O(n). Undo history shares the mark dicts, and only the tuples are new.
  `fight.state` is rewritten whole on each change, at about 100 bytes a mark.
- **Wire:** `web/tree.py`'s `diff()` sends a changed `ground` field whole, so every change resends every mark in the
  window. Each entry's `fresh` flag (`layers.fresh_flags()`) flips back to 0 on the next change, so even an unchanged
  mark's entry changes.
- **Client:** `Ground.update()` rebuilds its shapes from the whole list. `compose()` blits every settled cluster
  (cached) and rasters the young ones. Its key memory is sized for the cap (`SEEN_MAX` 4096, "the state keeps 400").

The round is already kept: the fight screen's `start_round()` increments `sc.round`, and `sc.to_json()` (with
`round`) goes into `state.scenario` at every `turn` entry, scenario or not. The replay viewer reads the same state.

## Goals / Non-Goals

**Goals:**
- Marks never removed and never replaced: same-kind marks stack.
- A turn's cost on the wire and in the client depends on its new marks, not on the fight's length.
- Blood shades from fresh red to brown-black over 12 rounds, deterministically (a reload or a replay shows the same).

**Non-Goals:**
- The Textual map: it keeps drawing a cell's newest mark.
- Ageing scorch, singe, debris or non-blood materials (`ichor`, `oil`, `bone`, `ash`). They keep today's look.
- Shrinking `fight.state` (compaction, a binary form). Measured as fine at several thousand marks; revisit if not.
- Making the TUI or a session without `layers` cheaper: they draw the newest mark per cell and are unaffected.

## Decisions

**1. Append only, in the engine.** `merged(marks, new)` becomes `tuple(marks) + tuple(new)`. `MARKS_MAX` and
`SMUDGES_MAX` are deleted, and every docstring that leans on them is fixed (`layers.fresh_flags()`, `SEEN_MAX`'s
comment). The rules never read marks, so the AI and the rules are untouched. *Alternative:* folding stacked marks
into one record per cell and kind with a list of seeds. That would bound storage by the map's area, but it makes
every update a rewrite in the middle of the list, which is exactly what defeats the append op. Rejected.

**2. Stacked copies get their own seed.** `seed_of(no, cell, kind)` stays the hash of `"{no}:{x}:{y}:{kind}"` for the
first mark of a kind on a cell in a turn. The k-th further one (k ≥ 1) in the same `stain()` call hashes
`"{no}:{x}:{y}:{kind}:{k}"`. This happens, for example, with a flurry's two sprays or two smears from one drag
path. Without it, two copies would draw the same shape on top of each other, and the client's `kind:seed` key would
collide. Marks from different turns already differ by `no`.

**3. The round stamp.** `_Marks` reads `r = after.scenario["round"]` when `after.scenario` is a dict holding an int
≥ 1, else 0, and every mark it adds carries `"round": r`. `record()` and `from_record()` keep it. A recorded mark
without one (an older fight) reads as round 0. A fight with no turns (`fights-resolve`) stamps 0, and its marks all
show the round-0 age relative to the round shown (see 5).

**4. Entries immutable on the wire.** A `layers` ground entry becomes `[col, row, kind, seed, dx, dy, ocol, orow,
round, blood, gore]`: the 9th element is the mark's round in the place of `fresh`. The `Map` node gains `round` (the
state's round, as in 3) and `fresh_from` (the index in `ground` of the first entry the change shown made; `len(ground)`
when none). The marks made by the change shown are the state's marks past `len(marks_before)` (`Session.marks_before()`,
the replay viewer's previous step), which is exact now that the list only grows. `fresh_from` is the count of window
entries coming from the marks before them. A pan is no change, so `fresh_from` is `len(ground)`. An undo shortens the
list; the server then sends a `set` (see 5), with `fresh_from` at `len(ground)`.

**5. The `ground` op.** In `tree._diff()`, for a `Map` whose `ground` changed: if the old `ground` is a prefix of the
new one (compared as lists; old entries are immutable, so this holds exactly when the window and level are the same
and only marks were added), it emits `{"op": "ground", "s", "id", "add": new[len(old):]}`. `ground` leaves the
`set`, and `round` and `fresh_from` stay in it. Anything else (a pan, a level change, an undo) keeps today's `set`.
The log op (`log_op()`) is the model. `hold_ground()` holds the op back with the field: while a motion plays, the
client's kept `ground` stays, and the end-of-motion patch carries the op (or the `set`) against what the client holds.
The client applies the op by appending to its node's `ground`. The prefix check is O(window marks) per change on the
server, which is cheap next to building the entries.

**6. Ageing.** In the client, `age = clamp(node.round − mark.round, 0, AGE_ROUNDS)` with `AGE_ROUNDS = 12`. A mark
with round 0 on a node whose round is 0 has age 0. A mark with round 0 on a node with round ≥ 1 is an older fight's,
and gets the full age. A blood-layer mark of material `blood` (no `gore` field, or `gore: blood`) is drawn in its
settled colour (today's dried `rgb(78,8,12)`, or its own `blood` colour dried as today, or the heat's char) mixed
toward `AGED = rgb(42,24,16)` by `age ÷ AGE_ROUNDS`. The ageing applies only once the mark has finished arriving: the
7 s wall-clock drying still runs from fresh to the age-0 shade. A mark of another material, a scorch, a singe and
debris are not aged. The ageing applies with the gore flag on or off: it is a property of blood, not gore.
*Alternative:* the server sending each mark's age. Rejected: every entry would change every round, which defeats 4
and 5.

**7. The baked floor.** `Ground` keeps a `floor` canvas per node: every settled mark (past its settle time, `SETTLE`)
drawn in list order at its age's shade, cut by the raised and liquid cells as today. It is rebuilt when the node's
round, place (pan or zoom), level, gore flag or liquid cells change, and when a mark settles that has a younger
settled mark above it. In that last case, a settling mark is appended to the floor only when every mark after it in
the list is still young; otherwise a rebuild is queued. Between rebuilds, `compose()` draws the floor once, then the
young marks over it. A round therefore costs one rebuild (O(window marks), once), and a turn's own marks cost what
they cost today. The per-cluster character cache (`CACHE_MAX`) stays for the young marks and the rebuild. Because an
older mark can now sit under a newer one of another kind on the same cell, the floor draws in list order: newest on
top, as today. `SEEN_MAX` (the key memory) drops its 400 assumption. It keeps every key currently in the window and
evicts the oldest of the rest, as now.

**8. The TUI.** `map_text()` already draws the newest mark of a cell. A stack changes nothing for it. The spec's
"newest on top" scenario stays.

## Risks / Trade-offs

- [A very long fight makes `fight.state` big; it is rewritten on every change] → At about 100 bytes a mark, 5000
  marks is 0.5 MB. The bench row (`tests/bench_ui.py`) measures a 3000-mark fight's change. Compaction is a later
  change if it shows.
- [Undo history holds a tuple per entry] → It shares the dicts. It costs O(n) pointers per entry, a few MB at worst.
- [A round's floor rebuild on a map packed with marks] → It happens once per round and only for the window's marks.
  The bench row covers it.
- [Stacks make busy cells darker and denser than before] → Intended: a cell where someone bled for ten turns
  should look it. The tileset's `marks.opacity` still bounds a single layer.
- [Old fights' marks have no round] → They read as round 0 and show fully aged in a fight that has rounds, which is
  right for marks of unknown age.
- [Clients of an older bundle] → The bundle is committed with the server, so the server and client change together.

## What changed in practice

- **The ageing follows the drying.** Design 6 says the ageing applies once the mark has arrived. The ink mixes the
  dried colour toward `AGED` by `age ÷ AGE_ROUNDS` times how far the 7 s drying has gone, so a mark still drying when
  a new round starts darkens smoothly instead of jumping at 7.5 s. At both ends it is the spec's colour: the fresh
  `rgb(150,14,22)`, then the age-0 `rgb(78,8,12)`, then the aged shade.
- **Materials age by their `gore` field, flag on or off.** A mark whose `gore` is another material (oil, ichor, ash,
  bone) never ages, even with the gore flag off, where it is drawn as plain blood. The spec says only blood ages, and
  the material is the mark's whatever the flag. A `smudge` ages by its own round.
- **The floor is also rebuilt when a settling shape meets one it holds.** Design 7 appends a settling mark to the
  floor when every mark after it is young. Appending clusters the new shape on its own, but a rebuild from nothing (a
  pan, a round) clusters overlapping shapes together, and that cluster's characters were never cached. A pan right
  after a drop settled then rastered the whole floor again (`ground.test.ts`'s "a pan keeps the rest" caught it). So a
  settling shape whose box (cells grown by `REACH`) meets a floor shape's rebuilds the floor from the cluster caches,
  which costs blits plus the one new cluster's raster, as before this change. A shape away from the others is still
  appended. "The head" is the list's longest all-settled prefix: young marks are normally at the end.
- **The floor is two canvases and is laid with `copy`.** Under- and over-shapes are baked apart, because the over-image
  is added (`lighter`). A plain `drawImage` of the floor onto the cleared image changed faint pixels' colour by
  rounding. The GPU path needs nothing of its own: the floor is drawn from the clusters' images, which the GPU path
  already makes, so it is a 2D canvas either way.
- **`round` and `fresh_from` are held back with `ground` during a motion** (`HELD_LAYERS`), so they land in the same
  patch as the marks they describe. A held `ground` op is dropped from the patch like the field's `set`. The
  end-of-motion patch is diffed against the `ground` the client holds, so it is an op when that is a prefix.
- **`Ground.update(ground, style, now, freshFrom = 0, round = 0)`.** A missing `freshFrom` means every entry may
  arrive (the client tests' marks). The Map component passes the node's `fresh_from`, or the length of `ground` when
  the field is missing.
- **The bench row is server-side.** `tests/bench_ui.py --marks` times a mark added and a new round on a 3000-mark fight
  (patch build, and its bytes: about 140 B for a mark, against the whole window's `ground` before). The client's
  compose is covered by `web/client/test/stacking.test.ts`: one rebuild a round, and a turn's mark composing without
  one. It isn't timed in Chromium.
- **Pre-existing failures, not from this change.** `test_the_same_characters_as_the_canvas` expected 4 comparisons,
  but `compareMosaics()` has made 6 since gore-effects: it now expects 6. The vitest "A skeleton's death" fails on main
  as well, in this environment (a pixel's colour, @napi-rs/canvas): left as it is.
