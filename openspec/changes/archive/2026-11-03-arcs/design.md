## Context

A campaign (`engine/campaign.py`, the `campaigns` spec) is a step graph: steps with a scenario, `sets`, `joins` and
`next`, played in order from its own screen, with flags that only accumulate. A world (`engine/world.py`, the `worlds`
and `chronicles` specs) is a tree of maps with places, read fresh on every load; the chronicle keeps facts by id and a
replayable command log. `npcs-and-shops` (pending, to be merged first) adds world flags to the chronicle state, NPC
records with dialogue trees and typed effects, and a provider interface. This change puts campaigns inside worlds.

## Goals / Non-Goals

**Goals:** several stories at once in one world; a story started by talking, a flag, entering a place or the start of
the chronicle; its steps happening at the world's places; time pressure through deadlines; a journal; a world editable
mid-chronicle without breaking saves.

**Non-goals:** steps that aren't fights (a dialogue-only step: a step is a scenario, as in campaigns; a talk can still
set the flags a step's `next` tests); merging an arc's fighters into a place's own scenario (the user chose replace);
DM commands on arcs (advance, stall: `dm-tools`); converting campaign files.

## Decisions

**An arc references a campaign file; the world says where.** `arcs: [{id, campaign, start, places}]`. The campaign
stays a standalone, playable file; `places` maps each of its step ids to a place id of the world. *Alternative:*
convert campaigns into a world-only format. Rejected: two formats for one story, and a campaign could no longer be
tested on its own.

**Hooks.** `start`: `"talk"` (default; only `start_arc`), `"begin"`, `{"flag": name}` (checked after every entry that
sets flags), `{"enter": place}` (checked on `enter` to that place, before the place is played, so a hook at the first
step's place starts the arc and plays its first step at once). An arc starts once; a second start is a no-op (and
`start_arc` on a started arc is greyed out: "you already know about it").

**A pending step replaces its place (user decision).** On `enter` to a place, the system looks for a pending arc step
there, in the world's arc order; the first found is played instead of the place's scenario, as a straight fight even
at a peaceful place, and even when the place is done (`once`). The fight goes through the existing place machinery
(`PlaceStep`, the place in progress, quit and resume), so nothing new is needed for saving a fight in progress; the
`place_result` entry gains `arc` and `step`. The place's own state (done, peace facts) is not touched by an arc step.

**Results and branching are the campaign's.** `campaign.step_result()`, `rule_holds()`, `join_holds()`, `next_go()`
are reused with the arc's flags; a `go` to a step makes it pending at its place, a `go` to an ending ends the arc.
`joins` join the chronicle's party at its end (refused beyond six, as `npcs-and-shops`' `join`, with a warning in the
journal instead of a refusal, since nobody chose it). A party with nobody left ends the chronicle as today; the arc
stays where it was.

