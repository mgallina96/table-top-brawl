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


## What changed in practice

### Decisions as implemented

- **Exposure.** "Remove the subtraction" alone would have left cover as a credit below 0 (cells in sight cost 0 today),
  so a seen cell behind a table would be safer than one out of range. Instead a cell in a shooter's sight and range
  now costs `_shot_share()` of the shot: `REACH_SHARE` less `COVER_SHARE` a point of cover (darkness and high ground as
  before), floored at 0; out of sight and out of range both cost 0. Relative to the measured scratch patch (out of
  range credited like out of sight) this is the same per shooter up to a constant, so every comparison between cells
  is the same; the floor is new (it only matters from cover + darkness 3 up).
- **Control.** `threat_of()` takes the best of damage and `control_of(a)` (the `HARM` of the `CONTROL` conditions an
  action without damage gives: prone, pinned, rooted, slowed; plus `SNARE_HARM` = `HARM["rooted"]` for a
  `set_range: clinch`), times `THREAT_HIT` like damage rather than a per-target `hit_odds()`: the same typical chance
  `threat_of()` already uses. `menace()` and `trap_worth()` read `threat()`, so they follow. Breaking free is a
  `GRIP_PART` ("later: out of their grip") in `_add_range()`: hit chance × `hold_threat()`, the holder's best
  `control_of()` among clinch-range actions the actor is open to now; it applies to any holder, not only fixtures.
  While pinned, the existing "rid of pinned" part already carried it.
- **Stall.** `idle()` treats a `words_only()` opponent action like a self action at the cell the move leaves the
  actor on (`then`, else `to`). `Stall.view()` gained `actor=` (the fight screen and the benches pass it) and leaves
  fixtures out; a fixture's turn makes no turn active (a gap it closes only moves the low).
- **Repeats.** `Repeats.penalty()` + `suggest(..., repeats=)`; `play_out()` asks `promoted()` and plays the promoted
  move alone. It promotes only when *every* played-out move carries a penalty (a move nobody repeated is no loop).
- **Tests.** Synthetic `make_char` fighters never looped on the fixture deck (40 setups tried on main), so the
  regression uses `tests/fixtures/taunt_loop_pair.json`: the stats, style and moves of the two roster dodgers that
  looped on The Bridge (copied, not read from `data/`), on the fixture map `tests/fixtures/data/maps/turret_deck.json`
  (two turrets behind hoardings, snare-and-bind chains built with `make_char`); seeds 1 and 2 ran 30 rounds with no
  blow on main and land one within a few rounds now. The spec's "Not weaker" scenario has no test: it is
  `bench_quality.py`'s on-demand strength gate (`--param STALL_STEP=0,1.0 --duels 0 --with-fights`), not run here.
- The "Death Match Duel" and "Club Nocturne Duel" scenarios are in `data/scenarios/Fair single duels/`.

### Measured (smoke: the fight screen's AI with `Stall`, `Repeats` and now `repeats=` / `actor=`, 60-round cap)

| Scenario, pair (fights) | caps | taunts | longest finished | mean rounds | wins |
|---|---|---|---|---|---|
| The Bridge, Luz / Hatsumi (40), before | 3 (102, 112, 118) | 417 | 52 | 26.1 | Luz 22, Hatsumi 15 |
| ... after | 0 | 122 | 48 | 18.7 | Hatsumi 24, Luz 16 |
| The Bridge, Aida / Zoie (40), before | 0 | 197 | 31 | 14.3 | Zoie 24, Aida 16 |
| ... after | 1 (102) | 157 | 23 | 14.8 | Zoie 25, Aida 14 |
| Death Match Duel, Luz / Hatsumi (10), before / after | 0 / 0 | 67 / 50 | 38 / 38 | 21.6 / 22.6 | |
| Club Nocturne Duel, Luz / Hatsumi (10), before / after | 0 / 0 | 79 / 44 | 44 / 36 | 29.6 / 27.3 | |
| Death Match Duel, Aida / Zoie (10), before / after | 0 / 0 | 97 / 70 | 43 / 33 | 25.7 / 22.1 | |
| Club Nocturne Duel, Aida / Zoie (10), before / after | 0 / 0 | 29 / 31 | 30 / 31 | 21.0 / 22.6 | |

Waits on The Bridge: Luz / Hatsumi 965 → 639, Aida / Zoie 513 → 543.

The one cap left (Aida / Zoie, seed 102, Aida west) is not a taunt loop: from round 17 both stand next to the chains
(Aida walked up to land a low blow on Zoie, who was already snared), the chains snare, haul down and bind them in
turn, and both sit pinned and prone at 1-2 stamina: their only legal moves are waiting and breaking free (cost 2), so
each breaks free when it has 2 stamina, mostly fails exhausted, and the chains bind again on their next turn (they act
every turn at no cost). That is the chains' rules and the stamina economy (out of this change: its non-goal is
changing what the chains do); a follow-up could look at the chains' bind frequency or a pinned fighter resting until
a break-free is likely.

### Snapshots and ratings

`tests/test_frozen_ai.py` refrozen: the suggestion snapshot changed, the duel snapshot did not. Ratings
(`uv run fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30`) are identical before and
after (ratings use `choose()` on the open arena, where nothing of this change applies): Marie-Claire Girardot 3.8,
Pete Rammer 8.7, Hatsumi Masane 5.2, Luz Avalos 5.9, Britney Rogers 4.8, Julia Hartman 5.5, Zoie Ross 5.5, Aida
Grassi 4.9, Irina Prikhodko 3.6, Zoya Mitchell 6.8, Aria Calder 5.0, Lola Corredor 4.8, Daisy Murray 4.9, wolf 6.2,
cyclops 11.5.
