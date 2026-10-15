# Next features: notes that aren't OpenSpec changes

Planned work lives in `openspec/changes/` (`openspec list`); the specs of today's behaviour in `openspec/specs/`.
The house rules every change follows are in `openspec/config.yaml` (`context:`).

These notes stay here because they aren't changes to build:

| Note                                                                      | Why it isn't a change                                            |
|---------------------------------------------------------------------------|------------------------------------------------------------------|
| [Balance review of the data](08_balance_review.md): fear, tier mismatches | design decisions about the data (costs, tiers), not behaviour    |
| [Faster simulations](13_faster_simulations.md): parallel duels            | only worth doing if ratings get slow; turn it into a change then |
| [Grid movement](14_grid_movement.md): the plan across the grid changes     | a roadmap: the work itself is the `add-grid-*` changes           |

When one of them turns into work, make it a change (`/opsx:propose`) and delete the note.
