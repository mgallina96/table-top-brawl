## 1. The portrait file and the sheet's field

- [ ] 1.1 `paths.PORTRAITS` and the `portraits` pool in `settings.py`, resolved along the chain as `icons` is
- [ ] 1.2 `src/fights/engine/portraits.py`: load, names, error, a cache by file and mtime; standard library only
- [ ] 1.3 `portrait` in the sheet's model (`schema.py`) and what carries it into the fight's definitions; rerun `schemas/generate.py`
- [ ] 1.4 The lint in `balance.py` beside `icon_errors()`, and the editor's field beside `icon` for sheets
- [ ] 1.5 Fixture portraits in `tests/fixtures/data/`; tests for every scenario of "Portrait files" and "Sheets can name a portrait"

## 2. The importer

- [ ] 2.1 The extra `portraits` (Pillow, NumPy, SciPy) in `pyproject.toml`, also in the dev group; the `fights-portrait` entry point
- [ ] 2.2 `src/fights/portraiter.py`: the steps of the design, from `prototype/` (leave out its drawn features and octants)
- [ ] 2.3 `--hints`, `--preview`, hints kept in `source`, the messages for no figure and a missing dependency
- [ ] 2.4 Tests on small figures drawn in the test (no render in the repository), one per scenario of "The portrait importer" and "A face suggested, not drawn"; route the new files in `tests/select.py`

## 3. The card

- [ ] 3.1 `portraits` and `portrait_of` in `ground_layers()`, `kit.Map` and `web/tree.py`; tests for "Portraits sent with the map"
- [ ] 3.2 `cards.ts`: the portrait's picture in `cardCanvas()`, its name in `looksOf()`; `scene.ts` passes the node's portraits
- [ ] 3.3 Client tests for the three new scenarios; check the label, the soil and the actor's ring on a portrait; rebuild the bundle

## 4. Content and docs

- [ ] 4.1 Hatsumi Masane's portrait from the posed render, `HatsumiMasane_TPose.png` in the main checkout's root (the two files' names are swapped); the hints are the prototype's face box, `CLOTH` and `BOOTS`. Compare with "soft" in `prototype/look.png`
- [ ] 4.2 The manual: `characters.md` (the field), `settings.md` (the folder), `command-line.md` (the importer and what a good picture is), `map.md` (the card); rerun `docs/manual/generate.py`, and the 3D map's screenshots if one shows a portrait
- [ ] 4.3 `docs/dev/web.md`: why indexed pixels, why the features are never drawn; `next_features/13_portraits_ragdoll.md`: keep the ragdoll half, with the T-pose findings
- [ ] 4.4 `uv run ruff format . && uv run ruff check --fix .`, and `uv run python tests/select.py --run` green
