## Context

`fight.py` shows the map in `#map`, a `MapView` (a `Static` with a cursor) in the top row, next to the status table
(`#top`: `#status` 1fr with `max-height: 10`, `#map` auto width). Below come the panes (targets, actions, pool, compel,
details), the controls and a 16-line log. `map_text()` draws every cell (`2 * w` characters per row, `h` rows) and
`legend_text()` wraps to `2 * w`; the cursor steps along rows and columns to the next shaded cell (`action_step`),
Enter or a click picks (`cell_at()`: `off.x // 2, off.y`), and `m` shows, focuses and hides the pane (`fit_map()` hides it
under `NARROW` = 100 columns). The status table is in initiative order, not focusable. `place_fighter()` puts each
unplaced fighter on the free cell nearest the home column of its side's half, so a side forms a blob. Maps have no size
limit (`schema.Map`).

## Goals / Non-Goals

**Goals:**

- A 50×50 map with up to 50 fighters is playable in the fight screen on a terminal of about 200×55, and usable at
  140×45 and 120×35 (more panning, the overview doing more work).
- The cost of a redraw depends on the window, not on the map.
- A map that fits the window looks and behaves exactly as today (all existing tests pass untouched).

**Non-Goals:**

- Zoom levels beyond detail and overview; a map editor; terrain, line of sight (`add-grid-terrain`); more than 50
  fighters; the AI (`optimize-grid-ai`).
- Changing what the engine stores: positions, ranges, saves are untouched.

## Layout facts (at 200×55)

Header 1 + footer 1 + controls 3 + log 16 leaves 34 rows for the top row and the panes. The pane gets half the width
(about 100 columns, 96 of content: 48 cells) and about 22 rows (a window of about 48×19 cells, enough for a dash,
±10 cells). Expanded (panes, controls and log hidden): 98 columns × 48 rows of content after the border and the
legend: 49×48 cells, nearly all of a 50×50 map. The overview needs 50 columns × 25 rows (+ border and legend).

## Decisions

### 1. A `Viewport` over the grid, and a `mapview.py`

`Viewport(x0, y0, cols, rows)` in cells, a plain object with no Textual in it:

```
 fit(grid, cols, rows)  cols, rows clamped to the map; a map that fits is shown whole from 0,0 (today's look)
 centre_on(cell)        x0 = cell.x - cols//2, y0 = cell.y - rows//2, clamped to the map
 reveal(cell, margin=2) the smallest scroll that puts the cell at least `margin` cells from every edge
 pan(dx, dy)            clamped
 contains(cell) · cells() · to_cell(col, row) · from_cell(cell)
```

`map_text(..., window=)` draws only `window.cells()`; `legend_text()` wraps to the window's width; `MapView.cell_at()`
adds `x0, y0`; the cursor keeps going over the whole grid (`action_step` is unchanged) and `reveal()` follows it.
The map widget and its drawing (`MapView`, `map_text`, `legend_text`, the new `Viewport` and `overview_text`) move to
`mapview.py`, re-exported from `fight.py` so `F.map_text` and the tests keep working. The move is the first task and
changes nothing else. Alternatives: a Textual `ScrollableContainer` around the full text (rejected: still renders every
cell, and the scrollbars fight the cursor and the clicks); `Widget.render_line` per row (rejected for now: the
`Static` + `Text` path is fast enough once the window bounds it, and keeps the code as it is).

### 2. Sizing

`MapView.on_resize` sets `cols = content_width // 2` and `rows = content_height - legend_lines` and redraws. In the
normal layout the pane is `width: auto; max-width: 50%` and the top row's height is chosen by code from the terminal
(`rows = clamp(size.height - 30, 10, grid.h)`, set on resize), so a big map doesn't push the panes off a small
terminal; the existing hide under `NARROW` stays. A map that fits keeps `width: auto` (today). In expanded mode `#map`
is `1fr × 1fr`.

### 3. Expanded mode (`M`)

Adds the class `expanded` to the app: `#panes`, `#controls`, `#log` and the status table get `display: none`, `#map`
takes the space and keeps the focus; the legend and the off-screen counts stay. Enter picks the destination (as in the
pane) and collapses; Esc resets it (as in the pane) and collapses; `M` collapses unchanged; a click picks and
collapses; `x`/`d` (Act and Dry run) work from anywhere as before and collapse. The window is recomputed on the change
(the `fit` of the larger widget). `m` in expanded mode collapses and hides. Alternative: a modal map screen (rejected:
two copies of the map handlers, and the dry-run copies and shading are already wired to `#map`).

### 4. Overview (`z`)

`overview_text(grid, chars, ..., window, cursor)`: each text row is two map rows drawn with `▀` (foreground = the upper
cell's colour, background = the lower one's), one character per cell. The colour of a cell: a fighter (its side's colour,
the actor white, down dimmed), else a feature (walls and blockers grey, exits and others amber), else the floor
(dark). If the map doesn't fit the pane even so, the scale `s` is the smallest integer with `ceil(w/s)` columns and
`ceil(h/(2s))` rows fitting, and a character stands for an `s × 2s` block, coloured by priority (the actor, a
fighter, a feature, the floor). The window's rectangle is outlined (a lighter background on its border cells). In the
overview the arrows (and hjkl) move the window's centre by a character, Enter or a click centres the detail view on that
cell and returns to it; picking a destination is only done in the detail view; `z` or Esc returns without moving.
Alternatives: a corner minimap (rejected: needs space the pane doesn't have at 140×45); braille/quadrant blocks (more
resolution than the 2-colour limit allows).

### 5. Moving around, and follow mode

