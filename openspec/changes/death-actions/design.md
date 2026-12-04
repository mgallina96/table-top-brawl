## Context

The end of a turn already has a pass that hears deaths: `R.fire_traits()` then `R.fire_splits()`, called from
`_resolve()`'s `close()` (resolve.py, after `close_turn()`) and at the end of `upkeep_scene()` (around resolve.py:6971).
They run before `cleanup()` buries anyone, so the dead still stand on their cells (`died_at` is the fallback). The
effects a death should cause already exist as action parts: area actions (`_resolve_area()`, `area_cells()`,
`_area_strike()`, `_area_hits()`), the acid `spill` step, damage types, `burning`. What is missing is a way to run an
action for a fighter who can no longer act.

## Goals / Non-Goals

**Goals:**
- An author writes a death action as an ordinary action (same editor form, same steps) plus `"trigger": "death"`.
- It fires on death only, once per fighter, chains, and is deterministic and replayable through the normal dice.
- Traits and splits keep their code and see the extra deaths.

**Non-Goals:**
- Firing on down, passing out, yielding, being hit, or other triggers (the field is an enum so they can come later).
- The AI reckoning with a foe's death action (standing back from a mech about to blow). A follow-up if play shows it.
- Aimed death actions (burst, line, cone): there is nobody left to aim.
- Death actions in the common pool.

## Decisions

**The death action is an action on the fighter's own list, marked by `trigger`.** Alternatives: a sheet field
`on_death: {action: id}` pointing at an action, or an inline action object under the sheet. A marker on the action
keeps one place to edit actions (the web editor's action form gains one field), reuses the schema and step validation
whole, and lets a creature have several. The cost is that every place that lists a fighter's actions must skip them:
`why_not()` refuses them (so the AI, the hints and every option list built on the rules skip them), and the web
fight's picker filters them out explicitly.

**Played as an `around` area with the actor's own cells included.** A living actor's `around` leaves out their own
cells; a dead one's area keeps them (that's where the puddle goes), which also makes `size` 0 meaningful. The
implementer adds a flag to the area path (for example an `own_cells` argument to `area_cells()`, or a dedicated
origin) rather than a second copy of the area code. The dead actor is not caught anyway: the area catches only the
living.

**One code path for the area.** `fire_death_actions()` builds a `StepCtx` for the dead fighter with the action, no
aim, no target, and drives the existing area resolution (`_area_strike()` / `_area_hits()` / the `always` list),
skipping cost, `requires`, charges and the precision check. `why_not()` is not called (it would refuse the dead). If
the area code reads the command's actor through `can_act()` or similar on the way, that check is bypassed by the
death-action entry, not relaxed for everyone.

**Attack: stat and `to_hit` only.** A dying actor would otherwise carry down/prone/wound penalties into the blast and a
mech's explosion would be weaker for being wrecked. The attack die is still rolled (purpose `attack`, who the dead
fighter, so tests script `"attack:M"`), so defenders keep their usual chance to dodge.

**Order: death actions, then traits, then splits.** Firing first means the trait and split passes need no change:
they scan the turn's events, which by then include every death the chain caused. The chain is a queue over the turn's
`Died` events; the fighters that already fired are remembered, so it ends (each fighter fires at most once; the fight
is finite). A blob that both bursts and splits lays its spill first, and its pieces then arrive on the acid; standing
on a spill at placement is whatever the spill rules already say about standing there.

**Where the dice come from.** `upkeep_scene()` already passes `dice` to `fire_traits()`; the death-action pass takes
the same `dice`. A turn without a `Died`, or a scene without a death action, scans the events and rolls nothing, so
seeded fights without death actions are unchanged (and the frozen AI snapshots, whose fixtures have none, don't move).

**Event.** `LastAct(who, action)` before the area's `Attacked`/damage/`SpillLaid` events, so narration and the web
can frame what follows as the dead fighter's doing. The area's own events name the dead fighter as actor as usual, so
kills credit them.

## Risks / Trade-offs

- [Code that assumes an area's actor is alive (stance, held object, light, the web's animation of the actor)] → the
  tests on the fixture creatures cover hit, miss, spill and chain; the web is checked by replaying such a fight.
- [Balance: a creature that explodes rates higher, and duels may end with both dead] → expected; ratings are
  on-demand, no gate.
- [The AI walks into blasts] → accepted for now (non-goal); a later change can teach `expect` about death actions.
- [A list of actions somewhere other than the rules (a balance figure, `test_shipped_data`'s "actions usable")] →
  tasks name balance and the shipped-data check explicitly.

## Migration Plan

None: a new optional field. Saved fights and sheets load unchanged.

## Open Questions

None blocking. Whether the AI should reckon with death actions is left to play.

## What changed in practice

Gaps the artifacts left open, decided while implementing:

- **`LastAct` carries the action's name** (`LastAct(who, action, name)`): the narrator needs the display name and the
  outcome may not have the dead fighter's sheet at hand. The line conjugates the name's first word
  (`narration.third_person()`: "burst into acid" -> "bursts into acid", "explode" -> "explodes"), so a death action is
  best named with a verb; the manual says so.
- **No `hits` either.** The spec refuses `spread`; a death action with `hits` would need shells with nowhere to aim, so
  the validation refuses `hits` too ("trigger: a death action plays once").
- **Where a death action's events end.** Nothing in the spec marks the end of the burst's events, and the readers
  (the record, the marks, the map's animation) must not mix them with the turn's actor's (a second `AreaStruck` or
  `Attacked` would rewrite the turn's own record). `events.last_act_spans()` cuts each from its `LastAct` to the next
  `LastAct`, `TraitFired` or `Split` (the passes that always follow). `narration._core()` builds the turn's record
  without them (`without_last_acts()`) and tells each death action from a record of its own span, inline at the place
  of its `LastAct` among the notices (after the "is dead"). The beat says it lowercase, mid-line.
- **`_area_strike()` isn't reused as is**: it always rolls the attack and reads the actor's conditions, gear and
  escape penalty. `_death_area()` emits the same `AreaStruck`/`Attacked` events itself (no attack die when nobody is
  caught, the attack being die + stat + `to_hit`), then reuses `_area_hits()` and the `S.run()` slots (`on_miss` on a
  miss, the `always` slot 19.5 for the spill) and leaves `ev.result` and the scratch alone. A death action doesn't add
  the dead to anyone's `provoked_by` (a grudge against the dead means nothing).
- **Balance figures** (task 2.3) figure a death action as the same `around` taken in play (`balance.as_taken()`,
  size 0 made 1, with a note), so `test_every_shipped_action_is_legal_somewhere` and the fights-balance table need no
  special case.
- **The web/map** (task 4.2): `marks.struck_areas()` pairs each `AreaStruck` with the action that struck it (the
  command's, or after a `LastAct` the death action, found by id on the dead fighter), so `fire_areas()`,
  `spill_areas()` and the scorch marks show a death action's flames and spray, an upkeep's included.
  `build_animation()` plays the turn's own action from its events without the death actions', then each death
  action's area at the end, as an area's hit (its flashes, flames and spray). The callouts still name everyone the
  turn's rolls name, the burst's victims included. Not checked in a browser in this pass: covered by these
  functions' tests only.
- **Content numbers**: blobling's `acid_burst` is `around` 1, AGI vs AGI, 1d3 acid, a 2-turn spill of 1d2;
  siege_mech's `reactor_blast` ("explode") is `around` 2, END vs AGI, 3d6 fire, `burning` on a crit.
