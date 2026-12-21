Needs `map-3d-motion` archived (its "Effects in 3D" in `openspec/specs/web-map-3d/spec.md`). Read `design.md`, then
`map3d/scene.ts` (`effects()`, `dropEffects()`, `setEffectPlanes()`, `setEmbers()`, `setGround()`), `map3d/embers.ts`,
and the flat layers' plans: `fire.ts` (`plan()`, `planStanding()`, the tongue's flicker in `draw`), `bursts.ts`,
`acid.ts`, `shots.ts`, `gore.ts` and `ground.ts` (`sprayDrops()`, the young marks' `born`). No host change: if one
seems needed, record why in the design's "What changed in practice".

## 1. The plans the two views share

- [ ] 1.1 `gore.ts`: pull the splash's, the splat's and the debris's seeded pieces out of their drawing into
      `splashPlan()`, `splatPlan()`, `debrisPlan()` (the same `r()` calls in the same order), the drawing calling them;
      each gore drawing's flying pieces exposed with their flat landing time (a cone's at 0.25 s, a swoosh drop's at
      its sweep time, a spurt's `t + SPURT_FLIGHT_S`, lumps' `LUMP_FLIGHT_S`, a splash's 0.2, a splat's 0.12,
      debris's 0.25) and their start place
- [ ] 1.2 `ground.ts`: `Ground.airborne` (default false): a fresh mark's flying pieces drawn only from their landing
      time, settled; the rest of the mark as today; a way for the scene to read each fresh mark's `born` and plan
- [ ] 1.3 Client tests (vitest, `web/client/test/ground.test.ts`): the flat drawing of a fresh splash, splat and
      debris unchanged by the pull-out (the same pixels at 0.05 s, 0.1 s and settled); "A stab's spurts" (with
      `airborne`, the floor shows none of a spurt's drops before they land, and the settled drawing at 1 s is the flat
      one); "An old mark" (with `airborne`, a mark before `fresh_from` is drawn whole at once)

## 2. The pieces, without three.js (`web/client/src/map3d/vfx/`)

- [ ] 2.1 `arc.ts`: the `Pieces` pool (preallocated `Float32Array`s: place, size, colour and alpha, spin, kind; a
      count; `push` refusing past `MAX_VFX` 8192; reset per frame), the parabola `h(k)` (`ARC` 0.35), the grain's
      rounding (`GRAIN` 16)
- [ ] 2.2 `flames.ts`: per burning cell of each fire, its four tongues at `now` (base, height `TONGUE_HEIGHT` 0.7 times
      the flat length with the flat flicker, lean `LEAN` 0.35 rad along the flat direction, heat) and its glow
      square; standing flames upright at `standingHeat()`; the flame atlas drawn once by a pure function in the flat
      flames' four colours
- [ ] 2.3 `gore.ts`: a fresh mark's flights from 1.1's plans (leave, land, from at `LAUNCH` 0.8 or 0.15, to, cube
      edge, the mark's fresh ink and material, the lumps' tumble), the wall's edge from `toEdge()`; nothing for a mark
      before `fresh_from`; with the gore flag off, a `spray`'s cone only
- [ ] 2.4 `dust.ts`: a dust burst's specks (`speckAt()` across, rising to `DUST_RISE` 0.45), its chips' arcs from 0.3
      up, a crack's square 0.8 over its cell and its fade
- [ ] 2.5 `acid.ts`: a spray's droplets (`dropAt()` across, the arc from `MOUTH_HEIGHT` 0.9 up), their three trail
      specks, the landed blots fading over `SPLAT_MS`, a burn's rising fizz and its green flush
- [ ] 2.6 `shots.ts`: a shot's trail of `SHOT_TRAIL` (6) specks over `STREAK` behind its head, never behind its start
- [ ] 2.7 `vfx/index.ts`: the planner the scene holds: `start(effects, t0)` (plans made once per effect),
      `marks(fresh)` (from the Ground), `drop()`, `write(now, pieces)` (every kind in plan order into the pool, ended
      plans dropped)
- [ ] 2.8 Client tests (vitest, `web/client/test/vfx.test.ts`, one per scenario): "The same for every viewer", "Ended
      by a key" (the planner after `drop()` writes nothing), "Past the cap" (9000 pieces asked, 8192 written, the
      first in plan order), "The front reaches a cell", "Only the area", "Leaning with the breath", "A burning tile",
      "A stab's spurts" (leave times and places, landings, heights), "Overkill lumps", "A slash's cast-off", "Bone,
      not blood", "Blood against the wall", "An old mark", "Gore off", "Shoved into the wall", "A squeeze", "The
      spray", "A burn", "A thrown knife" (the trail at 150 ms)

## 3. The scene

- [ ] 3.1 `map3d/vfx/draw.ts`: the four meshes (lit cubes, lit specks turned to the camera, additive flame quads and
      glows with the atlas on nearest filtering, additive trail specks), instanced attributes over the pool's arrays,
      the draw range set each frame, hidden when empty; the lit ones through the scene's light shader
- [ ] 3.2 `map3d/scene.ts`: the FireLayer, BurstLayer and AcidLayer, `Layered`, `setEffectPlanes()` and the `uploads`
      hook removed; `effects()` starts the planner and calls `light.addEffects()` for the fires (the `fireLit` hook
      kept); `dropEffects()` drops it; the standing flames from `d.flames` into the planner, drawn again at most every
      `STANDING_STEP_MS` while only they move; the scene's Ground `airborne`, its fresh marks handed to the planner;
      the crack's canvas drawn by `bursts.ts`'s crack drawing; the embers unchanged
- [ ] 3.3 Dataset hooks on the 3D canvas: `vfx` (`tongues,glows,cubes,specks,trail`), `vfxMax`, `airborne`, `planes`;
      `shots` gains each flight's trail (`x,y,z` of its specks after a `|`); `measure("vfx", ...)` round the write
- [ ] 3.4 Browser tests (`web`, `tests/test_web_map_3d.py`, skipped when the 3D canvas's `mode` isn't `gl`; hooks
      recorded on every display frame with `record()`): "A firebomb" (`test_a_firebomb_in_chromium` changed:
      tongues and glows seen, embers, `fireLit`, `planes` 0, no `uploads`), "A thrown knife" (the same test: the
      flight at 0.7 and its trail behind it on the line), "Ended by a key" (a key during the firebomb: `vfx` all zero
      from the next recorded frame), "A stab's spurts" (the gore flag on, a stab in 3D: `airborne` above 0, then 0
      with the floor drawn again), "The flat map keeps its look" (the map flat, a firebomb: the flat map draws, no 3D
      canvas)
- [ ] 3.5 `npm run build` (the committed bundle); `npm test`

## 4. Docs and the run

- [ ] 4.1 The manual: `docs/manual/map.md`'s 3D section (flames rise, blood and chips fly and land, dust rises, acid
      arcs, shots trail; the flat map as before); `uv run python docs/manual/generate.py`; `uv run python
      docs/manual/screenshots.py --only map-3d` (kept as is if the picture is unchanged)
- [ ] 4.2 `docs/dev/web.md`'s "3D view" section: the effects are the scene's own pieces from the flat plans (the
      "Effects are the flat layers on textures" note replaced), the pool and its cap, gore on the marks' clock and
      `Ground.airborne`, the new hooks (`uploads` gone), what bit; the measured costs in the design's "What changed in
      practice"
- [ ] 4.3 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` within the
      five-minute budget
