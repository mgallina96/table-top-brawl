# 8. Balance review of the data (design decisions, not code)

## Why

The strength rating and the editor's action figures surfaced things that look off. They are decisions for the
author, not bugs. Collected here so they don't get lost.

## Findings (as of the last rating run)

| What | Evidence | Options |
|---|---|---|
| Common `fear` (scare them off) looks underpriced | STR 8 gate, cost 1, STR vs NRV (~85% vs an average opponent at STR 9), compels `back_off`/`flee` for 3 turns with `fallback: skip` (they lose the turn if they can't comply), resist NRV vs 12. Pete Rammer used it on 63–67% of his turns in rating duels (68 of 116 uses on someone already compelled) and rated 9.4 while his tier is "fit" (~5.5). Since the AI values a compulsion by the turns it adds (2026-10-15) he uses it under 6% of the time and rates 8.7: still far above his tier, now mostly from his own actions. | raise the cost (2–3); `fallback: free`; lower the resist dc; `min_margin`; fewer turns |
| Pete Rammer (fit) plays above elite (8.7) | `fear` above, plus `sledgehammer` crits knock out (`on_crit: prone, unconscious`): 58% of his wins are KOs | after fixing `fear`, re-rate; maybe tone the sledgehammer crit down (`on_crit` unconscious only with `min_margin`) |
| Luz Avalos (fit) rates like trained/elite (~5.9–6.4) | rating breakdown | check her own actions in the editor's figures |
| Britney Rogers (fit) rates like average (~5.0) | rating breakdown | her own actions may be weak, or her stats spread thin |
| `neck_snap` / `force_neck_snap` | 6.3 / 5.5 damage per stamina vs 0.6–0.8 for other grapples (editor's action figures) | fine if they're finishers gated behind a downed/pinned target; check their `requires` |
| `cyclops` `trample` cost 8 | builder warns (cost > 6) | fine for a monster; a builder guideline, not an engine rule |
| `guard` / `brace` now cost 1 | changed by the author; one compel test had to use `wait` instead | a design decision, already made |

## How to review

1. Open `uv run python editor.py`, select the action. The right panel shows hit/crit, damage per stamina, peers
   in the same category, and "Look closer" flags.
2. Select a fighter or creature for its strength rating and "What it uses most".
3. CLI: `uv run python -m engine.balance --category dirty` (action table), `uv run python -m engine.rating data/fighters/*.json` (all ratings).
4. After changing common actions: the editor's save mirrors them into the skill; run `uv run pytest`.
   `tests/test_rating.py::test_roster_follows_the_tiers` reads the real sheets and may need its thresholds
   revisited after a deliberate rebalance.
