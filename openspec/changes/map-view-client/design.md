## Context

`MapState` (`present/map/state.py`) holds the grid, the shading, the motion and the held callouts, which are the
fight's, and the window, zoom, following, overview, cursor and hover, which are the reader's. The host draws the map
through the window with `map_text()`, serializes the whole tree after every message and diffs it. In 3D the host
already draws the whole level (`level_window()`) and sends the window as `cam`; the flat map gets only the window.

A profile of 20 cursor steps on the warehouse in 3D: 7.5 s in all, `map_text()` called twice a step (the text and the
bare floor), `view()` built twice a step, 100,000 cells looked at to change 40.

Effects, frames, light, fog and marks already play on the client's clock and stay as they are.

## Goals / Non-Goals

**Goals:**

- No view gesture waits for the server: the display frame after the input shows it.
- One owner for each piece of state, so there is nothing to keep in step.
- A message that doesn't change the map costs no map drawing.
- The fight, the placement screen, the replay viewer, the editor's maps and the icon preview share one client view.

**Non-Goals:**

- The rules, the reachable cells, the action list and the details stay on the server.
- The 3D switch, the level shown, the side overlay, the panes and the focus: `display-switches-client`.
- Drawing the map's characters in the browser from engine data: `map_text()` stays the one drawing of a cell.
- Making a list's highlight local: with the redraw gone its cost is small.
- The world screen's map.

## Decisions

**1. The node holds the whole level; the view is the client's.** `K.Map.text`, `ground`, `living`, `light` and the
frames cover the level shown, with no padding and no rulers, in both views; `origin` is the engine cell of the text's
first cell (levels lie one under the other in the engine's rows). *Alternative:* a margin round the window, fetched as
one pans: smaller messages, but it keeps the wait at every margin's edge and the two copies of the window.

**2. A client module `view.ts`, pure and tested without a page.** `MapView` holds `x`, `y` (fractions of a cell while
something moves), `zoom`, `fitted`, `follow`, `cursor`, `jumped`, and the pane's size; its functions are `pan`, `page`,
`drag`, `zoomStep`, `fit`, `recentre`, `jump`, `step`, `look`, `resize`. It is a port of `MapState` and `Viewport`
(`reveal()`'s margin of 2, `PAN` 4, the loose window of the 3D view whose middle cell stays on the map). It lives in
the page by map id, so a `replace` of the pane or a reconnect doesn't lose it; a new `map_id` (another map) starts it
afresh. `Map.svelte` and `Map3D.svelte` read it.

**3. The host asks, the client decides.** The node's `look` is `[n, x, y, kind]`, `n` counting up. A new `n` is applied
once: `turn` centres and is always followed (the user's own turn), `follow` centres only while following is on (an AI
turn), `show` scrolls the least that shows the cell (a destination). Following is the client's alone.

**4. The cursor is the client's, and the server is told.** The node carries `shade` (the cells the cursor may take, or
`"all"`), `home`, and `cursor` as `[n, x, y]` when the server places it (the away cell, a jump's landing, a level
change). A step moves it at once and sends `{type: "map", id, action: "cursor", x, y}`; `MapState.cursor` keeps the
last one, dropping a cell not in `shade`. Messages arrive in order, so Enter, `space` in the painter or `x` find the
cursor the user saw: the client sends the cursor before the key, never after. Cursor messages waiting for the socket
in the same display frame become one, the last. The cursor's look (`cursor_look`: its colours and its square's side) is
sent and drawn by the client, on the overlay canvas and on the 3D floor; `map_text()` is no longer given a cursor.

**5. Map keys run where they are pressed.** With a map focused the client answers the arrows, `hjkl`, the pans, the
pages, `c`, `[`, `]`, ctrl+plus / minus, and the owner's key bound to `map.fit`. The node's `view_keys` lists them, made from
`MAP_BINDINGS` and the owner's bindings, so the keys screen, the manual and the client read one table and an owner's
binding still wins over the map's. Enter, Esc, `<`, `>` and every other key go to the server. A view key pressed before
the server's focus has reached the page arrives at the server: it is sent back as `{type: "map_key", id, key}`, as a
log's scroll keys are today.

**6. A view gesture doesn't end a motion.** A pan or a zoom during a turn moves the view while the frames play. A
cursor step ends it like any other key: the player is taking their turn.

**7. Hover asks once.** The client outlines the hovered cell at once and sends the cell; the tooltip comes back with
the cell it is about (`tip`: `[x, y, text]`) and is shown only while the mouse is still there. The tooltip already waits
half a second, more than the answer takes. *Alternative:* the words of every cell with the map: up to 2,560 texts, drawn
again whenever an object or a fighter moves.

