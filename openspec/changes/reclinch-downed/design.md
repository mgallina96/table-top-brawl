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
   - the change goes through the strength gate (`tests/bench_quality.py --what versus`, at least 400 mirror duels,
     the new side's 95% interval reaching 50%) and `tests/bench_grid.py --check`;
   - `frozen_ai.json` is refrozen in the commit that changes the behaviour;
   - the roster ratings are rerun and recorded.

   If the gate fails, stop and report rather than tune the AI (out of scope).

## Risks / Trade-offs

- **Ratings and duels may shift.** Finishing moves on downed fighters become reachable, which can shorten fights. That
  is the intended rule, and the gate and the ratings will show the size of the effect.
- **A stale mark on resumed fights:** the mark is popped as soon as the character can act. A fight state saved
  mid-knockout resumes with the mark set, which is correct.
- **Callers of `move_block()` without the scene** keep the old, stricter answer. The tests for walking away cover the
  CLI, the fight screen and the AI's move list.

## Open Questions

None.
