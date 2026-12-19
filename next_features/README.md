# Next features: notes that aren't OpenSpec changes

Planned work lives in `openspec/changes/` (`openspec list`); the specs of today's behaviour in `openspec/specs/`.
The house rules every change follows are in `openspec/config.yaml` (`context:`).

These notes stay here because they aren't changes to build:

| Note                                                                      | Why it isn't a change                                            |
|---------------------------------------------------------------------------|------------------------------------------------------------------|
| [Balance review of the data](08_balance_review.md): fear, tier mismatches | design decisions about the data (costs, tiers), not behaviour    |
| [The overworld roadmap](09_overworld_roadmap.md): order, decisions, ideas | the plan across many changes and the ideas that aren't changes yet |
| [The web roadmap (v3)](10_web_v3_roadmap.md): decisions, shape, parity, order | the plan across many changes; each wave becomes a change when it starts |
| [Code review: cleaner and faster](11_code_review.md): quick wins, levers, duplication, dead code | a backlog of small fixes that go straight to `main`; the few big ones become changes when picked |
| [Light that fighters carry or see by](12_light_sources.md): dark vision, flashlights and torches, lights going out | ideas after web-dynamic-lighting; out of scope for now |
| [Fighter portraits and a 3D death ragdoll](13_portraits_ragdoll.md): icons from a picture, an armature, the body crumpling | two changes after the four 3D map changes |
| [Steady AI picks](14_steady_ai_picks.md): the same wait every turn, a deadline, working ahead | an idea to measure first; not designed yet |

When one of them turns into work, make it a change (`/opsx:propose`) and delete the note.
