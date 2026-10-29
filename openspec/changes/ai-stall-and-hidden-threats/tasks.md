## 1. Exposure and threat

- [ ] 1.1 `exposure()`: no credit for unseen cells (equal to out of range); cover and darkness still only lower seen cells' cost.
- [ ] 1.2 Control in `threat_of()` / `menace()` / `fixture_threat` / `trap_worth`; breaking free worth the threat it ends.
- [ ] 1.3 Tests (fixture maps under `tests/fixtures/data/maps/` named for their purpose, `make_char` fixtures with snare / bind actions; update the editor's fixture-map lists if a map is added): "Out of sight is no safer than out of reach", "Control is a threat".

## 2. Anti-loop

- [ ] 2.1 `idle()`: words-only moves are idle; `Stall.note`: fixture-only harm and harm to fixtures don't reset the clock.
- [ ] 2.2 Repeats: promote the best unplayed, unpenalised move when every played-out move is sunk.
- [ ] 2.3 Tests: the stall-pressure scenarios (taunts stalling, turrets don't keep it going), "A sunk repeat promotes another move", and the loop regression ("No taunt loop on The Bridge", fixture map, within 30 rounds).

## 3. Measure, refreeze, docs, checks

- [ ] 3.1 Before / after smoke (Luz/Hatsumi and Aida/Zoie on The Bridge, 20 seeds × both sides; a short check on Death Match Duel and Club Nocturne Duel), recorded in design.md; the scratch scripts in the main checkout's `.scratch/bridge_loop/` and `.scratch/levels/` can be reused.
- [ ] 3.2 Refreeze `uv run pytest tests/test_frozen_ai.py --snapshot-update` (that file only, not under -n) in the behaviour commit; say so in the PR; rerun `uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30` and record the levels.
- [ ] 3.3 `docs/dev/ai.md` (exposure, control threat, idle words, the stall clock's filter, repeats promotion); `docs/manual/ai.md` if it covers these.
- [ ] 3.4 `uv run ruff format --check .`, `uv run ruff check .`, `pyscn analyze src` (grade B or better), `uv run python tests/select.py --run`.
