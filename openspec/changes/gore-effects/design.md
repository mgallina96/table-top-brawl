## Context

The fight's ground marks are records in `FightState.marks`, made by `marks.stain()` after every `act` and `upkeep`
from the turn's events. Today the kinds are `drip`, `blood`, `spray`, `pool`, `scorch` and `singe`. The rules never
read them; they replay with the fight.

The web client draws them as mosaic shapes (`web/client/src/ground.ts`), on the GPU where it can (gpu-mosaic) and on
the canvas otherwise. `layers.ground_layers()` sends them as positional tuples:

    (x, y, kind, seed, dx, dy, ox, oy, fresh, blood)

A fresh mark (one made by the change being shown) animates in. The web map already plays other things the same way:

- a turn's motion arrives as frames (`build_animation()`): moves step a cell per 50 ms, and a hit flashes the target's
  cell;
- a fiery area's flames arrive with the motion (`marks.fire_areas()`);
- liquids, standing flames, fog and the light are client layers fed by `kit.Map` fields.

The Textual map draws each cell's newest mark of the kinds it knows (`MARK_SHARES`) as a tint and a glyph.

The look of every effect was settled in a prototype, `prototype/gore-preview.html`: a standalone page that mimics the
map's mosaic and its real timings. Its `Scene` class is a sketch, not code to port, but its shapes, sizes and timings
are the agreed look. The user's rules from the review: the camera stays a fixed view from above; nothing changes the
whole picture or follows a fighter's state; motion is short and cell-local; what lasts is a floor mark; everything
fits any creature; nothing clutters a crowded map.

## Goals / Non-Goals

**Goals:**

- One flag, `gore` in `data/settings.json`. Off means exactly today's look.
- Lasting effects are marks, made whatever the flag, so a fight replays the same with the flag on or off.
- Brief effects are client animations of fresh marks or of a motion's bursts, never server timers.
- The agreed 17 effects, drawn through the existing mark pipeline (shapes, mosaic, GPU or canvas), so they get the
  lighting, fog, liquids and zoom for free.

**Non-Goals:**

- The Textual map: it draws none of the new kinds and ignores the flag.
- Any rule change: no mark, material or flag is ever read by the rules or the AI.
- Camera effects (shake, desaturation, vignettes), the HP bar drain, the chalk outline, pools joining, glints: all
  dropped in review.
- A per-setting `gore` override, which nobody asked for: the flag is a viewer preference in the global file.
- Blood carried across turns (a fighter staying bloody): tracks are limited to the move that stepped in the pool.

## Decisions

### D1. The flag is read by the server and sent with the map

`settings.gore(data)` reads `"gore"` from the data root's `settings.json`; anything but `true` means off. It reads the
file the same way `default_id()` does.

`layers.ground_layers()` puts it in the map's fields as `gore`, and `kit.Map` and `tree.py` carry it to the client.
The client draws every new effect only when the field is true. With it false, or missing (an old server), the client
draws today's shapes for today's kinds and nothing for the new ones.

*Alternative:* a client-side preference (local storage, a URL flag). Rejected because the user asked for it in
`settings.json`, and the replay viewer and every tab should agree.

### D2. Marks are made whatever the flag

`marks.stain()` makes the new kinds and fields always. The flag only filters the drawing. Flipping the flag never
changes `fight.state`, and an old fight replayed with the flag on shows its gore.

*Alternative:* make them only with the flag on. Rejected: a fight's state would depend on a viewer preference.

### D3. New mark kinds and fields

