## 1. The panel

The map area's code is `MapForm` in `src/fights/ui/editor_maps.py` (split-app-classes): the methods below are its own,
and the tests reach them as `app.map_form.<method>`.

- [x] 1.1 `LegendRow` becomes `LegendPanel(Vertical)` (id `legend-entry`), with the same widgets, attributes and CSS
  classes, laid out as the design's seven labelled lines. Add CSS for `#legend-entry` and its lines; `#palette`
  becomes `height: 1fr; min-height: 5`.
- [x] 1.2 `show_legend_entry(glyph)` replaces `rebuild_legend_rows()`. It rebinds the panel and reloads its values
  without writing, through the existing value guard. For a `.` with no entry it shows the plain-floor text.
- [x] 1.3 Drive it:
  - from the palette's highlight;
  - from `map_picked()` (the eyedropper);
  - from `add_legend()`, which highlights the new glyph;
  - from a glyph rename, which keeps the entry;
  - from undo and redo, which fall back to `.` when the entry is gone.
- [x] 1.4 `legend_row_of()` becomes `legend_panel_of()`. `legend_changed()`, `remove_legend()` and
  `open_legend_detail()` take the panel; their behaviour is unchanged.
- [x] 1.5 Palette lines get the dimmed `terrain_words()` hint, cut with an ellipsis to the box width.

## 2. Tests

- [x] 2.1 Update the tests that use `LegendRow` (`tests/test_editor.py`, `tests/test_editor_rules.py`,
  `tests/test_editor_tilesets.py`) to highlight the glyph and use the panel.
- [x] 2.2 New tests for the spec scenarios:
  - "Every field visible" (200x50) and "Small terminal" (80x24): each widget's region inside `#palette-box`'s;
  - "The eyedropper";
  - "Browsing the legend changes nothing" (every glyph of every shipped map);
  - "Plain floor";
  - the renamed glyph keeping the panel;
  - removing the shown entry falling back to `.`.
- [x] 2.3 `uv run pytest -n auto` green; `tests/stress.sh 5` over the editor TUI files.

## 3. Docs and manual

- [x] 3.1 `docs/dev/editor.md`: the map form's legend paragraph (`LegendPanel`, `show_legend_entry()`, the palette
  hints).
- [x] 3.2 `docs/manual/editor.md` (Maps: pick a glyph in the palette, edit it in the panel below) and
  `docs/manual/maps.md` ("the legend row" becomes "the legend panel").
- [x] 3.3 Rerun the screenshots `map-painter` and `legend-effects` (`docs/manual/screenshots.py --only NAME`).
