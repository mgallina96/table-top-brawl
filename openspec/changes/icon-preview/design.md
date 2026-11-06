## Context

Icons are read by `fights.engine.icons` (`load()`, `baseline()`, an `(file, mtime)` cache, `IconError` with the file
and the element) and drawn only by the web client: the server sends a `kit.Map` with `figures`
(`[col, row, size, key, icon, colour]`), `icons` (the shapes) and `baselines`, and the footprint cells carry the
label's look (reverse for the actor, the underline for AI-played, flashes and markers, the bleeding background), so the
client's mosaic takes every label effect from the cells (`docs/dev/web.md`, "Figures", "The mosaic"). The web host
(`fights.web.host`) runs a presenter `Program` per tab with timers on the server's event loop; `fights-web --replay`
is the existing standalone program mode in `fights.web.server`.

## Goals / Non-Goals

**Goals:**
- See an icon exactly as a fight draws it, with no code path of its own for the drawing: the preview builds a real
  `FightState` and draws it with `map_text(floor_flag=True)` and `ground_layers()`.
- A saved SVG shows in the open tab within about a second, without a reload; a broken save says why and keeps the
  last good figure.
- Every look a label can have in a fight, at any footprint size and at several zooms at once.

**Non-Goals:**
- An SVG editor in the page (the user keeps their own editor).
- Saving anything: the preview never writes a sheet, an icon or a fight folder (its fight is in memory only).
- The terminal (the TUI draws labels, not icons).

## Decisions

- **A presenter program in `src/fights/web/iconlab.py`** (`IconLabProgram`, one presenter `IconLab`), like
  `replay.py`: it lives in `fights.web` because it exists only for the browser, and it may use the fight screen's
  presenter-side drawing (`fights.present.map`). The view: a controls column (fixed width, about 34 cells) and the
  preview column: the map pane on top, the zoom strip under it, the problems pane at the bottom.
- **The fight is a real state, rebuilt on every control change.** The chosen map (`--map`, else the setting's first
  map by name; a field to change it), one fighter: a sheet (`--fighter NAME`) or a creature template
  (`--creature ID`), placed with its footprint's top-left so the footprint sits in the middle of the map's free floor
  (the nearest cell to the middle where it fits; none: a problem "doesn't fit on <map>"). The size override sets the
  fighter's size the way a creature's size does (`R.foot()` reads it), so the footprint and the figure grow
  together. Building the state is the custom fight's own setup (`state.new_fight()` or what `fight` calls); no
  session, no folder.
- **The icon source.** The sheet's `icon` resolved with `icons.find()`, or a path (the field, or `--icon PATH`)
  that replaces it. With a path, the fighter's `icon` is set to a reserved name and the program feeds `icons` and
  `baselines` from `icons.parse_icon()` of that file (no copy into a setting). With no icon at all the problems pane
  says so and the map shows the label.
- **Watching: a timer, not a file-watcher dependency.** A `watch` timer every 0.25 s `stat()`s the icon file; a
  changed `(mtime_ns, size)` reparses it (bypassing nothing: `icons.load()`'s cache key changes with the mtime;
  for a path outside the settings, `parse_icon()` directly). A changed shape list or baseline redraws the view; the
  host's patch then carries only the map nodes' changed `icons`/`baselines`. Editors that save by rename (a new
  inode, a moment with no file) are fine: a missing file is "not saved yet", retried on the next tick, with the last
  good shapes kept. Rejected: `watchfiles` (a dependency and a thread for one file).
- **Problems.** An `IconError` (or a missing file) goes to the problems pane with the time, and the figure keeps the
  last good shapes; the map pane's subtitle says "stale" until a good save. A good save clears the pane and says
  "reloaded HH:MM:SS". `balance.icon_errors()` of the sheet is listed there too.
- **Side colour.** A choice of the tileset palette's side colours (`palette_of()`, `side_color()`, as the fight gives
  them) plus a hex field (`#rrggbb`; an invalid one marks the field invalid and keeps the last colour). The colour
  reaches the cells the same way a side's colour does (the `look` passed to `map_text()` and `ground_layers()`).
- **States** map onto the fight's own inputs, so their look is the fight's:
  - *Active (inverted)*: the fighter is `map_text()`'s `actor`.
  - *AI underline*: the fighter's id in `auto`.
  - *Bleeding*: a bleeding status on the fighter (whatever key `map_text()` reads for the red background).
  - *Lying*: the fighter down (prone), so the figure turns as `lying` does; *Dead*: down and dead at their cell, so it
    is a body on the fallen layer.
  - *Hit* / *Crit* buttons: a one-shot motion of the fight's hit or crit flash on the fighter (the frames the fight's
    animation makes for a damage event, `build_animation()` or the flash frames it uses), played with `play`.
  Lying and dead are exclusive with each other in the controls; active and AI can combine with everything.
