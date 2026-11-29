## 1. Schema, command and events

- [x] 1.1 `schema.py`: `hits` (2..6) and `spread` (needs `hits`) with `Field` descriptions; refuse `hits` on self
      actions and the steps listed in the spec (naming the step); editor fields follow from the schema
- [x] 1.2 `state.py`: `Command.targets` and `Command.aims` (normalised: `target` = `targets[0]`, `aim` = `aims[0]`);
      the command log saves them only when they differ from "all on target / aim"; old logs replay unchanged
- [x] 1.3 `events.py`: `HitBegins(actor, target, aim, hit, of)` and `HitLost(actor, target, hit, reason)`, following the
      event recipe in `docs/dev/engine.md` / `docs/dev/narration.md`
- [x] 1.4 `steps/query.py`: `Q.hits(a)`, `Q.spread(a)` (cached as the rest of `Q.plan()`)

## 2. Resolution

- [x] 2.1 `why_not()`: targets/aims longer than `hits`, a second distinct target or aim without `spread` ("this action
      strikes one target" / "one place"), each target and each aim checked as `target` / `aim` are
- [x] 2.2 `_resolve_multi()` for opponent actions: per hit `HitBegins`, the re-check (dead, fled, out of range →
      `HitLost`), `_contest()` on a replaced ctx (charge on the first only), `_hit_lands(own=None)` or that hit's
      `on_miss`; then the actor's own steps once and `close()`; `result` the best, `target` the first
- [x] 2.3 `_resolve_area()` factored into a per-shell body: per shell `HitBegins`, the catch (nobody → `HitLost`
      `nobody`), its attack, defenses, its own damage (`extras["area_damage"]` cleared between shells), pushes from its
      origin; cost, own steps, `close()` once. A one-shell area's events unchanged (existing area tests pass)
- [x] 2.4 `fights-resolve act`: `--targets ID,ID,...` and `--aims X,Y;X,Y;...`; `docs/manual/command-line.md`

## 3. Narration

- [x] 3.1 `narration.py`: one sentence per hit or shell in `beat()` / `narration_line()`, a lost hit's line, the
      summary's count in words (no digits, no "turn"); `HitBegins` / `HitLost` in the event table

## 4. Animation and marks

- [x] 4.1 `build_animation()`: split at `HitBegins`; per hit its target's flash (HIT_BG, CRIT_BG, new MISS_BG), its
      pushes, HIT_GAP; per shell its `Flew`, a flash on each one its `Attacked` events name, its pushes; lost hits no
      frames; one-hit frames unchanged
- [x] 4.2 `marks.fire_areas()` / `fiery()` / `bursts()`: each shell's fire and gore at its aim and on its frames
- [x] 4.3 Web: check the replay and the fight in the browser show the shells in sequence (rebuild the bundle only if a
      new frame field was needed)
      (done after the merge: a spread flurry's replay frames checked — a miss flash on the first target, a gap,
      then a hit flash on the second; the canvas played it, too fast for screenshots to show; no bundle change)

## 5. Screen

- [x] 5.1 Presenter `turn.py` / `logic.py`: a `hits` selector part for a `spread` opponent action (rows per hit after
      the first, candidates the fighters the action could be taken against, default the selected target); the command
      carries `targets`; a map click fills the next row
- [x] 5.2 The aiming flow for a `spread` area: one aim per shell, confirm sends the rest onto the first; the command
      carries `aims`
- [x] 5.3 `docs/manual/fight-screen.md` (the turn panel, "Aiming an area"); rerun the screenshot of the turn panel only
      if it visibly changes

## 6. AI and balance

- [x] 6.1 `expect.py`: a multi-hit action valued as its hits in order on the target as the earlier hits leave it; an
      area one per shell
- [x] 6.2 `ai.py`: candidates "all on X" and, for `spread`, the split over the two best foes / the two best aims
- [x] 6.3 `balance.py`: action figures multiply by `hits`; `scenario()` gives a `spread` action a second foe in reach
- [x] 6.4 Refreeze the AI snapshots (`uv run pytest tests/test_frozen_ai.py --snapshot-update`, that file only)

## 7. Content

- [x] 7.1 Base common `flurry` (spec values) in `data/settings/base/common/actions/actions.json`, mirrored into
      `.claude/skills/brawl-character/references/common_actions/`; the test fixtures' pool if it mirrors base
- [x] 7.2 `barrage` on the Mortar in `data/settings/modern-city/common/creatures/soldiers.json` (spec values)

## 8. Tests (one per Scenario)

- [x] 8.1 `tests/test_multi_hit.py`: fields (three hits valid, a barrage valid, too many, spread needs hits, no
      clinching twice); targets (unassigned to the first, one target only, a second out of reach); contests (one lands
      one misses, own damage, crit on the second, spread over two, cost once, own step once, same as one hit); area
      hits (three shells two places, nothing left to hit, one place only); lost hits (pushed out, dead, down but a
      target); narration (two blows told, a blow lost); the command line; `expect()` (two hits worth more); the AI's
      split candidate; flurry in the pool
- [x] 8.2 Animation tests (two flashes in order, shells one after another, one hit unchanged) beside the existing
      `build_animation()` tests
- [x] 8.3 Presenter tests in `tests/present.py`'s harness (the second hit picked, two shells aimed)
- [x] 8.4 `tests/test_shipped_data.py`: barrage in the shipped data (and the mirror check passes)
- [x] 8.5 Add the new test file to `RULES` in `tests/select.py` for the touched paths; the selection runs within budget

## 9. Docs

- [x] 9.1 `docs/manual/actions.md` (a "Several hits" section beside "Area actions"; fields), `docs/manual/rules.md`
      (how the hits resolve); rerun `uv run python docs/manual/generate.py`
- [x] 9.2 `docs/dev/engine.md`: the multi-hit walk (what runs per hit, per shell and once; dice order; the ctx copy and
      `area_damage` pitfall); `docs/dev/web.md` / the animation notes if the frames' grouping needs a word
- [x] 9.3 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green
