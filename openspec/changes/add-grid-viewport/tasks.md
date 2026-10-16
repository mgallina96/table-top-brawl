## 1. Move the map widget out of fight.py

- [ ] 1.1 New `mapview.py` with `MapView`, `map_text()`, `legend_text()`, `label_of()`, `map_layout()`, `side_color()` and
  the map constants; `fight.py` re-exports them (`F.map_text`, `F.MapView` ...); no behaviour change, every existing
  test passes untouched
- [ ] 1.2 Freeze the 10×10 arena's drawing (`map_text` + `legend_text` for a fixed scene) in a test, the reference for
  "a map that fits looks as before"

## 2. The window

- [ ] 2.1 `Viewport` (`mapview.py`, no Textual): `fit`, `centre_on`, `reveal(margin=2)`, `pan`, `contains`, `cells`,
  `to_cell`, `from_cell`; a map that fits is shown whole from 0,0
- [ ] 2.2 `map_text(..., window=)` draws only the window's cells; `legend_text()` wraps to the window's width;
  `MapView.cell_at()` adds the window's offset; `MapView.on_resize` sets the window from the content size and redraws;
  the draw with no size falls back to the whole map
- [ ] 2.3 The cursor scrolls the window (`reveal`); a destination outside the window scrolls it to show it
- [ ] 2.4 Pane sizing: `#map` `max-width: 50%`, the top row's height from the terminal
  (`clamp(size.height - 30, 10, grid.h)`); a map that fits keeps today's `width: auto`
- [ ] 2.5 Tests (`tests/test_viewport.py`): clamping, centring, margins, pan at the edges, a map that fits is whole;
  window drawing; click with an offset; the 10×10 drawing identical to 1.2

## 3. Moving around, follow mode, off-screen counts

- [ ] 3.1 Map-focused bindings: `H J K L` / shift+arrows (4 cells), `PgUp`/`PgDn`, the wheel (shift: columns), `c`
  recentre + follow on, `[` / `]` previous/next fighter; check no clash with the screen's bindings
- [ ] 3.2 Follow: a user-played turn recentres; an AI-played turn only while following; pans and jumps turn it off; the
  subtitle names an actor outside the window
- [ ] 3.3 `offscreen(window, chars, sides, actor)` and the "off screen" line under the map, by direction and side colour
- [ ] 3.4 Tests: follow on and off across user and AI turns (auto fighters), the subtitle, the counts

## 4. Expanded mode and overview

- [ ] 4.1 `M`: the `expanded` class hides panes, controls, log and table, `#map` fills the screen and keeps the focus,
  the window is recomputed; Enter, Esc, a click and `M` return as specified; `m` in expanded collapses and hides
- [ ] 4.2 `overview_text()`: half-block rows, the colour priority, the scale for maps that don't fit, the window's
  outline, the cursor
- [ ] 4.3 `z`: swap the pane to the overview; arrows move the window, Enter or a click centres the detail view and
  returns (follow off), `z`/Esc return; destinations are picked in the detail view only
- [ ] 4.4 Tests (headless `run_test(size=(200, 55))` and `(120, 35)`): the expanded layout and its exits, the overview's
  size for 50×50, the jump, the scale on a 120×35 terminal

## 5. The status table for many fighters

- [ ] 5.1 `status_order(chars, actor, mode, sides)` (distance, initiative, side; actor first, dead and fled last) and
  `v` to cycle; the table's title names the order; the height grows with the fight (`min(size.height // 3, 18)`);
  12 or fewer fighters unchanged
- [ ] 5.2 Tests: the order for 40 fighters, `v` cycling, the dead last, a small fight unchanged

## 6. Deploy zones

- [ ] 6.1 `--zone SIDE=X1,Y1,X2,Y2` parsing and checks (inside the map, enough free cells, side named); `FightApp.zones`;
  `place_fighter()` fills a side's zone from its centre outward, else the old rule
- [ ] 6.2 Placement screen: the same window; `z` zone mode (two corners, the whole side placed, `u` undoes the group,
  Esc cancels); a zone drawn with a lighter background while placing
- [ ] 6.3 `fight.settings` keeps `zones`; `--resume` restores them, `--zone` given wins per side; old files load with
  none; joiners of a side with a zone are placed inside it
- [ ] 6.4 Tests: zone parsing and refusals, 20 fighters in a rectangle, the placement screen's `z`, undo, save and resume

## 7. The warehouse map

- [ ] 7.1 `maps/warehouse.json`: 50×50, a central hall of about 20×20, four rooms with doors, two exits, crates and
  pillars named in the legend
- [ ] 7.2 `test_data.py`: loads through `schema.Map`, is 50×50, every floor cell connects to an exit; a fight on it with
  40 fighters auto-placed in two zones starts and plays a few turns headless

## 8. Close out

- [ ] 8.1 Manual pass in a real terminal at 200×55, 140×45 and 120×35 (half-block colours, the wheel, a click, expanded
  and overview); note the findings in the PR
- [ ] 8.2 CLAUDE.md: `mapview.py`, the window, expanded and overview, follow, the keys, zones and `--zone`, the status
  order; keep the `fight-screen` spec in step through the archive
