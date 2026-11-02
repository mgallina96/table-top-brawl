## Why

Today a campaign is a closed step graph played from its own screen. In a world, stories should live inside it:
several at once, started by a dialogue or by walking into a place, advancing as the party plays their steps wherever
they are in the world. The DM should be able to add or extend one after the chronicle has started: the long-lived,
DM-run campaign of a classic TTRPG.

## What Changes

- An **arc** is today's campaign hooked into a world: a `start` hook (a dialogue effect, entering a place, a flag set)
  and steps that happen **at a place** (a step names its place and scenario) or on a dialogue choice, with today's
  `sets`, `joins` and `next` rules.
- Several arcs run at once in one chronicle, each keeping its current node. Flags are **namespaced** per arc
  (`night_shift.boss_spared`) beside world flags (`pete_dead`), and an arc can read world flags.
- The world screen shows the active arcs: a journal with each arc's story so far, its next briefing and where to go.
- Arcs are read fresh from the world like everything else: adding an arc or a step mid-chronicle just works, and the
  chronicle's load check reconciles an arc whose current node was removed (stalled, the DM is told).
- Existing campaign files keep working as standalone campaigns; a converter (or a field) turns one into an arc of a
  world.

## Capabilities

### New Capabilities

- `arcs`: hooks, steps at places, several at once, namespaced flags, the journal.

### Modified Capabilities

- `campaigns`: a campaign can be used as an arc.
- `worlds`, `chronicles`: arcs in a world, their progress in a chronicle, the load check.
- `dialogue`: a `start_arc` effect and conditions on arc flags.

## Dependencies

`world-and-chronicle`; `npcs-and-shops` for dialogue hooks.

## Open questions

- Does an arc's step at a place replace the place's own scenario while it is pending, or add to it?
- Can an arc fail on its own (a time limit on the clock)?