| kind | made by | at | extra fields |
|---|---|---|---|
| `lumps` | `Died` whose killing `Damaged` (cause `hit`) went at least `LUMP_SHARE` (0.25) of `max_hp` and `LUMP_MIN` (2) HP past zero | `died_at` | `dir` (away from the attacker, as the spray's), `over` (overkill ÷ max_hp, 2 decimals) |
| `smear` | `Dragged`; and each cell of a `Moved.path` walked by someone prone in `before` | the new cell | `dir` (the step) |
| `track` | the cells of a `Moved.path` after a cell holding a `pool`, at most `TRACK_CELLS` (4) | each such cell | `dir`, `left` (4 to 1: how much blood is left on the feet) |
| `splash` | a `Moved.path` entering a cell holding a `pool` | that cell | `dir` |
| `splat` | `Fell` with `damage` over 0 | `to` | none |
| `debris` | `ObjectBroke` | the aimed cell for an area throw, the target's cell for a throw or a hit, else the actor's | `tone` (the object's `debris` colour, if any) |
| `charred` | `Died` of someone `burning` in `before` | `died_at` (beside the `pool`, which is still made) | none |
| `smudge` | `SubmissionProgress` or `HoldSqueezed` on someone bleeding in `before` | the held fighter's cell | `dir` (one of eight, picked by the seed) |

Existing kinds gain fields:

- **`spray`:**
  - `cut`: `"slash"` when the hit's largest physical part (`Damaged.parts`) is `slashing`, or `"stab"` when it is
    `piercing` and the hit is a crit;
  - `over`: the overkill share, on the killing hit.
- **`drip`, `blood`, `spray`, `pool` and every new blood kind:** `gore`, the fighter's material, when it isn't
  `blood`.

The overkill is `amount − hp_before`, with `hp_before` read from `before`. The seed rule is unchanged.

Same kind on a cell: a new mark still replaces the old, except `smudge`, which keeps the cell's last `SMUDGES_MAX` (3)
so a long struggle pushes the blood several ways. `MARKS_MAX` still caps the whole list.

*Why the engine:* each effect needs a turn's events and the state before it. The client only sees cells and frames, so
it can't tell a drag from a walk, a stab from a punch, or an overkill.

### D4. The wire: one extra element

The ground tuple gains an 11th element, a JSON object of the mark's extra fields: `cut`, `over`, `gore`, `left`,
`tone`, plus `dir` for the kinds that didn't carry it. It is `{}` when there are none. An old client ignores it; an
old server's ten-element tuple reads as `{}`.

`dx, dy` keep carrying `dir` for `drip` and `spray`, and now also for `smear`, `track`, `splash`, `lumps` and
`smudge`.

*Alternative:* more positional elements. Rejected because most marks would carry many empty slots, and every new
field would shift the format again.

### D5. Brief effects: fresh marks, and bursts with the motion

- **From marks:** what animates from a mark plays when the mark arrives fresh (protocol `fresh` = 1), as sprays and
  pools grow today:
  - lumps fly out and land;
  - the fountain's three spurts arc and land;
  - cast-off swooshes sweep in;
  - splash drops flick out;
  - a smudge pushes out;
  - the fall splat spreads.

  A mark that isn't fresh is drawn settled.
- **Bursts:** effects with no lasting mark come as bursts. `marks.bursts(before, outcome)` returns
  `Burst(kind, cell, dir, phase)`:
  - `crack` for `SubmissionProgress` and `HoldSqueezed`, at the held fighter's cell, phase `act`;
  - `dust` for `Knockdown` (the fighter's cell, phase `act`), for `Fell`/`Landed` (`to`, phase `end`), for a
    `Pushed` with `blocked` over 0, and for a `Slid` whose next cell blocks (the end cell, towards the blocker, phase
    `end`).

  The presenter sends them with the motion as it sends fire areas, only when the flag is on. The client starts `act`
  bursts with the first `act` frame and `end` bursts with the motion's last frame. A key that cuts the motion short
  drops them, as for flames.

### D6. How each effect is drawn (client, flag on)

All sizes and timings come from the prototype.

- **lumps:** count `clamp(round(3 + 5·k + u·1.5), 2, 10)`, where `k = clamp01((over − 0.25) / 0.75)` and `u` is a
  seeded value in [−1, 1]. Each lump is a clot (a dark lobe, a paler core, a little blood) or a splat (a skid along
  the throw, spikes, a ragged chunk), one or the other at random from the seed. Lumps are thrown away from the blow,
  0.3 to 1 cell. With `gore` `bone`, lumps are bone chips; with `oil`, bolts; with `ash`, crumbs.
- **cast-off (`spray` with `cut: slash`):** in the place of the cone, two short swooshes of separate drops. They start
  at the target and bend to one side, the side picked by the seed; the drops shrink, with gaps. They sweep in over
  0.2 s.
- **fountain (`spray` with `cut: stab`):** a small splat, then three spurts 0.17 s apart. Their drops arc up and land
  0.35 to 0.7 cells ahead, in a narrow band.
- **overkill spray (`spray` with `over`):** drop count and reach × `1 + min(1.6, 2.5·over)`. This is the prototype's
  scaling, to be tuned in play.
- **wall edge:** a spray drop whose path crosses a raised cell stops at its edge, drawn wider along the edge. Today it
  is cut off.
- **smear, track, splash, splat, debris, charred, smudge:** the prototype's shapes:
  - streaky strokes for a smear;
  - two to four blots for a track, fading with `left`;
  - a ring of drops outside the pool for a splash;
  - a disc with ten spikes for a splat;
  - matte grey-green bits (or `tone`) for debris;
  - a black-brown patch for charred, which hides the cell's `pool`, with embers dying for 2 s when fresh;
  - streaks and a bulge pushing the cell's `pool` and `blood` outward along `dir` for a smudge.
- **bloodied label:** a living fighter's entry carries their HP share. Below 0.5, the client stains the label's
  glyphs (`source-atop`) with blotches and runs, more as the share falls. Nothing moves.
- **heat and cold:** a blood mark within one cell (Chebyshev) of a flame cell dries six times faster, toward
  `#240e0a`. One on a cold cell dries ten times slower.
- **water:** blood that lands on water keeps today's dissolve treatment. A `pool` on a cell 8-adjacent to a water
  cell becomes a source: every 0.9 s it adds a cloud under the surface where its shape meets the water, and each
  cloud drifts off and fades in about 5 s. It never stops while the pool is there.
- **materials:** `ichor` draws in `#4f8a22` unless the sheet sets `blood`, and its clots are green. `oil` uses the
  sheet's colour, with bolts. `bone` has no liquid: its spray, pool and lumps are chips. `ash` draws a grey heap and
  grey drops.

*Why so prescriptive:* the user tuned these by eye. The implementer should match the prototype, not reinvent it.

### D7. The cold cells

A tile may set `"cold": true`. `layers.cold_cells()` sends the window's cold cells, plus one ring round it, as
`liquid_cells()` does. No shipped tile is cold yet; `heatcold` only needs the field.

## Risks / Trade-offs

- **[Draw cost]** More shapes per cell, and water sources that keep adding clouds. → Clouds are capped per source (at
  most 6 alive). New shapes go through the same cluster cache as today's (only fresh or changed clusters re-raster).
  The bursts are short.
- **[GPU path]** The GPU mosaic rasters the same field as the canvas path, so new shapes need no shader work. The
  `compareMosaics()` check covers them once a test map holds the new kinds.
- **[Marks cap]** More kinds fill the 400-mark cap sooner on long fights, and the oldest go first. → Accepted, as
  today.
- **[Overkill threshold for small creatures]** A 4 HP rat needs only 1 HP past zero for 25%. → `LUMP_MIN` of 2 HP.
- **[Material on old fights]** A mark made before this change has no `gore`, so it draws as blood. → Accepted.

## Migration Plan

Nothing to migrate. Old fights load: a mark without the new fields draws as today. A missing `gore` key reads as off.
Ship `"gore": true` in `data/settings.json`; setting it false brings back today's look.

## Open Questions

None. The prototype review settled every look.

## What changed in practice

- **Overkill is measured past the death line, not past zero.** The engine kills below `-max_hp / 2` (`R.dead()`), so
  "amount − hp_before" would make every one-hit kill from standing a crushing one (half of max HP or more) and the
  scenarios' numbers (3 HP left, hit for 9) wouldn't even kill. The overkill is the HP the killing hit goes past the
  line: `(-max_hp / 2) - (hp_before - amount)`. `LUMP_SHARE` and `LUMP_MIN` apply to that. The tests keep the
  scenarios' names and outcomes with numbers that kill: "Crushed" is 3 HP hit for 19 (6 past the line, `over` 0.3),
  "Only just dead" 3 HP hit for 14 (1 past it).
- **A drag's smear is on the dragged fighter's cells.** `Dragged.to` is the dragger's end cell; the defender follows
  into the cells the dragger left. The smear goes on each cell the defender was pulled onto (the dragger's start and
  path but its last, read from the dragger's `Moved`), with `dir` the step; that is the scenario's 5,2.
- **Crawling has no rule yet.** The rules refuse a prone fighter's free move, so the `smear` of a prone `Moved` is
  written for when a crawl exists; its test gives `stain()` the move a crawl would make.
- **Tracks and splashes are for walkers on their feet.** A prone walker smears instead (the prototype's split).
- **Clouds by the water are drawn in the marks' slice.** Like today's dissolve treatments, over the water's loop,
  mixed toward the water's colour and kept on its cells, not under the ripples (the map has no layer under them). A
  fresh pool starts feeding them 1.6 s after it lands (`POOL_FEEDS_MS`, the prototype's); one there at the first draw
  feeds at once. Each source's clouds come from the clock alone (`gore.cloudsAt()`).
- **A slash's or stab's target is found on the client.** The spray lies behind the target unless that cell is raised;
  the client knows the raised cells, so the cast-off and the fountain start from the cell before the spray (or the
  spray's own cell when the one ahead is raised).
- **Debris is a layer of its own** (`grit`: no liquid treatment, no drying); the char is soot (its embers are its
  over-shape, glowing for `EMBERS_S`).
- **A slow-drying blood mark stays young** until it has dried (its own `settle`), so the ice keeps it bright for its
  whole drying time instead of being cached at 7.5 s.
- **Shipped materials:** `oil` on the machines and on the traps (constructs that already bled oil-blue). No shipped
  creature is a skeleton, a shade or an insect, so none is `bone`, `ash` or `ichor` yet.
- **Editors:** sheets and creature templates get a `gore` choice and objects a `debris` text field; the tileset
  editor has no `cold` field (a tile's `cold` is set in the file).
- **The Textual map needed no change:** `map_text()` already keeps each cell's newest mark of the kinds it draws
  (`MARK_SHARES`), so a gore mark never hides an older one.
- **Existing tests that moved with the wire:** "The fields" expects the 11th element (`{}`); the lying labels' tests
  match `living` entries by their first three elements; "A pan is no change" puts its pools off the back-off's way
  (walking through a pool now leaves marks); "Marks are kept" kills only just past the line (a crushing kill now adds
  lumps after the pool).
