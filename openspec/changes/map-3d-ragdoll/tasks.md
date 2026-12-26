## 1. The file

- [ ] 1.1 `parts` in `portraits.py`: parsed, checked, in `wire()`; the errors name the piece; rerun `schemas/generate.py`
- [ ] 1.2 A fixture portrait with parts in `tests/fixtures/data/`; tests for the scenarios of "Portrait files" and "Portraits sent with the map"

## 2. The importer

- [ ] 2.1 `portraitmaker.py`: the cut, from `prototype/parts.py.txt` on the shipped importer's own steps (`figure_of()`, `tones()`, `reduce()` at twice the detail); the default outlines, joints and `stand` as fractions
- [ ] 2.2 `portraiter.py`: `--t-pose`, the hints' `t_pose`, keeping or dropping the parts, the preview with the parts and falls
- [ ] 2.3 Tests on figures drawn in the test, one per new scenario; the face rule on the head piece

## 3. The record and the wire

- [ ] 3.1 `fell` written by the session after a turn, beside the marks; one rule for the side, shared with `remember_sides()`, which then takes a body's side from `fell`; dropped when they get up and where `died_at` is
- [ ] 3.2 `falls` in `ground_layers()`, `kit.Map`, `tree.py` and `HELD_LAYERS`; the replay viewer too (its states must have `fell`)
- [ ] 3.3 Tests for "A fall is recorded" and "Falls sent with the map"; check that the AI's frozen snapshots don't change

## 4. The fall and the card

- [ ] 4.1 The solver, from `prototype/sim.js.txt`, from standing and from lying, in its own module with no three.js and no clock; vitest for "The fall"
- [ ] 4.2 The mosaic of a pose (samples, votes, the arms' shadow, the rim); its tests
- [ ] 4.3 The gore on the parts: the starting pose stained by the card's painter and carried back onto the pieces; a test for each scenario of "The ragdoll keeps the card's gore", and a look at a bloody, burnt fall in a real fight
- [ ] 4.4 `scene.ts`: the fall on a card, standing or already lying alive, the settled body and its cache, the border, the click, levels, the transition; a card's rebuild for new soil keeps the pose
- [ ] 4.5 A canvas hook for the falls (`key,running or rest`) for the browser tests; tests for "The ragdoll in 3D" and "A fallen body is a card", one of them in Chromium (`web`), waiting on the hook
- [ ] 4.6 Rebuild the bundle

## 5. Content and docs

- [ ] 5.1 Hatsumi Masane's parts, from the T-pose `HatsumiMasane_Pose.png` in the main checkout's root (the two pictures' names are swapped: `HatsumiMasane_TPose.png` is the portrait's). The hints are `parts.py.txt`'s and `tune2.py.txt`'s numbers (the archived `fighter-portraits` change). The portrait's `rows` and `palette` must not change. Compare with `prototype/parts.png`, and falls in a real fight with `prototype/ragdoll.html`
- [ ] 5.2 The manual: `map.md` (a death in 3D), `command-line.md` (`--t-pose`, what a good T-pose is, and that a skirt or a long coat isn't handled yet), `settings.md`; rerun `docs/manual/generate.py`, and a screenshot only if one shows it
- [ ] 5.3 `docs/dev/web.md`: limits that keep momentum, why the mosaic is drawn again, soil on the parts, the hook; `docs/dev/engine.md`: `fell`. Remove `next_features/13_portraits_ragdoll.md` and its line in the README there
- [ ] 5.4 `uv run ruff format . && uv run ruff check --fix .`, the client's tests, and `uv run python tests/select.py --run` green
