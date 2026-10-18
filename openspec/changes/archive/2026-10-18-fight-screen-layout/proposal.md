## Why

The fight screen's layout dates from before the grid: a wide status table, a row of panes, a controls row and a big
log on the left, and a small fixed map window (24×16 cells) with a details pane under it on the right. Today the map is
where a turn is read (terrain, lights, overlays, motion, callouts), yet it gets the least room. At 160×45 on the bar:

- the details pane under the map is mostly empty, about a third of the screen;
- the targets list is three lines over an empty block as tall as the action list;
- half the action list is blocked actions (10 of 20 rows);
- a whole row holds the scene tags box, which maps now make rare, beside Act and Dry run buttons that duplicate `x`/`d`;
- the status table spends its width on what everyone holds while the range column is cut off.

## What Changes

The author chose a **map-first** layout:

```
 Round 3 · Turn 12 · Britney's turn · The Bar
┌Fighters─────────┐┌The Bar──────────────────────────┐
│▶Br Britney ████▌││                                  │
│ Ai Aida    █████││          (the map, filling       │
│ Ar Aria    ████ ││           its panel)             │
│    pinned·bleed ││                                  │
├Turn  x act d dry┤│ legend · off screen              │
│Aida Grassi      │├Details · AI──────────────────────┤
│ cover up     [1]││ cover up (guard) · cost 1        │
│ set feet     [1]││ usable now · self gains guarding │
│ + 10 blocked (h)││                                  │
├─────────────────┴┴──────────────────────────────────┤
│ Log                                                  │
└──────────────────────────────────────────────────────┘
```

- **A sidebar** on the left (a share of the width): the **roster** on top (compact: label, name, HP and stamina bars,
  short conditions, distance to the actor), then the **turn panel** (targets sized to their rows, the action list, the
  pool and compel lists only when the highlighted action needs them, and a compact Act / Dry run row).
- **The map** on the right takes the rest of the width and the height above the details; its window **fills the
  panel** instead of a fixed 24×16 or 16×12.
- **Details and AI picks** under the map, a fixed share of that column.
- **The log** across the full width at the bottom, a fixed share of the height.
- **Blocked actions folded** into one line ("+ 10 blocked (h)"); `h` shows or hides them.
- **Scene tags** leave the screen: `e` opens a small dialog to edit them; the details show the scene's tags (the map's
  and the fight's).
- **Holding** leaves the roster: the details show what the actor and the target hold.
- Narrow or short terminals keep today's rule (the map hidden by default, details in the sidebar); the expanded map
  (`M`), the placement screen and the other modal screens are unchanged.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-screen`: the layout (map first), the map pane filling its panel, the compact roster, targets sized to their
  rows, folded blocked actions, the scene tags dialog; the old two-column, fixed-map-size and details-fold requirements
  are replaced.

## Impact

- **`fight.py`:** `compose()`, CSS, `fit_map()`/`fit_log()`/`side_details()`/`move_details()`, the roster
  (`refresh_status()`), `rebuild_actions()` (folding), `EnvScreen` and `e`, the turn panel's buttons, `h`.
- **`mapview.py`:** `window_size()` / `WINDOWS` replaced by fitting the window to the pane's content region.
- **Tests:** the layout tests in `tests/test_fight.py` (sizes at 200×55, 140×45, 120×35, 90×30, 120×25), the status
  table tests, tests that type into `#env`, `TestKeys` (`e`, `h`), the map pane size tests in `tests/test_viewport.py`
  that depend on `WINDOWS`. No engine or AI change; the frozen drawing and `test_frozen_ai.py` unchanged.
