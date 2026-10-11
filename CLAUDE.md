# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A dice-based brawl resolver for fiction. It lives inside an Obsidian vault (`../People`, `../Scenes`, `../Clubs` are sibling note folders). `resolve.py` is a single-file, stdlib-only CLI that resolves **one action at a time** between characters stored as JSON sheets in `fighters/`. It mutates the sheets' `current_status` in place and prints outcome JSON for a narrator to turn into prose. It never decides when a fight ends; it only raises flags.

`resolve.py` has no dependencies and must stay stdlib-only. `fight.py` is a Textual TUI on top of it (the only runtime dependency, managed with `uv`). Tests are pytest (dev dependency) in `tests/`: `uv run pytest`. There is no linter or build step.

Tests never touch `fighters/*.json` for writing: `conftest.py` builds synthetic sheets in `tmp_path` (`make_char`) and swaps the RNG for `ScriptedRNG`, whose queued `randint` values are consumed in the order resolve() draws them (attack d10, defense d10, damage dice, heal dice, nerve d10). `test_data.py` checks the real pool and sheets read-only (it fails on unknown action fields or conditions), and `test_simulation.py` plays random legal fights and asserts state invariants after every turn.

## Commands

```bash
python resolve.py range fighters/a.json fighters/b.json striking   # apart|striking|clinch (default apart)
python resolve.py initiative fighters/a.json fighters/b.json       # d10 + initiative, prints turn order
python resolve.py options fighters/a.json fighters/b.json --env wall   # usable actions + reason each other one is blocked
python resolve.py act fighters/a.json ACTION_ID fighters/b.json [--env wall,blinding] [--seed N] [--dry-run] [--force]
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

Library use: `from resolve import load, save, why_not, resolve`.

## Architecture

**Action pool merge** (`all_actions`): every character can use `common_actions.json` plus the `actions` array in their own sheet. A sheet action with the same `id` as a common one replaces it for that character. Each action is tagged `source: common|character`. If you edit the common pool, also copy it into the `brawl-character` skill's `references/`, so newly generated sheets don't duplicate common moves.

**Character sheets** (`fighters/<name>.json`, made by the `brawl-character` skill). `load()` requires `name`, `stats` (STR AGI END TEC WIT NRV), `actions`, `starting_status` and `current_status`. Optional fields: `initiative` (falls back to `(2*AGI+WIT)//3`), `willing_to_yield`, plus prose like `reasons` and `notes`. `current_status` holds hp/stamina, `conditions` (name → turns left, `null` = until removed), `range` (a per-opponent map keyed by **name**, kept symmetric on both sheets), `holding`, `pinned_by`, `submission_progress` and `low_hp_checked`. Saves are atomic (tempfile + `os.replace`).

**Action schema**: the fields interpreted by `why_not()` and `resolve()` define the action DSL. They are `category`, `target` (`self`/`opponent`), `range`, `cost`, `attack`/`defense` (stat spec; `"STR|AGI"` means use the higher), `to_hit`, `auto`, `damage` + `damage_stat`, `on_hit` (a string or `{cond, min_margin}`), `on_crit`, `on_miss_self`, `self_conditions`, `remove_self_conditions`, `set_range`, `requires` (`min_stat`, `self_has/not`, `target_has/not`, `env_tag`, `holding_tag`, `not_holding`, `not_clinched`, `target_pinned_by_self`, `target_holding`), `allow_prone`/`allow_pinned`, `picks_up`, `held_damage`/`held_after`, `submission`, `stamina_gain`, `heal`, `disarm` and `self_damage`. A new action field does nothing unless you also add handling for it in `resolve.py`.

**Turn model**: one `act` is the attacker's whole turn.
1. `start_turn` clears `guarding`/`bracing` and gives +1 stamina (not if winded), then pays the action's cost.
2. The roll is d10 + attack stat + mods against d10 + defense stat + mods. Margin > 0 is a hit and ≥ 5 is a crit (+2 damage, `on_crit` conditions).
3. `end_turn` applies bleeding (one HP per stacked instance; `conditions["bleeding"]` is a list of per-instance timers, see `bleeds()`) and ticks the actor's condition timers. Conditions gained this same turn don't tick.