Keys on the focused map (they win over the app's bindings only while the map has the focus: `c` is "compel pane" on
the screen, "recentre" on the map): `H J K L` and shift+arrows pan by 4 cells, `PgUp`/`PgDn` by a window, the wheel by 3
rows (shift: columns), `c` recentres on the actor and turns follow on, `[` / `]` centre the previous / next fighter in
initiative order (turn follow off), `z` the overview, `M` expanded. The cursor's own scrolling uses `reveal()` with a
margin of 2 and doesn't change follow. A pan turns follow off.

`follow` (a screen state, saved nowhere): at the start of a turn, a user-played actor always recentres the window (the
player must see their fighter); an AI-played actor recentres it only when follow is on, so a user who is looking
elsewhere isn't pulled away at AI speed. When the actor is outside the window the pane's subtitle says "<name> off
screen (c)". Placement joins use the same rule through the cursor (`reveal`).

### 6. Fighters off screen

`offscreen(window, chars, sides, actor)` returns, for each of the 8 directions (and by side colour), how many living
fighters stand outside the window that way; the legend area adds a line "off screen: ← 3 ■ 1 ■  ↗ 2 ■" (arrow, count,
side colour square). Nothing when everyone is in the window. It is the same data the status table's distance column
shows, drawn where the eyes are. Alternative: overlay markers on the window's border (rejected: the map is a single
`Text`; the border is the widget's).

### 7. The status table for many fighters

Up to 12 fighters, the table is unchanged (initiative order, `max-height: 10`). With more, the rows are the actor first
(pinned, `▶`), then the rest ordered by `v`: distance to the actor (default; Chebyshev, ties by initiative), initiative,
or side (then distance); the dead and the fled last, dimmed; `max-height` grows to `min(size.height // 3, 18)`. The title
says the order ("Fighters, by distance (v)"). The table stays unfocusable; the mouse wheel scrolls it. Sorting is in a
function (`status_order(chars, actor, mode, sides)`) tested apart.

### 8. Deploy zones

`--zone SIDE=X1,Y1,X2,Y2` (repeatable; cells inclusive, any corner order; the side's name as `--side` uses it; checked
against the map and for enough free cells in the zone before the app starts, else a usage error) and `z` in the
placement screen (zone mode: Enter on one corner, Enter on the opposite one; Esc cancels) set `FightApp.zones`
({side: rectangle}). `place_fighter()` uses the zone of the fighter's side when it has one: the free cell of the zone
nearest to its centre (so the side fills it compactly, outward from the middle), out of the way of whoever is there;
without a zone, or when the zone is full, the rule is today's. A fighter with no side or a side without a zone is placed
as today. In the placement screen, a zone placed with `z` immediately places all unplaced fighters of the current one's
side and moves on to the next unplaced one; `u` undoes the whole group. Zones are saved in `fight.settings` (`zones`:
{side: [x1, y1, x2, y2]}; an older file loads with none; `--zone` given with `--resume` wins for its side). The map
draws a zone as a lighter background while placing. Alternative: zones in the map file (rejected for now: zones belong
to a fight, not to a place).

### 9. The shipped 50×50 map

`maps/warehouse.json`: 50×50, walls on the border, a central hall of about 20×20 for melee, four rooms with doors, two
exits (`D`, tag `exit`), crates and pillars as blocking glyphs with names in the legend, long sight lines in the hall
and cover in the rooms. `test_data.py` loads it through `schema.Map`, checks every floor cell is connected to an exit
(flood fill) and that it is 50×50. The `optimize-grid-ai` benchmarks and the viewport tests use it.

## Verification

- `tests/test_viewport.py` (no Textual): `Viewport` clamping, centring, `reveal` margins, `pan`, a map that fits is
  shown whole; `status_order`; `offscreen` counts; `overview_text` colours and the scale for several sizes; zone
  parsing and placement; the warehouse map connected.
- `tests/test_fight.py` (headless `run_test(size=(200, 55))` and `(120, 35)`): the 10×10 arena's drawing is identical to
  today's (a frozen text); on the warehouse the window follows the actor at the start of a turn, scrolls when the cursor
  nears the edge, clicks pick the right cell with an offset, pan turns follow off and `c` turns it on, an AI turn doesn't
  recentre when follow is off, `M` hides the panes and Enter/Esc/`M` come back, `z` shows the overview and Enter centres
  the detail view, off-screen counts, the table with 40 fighters (pinned actor, by distance, `v`), zones from the
  command line and from the placement screen, a resume keeps zones.
- A timing check: redrawing the window of a 50×50 map costs the same as a 20×19 window (bounded by the window).
- Manual pass in a real terminal at 200×55, 140×45 and 120×35 (half-block colours, the wheel, a click), written into the
  PR.

## Risks / Trade-offs

- **Terminal sizes**: widgets are sized after layout; a first draw may happen with a size of 0. `on_resize` redraws, and
  the draw with no size falls back to today's whole-map text, so tests that never resize still pass.
- **Colours**: the overview needs truecolor or 256 colours to tell cells apart (two colours per character); Windows
  Terminal and most modern terminals are fine. The legend names what the colours mean, and the detail view doesn't depend
  on them.
- **Key clashes**: the map-only bindings (`c`, `z`, `[`, `]`, `H J K L`) hold only while it has the focus; the screen's
  `M` and `v` must not clash with anything (`A` and `i` are taken; `M`, `v`, `z` are free: checked when implementing).
- **fight.py size**: the move to `mapview.py` is a pure refactor done first and checked by the unchanged tests, so the
  rest of the change has a smaller surface.
- **Ordering with `optimize-grid-ai`**: both touch `fight.py` (that change `auto_pick`, `AUTO_CAP`, `fingerprint()`);
  this one starts after it is merged.
