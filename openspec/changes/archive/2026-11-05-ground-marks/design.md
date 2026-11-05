## Context

The map is drawn by `fights.present.map.draw.map_text()`, cell by cell through `draw_cell()`. The layers are:

1. the tile;
2. the light;
3. on a dark map, the unlit dimming;
4. the overlay (threat, sight);
5. the condition marker;
6. the selection;
7. the content (fighters, bodies, objects, path marks);
8. the callouts.

The web front end copies these cells exactly (`web-mapview`).

A fight is a `FightState` value. `turns` and `scenario` are already carried for the screen and never read by the
rules. The session is the only thing that writes the state. Every change goes through `Session._commit()`, and
`R.replay()` rebuilds a fight by running each log entry through `apply_entry()` and the `OPS` table, so anything kept
in the state must come out the same on that path.

A prototype settled the look:
- the browser prototype, https://claude.ai/artifact/FD2yEKqHVKjaFdrKyT9Yfc, whose source is
  `openspec/changes/web-ground-layers/prototype.html`. Its "Terminal cells" look is this change's drawing.

The user chose: marks are stored in the state and never fade, they are drawn at 0.65 opacity, the newest mark is on
top, marks are hidden under raised (blocking) cells, and animations play whatever the OS's reduced-motion setting is.

## Goals / Non-Goals

**Goals:**

- Marks that follow from what happened in the fight, kept in the state, and the same after replay, undo and fork.
- One drawing for the TUI and the web cells: a mark tints the cell and shows a glyph on bare floor, and fog veils the
  map and drifts.
- No rule, AI decision or narration changes.

**Non-Goals:**

- Shapes finer than a cell, alpha blending and smooth animation on the web. Those are `web-ground-layers`.
- Marks that fade or get cleaned up.
- Fog that blocks sight. That would be a rule and a separate change.
- Marks on top of raised cells, such as fire charring a table top.
- An in-game switch for animations.

## Decisions

### Marks live on `FightState`, written by the session, never by `resolve()`

`FightState.marks: tuple[dict, ...] = ()`. The new marks are added by `marks.stain(before, after, outcome, command)`,
a pure function in a new Textual-free module, `src/fights/engine/marks.py`. A small helper in `session.py` returns
`after.replace(marks=...)`, and both paths call it:

- `Session._play()` and `Session.upkeep()`;
- the `act` and `upkeep` operations in `OPS`, so `R.replay()`, `undo()` (which replays from the opening) and forks
  rebuild the same marks.

Alternatives considered:
- Writing marks inside `resolve()`: this puts display data into the rules. The AI's playouts would carry the marks,
  and the frozen snapshots would compare them.
- Rebuilding the marks from the whole log on each draw: no state change, but a replay on every redraw, and a viewer
  that holds only a state (`fight.state` alone, a save) could not draw them.

`FightState._fields()` includes `marks`, so the replay requirement ("the replayed state equals `fight.state`") checks
them.

### What a mark is

A mark is a record `{"at": [x, y], "kind": k, "seed": n}`, plus `"dir": [dx, dy]` for a `drip` or a `spray`, and
`"origin": [x, y]` for a `scorch` made by an area action. The cells are file cells (`R.from_cell()`, as the ground
keeps them). The kinds and their sources (`s0` is the state before, `s1` the state after):

| Kind | Made by |
|---|---|
| `drip` | each cell of a `Moved.path` walked by someone bleeding in `s0` (`R.bleeds()`); `dir` is the step |
| `blood` | `Damaged(cause="bleeding")`, on the fighter's cell in `s1` (else in `s0`) |
| `spray` | `Attacked(result="crit")`, or `Damaged(cause="hit")` with `amount * 4 >= max_hp` (`HEAVY_SHARE`). It goes on the target's cell plus the direction away from the attacker (the event's `actor`, or the `AreaStruck` origin), or on the target's own cell when that cell blocks or is off the map. `dir` is that direction |
| `pool` | `Died`, on the `died_at` in `s1` |
| `scorch` | each cell of an `AreaStruck` whose action is fiery, with `origin`; and the `to` of an `ObjectThrown` whose item inflicts `burning` |
| `singe` | each cell of a `Moved.path` walked by someone burning in `s0`; `Damaged(cause="burning")`; `ConditionApplied(condition="burning")`; `TerrainEffect` whose `conditions` hold `burning` (on its `at`) |

"Fiery" means that the action's steps give `burning`, or that the object the actor holds in `s0` (the thrown one)
has `burning` in its `inflicts`. That is how `lob_firebomb` works: its molotov has `"inflicts": ["burning"]`.