Condition modifiers live in the `CONDITIONS` table, and `STANCES` maps guarding/bracing to the categories they absorb (+3 defense, then consumed). Below 30% HP the defender makes an NRV check (target 7, or 9 on repeats) that can raise `wants_to_yield`.

**Down / dead**: HP may go negative. `hp <= 0` means *down*: `hurt()`/`end_turn` call `settle()` → `knock_down()`, which adds the permanent `down` (defense -10; `has(c, "prone")` is also true) and `wounded` conditions and increments `knockdowns` (each stack is -1 attack and defense in `mods()`). Down characters can't act but remain valid targets (so actions can use `requires.target_has: ["down"]`). `hp < -max_hp/2` is *dead* (`dead()`): untargetable, unhealable; it drops what it holds and `bury()` sets its range to everyone else to `apart` (releasing pins), so survivors aren't stuck in a clinch/pin with a corpse. `bury()` needs the other sheets, so it is called from `cmd_act` and `FightApp.cleanup_dead()`, not from `settle()`. Healing is the action field `heal` (dice), used by the common `help` action; it removes `down` once HP is above 0 but never `wounded`. `fight.py` skips down fighters' turns but runs `upkeep()` for them (bleeding and condition timers still tick; bleeding can kill), ends when ≤1 fighter is not dead, and also stops if nobody is standing. Leaving a clinch releases pins.

**Object pool**: `resolve.POOL` is a module-level list of `{name, tags}` for objects on the ground, persisted in `objects.json` (`--pool PATH`; `load_pool`/`save_pool`; `reset` clears it). Every place a character loses a held object calls `drop_held()`, which moves it into the pool; breaking is the exception and just destroys it. A pick-up action takes an object dict: if it *is* a pool entry (identity), `resolve()` removes it from the pool, otherwise it's a new scene object. `fight.py` shows a pool picker when the selected action has `picks_up`, and restores `R.POOL` after a dry run.

**Objects**: an object is `{name, tags, requires?, damage?, damage_stat?}` (same shape in the pool, in `current_status.holding` and in `starting_holding`). `requires` is a hard gate checked in `why_not` for `picks_up` actions (every stat must be met). Held-object damage comes from `held_dice()`: the object's own `damage`, else the highest `requires` value, else the `light`/`heavy` tags; thrown is one die step lower. `damage_stat` (may be `"STR|TEC"` = better of the two) overrides the action's. Whenever an object is copied (drop, pick-up) copy the whole dict, not just name/tags. A `ranged` object is fired with the common `shoot` action (`held_damage` + `requires.holding_tag: ranged`, any range; unlimited ammo). The object's optional `range_mod` (`{"clinch": -5}`) adds a to-hit modifier by current distance, applied in `resolve()` and reported as `range_mod` in the outcome; ranged objects also skip the heavy-object daze. An object makes its target bleed when it is `sharp` or has `bleeds: true` (checked in the `held_damage` branch of `resolve()`). `check_object()` validates new objects (CLI `--object` JSON and the TUI new-object field: `name: tag, STR>=5, dmg=1d8, stat=STR|TEC`).

**Common objects**: `common_objects.json` (next to `resolve.py`, `--common-objects PATH`; keep a copy in the skill's `references/`) lists templates for objects. `resolve.py objects` lists them, `resolve.py spawn NAME [-n N]` adds instances to the pool (`spawn_object()` deep-copies, so equal instances are independent), and `fight.py` opens a picker with `n`. Every entry is validated by `check_object()` on load.

**Output contract**: `beat` is one factual sentence for the narrator. The flags that matter are `<name>:down`, `<name>:dead`, `<name>:back_up`, `<name>:wants_to_yield`, `<name>:submission_locked` and `knockdown`. `actor_state`/`target_state` include `hp_band` and `stamina_band`, so prose can avoid raw numbers. If you add a condition, update `CONDITIONS`, `BEAT_COND`, and possibly `STANCES` together.
