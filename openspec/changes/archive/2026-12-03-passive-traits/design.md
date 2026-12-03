## Context

A turn's events come out of `_resolve()` (and `upkeep_scene()` for a skipped turn) as typed events: `Died`, `Down`
(`down` in `events.py`), `Fled`, ... Conditions go through `R.apply()` (immunity, gear, `CANCELS`) and are reported
by `ConditionApplied`; their numbers are `vocab.CONDITIONS` (`bolstered`: +2 attack, +1 defense, 2 turns), their
words `BEAT_COND`, their price to the AI `ai.HARM`. Creature templates are strict models with `tags`; sheets are loose.
The nearest thing to a pack reaction today is an action (`swarm_bolstering` gives `bolstered`).

Answers asked up front: this change listens to **deaths and downs** only; **the Alpha and the Omega** both count as
the pack's leader; bloodlust **refreshes** its timer when it fires again, it doesn't stack.

## Goals / Non-Goals

**Goals:** a general, data-only way to give fighters reactions; the two ghoul reactions as its first use; no change
to any fight that has no traits (dice, states, AI).

**Non-Goals:** other triggers (hurt, bloodied, a crit, fire, a fighter fleeing) — the `on` list grows later; traits
that do more than give a condition (heal, move, act out of turn); the AI planning around others' traits (killing the
alpha first because it demoralizes the pack) — later, in the AI's goals; a trait's own check or chance (no dice).

## Decisions

1. **Field name `traits`**, not `passives`: `passive` is already an attitude (`vocab.ATTITUDES`).
2. **One pass at the end of the turn**, after the action, its moves and the cell effects, before `end_turn()`'s
   timers: in `_resolve()` and `upkeep_scene()`, over the turn's `Died` and `Down` events. A `Down` followed by a
   `Died` of the same fighter in one turn counts as `died` only. The subject's place is where they were (`died_at`
   for the dead, their cell otherwise); `within` is `cell_dist()` from the bearer's nearest cell. Bearers in join
   order, each trait in list order. The condition is given with the bearer's turn just played counted as `fresh`
   when the bearer is the actor, so a trait fired on the actor's own turn lasts its full turns.
3. **Sides**: `ally` and `foe` are judged with the fight's sides (`state.sides` over the sheet's), as the rules judge
   them elsewhere.
4. **No dice.** A trait's condition goes through `apply(dice=...)` so gear can resist it (that is a `gear_check`
   roll, only when the bearer wears such gear): a fight whose fighters have no traits draws exactly the same dice.
5. **New conditions** in `CONDITIONS`: `bloodlust` (3, 1, 3) and `demoralized` (-2, 0, 3), with `BEAT_COND`
   ("is mad with bloodlust", "loses heart") and `ai.HARM` (`bloodlust` negative, about -3; `demoralized` positive,
   about 2). The schema rejects a trait that gives an unknown condition.
6. **The AI** prices the conditions it gets and gives through `HARM` and needs nothing else; its frozen snapshots
   don't contain traits, so they shouldn't move; if they do, refreeze.
7. **The editor**: the sheet and creature forms get a `traits` list edited as the forms edit their other lists of
   records; the fighter details in the fight list each trait's name and description under the defenses.

## Risks / Trade-offs

- [A wipe of a pack cascades: many ghouls get conditions at once, many beats] → one beat per bearer per trait per
  turn, the condition's own beat merged into it.
- [`within` without line of sight: a ghoul behind a wall reacts] → accepted for now (the pack hears it).

## What changed in practice

- **The pass runs after `end_turn()`, not before its timers.** `fire_traits()` is called at the end of `_resolve()`'s
  `close()` (after `close_turn()`: the move after the action, the cell effects, `end_turn()`, the spills drying) and
  at the end of `upkeep_scene()`. The actor's timers have ticked by then, so a condition their own trait gives lasts
  its full turns without a `fresh` list (decision 2's intent), and the deaths `end_turn()` causes (bleeding, a hold's
  damage) are heard too.
- **`down` hears `Down`, `PassedOut` and `WantsToYield`**: the proposal's "goes down without dying: passes out, or
  yields" (the spec named only `Down`). A fighter who goes down and dies in the turn counts as `died` only.
- **`TraitFired` carries more than (who, trait, subject)**: also `on`, `condition` and `text`, so the narrator says it
  without the sheets. Its beat (and summary notice, dropped like every notice when a third party's name has a digit)
  is "<bearer> <text or the condition's beat words> as <subject> falls" ("goes down" for a down). It is emitted only
  when `apply()` gave the condition (an immune bearer, or one whose gear kept it off, gets nothing told), and the
  `ConditionApplied` (cause `trait`, `by` the subject) follows it; that cause has no beat of its own.
- **Only the command's scene reacts**: a command with `others=()` (tests, balance) has no bystanders.
- **The fighter details**: there is no fighter-details view in the fight; the action details (the `D` pane) list the
  selected target's traits with their descriptions under the action's lines, the roster lists every fighter's traits
  by name ("traits: leader falls, bloodlust"), and the spawn dialog's creature summary lists a template's.
- **The editor's `traits` field is a JSON text field** (a new field kind, `json`), on the sheet's and the creature's
  identity sections: the forms have no editor for nested records, and the JSON tab already edits the whole record. A
  half-typed or non-list text writes nothing; an untouched field keeps the traits as they were.
- `BEAT_COND` lives in `resolve.py` (not `vocab.py`); the trait constants (`TRAIT_ON`, `TRAIT_SIDES`, `TRAIT_WITHIN`,
  `TRAIT_WITHIN_MAX`) are in `vocab.py`. The lint needs nothing of its own: the schema's `Trait` model (on `LoadSheet`
  and `CreatureTemplate`) rejects an unknown trigger, condition or key and duplicate ids, and `lint_sheet()` and
  `check_creature()` run it.
- The ghouls' `bloodlust` trait has the `text` "howls, mad with bloodlust"; `leader_falls` uses the condition's words
  ("loses heart"). The Ghoul Ravager got the tags and traits, and no acid splash (as asked).
- The skill's builder accepts `traits` (checked as the schema does) and knows the two new conditions.
