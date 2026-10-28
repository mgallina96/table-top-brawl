## 1. Map form

- [ ] 1.1 `LevelBar` in maps.py: levels, select, `+`, `level…` (rename, move, remove with confirmation); painter `level` and `<` / `>`; `MapDoc.paint` on the selected level; the open-air entry created when adding a level.
- [ ] 1.2 `rename_glyph`, `remove_legend`, `_resize_map` on every level; `MapDoc.state()` with `levels`, `ground_name`, `dark`.
- [ ] 1.3 Onion skin through map-levels-screen's see-through helper; a warning on painting open air on the ground level.
- [ ] 1.4 `map_json_compact` writes `levels` (rows one per line); a compact leveled map round-trips byte for byte.

## 2. Legend panel and placer

- [ ] 2.1 "between levels" Select on the `more…` line; refusals; `terrain_words`; `test_every_legend_field_is_visible` updated (80×24 still holds).
- [ ] 2.2 Placer per level: `level`, `<` / `>`, `cell_of` / `zone_of` with 3 / 5 numbers, writes through `R.from_cell` / `R.zone_from_cells`, the full leveled grid.

## 3. Tests, docs, checks

- [ ] 3.1 Tests (`tui_editor`, fixture `two_level_loft.json` and `loft_brawl.json`): every editor scenario of the delta spec; undo of level operations; the compact round trip.
- [ ] 3.2 Manual: `docs/manual/editor.md` (levels in the map form, the legend's between-levels choice, the placer), `docs/manual/maps.md`; `uv run python docs/manual/generate.py`; screenshot of the painter on a leveled map (`docs/manual/screenshots.py`).
- [ ] 3.3 `docs/dev/editor.md` (LevelBar, coupling table).
- [ ] 3.4 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better; `EditorApp` ≤ 15, `ScenarioForm` ≤ 20), `uv run python tests/select.py --run`.
