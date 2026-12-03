## 1. The server

- [x] 1.1 The overlay's state on the fight (screen state, not saved), the action `side_overlay` and `S` in
      `present/fight/keys.py`, the sub-title; the auto-on rule (design.md 4) from `board.aiming()`, the target list,
      the highlighted action's target, and the `auto` set
- [x] 1.2 The replay viewer's `S` (`web/replay.py`)
- [x] 1.3 `layers.py`: the living entries' side colour and label text, the node's `side_overlay`; `kit.Map`,
      `tree.py`; the controls' cells (the actor's label, the previews) as the client needs them on top
- [x] 1.4 Tests: "On the wire", "Not for an old client" (`tests/test_web_mapview.py`); "Toggled", "In the replay",
      "Aiming", "Not for the AI", "The key wins after the pick" (the presenter harness, `tests/present.py`)

## 2. The client

- [x] 2.1 The overlay canvas over the fog's in `kit/Map.svelte`; the labels (keyline, glow), the figures (their masks
      as `bloodied.ts` gets them), the controls on top; redrawn only when its inputs change; the bundle rebuilt
- [x] 2.2 Tests (`web/client/test/sideoverlay.test.ts`): "Through the dirt", "Through fog and shade", "A figure", "The
      dead get none", "Off", "The actor in the fog", "An aim through flames"
- [x] 2.3 Look at it in the browser (a ghoul pack in acid and blood, fog, an icon fighter, both tilesets) and tune
      the glow and keyline; note what changed in design.md

## 3. Docs and the gate

- [x] 3.1 The manual: `uv run python docs/manual/generate.py` (the keys), the fight map's page explains the overlay
      and the auto-on; rerun a screenshot only if one visibly changes
- [x] 3.2 `docs/dev/web.md`: the canvas order (map, effects, fog, overlay), why controls are drawn twice
- [x] 3.3 ruff; `uv run python tests/select.py --run` green within the budget; design.md's "What changed in practice"
