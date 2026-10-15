## 1. Setup

- [ ] 1.1 `uv add --dev hypothesis`
- [ ] 1.2 Move `check_invariants()` (and the "only current_status changes" check) where both test files can import it
- [ ] 1.3 A per-example reset helper for `R.POOL` and the `R._COMMON*` caches

## 2. Strategies

- [ ] 2.1 `HypothesisRNG`: `randint` / `random` drawn from `st.data()`
- [ ] 2.2 A scene strategy: 2–4 in-memory sheets (`conftest.sheet()` shape), stats 1–10, starting ranges, scene tags
  from `{wall, blinding, open}`
- [ ] 2.3 A turn loop that lists the legal moves like `fight()` and draws one (preference tiers as weighted draws),
  `upkeep()` for skipped turns, `cleanup()` after each, fled fighters removed, bounded `max_turns`

## 3. Property tests

- [ ] 3.1 Random brawls with synthetic and real sheets (read-only copies)
- [ ] 3.2 Grapple-biased brawl starting from a pin
- [ ] 3.3 Compel-biased brawl
- [ ] 3.4 Pack brawl with spawned wolves (`R.creature_sheet()`)
- [ ] 3.5 `settings(deadline=None, max_examples=...)` tuned so `uv run pytest -n auto` stays about as fast as now
- [ ] 3.6 Optional: `RuleBasedStateMachine` for act / upkeep / leave / join

## 4. Prove and trim

- [ ] 4.1 Break an invariant on purpose locally (e.g. skip the symmetric range write) and check the failure shrinks to a
  few turns; revert
- [ ] 4.2 Drop the seeded duplicates the property tests cover; keep the ones that check coverage (flags seen, actions
  used)

## 5. Docs

- [ ] 5.1 `CLAUDE.md` tests paragraph: hypothesis, where the invariants live, how to reproduce a shrunk failure
