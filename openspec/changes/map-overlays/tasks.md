## 0. Before starting

- [ ] 0.1 `map-look` is merged and archived; rebase on main

## 1. Engine and AI helpers

- [ ] 1.1 `reachable(..., paths=True)` and `path_to()`; `move_cells()` passes it; the reachable set and costs are
  unchanged (test)
- [ ] 1.2 `ai.enemy_reach()` shared by `exposure()` and `threat_cells()`; `exposure()` results unchanged
  (`tests/test_frozen_ai.py` passes unchanged)

## 2. Overlays

- [ ] 2.1 Path, line and push previews through the overlay hook and the content rules (design Decisions 1-2)
- [ ] 2.2 `threat_cells()` tint, cached per turn and situation
- [ ] 2.3 `seen_cells()` dimming, cached per actor cell
- [ ] 2.4 Light (`light`, `light_color` on tiles and legend entries; schema and lint), cached per map
- [ ] 2.5 HP fade and condition markers

## 3. Keys and pane

- [ ] 3.1 `O` cycles overlays (Map group, `show=False`; sub-title; legend items); `R` rulers (Map group,
  `show=False`; `window_size()` and `cell_at()` account for them); `TestKeys` updated
- [ ] 3.2 Bench: a 50×50 window redraw with threat and sight on, under 20 ms

## 4. Tests

- [ ] 4.1 `tests/test_viewport.py`: each overlay on a fixed scene (path cells, a throw's line stopping at a wall, the
  shove arrow, threat cells and their strength, sight dimming keeps fighters, light falloff, HP fade, markers,
  selection still wins)
- [ ] 4.2 `tests/test_fight.py`: `O` cycles and shows in the sub-title; `R` rulers and clicks under them (with
  `tests/tui.py` helpers)
- [ ] 4.3 `uv run pytest -n auto` green

## 5. Docs

- [ ] 5.1 CLAUDE.md: the map pane's overlays, `O`, `R`, light, the shared reach helper; screenshots in the PR
