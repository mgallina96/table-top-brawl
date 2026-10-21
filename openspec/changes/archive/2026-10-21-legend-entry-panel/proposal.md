## Why

The map form puts each legend entry on one line inside the 44-column `#palette-box`, beside the painter:
- the glyph (3);
- the effects button (13);
- the name (`1fr`);
- tags (12);
- cost (6);
- sight (18);
- cover (14);
- blocks and hidden (11 each);
- the tile (26);
- remove.

The fixed widths alone need about 140 columns. So in practice:
- the name shrinks to about one character, even at 200 columns;
- everything after it is clipped out of the box (cost, sight, cover, blocks, hidden, the tile picker, the remove
  button);
- the effects button added by `complete-editor` took more of the space.

The legend can't really be edited from the form today.

## What Changes

- **One legend row per entry is replaced by an entry panel** (`#legend-entry`) under the palette. It edits the entry
  the palette has highlighted, which is also the glyph being painted. Its labelled lines fit the 44-column box:
  - glyph and name;
  - tags;
  - cost and sight;
  - cover;
  - blocks and hidden;
  - tile;
  - the effects button (`more…` / `effects (N)` / `light`, opening the existing `LegendDetailScreen`) and remove.
- The panel follows the palette:
  - picking a glyph there, or with the painter's eyedropper `e`, shows that entry;
  - `+ add feature` selects the new entry.
- With the floor `.` highlighted and no `.` entry in the legend, the panel says it is plain floor.
- **The palette** takes the rest of the box's height (it was fixed at 10 lines). Each line gets a short hint of what
  the entry does (the `terrain_words()` summary, cut to the width), so the whole legend can still be read at a
  glance.
- The behaviour of every field (what it writes, refusals, undo, hidden rules, tile defaults, cover) is unchanged. Only
  the layout and the selection change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `editor`: the legend is edited through one entry panel for the selected glyph instead of one row per entry ("Glyph
  palette and legend editing", "The painter draws tiles", "Hidden entries in the map editor", "Cover in the map
  editor").

## Impact

- `editor.py`:
  - `LegendRow` becomes `LegendPanel`, a `Vertical` with the same widgets and classes, one instance;
  - `rebuild_legend_rows()` becomes `show_legend_entry(glyph)`;
  - the palette's highlight handler and `map_picked()` drive it;
  - `legend_row_of()` / `legend_changed()` / `remove_legend()` / `open_legend_detail()` take the panel;
  - the `#palette` and `#legend-entry` CSS.
- `src/fights/ui/editor_legend.py`: unchanged apart from how it is opened.
- Tests: `tests/test_editor.py`, `tests/test_editor_rules.py` and `tests/test_editor_tilesets.py` reach legend
  widgets through the panel.
- Docs:
  - `docs/dev/editor.md`;
  - the manual's `docs/manual/editor.md` (Maps) and `docs/manual/maps.md` (the legend "row" wording);
  - the `map-painter` and `legend-effects` screenshots.
