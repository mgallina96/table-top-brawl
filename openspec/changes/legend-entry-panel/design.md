## Context

Since `split-app-classes`, the map area is `MapForm` in `src/fights/ui/editor_maps.py`: it composes the form (its
`compose()`), handles its own events (`on_input_changed`, `on_select_changed`, `on_checkbox_changed`,
`on_button_pressed`, and `on_option_list_option_highlighted` for `#palette`) and holds `legend_row_of()`,
`legend_changed()`, `rebuild_legend_rows()`, `rebuild_palette()`, `add_legend()`, `remove_legend()`,
`open_legend_detail()`, `painter()` and the rest of the map's logic; `LegendRow` lives there too. The app reaches it
as `app.map_form`, and so do the tests (`app.map_form.add_legend()`). The methods named below are `MapForm`'s.

`MapForm` (`#form-map`) has the painter (`#painter`, `1fr`) beside `#palette-box` (width 44). The box holds:
- `#palette`, an `OptionList`, height 10: `.` first, then the legend glyphs in file order. Highlighting one sets the
  painter's glyph.
- `#legend-rows`, a `VerticalScroll` of one `LegendRow(Horizontal)` per legend entry, height 1. `rebuild_legend_rows()`
  remounts them all after each legend edit or undo.
- `+ add feature`.

`legend_changed(row, w)` reads the changed widget and writes the entry, with one undo step and the hidden, cover and
glyph rules. `remove_legend(row)` and `open_legend_detail(row)` act on a row. The row's fixed widths add up to about 140
columns in a 44-column box, so most of it is clipped.

## Goals / Non-Goals

**Goals:**

- Every legend field is visible and usable in the 44-column box, at 80x24 as well as at 200x50.
- Same writes, refusals and undo as today. Only the layout and the selection change.

**Non-Goals:**

- Widening the box or moving the legend to its own tab (the painter needs the width).
- New legend fields.

## Decisions

1. **One panel for the selected glyph.** `LegendPanel(Vertical)` (id `legend-entry`) holds the widgets
   `LegendRow` has today, with the same attributes and CSS classes (`g`, `name_in`, `tags_in`, `cost_in`, `opaque`,
   `cover`, `blocks`, `hidden`, `tile`, `more`, the remove button). This keeps `legend_changed()` and its rules
   unchanged. They are laid out as labelled lines (`.mapline`-style: a muted label of 6, then the widget):
   1. `glyph [g] name [name……]`
   2. `tags [……]`
   3. `cost [..] sight [select]`
   4. `cover [select]`
   5. `[blocks] [hidden]`
   6. `tile [select]`
   7. `[effects (N)] [remove]`

   The panel is `height: auto` and fits in 44 columns: a `Select` is `1fr` on its line.
   Rationale: keeping one row per entry would need about 140 columns. Stacking every entry's fields vertically would
   need 7 lines per entry (about 80 lines for the bar), with a scroll that hides the palette. Editing the glyph being
   painted is what the user is looking at anyway.

2. **The palette drives it.**
   - `on_option_list_option_highlighted` for `#palette` (already setting the painter's glyph) calls
     `show_legend_entry(glyph)`. It rebinds the panel to the glyph and reloads its widgets' values without firing
     changes, through the same guard `legend_changed()` uses (`on_input_changed` already drops stale values).
   - `map_picked()` (the eyedropper `e`) highlights the palette, so it follows.
   - `add_legend()` highlights the new glyph.
   - A glyph rename keeps the panel on the renamed entry.
   - An undo or redo that removes the shown entry falls back to `.`.

3. **Floor.** With `.` highlighted and no `.` in the legend, the panel hides its fields and shows "plain floor: walkable,
   no tags (add a `.` entry in the JSON tab to name or tag it)". A `.` entry, when the map has one, is edited like any
   other.

4. **The palette grows and hints.**
   - `#palette` becomes `height: 1fr; min-height: 5`.
   - The panel is under it, then `+ add feature`.
   - Each palette line is `<tile glyphs> <glyph> <name>` followed by `terrain_words()` dimmed, cut with an ellipsis to
     the box width, so blocks, cost, effects and hidden can be read without opening each entry.

5. **Names.** `LegendRow` becomes `LegendPanel` and `legend_row_of()` becomes `legend_panel_of()`; the tests follow.
   `rebuild_legend_rows()` becomes `show_legend_entry()`, called where the rows were rebuilt.

## Risks / Trade-offs

- **Only one entry editable at a time:** the palette with its hints shows them all, and one click (or `e` on the map)
  switches.
- **Stale change events when switching glyphs:** reloads go through the existing value guard, and a test switches
  between every entry of every shipped map and checks that no file is marked unsaved (the "Browsing changes nothing"
  rule).
- **Tests that addressed `LegendRow` by glyph:** they now highlight the glyph first, through `tests/tui.py`.

## Open Questions

None.

## What changed in practice

- **Refreshing the panel.** The palette's highlight handler reloads the panel only when the highlighted glyph (or the
  map) differs from the panel's. Every successful field edit now rebuilds the palette (its hint changed), and a reload
  on that rebuild would rewrite a field being typed in (`crate, ` back to `crate`). Undo, redo, add, remove, an
  effects Apply and a tileset change reload it explicitly (`after_map_edit(legend=True)`, `refresh_map_form()`).
- **The checkbox guard.** `on_checkbox_changed` now drops an event whose value is no longer the checkbox's, like the
  input and select handlers, so the ticks reloaded by the panel can't write a stale value.
- **The palette hint** starts with "blocks" for a blocking entry without a cost (`palette_hint()`), since
  `terrain_words()` only says "crossable" or "see-through" about blocking and the design wants blocks readable at a
  glance. The summary keeps `terrain_words()` as it was.
- **Rename and add** set the painting glyph to the entry (`rename_glyph()` always, not only when the painter was on
  the old glyph), so the palette highlights it and the panel stays on it.
- **80x24.** The editor's side panes are fixed (tree 42, figures 64), so at 80 columns the middle pane is one column
  wide and the palette box is clipped by the screen. That is outside this change. The panel itself fits the box at
  that size (box 12 lines high: palette 5, panel 7, `+ add feature`), and the test checks each widget's region
  inside the box's and that each takes the focus, as the tasks say.

