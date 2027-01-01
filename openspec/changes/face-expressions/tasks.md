Read `design.md` and look at the pictures in `prototype/` first: they are the approved look, and `prototype/looks.py.txt` and `prototype/faces.ts.diff.txt` the recipe to port, not code to ship. Then
`src/fights/engine/portraits.py`, `falls.py`, `src/fights/portraitface.py`, `src/fights/present/fight/roster.py`, `FightPresenter.motion_frames()` and `web/client/src/faces.ts`. Each Scenario of the delta specs that is new gets a test.

## 1. The file

- [x] 1.1 `engine/portraits.py`: the optional `looks`, the part `m`, 32 colours, checked; `face_wire()` has them; `portraiter._face_text()` writes them a row a line
- [x] 1.2 `schemas/generate.py`: the key, and rerun it
- [x] 1.3 Tests: the new scenarios of "Portrait files"; a fixture face with looks

## 2. The fall

- [x] 2.1 `falls.py`: `share` stays for who is limp when they are moved, and is written for who goes limp on another cell; the module's docstring
- [x] 2.2 Tests in `tests/test_falls.py`: "Moved while down for good", "Moved while down" as it was; the map's `falls` unchanged for both

## 3. The look

- [x] 3.1 `roster.py`: the resting look as a pure function of the fighter, whose turn it is and whether the place is at peace; `FighterCard.look`; the replay viewer's cards
- [x] 3.2 `FighterCard.flinch` from the played turn's outcome: the fight screen (cleared by the next turn and by an undo) and the replay viewer (a step forward only)
- [x] 3.3 `motion_frames()` and the played motion: a card keeps its look, and has no new flinch, until its flash or the motion's end
- [x] 3.4 Tests on the harness: every scenario of "The look of a face" and "A flinch" not marked as a client test

## 4. The client

- [x] 4.1 `faces.ts`: the looks over the neutral face with their fallbacks, `m`, the mouth and the teeth under blood, the lids of `limp` on the black eye, the blank eye, in `faceKey()` too
- [x] 4.2 `Face.svelte`, `protocol.ts`, `web/tree.py`: the look, and the flinch held 900 ms
- [x] 4.3 `web/client/test/faces.test.ts`: the scenarios marked (client test), the growth check on each look; build the bundle

## 5. The importer

- [x] 5.1 `portraitface.py`: the looks from their pictures, one palette, unchanged pixels the neutral's, the mouth's opening, the dropped jaw, the lash lines, `tones`; deterministic
- [x] 5.2 `portraiter.py`, `portraitmaker.py`: `--look`, `close_up`'s `tones`, the preview with a row for each look
- [x] 5.3 Tests: every scenario of "Looks from more pictures", on drawn pictures

## 6. Content, docs

- [x] 6.1 The faces of Irina Prikhodko, Julia Hartman and Zoie Ross, from `image_sets/` in the main checkout (gitignored: absent from a worktree, read it there) with `prototype/points.json`; look at each beside `prototype/wounds_*.png`
      and at the real size: eyes, teeth and mouths as clear as there, Zoie's hair as dark as today's. If the pictures can't be reached, leave this task open and say so
- [x] 6.2 Manual: `fight-screen.md` ("The fighters' bar"), `command-line.md` ("Portraits from a picture": how to render a set, too: one camera, head and light, only the face moving, no blood), `settings.md` ("Portraits"); `docs/manual/generate.py`; `screenshots.py --only fight`
- [x] 6.3 `docs/dev/web.md` beside the faces' notes: why patches, why a flinch is an event, why nothing before the flash, how the mouth is found; `docs/dev/engine.md`: why `share` outlives a move
- [x] 6.4 `uv run ruff format . && uv run ruff check --fix .`; the touched test files and `npm test` green
