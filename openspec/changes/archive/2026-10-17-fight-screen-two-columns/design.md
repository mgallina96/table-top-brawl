## Context

`FightApp.compose()` today yields `Horizontal#top` (`DataTable#status`, `MapView#map`), `Horizontal#panes`
(`#targets` 24, `#actions` 1fr, `#pool` 28, `#compel` 24, `VerticalScroll#detailbox` 1fr holding `Static#detail`),
`Horizontal#controls` (3 rows: `#env`, Act, Dry run) and `SelectableLog#log` (16 rows), between `Header` and
`Footer`. `fit_window()` sizes the map's `Viewport` from the terminal: `max(MIN_CELLS, (w // 2 - 4) // 2)` columns and
`max(MIN_CELLS, h - TOP_SPARE - 2)` rows minus the legend's lines and the off-screen line; `MIN_CELLS` = 10 keeps the
arena whole. So the pane's size depends on the map and the terminal, a 50×50 map takes half the width and every row
`TOP_SPARE` (30) leaves, and `#panes` gets what remains. `#status` is `max-height: 10`, raised to
`min(h // 3, 18)` by `refresh_status()` past `BIG_FIGHT` (12) fighters. `fit_map()` hides the map under `NARROW`
(100, `mapview.py`) columns unless `m` asked for it (`map_shown`). `M` (`set_expanded()`) sets `-expanded` on the
screen, which hides status, panes, controls and log.

The parallel change `show-the-dead` draws dead fighters' bodies grey (not in their side's colour) and adds a legend
item for them: that item is one of the items of the 2 capped legend lines decided here.

## Goals / Non-Goals

**Goals:**
- Two columns: the left one for the table, the panes, the controls and the log; the right one for the map and the
  details.
- A map pane whose size depends only on the terminal's size class, never on the map, so the layout is identical on the
  arena and the warehouse.
- Graceful folding on small terminals and when the map is hidden.

**Non-Goals:**
- No change to keys, bindings, the keys screen, the engine, the AI, saved settings.
- The placement screen's and the map picker's own map windows stay as they are (`PlacementScreen.fit_window()`).
- No change to how the expanded map (`M`) sizes its window, nor to follow mode, panning, `[`/`]`, `c`.
- No wider window for very wide terminals (24×16 is the largest size); a possible follow-up.

## Decisions

### Layout: one details box, moved on a fold

```
Header
Horizontal#main
  Vertical#left (1fr):   #status (auto, max h//3) / Horizontal#panes (1fr: targets actions pool compel [details])
                         / #controls (3) / #log (16, shrinking)
  Vertical#right (fixed): #map (fixed size) / [details: VerticalScroll#detailbox (1fr) > Static#detail]
Footer
```
There is one details box, `VerticalScroll#detailbox` holding `Static#detail`, in exactly one place: the end of
`#panes` (folded) or under `#map` in `#right`. Textual can't move a widget between parents (`move_child()` works within
one parent), so when `fit_map()` finds that the side changed (`side_details()` differs from where the box is), it
removes the box and mounts a fresh one with the same ids in the other container, then calls `update_detail()` (the
details are rebuilt on every highlight anyway). The scroll position of the details resets on a fold, which is
acceptable. Tests keep reading the single `#detail`. Alternative considered: two boxes written in parallel, one shown
by CSS; rejected (duplicate ids or a test helper, two writers to keep in step).

### Window sizes and thresholds

| class | condition | window | pane (cols × rows) |
|---|---|---|---|
| large | `w >= 140` and `h >= 40` | 24 × 16 cells | 52 × 21 |
| small | otherwise | 16 × 12 cells | 36 × 17 |

Pane width = 2 × cols + padding 2 + border 2; height = rows + 2 legend lines + 1 off-screen line + border 2. The
constants go in `fight.py`: `WINDOWS = ((140, 40, 24, 16), (0, 0, 16, 12))` (first that the terminal meets),
`LEGEND_LINES = 2`. Why 24×16: 48 text columns hold the 10×10 arena with room around it, a cell (2 characters by 1 row)
is about square on screen so 24×16 cells reads as a 3:2 landscape frame, and at 140
columns leave 88 for the left column (targets 24 + pool 28 + actions 36). At 40 rows the details still get 17 rows
(40 − header − footer − 21). The small size keeps the arena whole (20 columns in 32) and at 100×30 leaves 64 columns on
the left and 11 rows of details.