Rules over the list:
- A mark on a blocking cell, or off the map, is not made.
- A new mark on a cell that already holds a mark of the same kind replaces it and moves to the end, so a fighter who
  stands and bleeds doesn't add a record each turn.
- The list keeps at most `MARKS_MAX = 400` records; past that, the oldest are dropped.
- The order of the list is the order of the stack: the newest is last.

`seed` is `zlib.crc32` of `f"{no}:{x}:{y}:{kind}"`, where `no` is `s1.turns.no`, or 0 when the state has no turns.
It is stable for a given log and differs between turns. The TUI uses it to pick between glyphs, and the web uses it
for the shapes.

### Drawing: one layer in `draw_cell()`, a fog pass in `map_text()`

- `map_text(..., marks=state.marks, fog=fog_of(grid, scenario), fog_phase=...)`. The defaults draw nothing, so every
  other caller and the frozen drawings are unchanged.
- For each cell, `_Cells` takes the last mark on that cell (the newest).
- `draw_cell(..., ground_mark=(kind, seed))` mixes the mark's colour into the background after the light and the
  unlit dimming, and before the overlay, by the kind's share times the opacity. The default shares (at opacity 1)
  come from the mockup:

  | Kind | Colour | Share |
  |---|---|---|
  | `blood`, `drip`, `spray` | `#6a0d0d` | 0.55 |
  | `pool` | `#6a0d0d` | 0.75 |
  | `scorch` | `#060403` | 0.9 |
  | `singe` | `#060403` | 0.7 |

