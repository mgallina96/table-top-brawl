# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A dice-based brawl resolver for fiction. It lives inside an Obsidian vault (`../People`, `../Scenes`, `../Clubs` are sibling note folders). `resolve.py` is a single-file, stdlib-only CLI that resolves **one action at a time** between characters stored as JSON sheets in `fighters/`. It mutates the sheets' `current_status` in place and prints outcome JSON for a narrator to turn into prose. It never decides when a fight ends; it only raises flags.

`resolve.py` has no dependencies and must stay stdlib-only. `fight.py` is a Textual TUI on top of it (the only runtime dependency, managed with `uv`). Tests are pytest (dev dependency) in `tests/`: `uv run pytest`. There is no linter or build step.

Tests never touch `fighters/*.json` for writing: `conftest.py` builds synthetic sheets in `tmp_path` (`make_char`) and swaps the RNG for `ScriptedRNG`, whose queued `randint` values are consumed in the order resolve() draws them (attack d10, defense d10, damage dice, heal dice, nerve d10, then a submission's pass-out d10 and yield d10, and last, in `end_turn`, a hold's damage dice and nerve d10). `test_data.py` checks the real pool and sheets read-only (it fails on unknown action fields or conditions), and `test_simulation.py` plays random legal fights and asserts state invariants after every turn (plus a grapple-biased brawl that starts with a pin, so submissions, pass-outs and interrupts get exercised). `test_submission.py` covers submissions, unconscious, interrupts and `cleanup()`.

## Commands

```bash
python resolve.py range fighters/a.json fighters/b.json striking   # apart|striking|clinch (default apart)
python resolve.py initiative fighters/a.json fighters/b.json       # d10 + initiative, prints turn order
python resolve.py options fighters/a.json fighters/b.json [--with c.json] --env wall   # usable actions + reason each other one is blocked
python resolve.py act fighters/a.json ACTION_ID fighters/b.json [--with fighters/c.json ...] [--env wall,blinding] [--seed N] [--dry-run] [--force]
python resolve.py act fighters/a.json pick_up --object '{"name":"beer bottle","tags":["light","swingable","throwable","breakable"]}'
python resolve.py status fighters/a.json fighters/b.json
python resolve.py reset fighters/a.json fighters/b.json            # current_status <- starting_status
```

`--common PATH` (before the subcommand) overrides the action pool location. To experiment without changing sheets, use `act --dry-run --seed N`. A blocked action exits 1 with `{"error","reason"}` and leaves files untouched.

Interactive loop (rolls initiative, cycles turns, stops on ctrl+c or when ≤1 fighter has HP):

```bash
uv run python fight.py fighters/*.json [--env wall,blinding] [--seed N] [--reset]
```

Use `--reset` when the sheets are from a finished fight; the app refuses to start with fewer than two living fighters. Act saves the sheets; Dry run runs `resolve()` on deep copies. `tests/test_fight.py` drives `FightApp` headless with `App.run_test()` (wrapped in `asyncio.run`, no pytest-asyncio).

Mid-fight roster (`f` in the TUI, `RosterScreen` → `FightApp.leave()`/`join()`): a fighter may leave (fleeing) only if `standing()` and not clinched with anyone alive (striking/apart are fine), and not if that would leave fewer than two alive, so add reinforcements first. Leaving sets their range to everyone to `apart` and drops them from `chars`/`order` (the turn index is adjusted; if the actor leaves, the next fighter is up). A joiner (sheet from the sheets folder or a typed path, optional reset to `starting_status`) must be standing, rolls d10 + initiative (`init_keys` keeps each sort key) and is inserted into `order` without changing whose turn it is; they arrive `apart` from everyone. Once the fight is over nobody can leave, but a join restarts it: `over` is cleared, the buttons come back and play resumes with the fighter after the last actor.

`--with FILE` (repeatable) adds third characters to the scene. Actions that touch someone besides actor and target (interrupting a hold: `pull_off`) need the held character's sheet; if the target is in reach of someone who wasn't passed, `act` exits 1 with `"more sheets needed"` and writes nothing. Every sheet passed is saved.

Library use: `from resolve import load, save, why_not, resolve, cleanup, upkeep`. `why_not(..., others)` and `resolve(..., others)` take the other sheets in the scene (the TUI passes everyone); call `cleanup(chars)` after every `resolve()`/`upkeep()`.

## Architecture

**Action pool merge** (`all_actions`): every character can use `common_actions.json` plus the `actions` array in their own sheet. A sheet action with the same `id` as a common one replaces it for that character. Each action is tagged `source: common|character`. If you edit the common pool, also copy it into the `brawl-character` skill's `references/`, so newly generated sheets don't duplicate common moves.

