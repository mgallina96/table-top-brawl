## Context

A read-only investigation on main (after levels-stairs-and-climbing) reproduced the loop: Luz Avalos / Hatsumi Masane on
The Bridge, 20 seeds × both sides, 3 fights capped at 60 rounds (seeds 102 and 112 Luz west, 118 Hatsumi west); 416
taunts and 965 waits. Seed 102 from round 13: both on the deck, Luz snared by the chains at (20,6) (a clinch), Hatsumi
oscillating (25,6) ↔ (21,6): wait→21,6 ("advancing on Luz" +2.5, exposure −1.5), then taunt and back to 25,6
(heuristic 2.0: exposure +1.5, rattled +0.5) over the best blow (slap from 20,5: 0.4, exposure −2.1). Scripts and traces:
`.scratch/bridge_loop/` in the main checkout (`trace.py`, `probe.py`, `smoke_patched.py`, `t102*.txt`).

Code (ai.py, line numbers approximate):
- `exposure()` ~1690-1692: a shooter within range of a cell it can't see subtracts `REACH_SHARE × shot` (a credit);
  a cell beyond its range gets 0. Two turrets 5 cells from (25,6) that can't see it: −1.5; (21,6), 9 cells away: 0.
- `threat_of()` ~1546-1562 counts only damaging actions; the Grasping chains (snare, haul_down, bind: no damage) have
  threat 0, so `exposure()`, `menace()` and `trap_worth` next to them are 0; breaking free of their clinch scores its
  stamina cost (−0.4).
- `idle()` ~328 returns False for any move aimed at an opponent, so a taunt is never idle; `Stall.note` resets on any
  harm event, and `view()` ~4379 includes fixtures (a turret's bolt, the chains' bind, damage to the chains).
- `Repeats` ~4224 keys the penalty by action id; all three played-out moves (`SEARCH_TOP`) were taunt variants, so the
  penalty sank them equally (taunt still chosen at −10.5) while the slap was never played out.

Measured in scratch patches (40 Luz/Hatsumi fights): baseline 3 caps / 416 taunts; fix 1 alone 2 caps / 161 (and one
new Aida/Zoie cap: both snared by the same chains, the chains binding every turn: cause 2); fix 1 + taunts idle: 0 caps,
longest 29 rounds, 72 taunts.

## Goals / Non-Goals

**Goals:** remove the phantom cover, count control as threat, close the three anti-loop gaps, no taunt loop on The
Bridge, measured before / after; snapshots refrozen and ratings rerun.

**Non-Goals:** changing what the chains do (rules or data); a hard cap on taunts; changing duels' or ratings' use of
stall pressure.

## Decisions

### Exposure: no credit for being unseen

Change `exposure()` so a ranged threat contributes nothing to a cell it can't see and nothing to a cell beyond its
range (the two equal), and its cost to cells it sees and reaches as today; remove the subtraction. If that shifts
exposure scales elsewhere (cover's `COVER_SHARE`, darkness), keep their relative effect: they lower a seen cell's
cost, never below an unreachable cell's.

### Control in threat

`threat_of()` (and `menace()`, `fixture_threat`, `trap_worth`) add, per action without damage whose `on_hit` gives
`prone`, `pinned`, `held`, a clinch / snare (`set_range: clinch` by the actor) or `bound`-like conditions, the AI's
own valuation of those conditions on the target (the condition harm table the AI already uses for its own blows) times
the action's hit chance against a typical target (`hit_odds` as `threat_of` uses for damage). Breaking free of a hold:
its value includes that threat ended (the hold's holder's control threat), so it beats its stamina cost.

### Stall pressure

`idle(move)`: True also when the move's action (and its `then` move) has, against its target, no damage and no
condition other than words (`rattled`, a compulsion) — i.e. the `CONDITIONS` that `summary` counts as words today, or a
small explicit set. `Stall.note`: harm whose source is a fixed creature, and harm to a fixed creature, don't make the
turn active (`view()` keeps fixtures for the AI's own reasoning, but the clock filters by the event's actor / target).

### Repeats promote

After `Repeats` applies its penalty to the played-out moves, if all of them score below the best not-played-out move's
heuristic score, play that one out too (one extra playout set) and choose among all. Bounded to one extra move per
choice.

### Measuring

Before / after: Luz/Hatsumi and Aida/Zoie on The Bridge, 20 seeds × both sides (caps, taunts, longest fight, wins);
plus a short check on two other scenarios (e.g. Death Match Duel and Club Nocturne Duel) that nothing new stalls.
Record in "What changed in practice" with the rating levels.

## Risks / Trade-offs

- [Exposure changes everywhere] → snapshots refreeze; ratings move a little; the strength gate is optional.
- [Taunt-as-idle makes compel/taunt builds weaker in long quiet stretches] → only after two quiet rounds, as for other
  idle moves; that is the point.
- [Extra playout costs time] → only when every played-out move is sunk by repeats (rare); bounded to one.

## Migration Plan

None.
