## 1. Fixtures and the switch

- [ ] 1.1 `tests/fixtures/data/`: copy `data/` at `5986b5c` (`git archive 5986b5c data | tar -x` into a scratch folder,
  then move it). Include `common/{actions,objects,creatures}`, `fighters`, `maps`, `scenarios` and `tiles`; leave out
  `logs/`. Keep each file's bytes as they are.
- [ ] 1.2 `src/fights/engine/paths.py`: `FIGHTS_DATA` and `SHIPPED` (decision 2), plus the guard.
- [ ] 1.3 `tests/conftest.py`: set `FIGHTS_DATA` at the top, before any `fights` import.

## 2. Tests from the specs

- [ ] 2.1 `tests/test_layout.py`:
  - the defaults are under `paths.DATA`;
  - with `FIGHTS_DATA` unset (in a subprocess), they are under the project's `data/`;
  - an entry point run as a subprocess resolves `fighters/a.json` in the fixtures.
- [ ] 2.2 `tests/test_shipped_data.py` (decision 4):
  - load and lint every shipped file, with errors failing and warnings passing;
  - the skill mirror;
  - every shipped action legal somewhere;
  - the smoke fights.

  Also a test that a deliberately broken copy of a sheet (in `tmp_path`, through `SHIPPED` monkeypatched) is reported
  with its file name and error.
- [ ] 2.3 A content-independence test: copy `data/` to `tmp_path`, add a scenario, rename one and null a fighter's
  `holding`, point `paths.SHIPPED` at it, and check that `test_shipped_data`'s checks still pass. (The rest of the suite
  is independent by construction, since it never reads it.)
- [ ] 2.4 `tests/test_manual.py`: a missing named file is a warning, not a failure (decision 6).

## 3. Repoint the suite

- [ ] 3.1 Every test file that names `data/...` or a shipped file: path changes only (decision 3). No assertion changes.
  Check with `git grep -n '"data/' tests/` and `git grep -n 'paths.SHIPPED' tests/` that only `test_shipped_data.py`
  (and the layout test) read the real data.
- [ ] 3.2 `tests/test_data.py`: split as in decision 5.
- [ ] 3.3 The benches: fixtures by default, `--shipped` on demand (decision 7). `tests/test_frozen_ai.py` matches
  `frozen_ai.json` unchanged.

## 4. Checks

- [ ] 4.1 On this branch, with main's current data (the two new scenarios and `holding` null): `uv run pytest -n auto`
  green, and the 7 former failures pass without touching their assertions.
- [ ] 4.2 Tests' independence, tried by hand: rename a scenario, edit a fighter and delete a map in a scratch copy of
  `data/` (via `paths.SHIPPED` or a temporary local edit, not committed), and the suite stays green apart from
  validity failures you introduced on purpose.
- [ ] 4.3 `tests/stress.sh 5` if TUI tests changed (paths only, but the TUI files are touched).
- [ ] 4.4 `uv run ruff format --check .` and `uv run ruff check .` clean; `uv run pyscn analyze src` grade B or better.

## 5. Docs

- [ ] 5.1 `docs/dev/testing.md`: the fixtures, `FIGHTS_DATA`, `SHIPPED`, `test_shipped_data.py`, and the benches'
  `--shipped`.
- [ ] 5.2 CLAUDE.md ("Rules that bite" and the testing paragraph) and `openspec/config.yaml` (house rules): tests never
  depend on `data/`'s content.