Where the details go (`side_details()`): in the right column when the map is shown (not hidden by `m`), `w >= NARROW`
(100) and `h >= 30`; otherwise in the panes row. When the details fold but the map is shown (`m` under 100 columns, or
fewer than 30 rows), the right column holds the map alone at the small size. The map's default visibility is
unchanged: shown from `NARROW` columns, `m` toggles it (`map_shown`).

Scenario sizes: 200×55 large, details 32 rows (53 − 21), left 148 columns; 140×45 large, details 22 rows, left 88;
120×35 small, details 16 rows (33 − 17), left 84; 90×30 folded, map hidden, details in the panes row.

Alternative considered: deriving the size from a minimum left-column width and minimum details height; rejected as
harder to reason about and to test than two named classes.

### A small map centred in the frame

`Viewport.fit()` already shows a map that fits whole from 0,0. `MapView` gets `pad = (px, py)`: `px = (2 × cols −
2 × w) // 2` characters and `py = (rows − h) // 2` lines when the map is smaller than the window (the arena in the
large pane: 14 and 3; in the small one: 6 and 1), else 0. `refresh_map()` prefixes each map line with `px` spaces,
adds `py` blank lines above and pads below to exactly `rows` lines; `cell_at()` subtracts `pad` before
`window.to_cell()`. The window object stays the map's size (so reveal, pan and centre_on are no-ops as today).

### Fixed legend and off-screen lines

`legend_text(..., max_lines=None)`: with `max_lines` it stops at that many lines and ends the last one with `…` when
items were left out (the items keep their order: features, object, sides, then `show-the-dead`'s grey body item, which
can be the one cut). The pane passes `LEGEND_LINES` and pads to exactly 2 lines; the expanded map passes `None`. The off-screen
line is always present: blank when nobody is off screen, else `offscreen_text()` cut to the pane's width with `…`.
So the pane's content is always rows + 3 lines.

### The overview in the pane

`view.budget` becomes `(2 × cols, rows)` of the fixed frame (48 × 16 large, 32 × 12 small); the overview is drawn in
the map rows (padded to `rows`), the legend keeps its 2 lines and the hint takes the off-screen line. A 50×50 map:
scale 2 (25 columns, 13 rows) in the large pane, 3 (17 × 9) in the small one; in the expanded map at 200×55 it is
scale 1 (50 × 25), as today.

### Status table and log

`#status` gets `height: auto` and `max-height` = `h // 3` for every fight (the 10/18 split goes; `BIG_FIGHT` still
picks the ordering). The log: `height = clamp(h − 2 − status − 3 − 10, 6, 16)`, recomputed in `on_resize()` and after
`refresh_status()` (the table's height changes when fighters join or leave), so the panes keep 10 rows while the log
can shrink.

### Expanded map

`-expanded` hides `#left` and `#detailbox`; `#right` and `#map` become `1fr` both ways; `fit_window()` keeps today's
expanded formula and the full legend. Leaving restores the fixed size.

## Risks / Trade-offs

- [Mounting during a fold races with a highlight or an AI pick writing the details] → `update_detail()` runs after the
  mount completes (`await mount` / `call_after_refresh`) and queries `#detail` fresh each time.
- [The details' scroll position resets on a fold] → accepted: folds happen on resize or `m`, not during reading.
- [Tests written against the old window (48×19 at 200×55, overview scale 1 in the pane, `#detail`)] → updated in the
  same change; the frozen AI and engine tests are untouched.
- [The left column at 140 columns is 88 wide: with both pool (28) and compel (24) shown, actions get 12] → those two
  panes are rarely shown together; `#actions` gets `min-width: 20` and the row may clip compel. Accepted.
- [A long legend loses entries in the pane] → `…` marks it and `M` shows all of it.
- [A terminal resized across a threshold changes the window] → `fit_window()` already reruns on resize and keeps the
  window centred on the actor (or the cursor).

## Decisions taken with the user

- Thresholds and sizes stay as above (24×16 from 140×40, 16×12 otherwise, folding under 100 columns or 30 rows).
- A map shown while folded stays in the right column, alone.
- The log shrinks from 16 to no fewer than 6 rows to keep the panes row at least 10 rows high.
- One details box, re-mounted on a fold.