**Character sheets** (`fighters/<name>.json`, made by the `brawl-character` skill). `load()` requires `name`, `stats` (STR AGI END TEC WIT NRV), `actions`, `starting_status` and `current_status`. Optional fields: `initiative` (falls back to `(2*AGI+WIT)//3`), `willing_to_yield`, plus prose like `reasons` and `notes`. `current_status` holds hp/stamina, `conditions` (name → turns left, `null` = until removed), `range` (a per-opponent map keyed by **name**, kept symmetric on both sheets), `holding`, `pinned_by`, `submission_progress` and `low_hp_checked`. Saves are atomic (tempfile + `os.replace`).

**Action schema**: the fields interpreted by `why_not()` and `resolve()` define the action DSL. They are `category`, `target` (`self`/`opponent`), `range`, `cost`, `attack`/`defense` (stat spec; `"STR|AGI"` means use the higher), `to_hit`, `auto`, `damage` + `damage_stat`, `on_hit` (a string or `{cond, min_margin}`), `on_crit`, `on_miss_self`, `self_conditions`, `remove_self_conditions`, `set_range`, `requires` (`min_stat`, `self_has/not`, `target_has/not`, `target_has_any` (OR of conditions; an entry may be a list = AND group, e.g. `[["prone","dazed"],"unconscious"]`), `env_tag`, `holding_tag`, `not_holding`, `not_clinched`, `target_pinned_by_self`, `target_holding`, `target_pins_someone`), `allow_prone`/`allow_pinned`, `picks_up`, `held_damage`/`held_after`, `submission`, `interrupt`, `remove_target_conditions`, `stamina_gain`, `heal`, `disarm` and `self_damage`.

