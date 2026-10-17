## Why

The map is the heart of the fight screen, and today it looks like plain text:

- floor is `· `;
- every other feature is its file glyph doubled in the default colour (`##`, `DD`, `CC`);
- ground objects are all `∘`.

Only fighters have colour. Rooms don't read as rooms, a door looks like a crate, and a big map like the warehouse is a
wall of letters. The terminal is a limit, and also the game's character, but colour, a few well-chosen Unicode
characters and walls that join up go a long way inside it.

## What Changes

- **Tiles.** How a cell is drawn becomes a **tile**: a 2-character display string, a foreground colour, a background
  colour, and options (walls that join up, floor variants). The map file's glyph stays the cell's identity; tiles are
  only drawing.
- **Tilesets.** Tiles live in **tilesets** (`tiles/dark.json`, `tiles/light.json`, `tiles/ascii.json`), each a full
  set:
  - `tiles`: name → tile;
  - `defaults`: rules from legend tags to a tile (`wall` → `stone_wall`, `exit` → `door`, `tree` → `tree`, `bar` →
    `bar_counter`, ...), plus a floor tile and a fallback for untagged features;
  - `objects`: rules from object tags to a glyph and colour (`sharp` → `/`, `ranged` → `}`, `throwable` +
    `breakable` → `¡`, else `∘`).

  **Existing maps look better with no edits:** the tags pick the tiles.
- **Per-map choice.** A legend entry may name its tile (`"tile": "wood_table"`), which wins over the defaults.
- **Walls that join up.** A tile with `join: "<group>"` draws box-drawing characters from its four neighbours in the
  same group (`═ ║ ╔ ╗ ╚ ╝ ╠ ╣ ╦ ╩ ╬`, a cap for a lone end), the second character continuing the line east. The
  arena's border becomes one frame.
- **Floor texture:** a tile's `variants` (e.g. `· `, `  `, ` .`) picked per cell by a stable hash of the map name and
  the cell, and an optional `checker` background (every other cell slightly lighter).
- **Sides that don't rely on colour alone:**
  - a colour-blind-safe side palette (`SIDE_COLORS` reordered and adjusted: Okabe-Ito based);
  - a per-side bracket style on the actor's highlight;
  - the legend shows each side's sample label.
- **The overview** takes its colours from the tiles (blocking cells use the tile's colour, standable features theirs).
  A finer **braille** mode (2×4 dots per character) is used when half blocks would need more than one cell per dot.
- **The tileset is chosen** with `--tiles dark|light|ascii|PATH` on `fight.py` and `editor.py`. The default follows
  Textual's theme (dark or light). `ascii` reproduces today's drawing exactly, which keeps the frozen drawing test and
  gives a fallback for limited terminals and fonts.
- **The map editor's painter** draws with the same tileset, and the legend row shows the tile in use (default or named)
  with a picker.
- **A frame around the map pane** with the map's name in the border title.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-screen`: tiles, tilesets, joined walls, floor texture, object glyphs, the side palette, the overview's
  colours and braille, `--tiles`, the frame (new requirements).
- `editor`: the painter draws tiles; the legend row's tile picker (new requirement).
- `data-validation`: tileset records; the legend's `tile` (new requirement).

## Impact

- **`mapview.py`:**
  - `map_text()` cell composition through `tile_of()` / `draw_cell()`;
  - `legend_text()` samples;
  - `overview_text()` colours and braille;
  - `SIDE_COLORS`;
  - `OBJECT_GLYPH` replaced by object rules.
- **New `tiles/` folder** with three tilesets; `schema.Tileset`, `LegendEntry.tile`; `balance.lint_map()` warns on an
  unknown tile name.
- **`fight.py` and `editor.py`:** `--tiles`, the frame title, the editor's tile picker.
- **Tests:** `tests/test_viewport.py` (the frozen drawing with the ascii tileset; joined walls; variants are stable;
  defaults by tag), `tests/test_map_lint.py`, `tests/test_editor.py`, `tests/test_data.py` (the shipped tilesets
  validate; every shipped map's features resolve to a tile).
- No rule, AI or narration change.
- **Order:** after `add-trap-cells`. Hidden cells must draw as the floor tile; `shown_entry()` is the only way in.
