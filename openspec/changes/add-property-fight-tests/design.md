## Context

`tests/test_simulation.py` has `check_invariants(chars, ev)` (ranges symmetric, pins and holds only inside a clinch
with a holder who can act, `down` iff HP <= 0, condition timers well-formed, bleeding a list of positive timers,
compulsions carry their spec, held objects have the object shape, the summary has no digits and no "turn"), and
`fight()` which plays seeded random legal fights, with preference tiers for grapple- and compel-heavy brawls and
pack brawls with spawned wolves. Since 2026-10-15 it also asserts that nothing outside `current_status` changes
(`R.fork()` relies on it), and odd seeds play in `{"wall", "blinding", "open"}` so `flee` comes up. `ScriptedRNG`
in `conftest.py` feeds `randint` from a queue. Tests run in parallel with `pytest -n auto`.

## Goals / Non-Goals

**Goals:**

- The invariants written down as requirements (`fight-invariants`), so they are a contract, not only test code.
- Failures that shrink to a short fight with simple dice.
- Same or better coverage than the seeded brawls; suite time about the same.

**Non-Goals:**

- Changing engine behaviour. If a property test finds a real bug, that fix is its own change.
- Property tests for the TUI itself (the state machine stays at the engine/roster level).

## Decisions

- **Dice from hypothesis.** An RNG object whose `randint(a, b)` returns `data.draw(st.integers(a, b))` and `random()`
  draws a float. Shrinking then minimizes both the choices and the rolls. Alternative: a seed drawn by hypothesis
  — simpler, but a seed doesn't shrink meaningfully.
- **Moves chosen among the legal ones.** Each turn, list the legal (action, target, object, compel target) as
  `fight()` does, and draw an index with `st.integers(0, len - 1)`; preference tiers become weighted draws
  (`st.sampled_from` over a tier first). Legality stays the engine's job.
- **Sheets as dicts, not files.** `resolve()` doesn't need files; build sheets in memory (like `conftest.sheet()`)
  so function-scoped fixtures (`tmp_path`, `make_char`) aren't reused across examples. Spawned wolves use
  `R.creature_sheet()` directly.
- **Reset module state per example:** `R.POOL`, `R._COMMON*` caches, in a context manager used inside the test body.
- **Settings:** `deadline=None` (long fights), `max_examples` per test tuned so the file takes about as long as the
  seeded one; a `ci` / `dev` profile is not needed yet.
- **Proof it works:** a temporary test that breaks an invariant on purpose (e.g. monkeypatch `set_range` to skip
  the symmetric write) must fail and shrink to a fight of a few turns; documented in the PR, not kept.

## Risks / Trade-offs

- [Hypothesis examples are slower than seeded loops] → cap `max_examples`; keep the most valuable brawl variants.
- [Flaky health checks with large draws] → bound fight length (`max_turns`) and fighters (2–4).
- [Shrinking may produce sequences the seeded fights never reach, exposing real bugs] → that is the point; fix in
  separate changes.

## Open Questions

- Add the `RuleBasedStateMachine` for leave/join now, or after the engine-level properties land?
