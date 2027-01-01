Read `design.md` and look at the pictures in `prototype/` first: they are the approved look, and `prototype/styles.py.txt` (`aligned()`),
`parts.py.txt` (`build()`) and `gore.py.txt` (`hurt()`) the recipe to port. Then `src/fights/engine/portraits.py`, `soil.py`, `rips.py`, `src/fights/present/fight/roster.py`,
`web/client/src/kit/FighterBar.svelte` and `web/client/src/bloodied.ts`. Each Scenario of the delta specs gets a test.

## 1. The file

- [x] 1.1 `engine/portraits.py`: the optional `face` (`FACE_SIDE` 56, `FACE_COLOURS` 24, `FACE_PARTS`, `FACE_POINTS`), checked; left out of `Portrait.wire()`, with a
      method of its own for the bar; `portraiter.file_text()` writes it a row a line
- [x] 1.2 `schemas/generate.py`: the key, and rerun it
- [x] 1.3 Tests in `tests/test_portraits.py`: the scenarios of "Portrait files" and "Portraits sent with the map" added here; a small fixture face

## 2. The wounds

- [x] 2.1 `engine/wounds.py`: `wounds_of(status)`, HP by look from `soil` and `rips` as in the spec; pure, nothing written
- [x] 2.2 `tests/test_wounds.py`: every scenario of "Wounds by what caused them"

## 3. The bar

- [x] 3.1 `kit.py`: `FighterCard.face`, `.wounds`, `.blood` (`stain_look()`'s); `FighterBar.faces`; `web/tree.py` sends them, `faces` only when it changes
- [x] 3.2 `roster_cards()` fills the cards' (`wounds` only with `settings.gore()`), the fight screen and the replay viewer the bar's `faces`; the shares rounded as
      `soil_shares()` rounds, in one shared function
- [x] 3.3 Tests on the harness: "Two fighters with one portrait", "A big fight", "A portrait with no face", "The flag off", "A card with a face"; the replay viewer's bar

## 4. The client

- [x] 4.1 `web/client/src/faces.ts`: the face, its rim and its wounds by part on a 56 x 56 canvas, cached by its key, a generator for each wound and each run; the inks from `bloodied.ts` where they exist
- [x] 4.2 `FighterBar.svelte`, `kit.css`, `protocol.ts`: the face left of the card's content; the bar stays `BAR_ROWS`; the down and the dead aren't dimmed twice
- [x] 4.3 `web/client/test/faces.test.ts`: the scenarios marked (client test)
- [x] 4.4 A `web` test: "A click on a face", and the bar's height with and without faces; build the bundle

## 5. The importer

- [x] 5.1 `src/fights/portraitface.py`: the channels aligned, the crop from the points, the cut, the parts, the closed lids, the flat tones, deterministic
- [x] 5.2 `portraiter.py`: `--face`, `PICTURE` optional with it, `close_up` in the hints and in `source`, the preview, the face kept by an import without it
- [x] 5.3 Tests: every scenario of "A face from a picture", on drawn pictures

## 6. Content, docs

- [x] 6.1 The twelve faces, from `image_sets/` in the main checkout (gitignored: absent from a worktree, read it there) with `prototype/points.json`; look at each
      preview beside `prototype/parts.png`, the parts first: a wrong one is the outline's to correct. If the pictures can't be reached, leave this task open and say so
- [x] 6.2 Manual: `fight-screen.md` ("The fighters' bar"), `command-line.md` ("Portraits from a picture"), `settings.md` ("Portraits"), `characters.md`
      (`portrait`); `docs/manual/generate.py`; `screenshots.py --only fight`
- [x] 6.3 `docs/dev/web.md` beside the portraits' notes: why a face has features and a portrait none, why medians, why the channels are aligned, why the file says what each pixel is; `docs/dev/engine.md`: the wounds are derived
- [x] 6.4 `uv run ruff format . && uv run ruff check --fix .`; the touched test files and `npm test` green
