## 1. Tests from the specs

- [ ] 1.1 `tests/test_submission.py` (or a new `tests/test_reclinch.py`), with `make_char` and `ScriptedRNG`:
  - the cleanup lets go once (notes the first time, none the second);
  - `grab` on a downed opponent stays clinched after cleanup;
  - `pin` then `choke` on them;
  - `neck_snap` legal on an unconscious re-clinched target;
  - going down a second time drops the clinch again;
  - `knee` still refused (prone).
- [ ] 1.2 Movement:
  - `fights-resolve act ... --to X,Y` away from a re-clinched downed opponent is allowed, ends the clinch and
    releases the pin;
  - the same with the opponent back on their feet is refused ("can't move: clinched with B");
  - the AI's move list includes the step away;
  - the fight screen's reachable cells include it (a TUI test through `tests/tui.py`).

## 2. Engine

- [ ] 2.1 `cleanup()`: the `let_go` mark. Release holds every time; end clinches only when the mark is unset, then set
  it; pop it when the character can act.
- [ ] 2.2 `move_block()` / `_held_still()` with an optional `others`: a clinch with someone who can't act doesn't block.
  Pass the scene from `why_not()` / `resolve()` (the `--to`, dash and disengage paths), the AI's move generation and the
  fight screen.
- [ ] 2.3 Correct `pass_out()`'s docstring.

## 3. AI and ratings

- [ ] 3.1 Run `tests/test_frozen_ai.py`. If the reference changed:
  - run the strength gate (`uv run python tests/bench_quality.py --what versus ...`, at least 400 duels) and
    `uv run python tests/bench_grid.py --check`;
  - refreeze `frozen_ai.json` (`bench_grid.py --freeze`) in the behaviour commit;
  - record the gate's result in the design.
- [ ] 3.2 Rerun `uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30` and record the
  levels against the ones before.

## 4. Docs and manual

- [ ] 4.1 `docs/manual/rules.md`, Grappling: a fighter who goes down or out cold lets go and the clinch ends. You can
  grab them again to pin, choke, drag or finish them, and you're free to walk away from someone who can't act.
  `docs/manual/map.md`, "Being held": the exception. No screenshot or generated section changes; run
  `uv run python docs/manual/generate.py` to confirm.
- [ ] 4.2 `docs/dev/engine.md` (down/dead, cleanup): the `let_go` mark and `move_block(others)`.

## 5. Checks

- [ ] 5.1 `uv run pytest -n auto` green; `tests/stress.sh 5` if TUI tests changed.
- [ ] 5.2 `uv run ruff format --check .` and `uv run ruff check .` clean; `uv run pyscn analyze src` grade B or better.
