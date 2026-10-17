## 1. Layout

- [x] 1.1 `fight.py` `compose()`: `Horizontal#main` with `Vertical#left` (`#status`, `#panes` with targets, actions,
  pool, compel, `#controls`, `#log`) and `Vertical#right` (`#map`); one `VerticalScroll#detailbox` > `Static#detail`
  composed where `side_details()` puts it; header and footer around it
- [x] 1.2 `FightApp.CSS`: `#left` 1fr; `#right` width set from the window size; `#detailbox` 1fr (height in `#right`,
  width in `#panes`); `#status` height auto; `#actions` `min-width: 20`; `-expanded` hiding `#left` and `#detailbox`,
  `#right`/`#map` 1fr both ways; drop `#top`
- [x] 1.3 `move_details()`: when `fit_map()` finds the box on the wrong side, remove it and mount a fresh
  `VerticalScroll#detailbox` > `Static#detail` at the end of `#panes` or under `#map`, then `update_detail()` once the
  mount is done (the scroll position resets: accepted); `update_detail()` and the AI note query `#detail` each time

## 2. Fixed map pane

- [x] 2.1 `fight.py`: `WINDOWS = ((140, 40, 24, 16), (0, 0, 16, 12))`, `LEGEND_LINES = 2`, `SIDE_MIN_ROWS = 30`;
  `window_size()` (first entry the terminal meets; the small one whenever the details are folded) and
  `side_details()` (map shown, `w >= NARROW`, `h >= 30`); remove `MIN_CELLS`/`TOP_SPARE` from the fight screen's
  `fit_window()` (keep what `PlacementScreen.fit_window()` needs)
- [x] 2.2 `fit_map()` / `fit_window()`: set the `-side-details` class, the right column's width (2 × cols + 4) and the
  map's height (rows + 5); fit the window to the fixed cols × rows; the expanded branch as today; `view.budget` =
  `(2 × cols, rows)` in the pane
- [x] 2.3 `mapview.py` `legend_text(..., max_lines=None)`: stop at `max_lines`, end the last line with `…` when items were
  left out; `offscreen_text(..., width=None)` cut with `…`
- [x] 2.4 `MapView.pad` for a map smaller than the window (`px = cols − w` characters, i.e. `(2·cols − 2·w) // 2`, and
  `py = (rows − h) // 2`); `refresh_map()` draws the map (or the overview) padded to exactly `rows` lines, then 2
  legend lines, then the off-screen line (blank, or the overview's hint); the expanded map draws the full legend
- [x] 2.5 `MapView.cell_at()` subtracts `pad` (a click in the padding picks nothing); keyboard cursor unaffected
- [x] 2.6 `refresh_status()`: `max_height = h // 3` for every fight; the log's height
  `clamp(h − 2 − status − 3 − 10, 6, 16)` on resize and after the table changes

## 3. Tests (`tests/test_fight.py`, headless `App.run_test(size=...)` through `asyncio.run`)

- [x] 3.1 One `#detail` in the DOM at every size and after every fold/unfold; its parent is `#right` at 200×55 and
  `#panes` at 90×30; after a fold it shows the highlighted action's details again (existing `#detail` reads unchanged)
- [x] 3.2 At 200×55: map pane 52×21 on the arena and on `maps/warehouse.json`, window 24×16 on the warehouse,
  `#detailbox` 32 rows, `#left` 148 wide; at 140×45: 52×21 and 22 rows; at 120×35: 36×17, window 16×12, 16 rows
- [x] 3.3 Folding: at 90×30 the map is hidden, `#detailbox` inside `#panes`, `#right` not displayed; `m` shows the
  36×17 map alone with the details still in the panes; at 200×55 `m`-hide folds and `m` restores; at 120×25 the map
  shows with the details folded
- [x] 3.4 Centred arena: the content's lines (14 spaces, 3 blank lines in the large pane); a click at content 16,4
  picks 1,1; a click in the padding picks nothing
- [x] 3.5 Constant height (once `show-the-dead` lands, include a dead fighter: its legend item stays within the 2 lines): the pane's line count is the same with nobody off screen and with fighters off screen; a
  legend longer than 2 lines is cut with `…` in the pane and full in the expanded map
- [x] 3.6 Overview in the pane: warehouse at 200×55 has `ov_scale == 2` and the pane stays 52×21; in the expanded map
  `ov_scale == 1`
- [x] 3.7 Follow and pan on the warehouse in the fixed window: a user turn recentres, `H J K L` pan by 4, panning
  turns follow off, `c` recentres; `M` and back restores 52×21
- [x] 3.8 Status table capped at `h // 3` (40 fighters at 200×55: 18 rows); log 13 rows at 120×35 with 6 fighters
- [x] 3.9 Update the tests that assumed the old window (sizes from `(w // 2 − 4) // 2`, overview scale 1 in the pane,
  `#top`); `uv run pytest -n auto` green

## 4. Docs

- [x] 4.1 CLAUDE.md: the map pane paragraph (two columns, `WINDOWS` sizes and thresholds, the single details box
  re-mounted on a fold, centred small maps and `pad`, 2 legend lines and the off-screen line, the status table cap and the log's
  height); note that `show-the-dead`'s grey body item is one of
  the 2 capped lines' items
