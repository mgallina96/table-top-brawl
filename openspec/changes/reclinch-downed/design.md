## Context

- **`cleanup(chars)`** (`src/fights/engine/resolve.py`) runs after every action and upkeep. It is idempotent. For a
  character who can't act (`not can_act(c)`: HP 0 or less, or unconscious), it does two things every time:
  - it releases everyone `held_by(c)`;
  - it sets every clinch of theirs to striking (`relate(c, o, "striking")`, which also releases a pin or hold between
    the two), with the note "`<c> can't keep hold: <o> is out of the clinch`".

  So a clinch with an incapacitated character never survives a cleanup.
- **Holds already end on the event, not the state.** `knock_down()` calls `clear_hold(c)` once. A hold started later
  on a downed victim isn't cleared by any standing rule. Only the clinch rule is a standing one.
- **`pass_out()`**'s docstring says "a pin stays (the holder can follow up)", but the next cleanup ends the clinch
  and the pin with it.
- **Movement:** `move_block(c)` → `_held_still(c)` refuses any move while `st(c)["range"]` holds a `clinch` entry
  ("clinched with <name>"). It sees only `c`'s own sheet, not the partner's.
- **Actions this unlocks** (`data/common/actions/`):
  - `grab` (striking → clinch, no requirement on the target) re-clinches;
  - `pin` (`target_has: prone`; `has()` counts down and unconscious as prone);
  - `choke` and `arm_bar` (`target_pinned_by_self`);
  - `headbutt`, `elbow`, `eye_gouge`, `bear_hug`;
  - `ground_pound` (when pinned);
  - `drag`;
  - `neck_snap` (`target_has_any: dazed, unconscious, down`, TEC 7) and `force_neck_snap` (`unconscious, down`,
    STR 7).

  `knee`, `throw`, `wall_slam` and `tackle` refuse a prone target and stay refused.
- **`clinchers(c, others)`** (scramble up) already ignores holders who can't act.

## Goals / Non-Goals

**Goals:**

- A clinch ends once when one of the pair stops being able to act; after that, opponents can clinch them again and
  the clinch stays.
- A fighter clinched only with incapacitated people can walk away.
- Nothing else about clinches changes while both can act.

**Non-Goals:**

- Teaching the AI to look for this (no new scoring term). If its decisions shift anyway, the house rules for AI changes
  apply.
- New actions or data changes.
- Changing how holds end (they already end at the knockdown).

## Decisions

1. **A let-go mark on the status.** `cleanup()` handles a character who can't act in two steps:
   - it releases whoever they hold (every time, as now: they can't hold anyone);
   - only when `st(c).get("let_go")` is not set, it ends their clinches and then sets `st(c)["let_go"] = True`.

   When `can_act(c)` is true, cleanup pops `let_go`. The key is read with `.get()` (real sheets don't have it), and
   it lives in the fight state like every status key. `reset` and a fresh fight start without it. The cleanup stays
   idempotent, and a second cleanup returns no notes.

   Alternatives considered:
   - Ending the clinches inside `knock_down()` / `pass_out()`, at the event. Those don't have the other sheets, and
     HP can drop below 0 through several paths (`settle()`, upkeep effects). The cleanup already sees everyone.
   - Remembering who started each clinch. That's more state for the same result.

2. **Free to leave.** `move_block()` / `_held_still()` takes the scene (an optional `others`). A `clinch` entry blocks
   the move only if that partner can act. Callers that have the scene pass it:
   - `why_not()` and `resolve()` for `--to`, dash and disengage;
   - the AI's move generation;
   - the fight screen's reachable cells.

   Without `others`, the old answer stands (blocked), which is the safe default for a caller that can't see the
   partner. Moving away goes through `sync_ranges()` as today, and it ends the clinch through `relate()`, releasing the
   pin.

3. **Who checks "can act":** `can_act()` as it is. The dead are already buried, apart and off the map.

4. **`pass_out()`'s docstring** is corrected. The hold is over, and the clinch and pin end at the next cleanup (once).
   The holder can re-clinch.

5. **The AI.** Nothing is added to it. Re-clinching may start to score through its existing lookahead (for example,
   `neck_snap` becomes reachable). Run `tests/test_frozen_ai.py`. If the frozen reference no longer matches:
   - `frozen_ai.json` is refrozen in the commit that changes the behaviour, with a note in "What changed in practice"
     on which picks changed and why;
   - the roster ratings are rerun and recorded.

   No strength gate (house rules): odd AI behaviour is fixed as it shows up in play.

## Risks / Trade-offs

- **Ratings and duels may shift.** Finishing moves on downed fighters become reachable, which can shorten fights. That
  is the intended rule, and the rerun ratings will show the size of the effect.
- **A stale mark on resumed fights:** the mark is popped as soon as the character can act. A fight state saved
  mid-knockout resumes with the mark set, which is correct.
- **Callers of `move_block()` without the scene** keep the old, stricter answer. The tests for walking away cover the
  CLI, the fight screen and the AI's move list.

## Open Questions

None.

## What changed in practice

- **Submissions on someone who can't act.** The grappling spec's "Submission progress" said "No progress SHALL be
  added to a defender who can't act", and `_blow_lands()` only called `submit()` for a defender who can act. That
  made the change's own scenario ("Pinning and choking a downed opponent": B has submission progress from A) and the
  proposal's "a hold started afterwards on a pinned, downed victim runs normally" impossible. Following the intent,
  the requirement is modified in this change's grappling delta:
  - a submission hit counts (progress, then the lock) on a defender who already couldn't act before the blow;
  - the blow that itself puts the defender down or out cold still adds none (as before, so "What ends a hold" holds);
  - nothing is rolled for a defender who can't act: no pass-out check and no yield check (`submit()` returns after
    the lock). Someone already down or out cold can't pass out or decide to give in.

  `tests/test_submission.py::test_no_progress_on_unconscious_or_down_target` became
  `test_progress_on_a_pinned_target_already_out` accordingly.
- **The march in `ai.suggest_near()`** also takes the scene: a fighter clinched only with a body now walks off
  towards the enemy instead of thinking about breaking free. `tests/test_stall.py`'s
  `test_clinched_with_a_body_breaks_free_under_pressure` described the old rule and became
  `test_clinched_with_a_body_walks_away`. `ai.in_the_way()` and `ai.threat_cells()` (through
  `enemy_reach(o, scene)`) take the scene too; `ai.foe_rows()` keeps the old, stricter answer.
- **Saving the mark on the fight screen.** `FightApp.cleanup()` saves only the sheets cleanup()'s notes name; it now
  also saves whoever's `let_go` mark changed, so a resumed fight keeps it.
- **The AI and ratings.** `tests/test_frozen_ai.py` still matches: `frozen_ai.json` is unchanged (no refreeze). The
  roster ratings (`fights-rating data/fighters/*.json --creature wolf --creature cyclops -n 30`) are identical to
  main's, since rating duels end as soon as someone is down or out cold: aida_grassi 5.3, aria_calder 5.2,
  britney_rogers 5.0, daisy_murray 5.5, hatsumi_masane 5.5, irina_prikhodko 3.6, julia_hartman 5.3, lola_corredor 4.8,
  luz_avalos 5.9, marie_claire_girardot 3.8, pete_rammer 8.3, zoie_ross 5.4, zoya_mitchell 9.9, wolf 6.2,
  cyclops 11.6.