**8. Draw on change.** The board keeps the last drawn map with a key of everything `map_text()` and the layers read (the
state's identity, the shading, the destination, the away and then cells, the previews, the overlays, the aim, the
level, the tileset, the fog's phase, the held callouts). An equal key returns the same `Text` and layers, and
`map_cells()` is kept by the `Text` it was cut from, so neither is done twice for one message. The key is one named
tuple built in one place, and a test draws afresh beside it after every key of a scripted fight, so a forgotten input
shows as a difference instead of a stale map. *Alternative:* flags set by whoever changes something: easy to forget,
nothing to check against.

**9. What reads the window moves with it.** The rulers, the off-screen line (from `living`, plus `elsewhere`: the
fighters on other levels as above / below and their colour) and the border's "zoom 125%" and "off screen (c)" are drawn
by the client; the server's own words ("go to 5,4 · a table") follow them in the same border. The flat map's callouts
come as `calls`, as in 3D, and the client places them inside the view, instead of `map_text()` writing them into cells.

**10. The 3D view loses its special cases.** `cam`, `tactical` and `flat` were the server telling the client where the
window was; the client now computes them from `view.ts`, for the loose and the strict window. `no3d` told the server to
cut the map again: the flat map now has the same cells. The drag is one offset in one place: no slide, no queue.

**11. The overview becomes a fit.** It drew the map at one character a cell because a terminal can't scale. Zoom to fit
shows the same whole map with its real look. `ov_*`, `overview_text()` and its braille go; a tileset's `overview` and
`braille` fields stay accepted, so old files load, and nothing reads them.

## Risks / Trade-offs

- [A stale map from a missing part of the draw key] → decision 8's test beside a fresh drawing.
- [Fight tests read the window on the server] → they move to vitest with the arithmetic; the harness keeps tests of
  what the server decides (`look`, `shade`, `cursor`). It is the largest part of the work.
- [Frames of a whole level cost more to draw than a window's] → 3D already pays it; the frames are kept per motion.
- [Bigger first message] → once per map or level, on a local server; later patches carry cells.
- [The painter's `space` acting on the wrong cell] → the cursor goes before the key, tested in the browser with a slow
  server.
- [The cursor's previews lag it] → by one answer, and only the last cursor counts; the cursor itself never waits.

## Migration Plan

One branch, one pass, in the tasks' order: the host sends whole levels first (the client still slides), then `view.ts`,
then the cursor and hover, then the old fields go. No saved file changes. Going back is reverting the merge.

## Open Questions

None.

## What changed in practice

- **A pan paints the window again** (tasks 4.1, decision 2): the flat canvas is exactly the window's cells and is
  repainted when the window moves; only a drag has cells to spare round it (6 a side) and slides. Drawing just the
  incoming cells needed every layer's canvas (ground, light, fog, figures) to scroll its content and saved nothing that
  showed: a pan is on the next frame either way.
- **The cursor and the callouts are looks put on the cells as they are painted** (decisions 4 and 9), not a canvas over
  them: a cursor under a label recolours the label's own cell, which an overlay can't. The 3D floor takes the same
  looks.
- **`opens`** ("", "fit", "shrink", "grow") says how a map opens, in place of a flag: the placers shrink to fit, the 3D
  view of a small map grows to it, both in the browser, which alone knows the pane. It waits until the first zoom of
  the player's, so the first `3` on a fight opened flat may still fit a small map.
- **A look on another level** (`turn`, a jump with `]`) makes the browser ask for that level (`level`, with the cell) and
  apply the look when it comes: one round trip, as the level shown stays the server's.
- **`free_keys`** beside `view_keys`: the zoom's keys, which work whatever has the focus. A focused component that is no
  map node of its own (the fight's map pane) carries its `view_keys` too, for a key pressed before the focus is known.
- **The rulers' "no room for them now" is gone** from `R`'s notice: the host doesn't know the pane's size any more. They
  come and go with the room.
- **The rulers and the off-screen line are the page's text**, not cells of a canvas.
- **The editor's maps are drawn at every message** (task 1.3): they have no key. They are small and cost little in the
  profile; the fight's, the placement's and the replay's are the ones that did.
- **`calls` go only to a host that draws the layers**, which every browser tab is.
- **The sides' colours** are given out in the order things are first drawn, so the fight still draws its map before the
  fighters' bar when it opens: with the window gone from the server nothing else asked for it, and the colours of the
  sides swapped.
- **The painter's map is centred** in its pane when smaller than it, as the fight's is ("A small map is shown whole"); it
  used to lie in the corner.
