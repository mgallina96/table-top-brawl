## Context

The AI values a move by what it does (`value()`, `_rules_parts()`) plus place parts for where it ends
(`Move.extra`: exposure, terrain, cover, perches). With nobody near, a fighter marches on the nearest enemy
(`advance()`, `_walker_goal()`, `suggest_near()`'s march branch); a fighter who can shoot from afar
(`far_reach()`, `only_far()`) ranks its moves without a lookahead. Attitudes reach every AI entry point and the
playouts through a context (`attitudes_in()`, `_ATTITUDES`), set from the fight's overrides by fighter id; the fight
screen keeps those overrides in its settings (`fightfiles.py`, `"attitude"`), filled from a scenario's presets and
waves (`present/fight/setup.py` `scenario_attitudes()`, `logic.py` on a wave's arrival). A `reach` objective
(`objectives.py`) only decides an outcome.

## Goals / Non-Goals

**Goals:**
- A fighter's goal zone from its entry (`goal`), else its side's first `reach` objective.
- Progress towards the goal scored on every move, the goal held once reached, the march on the goal.
- Goals in the playouts, in a resumed fight, in waves; edited and linted like zones.
- The Battlefield's platoons cross the river.

**Non-Goals:**
- A new objective type or a new attitude: the goal is a field, any attitude can carry it.
- Goals set by hand on the fight screen (the sides screen keeps attitudes and lethality only); a goal comes from a
  scenario. The command line takes none either.
- Formations or coordinated advances: each fighter walks its own path to the zone.
- Goals in duels, ratings and the balance tools (no scenario there: no goal).

## Decisions

**A goals context, like attitudes.** `goals_in(goals)` sets a `ContextVar` of `{fighter id: rect}` (the engine's
cells, the level kept), and `goal_of(c)` reads it. Every entry point that takes `attitudes` takes `goals` next to
it (`suggest()`, `moves()`, `choose()`, `play_turn()`, `rank_moves()`, the playout's turn), so the playouts see every
fighter's goal without a parameter threaded through. Alternative considered: a goal on the fighter's status —
rejected, it would put an AI notion in the rules' state and in every save of the state.

**The fallback is resolved at setup, not in the AI.** Scenario setup (the fight screen's `scenario_setup()` path
and `playout.setup()`) computes each fighter's goal: the entry's `goal`, else the first `reach` objective of the
fighter's side. The fight's goals map is then the single source; the AI never reads objectives. A wave fighter gets
its own entry's goal or the fallback the same way when it arrives. So a resumed fight needs only its saved goals.

**Progress is a place part.** A move ending on cell `d` from start `s` gets "advancing on the goal" worth
`GOAL_STEP × (steps(s) − steps(d))`, steps by `R.path_steps()` from the zone's cells (a big fighter's footprint
as `advance()` does it), where `GOAL_STEP` is a constant sized so a step or two of progress weighs about a modest
blow (proposed 1.5 per step, tuned on the Battlefield and recorded in docs/dev). It is a place part
(`Move.extra`), so a move-then-act gets it for its `to` and a pure move for its cell, and the style's weights apply
under the advance knob. A move that ends in the zone gets a one-off arrival worth (`GOAL_ARRIVE`); one that starts in
the zone and ends outside costs "leaves the goal" (`GOAL_LEAVE`, larger than any step of progress). The steps
field from the zone is computed once per suggestion per goal (cached like the other path fields).
Alternative considered: a term in the playouts' evaluation only — rejected, the heuristic picks what is played out,
and a goal invisible to it would never be played out.

**The march heads for the goal.** In `suggest_near()`, when the actor has a goal it isn't in and nobody is near (or
it only shoots from afar), the march is to the goal's nearest cell instead of the nearest enemy: `advance()` gets a
goal mode (the zone's steps field instead of an enemy's), worth at least `ADVANCE_FLOOR` as a march is. A fighter in
its zone with nobody near waits there (the hold costs any step out).

**Attitudes first.** `passive`, `avoiding` and `follow` read no goal (their own intents stay); `aggressive` and
`defensive` do — a defensive fighter's "walks only towards whoever attacked them" yields to the goal's march.

**Persistence.** `fight.settings` gets `"goal": {fighter id: rect}` next to `"attitude"`; `fightfiles.py` reads and
writes it; the fight's logic object keeps `self.goals` and passes it to `AI.suggest()` (`auto.py`), and adds a wave
fighter's goal on arrival. A settings file without `goal` has none.

**Editing.** The scenario editor's preset and wave-fighter forms get a `goal` field picked on the map with the zone
picker (`mappick.py`), shown with its own mark; clearing it removes the key. Lint: a goal off the map, with a bad
shape or with no free cell is an error (the same checks a `zone` has).

## Risks / Trade-offs

- [The pull is too weak or too strong: soldiers dawdle, or walk past an easy kill] → one constant per part, tuned on
  the Battlefield by a few auto-played rounds, recorded in docs/dev; a per-entry weight is left for later.
- [A crowd jams a narrow way to the zone (a river crossing)] → progress is by path steps, so a blocked fighter takes
  another way or shoots; no formation logic.
- [Cost: a steps field per goal per suggestion] → cached per (zone, footprint) in the suggestion's cache; the
  Battlefield has one goal.
- [A `reach` objective now steers fighters in older scenarios] → only the fixture `loft_brawl` has one; the frozen
  snapshots show whether anything moves, and are refrozen if so.

## Migration Plan

None: `goal` is optional, a settings file without it has no goals. Rollback is reverting the change.

## What changed in practice

- **Goals stay in file form.** The context, `Playout.goals`, the fight's `goals` and `fight.settings` keep a goal as
  the scenario writes it (`[x1, y1, x2, y2]`, a fifth number its level), like a `reach` objective's zone, so the
  settings stay readable; `ai.goal_rect()` turns it into engine cells where the AI needs them.
- **A zone's steps field is `R.zone_steps()`**, a `PathField` seeded on the zone's cells (a big fighter: the top-left
  cells of squares overlapping the zone), cached in the path cache with the others rather than per suggestion.
- **No style knob.** There is no "advance" knob among the style weights, and the advancing parts aren't styled
  either, so the goal's parts aren't scaled by the style.
- **The constants:** `GOAL_STEP` 0.5 (not 1.5: on the Battlefield's mud 1.5 made the riflemen walk instead of shoot),
  `GOAL_ARRIVE` 2, `GOAL_LEAVE` 5; the reasons in `docs/dev/ai.md`.
- **The playouts add the goal's parts on.** evaluate() can't see a goal, so the parts of a played-out move are added to
  every run (as the stall pressure is), or the lookahead would undo the pull; the progress also goes into the cells'
  `rough()` and the kept destinations' score, and the cells nearest the goal are candidates, else a move-then-shot
  towards the goal would never be listed.
- **The march** with a goal replaces advance()'s walk only when it is a march (no blow possible this turn); a walk to
  an enemy one can hit next turn stays. `suggest_near()` marches on a goal even with no enemy anywhere on the map. A
  move gaining ground on the goal is not idle (the stall clock) and passes the defensive filter.
- **Slots** have no `goal` field, but their fighters take their side's `reach` zone like the presets.
- **`rank_moves()`** takes no `goals`: it never took `attitudes` either; the context set by `suggest()` covers it.
- **The lint**: a badly shaped goal is the schema's error (the `Zone` type); off the map or with no cell to stand on is
  `balance.goal_errors()` (presets) and `_wave_errors()` (wave fighters). There is no generated field reference for
  scenario entries, so the manual's scenarios page describes `goal` by hand.
- **The keys are `a` and `A`**, not `g` and `G`: `g` is the editor's Glyphs panel key (`tests/test_panel_keys.py`
  refuses a placer key that is also a panel's), and `a` is free in the editor.
- **The editor** draws the selected entry's goal with its own background (`GOAL_BG`), only while it is selected, and
  shows it in a `goal` line of the entry's fields.

## Open Questions

None open: the goal source (entry, then `reach`), holding on arrival, and the weight (advance while fighting) were
decided before the change.