- The glyph on a floor cell with no other content is the lowest entry in `_ground_content()`, under bodies, objects
  and path marks:
  - `drip`: `, ` or ` .`
  - `spray`: `, `
  - `blood`: `░ `
  - `scorch`: `∴ ` (at an area's `origin`) or `: `
  - `singe`: `. `

  The seed picks between the variants. Blood glyphs are `#b02020`-ish and scorch glyphs are ember `#7a3a12`-ish,
  both faded by the opacity.
- The tileset key `marks` sets `opacity` (default 0.65), `blood` and `scorch` colours, and the glyphs per kind.
  `lint_tileset()` checks it: an opacity in 0 to 1, colours as `#rrggbb`, single-width glyphs.
- Fog is the last pass of `_cell_look()`, before the callouts:
  - it mixes the cell's foreground and background toward `fog.color` (default `#b8c2ca`) by
    `density × (0.25 + 0.75 × smoothstep(noise(x + phase, y × 1.6)))`;
  - a fighter's label takes 0.35 of that share on its foreground, so it stays readable;
  - on an empty floor cell where the share is over 0.55, it draws `░░`;
  - the cursor, the destination and the selection backgrounds stay above the fog;
  - `noise()` is a fixed sum of sines, deterministic.
- `fog_phase` comes from `MapState`. It has a fog clock that, while the map is showing and the map has fog, adds
  `FOG_STEP = 0.4` every `FOG_TICK_S = 1` second. The clock is a timer through the host's hook, so `ManualTimers`
  drives it in tests. The web host's clock is the same, so the browser's patches move the fog too.

Alternatives considered:
- Fog as an overlay hook: the overlay sits under the content, and fog must veil the content too.
- Animating the fog at 60 fps in the TUI: it would repaint the whole pane; one step a second is enough in a terminal.

### Fog in the data

`Map.fog` and `Scenario.fog` are `{"density": float in (0, 1], "color": "#rrggbb"?}`. A scenario's `fog` wins over
its map's, and `"fog": false` in a scenario clears the map's. A peace-mode or world scene uses its map's fog. The
schema rejects a density outside (0, 1] and a colour that isn't `#rrggbb`.

## Risks / Trade-offs

- [Marks bloat `fight.state` in a long fight] → The cap of 400, and the same-kind replacement on a cell.
- [A mark under a fighter hides the fighter's condition marker] → The condition marker (`mark_bg`) is drawn after
  the ground mark and replaces the background, so a bleeding fighter still shows `BLEED_BG`.
- [Fog makes the map harder to read] → It is opt-in per map or scenario, labels keep most of their colour, and the
  selection stays above it.
- [The extra timer makes fight-screen tests flaky] → The clock runs only when the map has fog. Fixtures without fog
  start no timer, and tests with fog step it through `ManualTimers`.
- [Replay of old fights] → Old logs replay with marks computed now. Their `fight.state` has no `marks` and reads as
  `()`, so a replay of an old fight gives marks its saved state lacks. `R.replay()` compares only on demand (the
  spec's scenario plays a new fight), so this is acceptable; reading an old state never fails.

## Migration Plan

None. `marks` is optional in `fight.state` (absent means none) and `STATE_VERSION` stays 7. An old program ignores
the key.

## Open Questions

None. The look and the defaults were settled with the prototype.

## What changed in practice

Decided while implementing, where the artifacts left a gap:

- **`map_text(ground_marks=)`, not `marks=`.** `map_text()` already had a `marks` parameter (the turn's path marks,
  `preview_marks()`), so the state's marks go in as `ground_marks`, with `fog` and `fog_phase` beside them.
- **Cells.** In a state a mark's `at` and `origin` are engine cells (tuples, like the ground's) and `dir` a tuple;
  `fight.state` writes them as files do (`marks.record()`, read back by `marks.from_record()`). The seed hashes the
  file cell's x and y. `marks.KINDS`, the record's keys and the tileset's `marks` key are as the specs say, for
  `web-ground-layers`.
- **Who clears them.** A map change (the `map` entry) and a reset (`reset`) clear the marks: their cells mean
  nothing on another map or in a fresh fight. `ai_view()` strips them, and `Scene.freeze()` copies the origin's
  through (like `turns`), so the rules' own states keep them unread. The frozen AI snapshots didn't change.
- **The sources, precisely.** A spray starts from the target's cell before the turn and points away from where the
  attacker struck from (the end of their move before the action, else their cell before the turn), the 8-way sign of
  the difference; on the area's origin it has `dir` (0, 0) and lands on the target's own cell. A heavy hit is
  `amount * HEAVY_SHARE >= max_hp` with `HEAVY_SHARE = 4`. An `ObjectThrown` scorches only when the turn has no
  `AreaStruck` (a lobbed bottle's burst already scorches its cells, and its landing would replace the origin's
  record). "Fiery" walks the action's steps (not its `requires`) for `burning` under `cond`, `condition`,
  `conditions` or `inflicts`. A move the engine records as a jump (`how: "over"`, a path of its end cell only) leaves
  one drip: the marks follow the events.
- **The look, from the prototype's `tuiCell()`.** The fog's share takes 0.6 on the background and 0.8 on the glyph
  (a label 0.35, so the spec's 0.6 share mixes a fighter's label by 0.21); `smoothstep()` includes the prototype's
  ramp (`(n - 0.3) / 0.45`, then 3t² - 2t³). Thick fog's `░░` is drawn in `#e6ecf0` mixed 0.35 into the fogged
  background. A body's label counts as a person's. A style with no colour of its own (the ascii tileset's) keeps it
  under fog; a cell with no background mixes from `BASE_BG`. A pool has no glyph (the prototype draws none); the
  scorch's glyph list is "the first at an area's origin, the rest elsewhere" (`["∴ ", ": "]`). A blood glyph's colour
  follows the tileset's `blood` (half way to `#b02020`); a scorch glyph's is the prototype's ember, fixed. The mark's
  glyph is drawn by `draw_cell()` when the cell is bare floor with no content, which is the lowest entry of the
  content as `_ground_content()` would give it.
- **The fight's fog.** `Board.map_fog()` is `fog_of(grid, scenario)` with the scenario file the fight started from
  (`FightLogic.scenario_record()`, read once from its saved path), so a resumed fight has the same fog. A peaceful
  place or a world scene gets its scenario's fog when that file sets one, else its map's.
- **The clock.** `MapState.fog_clock(on=)` is one timer at a time (`FOG`), re-armed by each redraw while
  `Board.fog_shown()` holds (the map has fog, is displayed, the pane or the big map shows), so it stops by itself.
  The placement screen draws the marks and the fog at the map's phase but runs no clock of its own.
- **The editor.** The density is a choice of 21 values (0 for no fog, then 0.05 to 1); the colour a text field whose
  text is written only once it is a whole `#rrggbb`. The scenario's "fog" mode starts at density 0.5, and a density
  of 0 there goes back to "as the map". The map's undo keeps `fog`. The helpers both forms share are
  `src/fights/present/editor/fog.py`.
- **The tileset key.** `marks.glyphs` takes only the six kinds, each a non-empty list of two-character glyphs.
- **The screenshot.** The `ground-marks` recipe plays its turns through the session with scripted dice (forced, at
  set cells: a bleeding walk, a crit, a lobbed firebomb) and shoots the big map; it stops the fog's clock and the
  reach's shading first, so the shot doesn't depend on the run's timing.
