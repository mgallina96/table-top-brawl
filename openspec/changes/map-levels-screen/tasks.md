## 1. Drawing one level

- [ ] 1.1 `Viewport` band (`y_min`, level height) and `MapView.level`; `<` / `>` bindings; `jump` switches level; Board follows the actor's level; title, ruler and legend per level.
- [ ] 1.2 See-through (dimmed level below in open air), ceiling shade, ↑ marks, "N above / N below" off-screen counts, as mapview helpers.
- [ ] 1.3 Fall step in `build_animation` and a "falls" callout.
- [ ] 1.4 Tests (`tests/test_levels.py` / `tests/test_viewport.py`, fixture `two_level_loft.json`, `tui_fight`): every fight-screen scenario of the delta spec; `draw_arena` snapshot unchanged; the two stacked-drawing tests updated.

## 2. Panels, placement, overview

- [ ] 2.1 Roster level name; turn panel target level.
- [ ] 2.2 Placement screen `<` / `>`, zone corners on one level; auto-placement by slot / zone level.
- [ ] 2.3 Overview levels side by side, `overview_cell` back to a level.
- [ ] 2.4 Tests for each.

## 3. Content, docs, checks

- [ ] 3.1 A shipped leveled map for the manual's screenshots: give Riverside Loft (data/maps/d059a700-….json) a real mezzanine or add a small leveled map; keep any duel mirror-symmetric and lint-clean (the symmetry checker in `.scratch/duels/`).
- [ ] 3.2 Manual: `docs/manual/fight-screen.md` (levels on the map, `<` / `>`), `docs/manual/keys.md` via `uv run python docs/manual/generate.py`; a screenshot recipe of a two-level fight (`docs/manual/screenshots.py`).
- [ ] 3.3 `docs/dev/fight-screen.md`, `docs/dev/map-drawing.md`.
- [ ] 3.4 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better; `FightApp` coupling unchanged), `uv run python tests/select.py --run`.
