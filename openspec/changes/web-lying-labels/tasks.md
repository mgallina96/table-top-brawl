## 1. Server: who lies, and to which side

- [ ] 1.1 `layers.ground_layers()`: `lying` (`[col, row, key, side]`, the window and one cell round it) from the
      fighters prone (`R.has_cond(c, "prone")`), asleep, and the bodies `draw.bodies()` draws; `living` entries gain
      the fighter id as a third element; `kit.Map` and `web/tree.py` carry the field
- [ ] 1.2 The side: the fight presenter (and the replay viewer) keeps `{fighter id: side}`, set when a state change
      makes a fighter lie (sign of their column minus the actor's; 1 for 0, no actor, or themselves), dropped when
      they stand; default 1
- [ ] 1.3 Held back during a motion with `ground` (the motion's end patch brings it)
- [ ] 1.4 Tests: "Knocked down to the left", "Dropping prone", "Still on their side after a crawl", "Asleep and dead",
      "Held back during a motion", "An old client" (tests/test_web_mapview.py, next to the ground-layer tests)

## 2. Client: a label on its side

- [ ] 2.1 `web/client/src/lying.ts`: per key the angle on the client's clock (tip over / get up in `TIP_S` 0.3 s,
      ease-out with a small settle; no animation at the first draw or for a key coming back into the window), and
      whether anything still turns
- [ ] 2.2 `grid.ts`: a lying cell's label bitmap drawn rotated about the cell's centre in the label pass; the map
      repaints every frame while a label turns (with `Ground.young()`); `protocol.ts` and `kit/Map.svelte` take
      `lying`
- [ ] 2.3 Tests (web/client/test/lying.test.ts, on a real canvas as ground.test.ts): "Tipping over", "Getting up",
      "Already down"; a Chromium test: "A label on its side in a real browser"
- [ ] 2.4 Rebuild and commit the bundle (`npm run build`)

## 3. Docs

- [ ] 3.1 `docs/dev/web.md`: `lying` and the side rule next to the ground layers
- [ ] 3.2 `docs/manual/map.md`: the browser paragraph (fighters on the ground lie on their side, tip over and get
      up); no screenshot recipe changes (the manual's pictures are the terminal's)
