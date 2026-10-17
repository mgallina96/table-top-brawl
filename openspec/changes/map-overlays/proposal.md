## Why

`map-look` makes the map readable as a place. A lot of what matters in a turn is still only in words, in the details
pane:

- where a move will go, and through what;
- where a thrown bottle flies, which way a shove sends someone;
- which cells an enemy can reach next turn;
- what the actor can see;
- how hurt everyone is.

Drawn on the map, those become glanceable. The data already exists: the engine computes paths, reach and sight, and
the AI computes exposure.

## What Changes

- **Path preview:** with a destination set, the cells of the cheapest path from the actor to it are marked with a
  faint `∙` (under nothing: fighters, objects and markers win).
  - With a throw or `shoot` highlighted, the line to the target is marked.
  - With a push highlighted, an arrow is shown on the defender's far side, in the push's direction (`→`, `↗`, ...).
- **Threat tint** (toggle): a faint red background on every cell some enemy of the actor who can act could attack next
  turn. That means the cells reachable to them (`reachable()`) plus their striking ring, and for ranged actions the
  cells they see within range. The tint is stronger with two or more enemies.
- **Sight dimming** (toggle, needs `add-grid-terrain`): cells the actor can't see are dimmed (fg and bg darkened).
  Nobody is hidden.
- **Light sources:** a tile or legend entry with `light: R` (a fireplace, a lamp) brightens the background of the
  cells it sees within R, fading with distance. This is drawn only, with no rule effect.
- **Fighters' state:**
  - HP fades a fighter's label colour toward grey as their HP share falls;
  - a condition marker on the cell's background, when nothing selection-related is there: bleeding dark red, pinned or
    in a hold purple, prone or down already dimmed.
- **Keys:**
  - `O` cycles the overlays: off → threat → sight → threat + sight. It is in the Map group, not in the footer, and its
    state is in the sub-title;
  - the path, line and push previews are always on when a destination or action applies;
  - `R` toggles coordinate rulers on the pane's top and left edges (`0 1 2 ...`, every fifth emphasised), useful with
    the CLI's `X,Y`. They take one line and two columns, and only show when the pane has room (`window_size()` gains
    one).
- Overlays are computed once per refresh for the window only, and cached per turn and situation.

## Capabilities

### New Capabilities

None

### Modified Capabilities

- `fight-screen`: path, line and push previews; threat tint; sight dimming; light; HP fade and condition markers; `O`
  and `R`; rulers (new requirements).

## Impact

- **`resolve.py`:** `reachable(..., paths=True)` returns the predecessor of each cell (a cheapest path), with no change
  to the reachable set. `sees()` comes from terrain.
- **`mapview.py`:** overlay functions plugged into `map_text(..., overlay=)` (the hook from `map-look`); arrows; the
  rulers; `legend_text()` items for the active overlays.
- **`fight.py`:** the `O` and `R` bindings in `KEY_GROUPS` (Map), the sub-title, the per-turn caches.
- **`ai.py`:** the threat set reuses `exposure()`'s reach logic, through a small shared helper.
- **Tests:** `tests/test_viewport.py` (each overlay drawn on a fixed scene), `tests/test_fight.py` (`O` cycles, `R`
  rulers, `TestKeys` updated), `tests/test_grid.py` (paths are cheapest and legal).
- No rule, AI decision or narration change.
- **Order:** after `map-look`.
