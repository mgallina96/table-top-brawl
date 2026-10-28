## Context

From a survey of main after map-levels-core:
- `mapview.map_layout` (~87) stacks levels' rows with a blank `SEPARATOR` row; `map_text` (~286) iterates every
  internal row (`R.tall(grid)`) or `window.spans()`, draws a non-cell as blanks, and composes each cell through
  `draw_cell` (tile, light, unlit, the `overlay` hook `Look(tint, share, dim)`, marks, selection, content).
- `Viewport` (~1292: `x0, y0, cols, rows, w, h`; `whole()` / `fit()` use `R.tall`; `to_cell` / `from_cell` are plain
  offsets) decides what's on screen; cursor steps stop at non-cells (separators); `cell_at` maps clicks.
- `MapView.BINDINGS` already uses `[` / `]` for previous / next fighter (`jump`, mapview ~1783); app keys
  (`KEY_GROUPS`, fight.py ~1276) don't use `<` / `>`.
- `ruled` prints internal row numbers; `legend_text` / `_feature_items` scan all levels; `offscreen()` counts fighters
  outside the window by compass arrow; the overview uses `R.tall`.
- `build_animation` (~1008) has no step for `ev["fell"]`; callouts outside the window are dropped.
- Board (fight/map.py): `refresh_map` (~219) and its parts; `border_title` = map name (~250); `follow_actor` (~592);
  `fit_window` (~659).
- Roster row (fight/roster.py ~205-265), turn panel target label (fight/actions.py ~396).
- Placement (fight.py): zone helpers (~299-362), `PlacementScreen` (~475-745; `mark_corner` doesn't keep corners on
  one level), auto-placement `entry_cell` / `place_fighter` (~1808-1874) use `ground_first` and the ground's middle
  row.
- `FightApp` is at its coupling limit (15): new code goes in mapview.py, Board, RosterPane, PlacementScreen.

## Goals / Non-Goals

**Goals:** one level drawn at a time, hints of the others, keys, roster and panel, fall animation, placement and
overview per level; single-level maps look exactly as before.

**Non-Goals:** cross-level sight rules (map-levels-ranged; the overlay just uses `R.sees`), editing levels
(map-levels-editor, which reuses this change's drawing helpers).

## Decisions

### `<` / `>` change level; `[` / `]` stay

The user's first idea was `[` / `]`, but those already jump between fighters on the map. `<` (up) and `>` (down) are the
roguelike stairs keys and free; jumping to a fighter also switches to their level. Bound on `MapView` (so the fight
pane, the placement screen and the editor's painters share them), shown in the generated keys reference.

### The band lives on MapView and Viewport

`MapView.level` (None on a single-level map). `Viewport` gains a band: `y_min = level × (h + 1)` and `h = grid["h"]`,
so `fit`, `clamp`, `reveal`, `centre_on`, `spans` stay inside it; `to_cell` keeps returning internal cells, so cursor,
keys and clicks work unchanged. Board's `refresh_map` sets `level` to the actor's when `follow` is on (as
`follow_actor` does for the window). `ruled` prints `y − y_min`; the legend scans only the shown level's rows; the
title is "<map name> · <level name>".

### Seeing the other levels

In `map_text`, for an open-air cell of the shown level, draw the cell `(x, y − (h + 1))` (the level below, repeatedly
while that is open air too) with its content, through a dim `Look` (`BELOW_SHARE`); for a cell whose cell above
(`y + h + 1`) is on the map and not open air, add a faint ceiling `Look` (`CEILING_SHARE`). A fighter above a shown
cell adds an ↑ mark (the existing mark layer). `offscreen()` adds "N above / N below" for fighters on other levels.
These are pure helpers in mapview.py so the editor's onion skin reuses them.

### Falls and callouts

`build_animation` gets a fall step after the slides: on the level shown, if `fell.from` is there, the faller moves onto
it and a "falls" callout is placed there; if `fell.to` is there, a flash on it. Callouts on other levels are already
dropped by the window.

### Roster, panel, placement, overview

Roster row: the level name with kind / side / conditions (only on leveled maps). Turn panel: " · on the mezzanine"
when the target's level differs. Placement: `<` / `>`, `mark_corner` refuses a corner on another level ("a zone
stays on one level"); `entry_cell` / `place_fighter` use the slot's or zone's level and that level's middle row.
Overview: each level painted at an x offset `z × (w + gap)` with its name above; `overview_cell` maps back and
switches `level`.

## Risks / Trade-offs

- [`map_text` complexity] → the see-through and ceiling layers go in helpers; keep functions ≤ 19.
- [Screenshots/test snapshots of single-level maps must not change] → every new layer is gated on leveled grids; the
  viewport snapshot test (`test_viewport.draw_arena`) must stay identical.
- [The two tests encoding the stacked drawing] → `test_drawn_one_level_under_the_other` and
  `test_the_fight_screen_plays_on_two_levels` change on purpose.

## Migration Plan

None.

## What changed in practice

- **Keys.** `<` (up) and `>` (down), as the design says (the proposal's `[` / `]` stay previous / next fighter). On a
  map without levels they notify "This map has one level"; at the top or the bottom, "No level above / below <name>".
- **The level follows through the window, not through `refresh_map()`.** `Viewport.centre_on()` and `reveal()` go to
  the cell's level, so `follow_actor()` at a turn's start, `[` / `]`, the overview, `c` and the map's focus switch level
  with no code of their own. Setting the level in `refresh_map()` while following would have pulled the view back to
  the actor's level every time the player moved the cursor up the stairs (the cursor doesn't turn following off); so the
  map changes level at a turn's start, not in the middle of an AI turn's walk up the stairs.
- **The cursor and the levels.** `<` / `>` move the cursor to the nearest shaded cell of the level shown, else none;
  the map's cursor comes back home only when home is on the level shown (`Board._map_home()`).
- **No window, no band.** `map_text()` without a window still draws every level one under the other (with the
  see-through and ceiling layers): the scenario screens' full-size map uses it, so their slots upstairs stay visible.
- **Off-screen counts.** Fighters on other levels are counted only as "N above" / "N below" (with a square per side),
  never by compass direction; the actor counts too when the player looks at another level. The `↑` mark is drawn for
  fighters on any level above (the nearest wins a cell), and only on a cell with nothing else on it (the marks layer).
- **The fall step** moves the faller onto `fell.from` only when the push's slide didn't end there already, then onto
  `fell.to` with a `FALL_BG` flash; the "falls" callout is its own kind (`fall`), shown from that flash on. A landing
  right under the open air flashes through it.
- **Auto-placement.** `ground_first()` became `level_first(cells, grid, z)`; `FightApp.start_level(c)` is the level of
  the side's zone (a scenario slot's zone is one), else the ground. A slot with a cell is placed on it, as before.
- **Targeting** across levels is unchanged (the engine already refuses what can't reach); the panel only names the
  level.
- **Content.** A new small map, the Mezzanine Bar (data/maps/51f2f3a5-….json: a 20x10 bar floor, a mezzanine ring
  round a railing gap, stairs in the south-west corner), and a scenario at the root of data/scenarios, "Up on the
  Mezzanine" (two player slots by the door, two thugs and a vixen, one on the mezzanine), rather than reshaping the
  mirrored Riverside Loft duel. The manual's `levels` screenshot is that scenario a turn in, `<` on the focused map.
  The map-picker and scenario-picker screenshots (single-level) were not shot again, so their lists don't show the new
  map and scenario yet.
