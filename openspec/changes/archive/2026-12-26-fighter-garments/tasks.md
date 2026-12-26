## 1. The file

- [x] 1.1 `portraits.py`: `MAX_COLOURS` 32, digits `0`-`9a`-`v` (capitals still read), `MAX_PART` 384, `parts.garments` checked, in `wire()`; the errors name the garment; the docstring; rerun `schemas/generate.py`
- [x] 1.2 A fixture portrait with garments in `tests/fixtures/data/`; tests for the scenarios of "Portrait files". The old fixtures stay as they are and still load

## 2. The importer

- [x] 2.1 128 rows, 32 colours, one-digit writing; the face's blur of `prototype/wide.py.txt`; the face's share of the palette; tests on drawn figures ("The portrait importer", "A face suggested, not drawn"). Keep the parts only when palette and height are the same
- [x] 2.2 The hints `skin` and `face_outline`, for both pictures: checked in `check_hints()`, used in `tones()` and `face_area()`; tints evened among like colours when `skin` is given; no skin colour outside them; low tints on near-white cloth dropped. Tests for "Clothes keep their colours"
- [x] 2.3 `t_pose`'s `garments` and `hem`: the garments cut, the lining filled, the thighs made up, the hair's end where it differs. Tests for "Garments from the T-pose"
- [x] 2.4 The preview with the garments: the pieces and, drawn plainly, the falls

## 3. The fall

- [x] 3.1 The garments' nets in a module of their own beside `ragdoll.ts` (no three.js, no clock), from `prototype/sim.js.txt`, with their own chances from the seed; the closed garment's knees; limits widened to `stand`. Vitest for "Garments in a fall" and the changed scenarios of "The fall". First record the end poses of some falls without garments, and check they don't move
- [x] 3.2 `bodies.ts`: base-36 digits (also in `cards.ts`), 32 colours in the votes, the garments in the draw order, the covered thighs left out, the hem's shadow, `darkerOf()` by tint. Vitest for "Garments drawn"
- [x] 3.3 The gore on the garments. Vitest for its scenarios; the stains' share of a 128-row card against a 96-row one
- [x] 3.4 One browser test (`web`) of a death in a skirt, on the `falls` hook and the steady clock of `tests/test_web_map_3d.py`; extend an existing one rather than add a page load if it fits
- [x] 3.5 Rebuild the bundle

## 4. Content

The six pictures are in the main checkout's root (`/Users/manuelgallina/code_projects/table-top-brawl/`), the user's and untracked: read them there, never move, change or commit them.

- [x] 4.1 Hatsumi Masane again at 128 rows, both pictures, with her own hints. Her two files' names are swapped: `HatsumiMasane_TPose.png` is the portrait's picture, `HatsumiMasane_Pose.png` the T-pose
- [x] 4.2 Marie-Claire Girardot and Julia Hartman (`MarieClaireGirardot_*.png`, `JuliaHartman_*.png`, named rightly): hints from `F` and `G` of the prototype as fractions, `portrait` in their sheets
- [x] 4.3 Look at each beside `prototype/sizes.png` and `parts.png`: the faces soft and with no features, the red jumper red, no pink on the white sleeves, no dark specks at Marie-Claire's hand
- [x] 4.4 Look at falls of all three in a real fight, from standing and while down, with the gore flag on and off, beside `prototype/garments.html`

## 5. Docs and checks

- [x] 5.1 The manual: `command-line.md` (128 rows, 32 colours, `skin`, `face_outline`, `garments`, `hem`; skirts and long coats are handled now, and how), `map.md` and `settings.md` where they describe the parts; `docs/manual/generate.py`, and a screenshot only if one shows a portrait
- [x] 5.2 `docs/dev/web.md`: the digits, why garments are nets and thighs are left out, chances of their own, stains without an inverse turn, shadows by tint; the sizes that say 96 rows
- [x] 5.3 `uv run ruff format . && uv run ruff check --fix .`, the client's tests, and `uv run python tests/select.py --run` green
