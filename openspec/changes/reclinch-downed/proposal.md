## Why

When a fighter goes down or out cold, every clinch they are in ends. That is right in the moment: someone who can't
act can't hold on. But `cleanup()` (`src/fights/engine/resolve.py`) re-applies the rule after every action. As long as
the fighter can't act, any clinch with them ends at once, even one an opponent starts afterwards. So a standing
attacker can never get hold of a downed or unconscious opponent:
- no pinning them so they can't get back up when they come round;
- no choke or arm bar on them;
- no clinch strikes or drags.

Shipped actions that exist for exactly this case are unreachable as a result. `neck_snap` and `force_neck_snap` need
clinch range on a `down` or `unconscious` target, and that clinch never survives the cleanup.

## What Changes

- **Dropping the clinch is a one-off.** When a fighter can no longer act, cleanup ends their clinches and releases
  their pins once, as today. It marks them as having let go, and doesn't end a clinch with them again while they stay
  unable to act. The mark clears when they can act again, so going down a second time drops the clinch again.
- **Re-clinching an incapacitated opponent works.** A standing attacker can clinch a downed or unconscious opponent
  again with `grab` or any action that sets clinch. From there they can:
  - pin them;
  - start a submission once they're pinned;
  - use clinch strikes;
  - drag them;
  - use `neck_snap` / `force_neck_snap`.

  Each action's own `requires` still applies; for example, `knee` and `throw` refuse a prone target.
- **The able one is free to leave.** A fighter clinched only with people who can't act isn't held in place. They can
  move, dash or disengage, and moving away ends the clinch. Once the incapacitated one can act again, the normal
  clinch rules hold for both.
- **Holds:** unchanged. A hold already ends when its victim goes down, since that happens at the knockdown itself. A
  hold started afterwards on a pinned, downed victim runs normally.
- **The AI:** no new rules for it. Its choices follow from its scoring as they are. If its decisions change, the
  strength gate, the benchmarks and the `frozen_ai.json` refreeze follow the house rules.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `grappling`: the "Clinch" movement rule (free to leave a clinch with only incapacitated partners), and "A clinch
  ends when one of the pair goes down" (once, then re-clinching is allowed).
- `action-resolution`: "Holders who can't act let go" (once, at the moment they stop being able to act).

## Impact

- `src/fights/engine/resolve.py`:
  - `cleanup()` and its let-go mark (a new status key, read with `.get()`);
  - the clinch check in `_held_still()` / `move_block()`, and its callers that have the scene;
  - the docstring of `pass_out()`.
- The AI and ratings may move: run the strength gate if `tests/test_frozen_ai.py` changes, and rerun the roster
  ratings.
- Tests: `tests/test_submission.py` (the cleanup notes), and new tests for re-clinching, pinning, choking, dragging
  and leaving a downed opponent.
- The manual: `docs/manual/rules.md` (Grappling) and `docs/manual/map.md` ("Being held"). Docs: `docs/dev/engine.md`
  (down/dead, cleanup).
