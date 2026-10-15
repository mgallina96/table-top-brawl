## Why

In a Ghoul vs Julia Hartman fight the AI fighters loop on taunt and cover up and never close in, although at striking range
the Ghoul is far stronger (dirty claw about +5.4 against Julia's best, body shot, about +2.1). The heuristic does want to
close in (`closing in +3.0`, ranked first), but the played-out lookahead then re-ranks the top moves with `evaluate()`,
which only counts HP, conditions and stamina: it has no idea that being at striking range matters, so closing in scores
-0.2 and ends last. Every move is worth about 0, the playouts are seeded and deterministic, so the same loop repeats
forever.

## What Changes

- `ai.evaluate()` gains a **position term**: each fighter who can act is worth the best expected value of their
  opponent-targeted moves at the current range, and the scene is scored as the actor's side minus the enemies'
  (times `POSITION_WEIGHT`). A move that changes the range now changes the evaluation, so closing in pays for the
  fighter who is better there and backing off pays for the one who is worse.
- `value()`, `choose()` and so the strength rating are **not touched**: `evaluate()` is only reached through
  `lookahead()`, which the rating's duels don't use. The flat `closing in` / `backing off` parts stay, since they
  put the move in the played-out shortlist.
- The fight screen adds an **anti-loop penalty**: when a fighter is about to repeat an action id they already chose in
  the same situation (same HP, ranges and condition names for everyone, stances ignored), that move loses a growing
  amount of its score, so a clearly best move keeps going (bad luck) but a marginal one gives way. It applies to the
  suggestion (the `i` key and auto-play); `ai.suggest()` stays pure, deterministic and without history.
- No noise is added to `suggest()`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `fight-ai`: the evaluation also counts each side's potential at the current range.
- `fight-screen`: suggestions (the `i` key and auto turns) penalize repeating an action in an unchanged situation.

## Impact

- `ai.py`: `evaluate()` (new `env` argument, `potential()`, `POSITION_WEIGHT`), `lookahead()` and `suggest()` thread
  `env` and a per-call cache through; the suggestion is a little slower (about one extra `options()` per fighter per
  playout state).
- `fight.py`: a history of chosen actions, a situation fingerprint, the penalty and its explain line.
- Tests (the file that holds the suggestion tests, `tests/test_fight.py`), `CLAUDE.md`, the two specs above.
- The roster rating must not change (`tests/test_rating.py` unchanged).
