Needs `map-3d-scene` merged and archived (its `web-map-3d` and `settings` requirements in `openspec/specs/`). Read
`design.md`, then `src/map3d/` as `map-3d-scene` left it, `web/host.py` (`moving_figures()`, `play_message()`) and
`player.ts`. Tests that touch `settings.json` point the data root at `tmp_path`.

## 1. The frames

- [ ] 1.1 `present/map/layers.py`: `living_frames` (per frame, `living` with each moving fighter at its
      `Frame.fighters` cell) and `strike` per frame (phase ACT, a flash on another fighter's cell: `[actor id, x, y]`)
- [ ] 1.2 `present/map/draw.py` / the board: each frame's bare floor (`map_text(bare=True)` with the frame's flashes,
      glyphs and calls); `present/kit.py` `Map`: `living_frames`, `floor_frames`, `strikes`
- [ ] 1.3 `web/host.py`: `moving_living()` (as `moving_figures()`: `set` ops of `living` where they change, the held
      tree the last frame's), each frame's `floor` diff beside `cells` (the held `floor` the last frame's), `strike`
      in its frame
- [ ] 1.4 Tests: "A three-step walk" (the frames' `living`), "A flash on the floor" (the frame's `floor`), "A jab
      lands" (the frame's `strike`), "A push" (`living` jumps three cells in one frame)

## 2. Motion in the client

- [ ] 2.1 `player.ts` / `Map.svelte`: a frame's `floor` and `strike` reach the 3D view in the frame's paint; the 3D
      view stays shown while a motion plays (the hiding from `map-3d-scene` goes)
- [ ] 2.2 `src/map3d/moves.ts` (no three.js): a card's place at a time from its frames (the slide, the hop, no hop
      past two cells, the strike's quarter cell there and back); `scene.ts` places the cards on the effect clock; a
      motion ended early puts them at the last frame
- [ ] 2.3 Falls: the cards turn down and back up on `lying.ts`'s clock, toward the side
- [ ] 2.4 Flash colours on the cards of flashed cells, for the frame
- [ ] 2.5 Client tests (vitest): "A three-step walk" (the place and the hop at 60 ms into the second frame), "Ended by
      a key", "A push", "A jab lands" (the actor's offset at the frame's middle)

## 3. Effects, callouts, sides

- [ ] 3.1 The fire, burst and acid layers on canvases placed by the floor `MapCanvas`'s `cellRect()`, laid 0.02 over
      the floor (the fire's glow added), uploaded only while they run and at their own step
- [ ] 3.2 Embers: an instanced mesh of small squares rising from each burning cell as the front reaches it, for
      `FLARE_MS`; a few for standing flames
- [ ] 3.3 Shots: the glyph on a sprite, 0.7 over the floor, along its line over its `ms`
- [ ] 3.4 Callouts: tags 1.6 cells over each TOP cell, unlit, drawn last
- [ ] 3.5 The side overlay: cards unlit in the side's colour, the ring twice as thick, the tag 1.5 times bigger
- [ ] 3.6 `Map.svelte`: the flat canvases not painted while 3D shows, painted at once on switching back
- [ ] 3.7 Browser tests (`web`, skipped when the renderer can't draw): "A knockdown", "A firebomb" (the floor lit
      near the fire: the 3D canvas's test hook), "A thrown knife" (the sprite's place at the half time), "A miss
      called out", "Sides shown", "Back to flat after a turn"
- [ ] 3.8 `npm run build` (the committed bundle); `npm test`

## 4. The default and the docs

- [ ] 4.1 `engine/settings.py`: `map_3d()` true unless the key is `false`; `schemas/settings.json`'s description
- [ ] 4.2 Tests: "Left out", "Switched off", "Written, the rest kept"
- [ ] 4.3 `docs/manual/screenshots.py`: the fight-map recipes (`fight`, `placement`, `move-preview`, `then-preview`,
      `ai-suggestion`, `big-map`, `overview`, `levels`, `threat-overlay`, `ground-marks`) set `map_3d` false in their
      scratch data root; `map-3d` stays 3D; rerun `--only map-3d`
- [ ] 4.4 The manual: `docs/manual/map.md` (3D by default, motions and effects in 3D, `3` back to flat);
      `uv run python docs/manual/generate.py`
- [ ] 4.5 `docs/dev/web.md`: the 3D view's motions (the frames' `living` and `floor`, the effect clock, strikes from
      flashes, the effect canvases as textures) and what bit
- [ ] 4.6 `uv run python tests/select.py --run` within the five-minute budget; `uv run ruff format . && uv run ruff
      check --fix .`
