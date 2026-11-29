## Why

Every opponent action today is one attack against one defense: a flurry of punches, a one-two, a double slash across
two people can only be written as one hit with bigger damage, or as an area that rolls a single attack for everyone.
Fiction is full of quick combinations, and the dice should play each blow of them, each one parried or not on its own.

## What Changes

- An action may carry `hits` (2 to 6): it resolves as that many hits in sequence, each a full contest under the current
  one-defender rules (its own `attack` die with flank, charge, range, height and cover; its target's `defense` die,
  modifiers and stance; its own margin, `damage` roll and `on_hit` / `on_crit` / `on_miss` on that target). The cost and
  the actor's own steps are paid and played once, after the last hit.
- `hits` works on area actions too: each hit is a whole area resolution (a mortar's `barrage` drops three shells),
  with its own aim, its own `attack` die, a `defense` die for each fighter it catches and its own `damage` roll.
  With `spread` each shell may be aimed at its own cell (`Command.aims`); without it every shell falls on the one aim.
- An action with `spread: true` may aim its hits at several fighters: the command carries a per-hit target list
  (`Command.targets`, repeats allowed, each target one the action could be taken against); hits it leaves unassigned go
  to the first target. Without `spread` every hit goes to the one target.
- A later hit whose target is dead, fled or no longer in reach (pushed away by an earlier hit, say) is lost: no roll,
  a `HitLost` event, and the narrator says the blow found nobody; a later shell whose area catches nobody is lost the
  same way. A downed target can still be hit, as now.
- New events `HitBegins` (hit n of N, on whom) and `HitLost`; the outcome's `result` is the best of the hits, its
  `target` the first target.
- The map's animation (TUI and web, `build_animation()`) plays the hits one after another: per hit a flash on its
  target (hit and crit colours as now, a dimmer flash for a miss), that hit's pushes, then a short gap before the next;
  for an area, per shell its flight, a flash on each fighter it caught (their own result) and its fire and gore.
- The narrator gives each hit its own beat; the summary says how many landed in words.
- The fight screen (presenter, so TUI and web) gets a hits selector for a `spread` action, like the compel selector;
  `fights-resolve act` gets `--targets ID,ID,...`.
- The AI and `expect()` value multi-hit actions (all hits on one foe, and for `spread`, splits over foes in reach);
  the frozen AI snapshots are refrozen.
- A new common action in base, `flurry` (2 hits, `spread`, TEC against AGI, −1 to hit, 1d4 STR each), mirrored into
  the skill's `references/common_actions/`.
- A `barrage` action on the modern-city Mortar (3 shells, `spread`, the mortar round's burst with −1 to hit, cost 4).
- Lint, schema, editor fields, the manual (actions, rules, fight screen, command line) and its generated references.

## Capabilities

### New Capabilities
- `multi-hit-actions`: actions of several sequential hits, on one defender or as repeated areas, their targets and aims, lost hits, events, narration, animation,
  the screen's and the CLI's picking, the AI's use, and the common `flurry`.

### Modified Capabilities
<!-- none: one-hit and area actions are unchanged; everything new lives in multi-hit-actions -->

## Impact

- Engine: `schema.py` (`hits`, `spread`, the refused steps), `state.py` (`Command.targets`, saved in the command log),
  `resolve.py` (`_resolve_multi()` beside `_resolve_area()`, legality per target), `events.py`, `narration.py`,
  `steps/query.py`, `expect.py`, `ai.py`, `balance.py` (lint and action figures), `session.py` / the CLI.
- Presentation: `present/map/draw.py` (`build_animation()`), `present/fight/turn.py` and `logic.py` (the hits
  selector), the editor's action fields; the web gets both through the presenters (bundle unchanged unless a new
  frame field is needed).
- Data: `data/settings/base/common/actions/actions.json` and the skill mirror; the Mortar in
  `data/settings/modern-city/common/creatures/soldiers.json`; the test fixtures.
- Web marks: `marks.fiery()` and `marks.bursts()` read one aim from the command today; they read every shell's.
- Tests: a new `tests/test_multi_hit.py`, animation and presenter tests, frozen AI snapshots refrozen.
