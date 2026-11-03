## Why

Today a campaign is a closed step graph played from its own screen. In a world, stories should live inside it:
several at once, started by a dialogue, a flag or walking into a place, advancing as the party plays their steps
wherever they are in the world. The DM should be able to add or extend one after the chronicle has started: the
long-lived, DM-run campaign of a classic TTRPG. Worlds are read fresh on every load, so an arc added to a world file
mid-chronicle simply appears.

## What Changes

- **Arcs in a world**: a world's new `arcs` list; each arc has an `id`, a `campaign` (an existing campaign file,
  unchanged and still playable on its own), a `start` hook, and `places` mapping every campaign step to a place of the
  world. No conversion: the campaign file is the arc's story, the world says where it happens.
- **Starting an arc**: `start` is `talk` (only a dialogue's new `start_arc` effect starts it; the default), `begin`
  (active when the chronicle starts), `{"flag": name}` (when that flag is set) or `{"enter": place}` (when the party
  enters that place). Several arcs can be active at once.
- **A pending step replaces its place's scenario**: while an arc's step is pending at a place, entering that place
  plays the step's scenario (a straight fight, even at a peaceful place, and even at a place that is done); once the
  step is played the place is itself again. The step's `side`, `briefing`, `win_text`, `lose_text`, `sets`, `joins`
  and `next` work as in a campaign.
- **Deadlines**: a campaign step may have a `deadline` (whole days). In a world, a step pending for that long without
  being entered is late: the arc takes the step's `next` option with `"result": "late"` (its flags considered), else
  the built-in ending `too_late` (a loss, "Too late."). Standalone campaigns ignore deadlines; steps without one wait
  forever.
- **Arc flags are namespaced**: an arc's `sets` writes `<arc>.<flag>` into the chronicle's world flags (from
  `npcs-and-shops`); inside the arc a plain name means its own flag, `world.<flag>` a world flag and `<arc>.<flag>`
  another arc's. Dialogue conditions can test arc flags by their full name.
- **The journal** (`j` on the world screen): each arc started, its story so far, its next step's briefing, the place to
  go, the deadline, and its ending once over. Entries leading to a pending step's place are marked on the map.
- **The load check** reconciles arcs with an edited world: an arc the world no longer has is dropped with a warning; an
  arc whose current step, campaign or place is gone is **stalled** (shown in the journal and the DM view, warned in the
  log) until the world has it again.
- **Narration**: an arc starting, a step's result, lateness and an ending are told, in words with no digits and never
  "turn".
- **Editor**: the world form's arcs (campaign, hook, the step-to-place table); the campaign form's `deadline` per step
  and the `late` result in `next`.
- **Content**: Harbor County gets the arc `night_shift` on the Night Shift campaign, started by Vince's "Any work
  going?" (`start_arc`), its alley and park at the world's places, the mezzanine at a new place, and the park with a
  deadline of two days leading to a new ending.

## Capabilities

### New Capabilities

- `arcs`: arc records, hooks, steps at places, deadlines, arc flags, the journal, arc checks, the load check of arcs,
  their narration.

### Modified Capabilities

- `campaigns`: a step's `deadline` and the `late` result in `next` (ignored when played standalone).
- `dialogue` (from `npcs-and-shops`): the `start_arc` effect and conditions on arc flags.
- `chronicles`: arc state and the arc entries, their replay and undo.
- `editor`: arcs in the world form; deadlines in the campaign form.

## Dependencies

`world-and-chronicle`, `rest-and-risk`, `peace-mode` (merged); `npcs-and-shops` (world flags, dialogue effects; to be
merged before this change is built), which itself needs `money-and-loot` and `trade`. Task 0.1 matches names to the
code those changes merged.

## Impact

- New `src/fights/engine/arcs.py` (hooks, pending steps by place, deadlines, flag names, the arc state's helpers);
  `src/fights/engine/world.py` (the `arcs` world field and its lint, arc state in the chronicle, `enter` routing to a
  pending step, the late check after clock-moving commands, `told()` words, the load check);
  `src/fights/engine/campaign.py` and `schema.py` (`deadline`, `late`); the dialogue module from `npcs-and-shops`
  (`start_arc`, arc-flag conditions).
- `src/fights/ui/fight/world.py` (the journal screen, `j`, entry marks), `src/fights/ui/fight/campaign.py` (a pending
  step played through the place machinery).
- `src/fights/ui/editor/` (world form arcs, campaign form deadline).
- Data: `data/settings/modern-city/` (Harbor County's `night_shift` arc, a warehouse place, Vince's choice, the Night
  Shift campaign's park deadline and its new ending).
- Docs: the manual's worlds, campaigns, editor pages and generated references, a journal screenshot;
  `docs/dev/scenarios.md` (arcs: why flags are prefixed, the late check's place in an entry).