**Deadlines (user decision).** `deadline` (whole days) on a campaign step; the arc state keeps `since` (the clock when
the step became pending). Due at `since + 2 × deadline` half-days. The check runs inside every command that moves the
clock (`move`, `wait`, `sleep`, long turns), after the clock moves and before any encounter is rolled; a step whose
place is in progress is never late. Late takes the first `next` option with `"result": "late"` whose flags hold, else
the built-in ending `too_late` (lose, "Too late."). The transition is stored in the command's entry (`late: [{arc,
step, go}]`), so replay applies it and undo of that command takes it back. *Alternative:* a separate `late` entry.
Rejected: it would need its own undo pairing with the command that caused it.

**Flags.** World flags (from `npcs-and-shops`) are plain snake_case names; an arc's flags are stored in the same list
as `<arc>.<flag>`. Inside an arc's `sets`, `next` and `joins`, a plain name is the arc's own, `world.<flag>` a world
flag, `<other_arc>.<flag>` another arc's. Dialogue `needs.flags` / `not_flags` and `{"flag": ...}` hooks use full
names. A standalone campaign never sees a prefix (its names stay plain); `world.` names there are never set, and the
campaign lint's existing warning covers it.

**State.** The chronicle state gains `arcs`: per arc id `{step, since, history: [{step, result, text, clock}], ending,
stalled}`. Not started: absent. The world screen reads it for the journal; nothing about arcs is in the fight folder.

**Load check.** An arc id the world no longer has: its state dropped, warning. A current step the campaign no longer
has, a campaign that doesn't resolve, or a step whose place is gone: `stalled: true`, warning ("arcs: night_shift:
step 'park' no longer exists: stalled"); a stalled arc's step is never pending at any place and is never late; the
next load that finds it whole clears `stalled` (with `since` reset to that load's clock, so a long stall doesn't make
it late at once). A deadline added to a pending step counts from `since` as stored.

**The journal.** `j` on the world screen opens a journal screen: per started arc, its name (the campaign's), the
story so far (history), then either the next step's briefing, the place's name, "until the night of day N" when it
has a deadline, or the ending's text and result; stalled arcs say so (the DM view adds ids). An entry whose place has
a pending step is drawn with a mark on the map when seen.

**Narration.** `told()` gains: "A new story begins: <arc name>.", the step's `win_text`/`lose_text` as for a place,
"Too late: <briefing of the missed step>" (never digits), "<arc name> is over." with the ending's text.

## Decided without the user

- Steps are always fights (no dialogue-only steps); talks influence arcs through flags and `start_arc`.
- Two arcs pending at one place: the world's arc order decides; the lint warns when two arcs map steps to one place.
- An arc step at a peaceful place plays as a straight fight; at a done place it still plays.
- `joins` beyond six are skipped with a journal warning rather than refused.
- The late check runs after the clock moves and before encounter rolls; a step in progress is never late.
- A stalled arc resumes by itself when the world has its pieces again, with its deadline restarted.
- Undo of a command undoes lateness it caused; undo of a `place_result` for an arc step follows the place rules.
- No DM commands here; `dm-tools` adds advance and stall.
- Journal key `j` (free on the world screen); entry mark for pending steps.

## Risks / Trade-offs

- [Flag names with dots] → only arc flags carry a dot; world flags stay plain snake_case, so the lint can tell them
  apart and refuse a world flag with a dot.
- [A campaign edited mid-chronicle] → read fresh like everything else; the load check stalls rather than guesses.
- [An `enter` hook on a place that is also a pending step's place] → the hook runs first, then the pending-step lookup;
  tested.

## Migration Plan

The chronicle state gains `arcs` (absent: none) and `place_result` gains optional `arc`/`step`; no version bump.
Campaign files gain optional `deadline` and the `late` result; old files load as before.

## Open Questions

None for the user.

## What changed in practice

Decided while implementing (autonomous run: the option closest to the design, recorded here).

- **The hooks, matched to the merged code (task 0.1).** World flags are the chronicle state's `flags`; arc flags go
  in the same list as `<arc>.<flag>`. The effect is `{"effect": "start_arc", "arc": id}` (schema `EFFECT_KINDS`,
  `EFFECT_ARGS`), its `talk` result `{effect: start_arc, arc, name}`; `dialogue.play()` greys it through
  `Sides.started` ("you already know about it"), the provider check refuses an unknown arc through `Ctx.known["arcs"]`
  and `dialogue.lint()` takes the world's arc ids. `apply()` of a `talk` starts the arcs its effects name. Roaming
  encounters' `met` and `_after_turn()` are untouched: the arcs' facts live in their own keys (`started`, `arc`,
  `step`, `go`, `sets`, `joined`, `skipped`, `ending`, `late`).
- **Every arc fact is decided in `Chronicle.write()`** (`arc_facts()`), not in `plan()`: write is the one path of
  every new entry (`do()`, `peace_do()`, `record_place()`, the DM's `reconcile`). Before the entry applies: an
  `enter`'s hooks and the step it plays, a `place_result`'s result, flags, joins and `go`. After it applies: the flag
  hooks, and `late` when the entry moved the clock. So the late check sees the clock the whole command left (a
  sleep's encounter moves the clock at its `place_result`, which is checked too; a DM's clock change as well); an
  encounter begun in the same entry doesn't interact with it. Replay and undo only copy what the entry carries.
- **A flag hook fires after any entry that leaves its flag set**, not only one that sets it: an arc added
  mid-chronicle whose flag is already set starts at the next entry. Likewise a `begin` arc added after the chronicle
  started begins at the next load (a `reconcile` change, "arcs: X begins").
- **Flag names**: `schema.Flag` (snake_case, or two snake_case parts joined by a dot) for a step's `sets`, `next`
  flags, a `joins` flag, dialogue `needs` and `set_flag`, and a `{"flag"}` hook. The "world flag with a dot" warning
  is any dotted flag the world's dialogues set or test, or a hook names, whose prefix is no arc of the world. An arc
  can't be called `world` (the prefix of world flags inside an arc).
- **`late` matches only explicit `late` options**: `campaign.next_go()` with the result `late` skips options without
  a result (those are for a win or a loss). `too_late` is a built-in ending in `campaign.ending_of()` and a `go` the
  campaign lint accepts, as `party_lost`.
- **The arc state** is `{step, since, history, ending, result, text, stalled}` (`result`/`text` the ending's, kept so
  the journal needs no campaign); a history row `{step, place, result (win, lose or late), text, clock, note}`.
- **A step in progress** is the place in progress with `arc`, `step` and `scenario`: the place's id and name kept (the
  history says "The back alley"), never in peace, no NPC setup and no restock (the place's people stand in the
  place's own scenario), never done by a win; the chronicle's history row names `arc` and `step`. The world screen
  asks `Chronicle.fight_at()` what entering would play, so a peaceful place with a pending step opens the slot screen;
  the fight's heading is "<place> (<arc name>)" with the step's briefing.
- **Joins** are built as `Chronicle.start()` builds the party (numbered names, `tournament.fighter_id()`); past six
  they are `skipped` on the entry and noted in the arc's history ("the party is full: Wolf doesn't join").
- **The journal**: "until the night of day N" is the day of the last half-day before the step is due. The entry mark
  is `!!` (bold magenta) on the first cell of the entry's zone, drawn when seen (always in the DM view), and the ways
  in pane adds "!! <arc name>" after that entry. In the log a step's text is told once, by the narration.
- **Lint messages** beyond the spec's: "arcs: X: start: unknown place 'p'", "arcs: X: places: 'k' is no step of
  <campaign name>", "arcs: X: step 'k': unknown place 'p'", "arcs: X: no campaign 'raw'", "arcs: X: <raw>: <the
  campaign's first error>"; an arc id clashing with another world id is the shared "id 'x' is used twice" message.
  `world_lint()` gained the hooks `campaigns` (the folder) and `campaign_for(path)` (the editor lints its own
  campaign docs); `load_world()` gained `campaigns`.
- **Load check warnings**: "arcs: X is gone: its story is dropped", "arcs: X: step 'k' no longer exists: stalled",
  "arcs: X: its campaign is gone: stalled", "arcs: X: step 'k' has no place: stalled", "arcs: X: whole again: step
  'k' is pending".
- **Content**: the warehouse is a new building on Harbor City's south side, its door `w` at 13,9 (the risk layer
  cleared under the walls); `the_warehouse` plays Up on the Mezzanine. Vince's "Any work going?" starts `night_shift`
  and goes on to a new node `work`. Night Shift's `too_late_park` is a loss ("By the time you reach the park the wolves
  have had their fill...").
- **The editor**: the arcs are `ArcSection` in `ui/editor/world_arcs.py` (after the people); the campaign is written as
  its file stem, a `talk` start is left unwritten (the default).
- **Screenshots**: a new `journal` recipe; `world-screen` (the footer's `j`) and `editor-campaign` (the park's
  deadline and `late` row) rerun.
- **Tests**: the arc tests' world is a one-map town written into tmp_path (`tests/arcs_world.py`), its Night Shift a
  three-step copy whose alley has the preset `boss`.
