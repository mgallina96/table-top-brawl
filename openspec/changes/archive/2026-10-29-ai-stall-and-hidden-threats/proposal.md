## Why

On The Bridge (now a deck with turrets and chains over a gorge) 3 of 40 Luz Avalos / Hatsumi Masane fights ran to the
60-round cap: one fighter walks up to her chained opponent, taunts and steps back to a cell the turrets can't see,
again and again. An investigation (seed 102 traced turn by turn) found three causes in the AI's judgement:
1. a cell a turret could reach but can't see counts as safer than a cell the turret can't reach at all (a phantom
   −0.75 exposure per turret), so hidden spots near turrets look like shelter;
2. the chains' snare, haul down and bind do no damage, so the AI sees them as no threat: fighters stand next to them,
   get snared, and breaking free or breaking the chains is worth nothing;
3. the anti-loop tools miss this loop: stall pressure never counts a move aimed at an opponent (a taunt) as idle, the
   stall clock restarts on the fixtures' own events, and the repeat penalty hits all three played-out moves alike
   (all taunts) without ever promoting the blow.
In scratch patches, fixing 1 and counting a taunt with only `rattled` as idle took the caps from 3 to 0 (taunts 416 →
72); fixing 1 alone opened a chains double-snare deadlock in another pair, so 2 is needed too.

## What Changes

- Exposure: a fixed or shooting enemy's cells beyond its reach and the cells it can't see get the same credit; hiding
  from a turret is no better than being out of its range.
- Threat counts control as well as damage: an enemy's (or fixture's) actions that snare, knock down, pin or bind count
  as threat by the harm of their conditions times their chance to land; so standing next to the chains is exposure,
  and breaking free of their hold or breaking the chains is worth the threat it removes.
- Stall pressure: a move whose only effect on the target is words (a taunt's `rattled`, a compulsion) counts as idle;
  harm done by a fixture alone (a turret's bolt, the chains' bind) doesn't make a turn active.
- Repeats: when the repeat penalty would sink every played-out move, the best move that wasn't played out and isn't
  penalised is played out too.
- AI decisions change on purpose everywhere: refreeze the AI snapshots, rerun the ratings.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `fight-ai`: exposure to unseen cells; control as threat; stall pressure's idle moves and active turns; repeats
  promoting an unplayed move.

## Impact

- `src/fights/engine/ai.py` (`exposure()` ~1690, `threat_of()` / `menace()` ~1546, `trap_worth`, `idle()` ~328, the
  stall clock `Stall.note` / `view()` ~4379, `Repeats` ~4224 and the play-out selection).
- Tests: fixture-based unit tests for each cause and a loop regression (no data/); AI snapshots refrozen; ratings
  rerun and recorded.
- Docs: `docs/dev/ai.md`; manual `docs/manual/ai.md` if it describes stall pressure or threat.
