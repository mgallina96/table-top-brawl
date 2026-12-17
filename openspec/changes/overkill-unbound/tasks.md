## 1. The flag

- [ ] 1.1 `settings.gore_overkill()` beside `gore()` (shared reading), `layers.ground_layers()`, `kit.Map`, the web tree
      and the replay viewer carry it; the client reads it (missing: false) into `GoreScene` and the cache keys
- [ ] 1.2 `"gore_overkill": true` in `data/settings.json`
- [ ] 1.3 Tests: "Sent beside gore", "Anything but true", "Gore off"

## 2. The raised caps

- [ ] 2.1 `gore.ts` / `ground.ts`: `lumpCount()`, `lumpPlan()`, `sprayScale()`, `heavyScale()`, `sprayDrops()`,
      `sprayReach()` per the design, today's caps the default; the `lumps` shape's own `reach`
- [ ] 2.2 Tests: "Under the caps nothing changes", "Past the caps it grows", "The caps hold", "Nothing cut at the box",
      "Toggled"
- [ ] 2.3 Rebuild the committed client bundle
- [ ] 2.4 Look at it once in a browser: a kill at today's caps and one at the raised caps, flag on and off, and a
      crowd of kills at the raised caps; lower the raised caps (design, spec) if it stutters

## 3. The narrator

- [ ] 3.1 `marks.py`: the overkill function, sharing the marks' arithmetic
- [ ] 3.2 `narrator.py`: the bands' words, the lines of the request, the finisher's intensity, the blow as the end, the
      autopsy's line, and `SYSTEM`'s rules (fit the injuries to the band; a finisher always stays and is scaled by it;
      the blow itself finishes only without one)
- [ ] 3.3 Tests, one per scenario of `overkill-narration`, with `ScriptedProvider` or the request alone, never the network

## 4. Docs

- [ ] 4.1 `docs/manual/settings.md` (the key, the example line), `docs/manual/map.md` (Gore), `docs/manual/playing.md`
      (the narrator: how a kill's force shapes the prose and the finisher)
- [ ] 4.2 `docs/dev/web.md` (why each factor's curve only changes past its old cap, why the reach flattens) and
      `docs/dev/narration.md` (why the overkill isn't a `Finisher` field)
- [ ] 4.3 `uv run python tests/select.py --run`, ruff
