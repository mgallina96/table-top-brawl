## Why

Today the fight screen stacks `#top` (the status table, `1fr` and at most 10 rows, beside the map pane, `auto` and
at most 50% wide) over `#panes` (targets, actions, pool, compel, details), the controls and a 16-row log. The map
pane grows with the map (`fit_window()`: half the width, the rows `TOP_SPARE` leaves), so a big map such as the 50×50
warehouse makes `#top` tall and squeezes the panes, while the space under the status table beside the map is wasted,
and the layout jumps whenever the map or the terminal changes.

## What Changes

- The fight screen becomes two columns. Left (`1fr`): the status table (auto height, capped at a third of the
  screen, scrolling in big fights), the panes row (targets | actions | [pool] | [compel], `1fr`), the controls (scene
  tags, Act, Dry run) and the log at the bottom. Right (a fixed width): the map pane on top and the details pane under
  it, taking the rest of the height and scrolling.
- The map pane gets a fixed size independent of the map: a window of 24×16 cells (52 columns × 21 rows with the
  border, the padding, 2 legend lines and the off-screen line), or 16×12 cells (36 × 17) on smaller terminals. A map
  smaller than the window (the 10×10 arena) is drawn whole, centred in the same frame, so the pane never changes size
  between maps.
- The legend gets exactly 2 lines in the pane (cut with `…` when it doesn't fit; the expanded map shows all of it) and
  the off-screen line always takes 1 line (blank when everyone is in the window), so the pane's height is constant.
- Below `NARROW` (100) columns, below 30 rows, or with the map hidden (`m`), the details go back into the panes row as
  today; the map, when shown there, keeps the right column alone at the small size.
- The status table is capped at a third of the screen's height in every fight (no longer 10 rows for small fights,
  18 for big ones). The log keeps 16 rows while the panes keep at least 10, shrinking to no fewer than 6.
- The expanded map (`M`), the overview (`z`), follow mode, panning, every key, the placement screen, the map picker,
  the engine and the AI are unchanged; the overview in the pane is drawn within the fixed frame (a 50×50 map at
  1 character for 2×4 cells).

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `fight-screen`: the layout (two columns, the details beside the map, folding), the map pane's fixed size (window,
  centred small maps, fixed legend and off-screen lines), the overview's room in the pane, the status table's cap,
  and the expanded map hiding the left column.

## Impact

- `fight.py`: `FightApp.CSS` and `compose()` (a left column and a right column; the single details box re-mounted
  in the right column or the panes row when the layout folds), `fit_map()` / `fit_window()` (fixed window sizes, thresholds, folding), `update_detail()` (queries the
  re-mounted box), `refresh_status()`'s max height, the log's height on resize; `MIN_CELLS` / `TOP_SPARE`
  replaced by the window sizes.
- `mapview.py`: `legend_text()` gets a line limit, `offscreen_text()` a width, `MapView` a padding offset for
  centred small maps (drawing and `cell_at()`); `Viewport` unchanged.
- `tests/test_fight.py`: new layout tests at fixed sizes; tests that assumed the old window (e.g. 48×19 cells, the
  overview at scale 1 in the pane) or read `#detail` directly are updated.
- The parallel change `show-the-dead` draws bodies grey and adds a legend item for them: one of the items of the pane's
  2 capped legend lines.
- CLAUDE.md's map pane paragraph.
