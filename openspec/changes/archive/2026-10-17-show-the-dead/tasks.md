## 1. Engine

- [x] 1.1 `resolve.bury()`: before popping `position`, record `current_status.died_at = list(position)` when the dead
      fighter has one; never overwrite an existing `died_at` (a second `bury()` has no position left). Update its
      docstring
- [x] 1.2 `resolve.band()`: add `"died_at": s.get("died_at")` next to `"position"` (CLI `status`, outcome states); if
      whole-dict comparisons of `actor_state`/`target_state` in the tests make that churn large, add it in
      `cmd_status()` only and say so in the spec
- [x] 1.3 Check `leave_grid()` / `flee()` record nothing, and that no grid reader (`on_grid`, `occupied`, `reachable`,
      `sync_ranges`, `misfits`) or `ai.py` reads `died_at`

## 2. Map drawing (mapview.py)

- [x] 2.1 `DEAD_STYLE = "dim strike #9e9e9e"` (bodies and the legend sample: grey whatever the side) and a helper `bodies(grid, chars) -> {cell: c}`: dead
      fighters with a `died_at` on a non-blocking cell of `grid["cells"]`, later ones in `chars` winning a shared cell
- [x] 2.2 `map_text()`: after the living fighter, ghost, `[]` and `<>` branches and before ground objects, draw a body
      as `label_of(c["name"], names)` with `DEAD_STYLE` plus the cell's background (no `side_color()` call, so
      the order sides get their colors is unchanged)
- [x] 2.3 `legend_text()`: a `Text.assemble(("Xx", DEAD_STYLE), " dead")` item after the sides (last), when
      `bodies()` is non-empty for the whole map; it is subject to `fight-screen-two-columns`'s 2-line in-pane cap with
      "…" (full legend in the expanded map): whichever change lands second rebases
- [x] 2.4 Leave `overview_text()` and `offscreen()` as they are (they skip the dead); a test pins it

## 3. Fight screen (fight.py)

- [x] 3.1 `use_map()` (map picker): pop `died_at` from every fighter in `self.chars` along with the recorded cells
- [x] 3.2 Confirm `refresh_map()`, the placement screen and the expanded map pass every fighter, the dead included
      (they draw from `self.chars`), and that a dry run's copies show a body killed in the dry run

## 4. Tests

- [x] 4.1 Engine (`tests/test_grid.py`): `cleanup()` after a death at 4,4 gives no `position` and `died_at == [4, 4]`;
      a second `cleanup()` keeps it; another fighter may move onto 4,4; an unplaced dead fighter gets no `died_at`; a
      fled fighter has none
- [x] 4.2 `tests/test_simulation.py`: the invariant "the dead have no cell" stays; add: every dead fighter who was
      placed when they died has a `died_at` on a floor cell, the living and fled have none
- [x] 4.3 CLI (`tests/test_cli.py`): `status` prints `died_at` `[4, 4]` for a dead sheet and `null` for a living one;
      `reset` leaves no `died_at`
- [x] 4.4 Mapview (`tests/test_viewport.py` or a new `tests/test_mapview.py`): the body's span at its cell has
      style `dim strike #9e9e9e` whatever the side, and a downed
      fighter next to it is dimmed in their side color (no strike); a living fighter on the cell wins it; a body beats a ground
      object; the ghost/`[]`/`<>` beat a body; a `died_at` on a wall or off the map is not drawn; two bodies on one
      cell draw the later; the legend has "dead" only when a body is drawable; `label_of` gives `W1`/`W2` for a dead
      Wolf and a living Wolf 2; the overview paints the body's cell as floor
- [x] 4.5 TUI headless (`tests/test_fight.py`): kill a fighter through Act and check the map pane's text shows their
      label at the cell where they died and the legend says "dead"; a `--resume` of a folder whose sheet has `died_at`
      draws it; picking a map in the picker clears `died_at`
- [x] 4.6 `tests/test_frozen_ai.py` passes unchanged (no `--freeze`); run `uv run pytest -n auto`

## 5. Docs

- [x] 5.1 CLAUDE.md: in **Grid** ("The dead and the fled have no cell") and **Down / dead** (`bury()` records
      `died_at`, never read by the rules; reset clears it); in the map pane paragraph (bodies drawn struck and dimmed in grey
      under the living and the markers, over objects, the `dead` legend item after the sides, not in the overview; the picker clears
      `died_at`); `status` prints `died_at`
