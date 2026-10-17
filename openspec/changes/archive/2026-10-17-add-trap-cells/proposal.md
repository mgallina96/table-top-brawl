## Why

`add-grid-terrain` gives cells effects (enter, stay, shoved) with a check, conditions and damage. That covers
hazards that are always there and always visible: broken glass, a fire, chairs. A trap is different in two ways:

- **It springs once:** a pressure plate fires, then it is spent.
- **It can be hidden:** the cell looks like floor until someone sets it off.

Neither can be said in a map today. And if a trap is hidden, the AI mustn't know about it either.

## What Changes

- **`once: true` on an effect:** the effect fires the first time it is triggered on a cell (check met or not), then
  that cell's effect is spent for the rest of the fight. The other cells of the same glyph are unaffected.
- **`hidden: true` on a legend entry:** its cells are drawn, described and listed as the floor (map pane, overview,
  placement screen, legend, details, narration places, `status --prose`, the CLI's `options`) until one of its
  effects is triggered on that cell, which **reveals** that cell.
  - A hidden entry must look like floor in every way that matters: not `blocks`, `cost` 1, not `opaque`. The schema
    enforces it.
- **The fight's state** keeps spent effects and revealed cells (`fight.state`: `"terrain": {"spent": [[x, y, i]],
  "revealed": [[x, y]]}`).
  - They are restored on `--resume`.
  - They are cleared by `--resume --reset`, by the CLI's `reset`, and when the map picker changes the map.
  - A dry run restores them, like the ground.
- **The AI doesn't know:** unrevealed hidden effects are left out of the hazard term and don't fire inside the AI's
  playouts or rollouts (`R.HIDE_UNREVEALED` while `suggest()` plays out). Revealed ones count like any effect.
- **Narration:** springing a trap says "<name> sets off <feature>" before the effect's text. A spent trap is named
  like any feature once revealed ("by the sprung trap" when its entry names the spent state, see design).
- **The editor:** a "hidden" checkbox per legend row (refused when the entry blocks, costs more or is opaque). The
  painter shows hidden cells dimmed, so the author sees them.
- **The bar map** gets one hidden pressure plate by the back door (`once`, enter: AGI vs 7 or 1d6 and prone).

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `grid-movement`: traps that spring once; hidden cells (new requirements).
- `data-validation`: the trap fields.
- `narration-output`: setting off a trap; hidden cells are floor in words.
- `fight-ai`: the AI ignores unrevealed traps.
- `fight-screen`: hidden cells drawn as floor until revealed.
- `editor`: the hidden checkbox and dimmed hidden cells.

## Impact

- **`resolve.py`:** the effect step (once, reveal), `TRAPS` state (spent and revealed, in the open fight), `place_of()`
  / `features()` (unrevealed hidden cells count as floor), `HIDE_UNREVEALED`, `save_all()` / `open_fight()` (the
  `terrain` key), `cmd_reset()`.
- **`ai.py`:** `lookahead()` / rollouts under `HIDE_UNREVEALED`; the hazard term skips unrevealed cells.
- **`mapview.py`:** drawing, the legend, the overview. **`fight.py`:** dry runs restore the trap state; the map picker
  clears it.
- **`editor.py`:** the hidden checkbox and the painter. **`schema.py`:** the fields and the hidden-entry rule.
- **Data:** `maps/bar.json`.
- **Tests:** `tests/test_terrain.py` (traps), `test_fight_state.py`, `test_narration.py`, `test_ai_grid.py`,
  `test_fight.py`, `test_editor.py`.
- **Order:** after `add-grid-terrain`, which it builds on.