- **Zoom strip: separate `kit.Map` nodes** of the same small window round the footprint (the footprint plus one cell
  each side), each with its own `zoom` (0.75, 1, 1.5, 2, 3) and `fixed_zoom=True` so the wheel doesn't change it.
  The main map keeps the normal wheel zoom. Each strip map is a full map node, so it draws through the same client
  path (cells, figures, mosaic cache per size and shift).
- **Guides: a client overlay.** `kit.Map.guides` (bool, default False, sent only when true): the client draws, over
  the map, a 1-device-pixel line on every cell edge and, for each figure, the bottom row's baseline (where
  `shiftOf()` puts `data-baseline`) in a contrasting colour, after the figures. Off, nothing changes.
- **Command line.** `fights-web` gets an exclusive group: `--replay DIR` or `--icons`; `--icons` takes `--map`,
  `--fighter`, `--creature`, `--icon` and the shared `--setting`, `--port`, `--lan`, `--no-browser`. A bad name or path
  exits with the same "not the name of ..." errors `fight` gives.

## Risks / Trade-offs

- [Polling a file 4 times a second] → one `stat()` per tick, only while a tab is connected (the presenter's timer
  stops with the session).
- [A fixed state per control change rebuilds the map] → the map is small and the host sends only a diff; the mosaic
  is cached by the icon's shapes, so only a changed icon re-rasterises.
- [Placing a big creature on a small map] → the nearest fit to the middle; no fit is a problem in the pane, not a
  crash.
- [The flash buttons depend on the animation code's shape] → reuse the function the fight screen uses for a damage
  event's flash; a test checks the motion's frames carry the flash style on the footprint.

## What changed in practice

- **A 4-cell size.** The engine's footprint table stops at 3 (`huge`), so "the size override sets the fighter's
  size the way a creature's does" had nothing to set for 4. The preview lends the table a reserved size,
  `iconlab.BIG` ("preview-4"), only while it builds and draws its state (`iconlab.footprints()`); no engine rule
  or vocabulary changed.
- **The icon is lent, not fed afterwards.** Feeding `icons`/`baselines` after `ground_layers()` wasn't enough:
  `has_figure()` asks the setting's file, so a path outside the setting (or a broken save) drew the label instead.
  `fights.engine.icons` gained `lent()`, a context that makes `load()`, `baseline()` and `error()` answer from given
  shapes; the preview lends its last good read under the fighter's icon name (a path's file stem). Both a setting's
  icon and a path are read with `icons.parse_icon()` (the same parser `load()` uses; the cache is not needed).
- **Bleeding** is a `bleeding` condition of 3 turns (`R.bleeds()`, what `marker()` reads for BLEED_BG); **lying** is
  `prone`; **dead** is HP at -max HP with `died_at` the cell and no position.
- **The flash** is `build_animation()` of an `Outcome(actor=fighter, target=fighter, result="hit" | "crit")`: the
  fight's own HIT_FLASH frame and its HIT_FADE frames, played on the main map's MapState as a turn's are.
- **Layout.** Controls 34 cells wide (labels 9), the problems pane 7 lines, the zoom strip as tall as its biggest map
  (the footprint plus a cell each side at x3) plus its border; the main map takes the rest. The main map shows a
  window round the figure fitted to its pane at the wheel's zoom (ctrl+wheel); the strip's maps are fixed.
- **One fighter control.** The fighter and the creature are one choice (creatures first, then sheets), its values
  `creature:<id>` and `sheet:<path>`; with neither on the command line, the first creature with an icon by name.
- **The colour** is a choice of the tileset palette's side colours (its blank option, "custom", when the colour
  isn't one) and the `#rrggbb` field; picking a palette colour writes it into the field. `kit.Input` gained
  `invalid` (the presenter's own check) so a malformed colour shows invalid.
- **Always layers.** The preview draws with `floor_flag=True` and the layers fields whatever the hello said: a
  client without layers isn't one the preview is for.
- **The sheet's icon lint** (`balance.icon_errors()`) is listed only while no read has succeeded and none failed
  (an icon the setting has no file for); a read's own error says the same thing better otherwise.
- **The watch stops** when the session's last tab goes (`Attached`) and starts again when one comes back.
- **No new fixture creature.** A `dragon` added to `tests/fixtures/data/` changed what a dozen other tests list as
  the known creatures (and the golden steps' snapshot), so `tests/test_web_iconlab.py` lends the library a huge
  Dragon (the drake with the fixture's `dragon` icon) and the Cyclops an icon written in tmp_path, by monkeypatch.
- **The wheel's decision** moved out of `Map.svelte` into `input.ts`'s wheelMessage() so the client test can hold
  "The wheel on a fixed map" without a DOM.
