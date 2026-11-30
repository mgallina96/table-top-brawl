## 1. Traps that push

- [x] 1.1 `vocab.py`: the eight directions. `schema.py`: `PushSpec` (`cells` ≥ 1, `dir`) and `CellEffect.push`.
      `_does_something` accepts a push alone, and `push` on a `shoved` effect is refused. The field reference is
      regenerated (`docs/manual/generate.py`).
- [x] 1.2 `resolve.py` `apply_effect()`: after conditions and damage, push through `push()` with `frm` one step against
      `dir`, then `fall()` on open air. Record the push in the `terrain` record / `TerrainEffect` (cells covered, not
      covered).
- [x] 1.3 A push from an `enter` effect ends the movement, like an incapacitating effect, in every kind of move listed
      in grid-movement. `stay` pushes apply at the end of the turn and in `upkeep()`.
- [x] 1.4 Narration: a trap's push told in its words (the effect's `text`, then the push and any fall), no digits.

## 2. Jumping down

- [x] 2.1 `_jump_aim_problem()`: accept open air on the actor's level, ahead of the blocking check. Other refusals
      unchanged.
- [x] 2.2 `jump()` / `jump_landings()`: on an open-air aim, draw no jump checks, put the actor on the aim, `fall()`,
      no move after. The `Jump` event gets `drop`. Narration: "jumps down".
- [x] 2.3 The CLI's `act A jump --aim X,Y,Z` drops. `options` lists drop aims where it lists jump aims.

## 3. The AI

- [x] 3.1 `expect.fall_events()`: add the landing cell's `shoved` effects.
- [x] 3.2 `expect.cells_events()`: the events of a push effect (its own, plus the push way's `shoved` events and
      falls, weighted by its chance to apply).
- [x] 3.3 Drop links in the goal field (`DROP_STEPS` = 6 per level, in one place). Drop moves are listed only when the
      drop's landing beats the way without it. `jump_parts()` values a drop as one sure landing.
- [x] 3.4 Refreeze the AI snapshots if they move (`uv run pytest tests/test_frozen_ai.py --snapshot-update`, that file
      only).

## 4. Screens

- [x] 4.1 Fight screen (`present/fight/board.py` and the details): open-air drop cells shaded, and the drop's details
      line from the fall's constants.
- [x] 4.2 Map editor (`present/editor/`): `push` in the effects dialog (cells and direction), the schema's messages,
      and the push in the summary line.

## 5. Content

- [x] 5.1 Tiles: a spring plate and spikes in base's tilesets, if missing (each tileset that the lint requires).
- [x] 5.2 The Gauntlet map in `data/settings/modern-city/maps/`, following design.md's layout rules (sections, walled
      pit rooms with a stair at each section's end, spike-free walkways, no lint warnings).
- [x] 5.3 The Gauntlet scenario: `finish` for `players`, one to four slots on the start platform, and a briefing.
- [x] 5.4 A `.scratch/` auto-play: an AGI 7+ runner and an AGI 2–3 runner from the shipped roster run it. Check that
      the strong one jumps the pillars and the weak one drops and comes back up. Tune `DROP_STEPS` or the layout only
      if not.

## 6. Docs

- [x] 6.1 `docs/manual/`: the maps page (`push` on effects: directions, ends the move, chained pushes refused), the
      actions page (jumping down), the scenarios page (The Gauntlet as an example of sections and pits), the fight
      screen page (aiming a drop), the map editor page (push in the effects dialog). Run `generate.py`, and rerun
      screenshots only where a shot changes.
- [x] 6.2 `docs/dev/`: engine.md (a push effect reuses `push()` with a synthetic source cell; why `shoved` pushes are
      refused; the push on entry is an interruption), ai.md (drop links, drop listing, falls priced with their
      landing).
- [x] 6.3 Record any decision taken in practice under "What changed in practice" in `design.md`.

## 7. Tests (one per Scenario; fixtures under `tests/fixtures/data/`, e.g. extend `maps/course.json` or add a small
      `maps/gauntlet_bits.json`)

- [x] 7.1 grid-movement: the spring plate, off the walkway, against the wall, kept their feet, push only, no chained
      pushes, spikes below.
- [x] 7.2 jumping: aimed at the air (and the existing what-a-jump-may-cross tests updated), skipping the section,
      onto the spikes, no move after a drop, told.
- [x] 7.3 fight-ai: not onto the spikes, a runner minds the spikes, round the plate, a plate against a wall, can't make
      the pillars, can make the pillars, no goal no drop.
- [x] 7.4 fight-screen: looking down (presenter harness).
- [x] 7.5 editor: a spring plate, not on shoved (presenter harness).
- [x] 7.6 obstacle-courses: shipped and clean, every fall leads back, a fall loses the section not the course,
      somebody gets through (`slow` if over 5 s). Only these read `data/`, in `tests/test_shipped_data.py`.
- [x] 7.7 `tests/select.py` RULES cover the new tests, and the selection stays within the five-minute budget.