**Submissions** (`submission`: `true` = `{lock_at: 2}`, or an object `{lock_at, escape_penalty, hold: {stamina, damage, conditions}, pass_out: {at, turns, check, dc}, yield_check}`; see `submission_spec()`/`submit()`). Each hit adds to the target's `submission_progress` (and records `submission_by`). At `lock_at` the target gets `current_status.submission_hold` (`{by, action, name, escape_penalty, hold}`, copied from the action because the victim's turns can't see it) and `<name>:submission_locked` is raised. While it exists: `resolve()` subtracts `escape_penalty` from any action the victim uses that removes `pinned` (not just `break_free`; reported as `escape_penalty`), and `end_turn()`/`upkeep()` apply `hold` last, at the end of the victim's own turn (stamina, conditions, then damage through `hurt()`). From `pass_out.at` each hit forces d10 + stat vs `dc + progress - at`; a fail calls `pass_out()`: `unconscious` for `turns`, the hold is cleared but the pin stays. `yield_check` is one NRV check (vs 8) when the lock closes, skipped if they already passed out. The hold is cleared by `release_pin()`, `set_range()` leaving the clinch with the holder, `knock_down()`, death and `pass_out()`. A new status key must be read with `.get()` (the real sheets don't have `submission_hold`/`submission_by`).

**Interrupts** (`interrupt: {range, min_margin}` on an opponent action; `requires.target_pins_someone`). The target is a holder (`held_by(target, others)`: pinned by them or locked by them). On a hit every held character is released (`release_pin`) and `set_range(holder, victim, range)` runs; `range: "clinch"` therefore breaks the hold but keeps the grapple. The action's own `set_range` still sets actor-target distance. `why_not` and `resolve` need `others`; without the victim's sheet the action is blocked with "defender is not holding anyone down". Flag: `<victim>:released`.

**Waking**: `remove_target_conditions` (a hit removes the listed conditions; `unconscious` goes through `wake()`) and `WAKE_DAMAGE` (4+ damage in one hit wakes an unconscious target; crits count, unconscious targets are hit almost automatically). Waking leaves them `dazed` and raises `<name>:woke_up`. A new action field does nothing unless you also add handling for it in `resolve.py`.

**Turn model**: one `act` is the attacker's whole turn.
1. `start_turn` clears `guarding`/`bracing` and gives +1 stamina (not if winded), then pays the action's cost.
2. The roll is d10 + attack stat + mods against d10 + defense stat + mods. Margin > 0 is a hit and ≥ 5 is a crit (+2 damage, `on_crit` conditions).
3. `end_turn` applies bleeding (one HP per stacked instance; `conditions["bleeding"]` is a list of per-instance timers, see `bleeds()`) and ticks the actor's condition timers. Conditions gained this same turn don't tick.

Condition modifiers live in the `CONDITIONS` table, and `STANCES` maps guarding/bracing to the categories they absorb (+3 defense, then consumed). Below 30% HP the defender makes an NRV check (target 7, or 9 on repeats) that can raise `wants_to_yield`.

**Unconscious**: a timed condition (like `down`: defense -10, counts as prone, can't act, still targetable) but HP stays above 0, with no knockdown/wounded stack. `can_act(c)` (HP > 0 and not unconscious) is the single "may take a turn" test: `why_not`, `fight.standing()` and the simulation all use it. Unconscious fighters skip their turns through `upkeep()`, which ticks the timer; at 0 `wake()` runs. `knock_down()`/`settle()` remove it (down supersedes). `fight.py` does not end the fight while someone is merely unconscious.

**Down / dead**: HP may go negative. `hp <= 0` means *down*: `hurt()`/`end_turn` call `settle()` → `knock_down()`, which adds the permanent `down` (defense -10; `has(c, "prone")` is also true) and `wounded` conditions and increments `knockdowns` (each stack is -1 attack and defense in `mods()`). Down characters can't act but remain valid targets (so actions can use `requires.target_has: ["down"]`). `hp < -max_hp/2` is *dead* (`dead()`): untargetable, unhealable; it drops what it holds and `bury()` sets its range to everyone else to `apart` (releasing pins), so survivors aren't stuck in a clinch/pin with a corpse. `bury()` needs the other sheets, so it isn't called from `settle()`: `cleanup(chars)` (called from `cmd_act`, `FightApp.cleanup()` after every act and every skipped turn, and the simulation) buries the dead and also makes a holder who can no longer act (down or unconscious) release whoever they pinned (the clinch stays). Healing is the action field `heal` (dice), used by the common `help` action; it removes `down` once HP is above 0 but never `wounded`. `fight.py` skips down fighters' turns but runs `upkeep()` for them (bleeding and condition timers still tick; bleeding can kill), ends when ≤1 fighter is not dead, and also stops if nobody is standing. Leaving a clinch releases pins.

**Object pool**: `resolve.POOL` is a module-level list of `{name, tags}` for objects on the ground, persisted in `objects.json` (`--pool PATH`; `load_pool`/`save_pool`; `reset` clears it). Every place a character loses a held object calls `drop_held()`, which moves it into the pool; breaking is the exception and just destroys it. A pick-up action takes an object dict: if it *is* a pool entry (identity), `resolve()` removes it from the pool, otherwise it's a new scene object. `fight.py` shows a pool picker when the selected action has `picks_up`, and restores `R.POOL` after a dry run.

**Objects**: an object is `{name, tags, requires?, damage?, damage_stat?}` (same shape in the pool, in `current_status.holding` and in `starting_holding`). `requires` is a hard gate checked in `why_not` for `picks_up` actions (every stat must be met). Held-object damage comes from `held_dice()`: the object's own `damage`, else the highest `requires` value, else the `light`/`heavy` tags; thrown is one die step lower. `damage_stat` (may be `"STR|TEC"` = better of the two) overrides the action's. Whenever an object is copied (drop, pick-up) copy the whole dict, not just name/tags. A `ranged` object is fired with the common `shoot` action (`held_damage` + `requires.holding_tag: ranged`, any range; unlimited ammo). The object's optional `range_mod` (`{"clinch": -5}`) adds a to-hit modifier by current distance, applied in `resolve()` and reported as `range_mod` in the outcome; ranged objects also skip the heavy-object daze. An object makes its target bleed when it is `sharp` or has `bleeds: true` (checked in the `held_damage` branch of `resolve()`). `check_object()` validates new objects (CLI `--object` JSON). The TUI has no free-text object field: new object kinds go in `common_objects.json`, and the TUI only picks from the ground pool (`n` spawns a common object).

**Common objects**: `common_objects.json` (next to `resolve.py`, `--common-objects PATH`; keep a copy in the skill's `references/`) lists templates for objects. `resolve.py objects` lists them, `resolve.py spawn NAME [-n N]` adds instances to the pool (`spawn_object()` deep-copies, so equal instances are independent), and `fight.py` opens a picker with `n`. Every entry is validated by `check_object()` on load.

**Output contract**: `beat` is one factual sentence for the narrator. The flags that matter are `<name>:down`, `<name>:dead`, `<name>:back_up`, `<name>:wants_to_yield`, `<name>:submission_locked`, `<name>:unconscious`, `<name>:woke_up`, `<name>:released` and `knockdown`. A submission hit may also report `submission_progress`, `pass_out_check`, `yield_check` and `escape_penalty`; interrupts report `released`. `actor_state`/`target_state` include `hp_band` and `stamina_band`, so prose can avoid raw numbers. If you add a condition, update `CONDITIONS`, `BEAT_COND`, and possibly `STANCES` together.
