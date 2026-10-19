## Why

Line of sight is all or nothing. Something either blocks it completely (opaque) or makes no difference to a shot. So someone crouched behind a park bench, the fountain's rim or the railings is as easy to shoot as someone in the open. Meanwhile the bar's tables and counter are opaque, so nobody can throw a bottle across a table at all, even though they can climb over it. Furniture you can duck behind should make you harder to hit from afar without hiding you.

## What Changes

- **A new optional `cover` field on map legend entries:** `1` (low cover: a table, a bench, a rim) or `2` (high cover: a bar counter, a dumpster).
- **When cover applies:** an opponent action used from 2 or more cells away, the same set that needs line of sight (not a movement action or a closing one), whose flight line crosses a cover cell next to the defender. The defender then adds that cover to their defense roll; with several such cells, the highest counts, without stacking. The roll's breakdown names it (`["behind a table", 1]`), so the log reads `+ 1 behind a table`.
- **Cover never applies:**
  - between neighbours;
  - against a closing action;
  - when the cover cell is next to the attacker rather than the defender (you can't use the table you're standing behind as cover against someone on your side of it).
- **Shipped maps updated:**
  - bar: tables and the bar counter become `opaque: false` with `cover: 1` and `cover: 2`;
  - park: benches, the fountain and the railings get `cover: 1`;
  - alley: dumpsters become `opaque: false` with `cover: 2`.

  Walls, pillars, crates, hedges, bushes and crowds stay opaque.
- **The AI counts cover:**
  - its hit odds include the defender's cover;
  - its exposure judges a cell with cover against a shooter as safer than open ground (a share of the shot's threat, by the cover value);
  - out of sight stays the best cover.
- **Validation:** the schema accepts `cover` as 1 or 2. A hidden entry can't have cover (it must look like floor). The map lint warns about cover on an opaque cell (it would never apply).
- **Map editor:** the field appears in the legend form, and the map pane's cell description says "low cover" or "high cover".

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `grid-movement`: cover on map cells and its effect on ranged and thrown attacks.
- `data-validation`: the `cover` field.
- `fight-ai`: odds and exposure with cover.
- `editor`: the legend field.

## Impact

- `engine/schema.py` (`LegendEntry.cover`), `engine/resolve.py` (`cell_kind()` carries `cover`; `cover_of(attacker, defender, grid)` from `flight_line()`; the defense roll in `resolve()` adds it as a named part), `engine/ai.py` (`hit_table()`, `exposure()`), `engine/balance.py` (`lint_map` warning), `editor.py` (legend form), `ui/mapview.py` (cell description).
- Data: `data/maps/bar.json`, `park.json`, `alley.json`.
- Implemented in one batch with `add-act-then-move` and `add-ai-personalities`: the strength gate, timing benchmarks, the `frozen_ai.json` refreeze and the roster rating rerun run once for the batch.
- Docs: `docs/dev/grid.md`, `docs/dev/ai.md`, manual `maps.md` and `rules.md`; editor field reference regenerated.
- Depends on `log-roll-breakdown` (the named defense part) and lands after `ai-traps-as-scenery` (both touch `exposure()`).
