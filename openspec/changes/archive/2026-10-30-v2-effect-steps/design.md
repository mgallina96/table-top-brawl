## Context

- **Assumed landed on `v2`** (`docs/v2/plan.md`): #1 fighters are ids; #2 dice are drawn by name
  (`dice.roll("damage", who, spec)`; the names in `v2-named-rolls`' table); #3 a fight is a `FightState` value and
  `resolve(state, command, dice) -> (state, events)` works on its own copy, the command carrying `actor`, `action`,
  `target`, `to`, `then`, `away`, `land`, `object`, `compel_target`; #4 every fact is a typed event emitted through one
  `emit` (`Damaged`, `ConditionApplied`, `Pushed`, `Landed`, `Dragged`, `Compelled`, `SubmissionProgress`, `Locked`,
  `Released`, `ObjectThrown`, `ObjectBroke`, `Disarmed`, `Healed`, `CaughtBreath`, `Fled`, `Flew`, `Knockdown`,
  `Cushioned`, `Charged`, `Attacked`, `Contested`, `KeptDown` ...); #5 range bands come from positions, clinch / pin /
  hold are `state.grapples` relations (`grapple()`, `end_grapples()`, `release_pin()`, `prune_grapples()`), and every
  fighter in a fight has a cell. Function names below follow those changes; where they named things differently,
  theirs win.
- **The DSL today** (counts at `bf60e19`): `schema.Action` has 40 fields, `schema.Requires` 25 keys, plus the nested
  `Submission` / `Hold` / `PassOut`, `Compel` / `Resist`, `Interrupt`. The shipped data (common pool, 5 creature
  files, 13 sheets, the test fixtures) holds 296 actions using every field but none outside the schema. `why_not()`
  reads them in `base_problem()`, `_own_problem()`, `_target_problem()`, `fixture_problem()`, `movement_problem()`,
  `drag_problem()`, `compel_target_problem()`; `resolve()` in `_approach()`, `_resolve_self()`, `_contest()`,
  `_let_fly()`, `_damage()` / `_held_hit()`, `_hit_moves()`, `_hit_target()`, `_break_holds()`, `_hit_self()`,
  `_cushion()`, `_blow_lands()`. Outside the engine: `ai.py` (about 90 reads), `fight.py` and
  `ui/fight/actions.py` (the details pane's `_detail_*`, the choices to ask: landing cell, drag cell, compel target,
  object), `balance.py` (`scenario()`, `rolls()`, `reach()`, `builder_score()`), the editor's `fields.SECTIONS`, the
  skill's `build_character.py` (its own key tables), `docs/manual/generate.py` (via `SECTIONS`).
- **Derived behaviours:** `closing(a)`, `slipping(a)`, `splits(a)`, `landing_action(a)`, the sight exemption, the
  fixture refusals (`fixture_problem()` reads `drag`, `set_range`, `submission`, `requires.target_pinned_by_self`,
  `pinned` in `on_hit`/`on_crit`, `compel`), `escape_penalty()` (an action removing `pinned` from the actor).
- **What the engine keeps as dicts:** actions stay plain dicts in memory (the editor edits raw JSON; the pydantic
  models validate only). This change keeps that.

## Goals / Non-Goals

**Goals:**
- One class per effect and per requirement, owning its validation, legality, application, words, expectation and
  balance setup. A new mechanic is a new class plus a line in the registry.
- The derived behaviours written down as steps.
- Seeded results identical to before the change; every shipped and old file still loads.
- `expected()` for every step, ready for #7.

**Non-Goals:**
- New mechanics, or any change to what an action does.
- Using `expected()` in the AI (#7), or deleting `ai.py`'s harm model (#7).
- Cell effects (`CellEffect`: `enter`, `stay`, `shoved`) and falls as steps: map data applied by the turn, not by an
  action (Open Questions).
- Typed action objects in memory.

## Decisions

### 1. The action's JSON shape

Action level: `id`, `name`, `description`, `narration`, `category`, `target`, `range`, `cost`, `requires`,
`allow_prone`, `allow_pinned`, `roll`, and five step lists: `before`, `always`, `on_hit`, `on_crit`, `on_miss`.

- **`roll`** groups what the contest needs: `{"attack": STAT, "defense": STAT, "to_hit": 0, "charge": false,
  "against": "target"}`. No `roll` means automatic: today's `auto: true` and every self action. `against:
  "clinchers"` is today's `vs_clinchers` (a self action contesting every clinched opponent). `charge` stays a roll
  property (+1 attack; the damage step adds the +1 damage). This removes three cross-field rules ("a rolled opponent
  action needs attack and defense", the `vs_clinchers` rule, "charge is on an opponent action").
- **The lists** say when a step applies:
  - `before`: before the roll, whatever happens (a `dash`, a `close_in`);
  - `always`: after the roll, hit or miss (`throw_held`: the object leaves the hand);
  - `on_hit`: when it works: a hit, a crit, an automatic action, a self action, a won contest against clinchers;
  - `on_crit`: also on a crit (margin ≥ 5; an automatic action never crits);
  - `on_miss`: on a miss.
- **A step** is `{"step": "<type>", ...params}`, with `min_margin` (default 0) allowed on any step in `on_hit` and
  `on_crit`: the step is skipped when the roll's margin is below it, and applies when there is no roll. This is the
  one way to express outcome tiers: today's condition entries' `min_margin`, `compel.min_margin` and
  `interrupt.min_margin` all become it, and any step gets tiers for free (`{"step": "push", "cells": 2,
  "min_margin": 4}`). `on_miss`, `before` and `always` refuse `min_margin` (nothing to compare).
- **`requires` keeps its shape**: an object, one key per predicate, values as today. A list of `{"req": ...}`
  objects was considered: noisier, allows duplicates, and the order is fixed by the registry anyway (Decision 4).

*Alternatives:* keeping `attack`/`defense`/`to_hit`/`auto` flat (less churn, but the three cross-field rules stay and
"rolls" stays a derived notion, `balance.rolls()`); single-key steps (`{"push": {"cells": 1}}`: a discriminated union
on `step` is what pydantic validates well and what the editor's type picker edits); a shorthand string for a
condition step (`"prone"`): two spellings for the editor, the builder and the migration, so no shorthand.

Before and after, four shipped actions:

```json
{"id": "haymaker", "name": "haymaker", "category": "strike", "target": "opponent",
 "range": ["striking"], "cost": 3, "attack": "STR", "defense": "AGI", "to_hit": -2,
 "damage": "1d8", "damage_stat": "STR",
 "on_hit": [{"cond": "dazed", "min_margin": 3}], "on_miss_self": ["off_balance"],
 "requires": {"self_type": ["humanoid"]}}
```
```json
{"id": "haymaker", "name": "haymaker", "category": "strike", "target": "opponent",
 "range": ["striking"], "cost": 3,
 "roll": {"attack": "STR", "defense": "AGI", "to_hit": -2},
 "requires": {"self_type": ["humanoid"]},
 "on_hit": [{"step": "damage", "dice": "1d8", "stat": "STR"},
            {"step": "condition", "cond": "dazed", "min_margin": 3}],
 "on_miss": [{"step": "condition", "on": "self", "cond": "off_balance"}]}
```

The tackle (a closing action today only because its range has `apart` and `set_range` is `clinch`):

```json
{"id": "tackle", "name": "tackle", "category": "grapple", "target": "opponent",
 "range": ["apart", "striking"], "cost": 4, "attack": "STR", "defense": "STR|AGI", "to_hit": -1,
 "damage": "1d4", "damage_stat": "STR", "requires": {"target_not": ["prone"], "min_stat": {"STR": 5}},
 "on_hit": ["prone"], "set_range": "clinch", "charge": true, "on_miss_self": ["prone"]}
```
```json
{"id": "tackle", "name": "tackle", "category": "grapple", "target": "opponent",
 "range": ["apart", "striking"], "cost": 4,
 "roll": {"attack": "STR", "defense": "STR|AGI", "to_hit": -1, "charge": true},
 "requires": {"target_not": ["prone"], "min_stat": {"STR": 5}},
 "before": [{"step": "close_in"}],
 "on_hit": [{"step": "damage", "dice": "1d4", "stat": "STR"}, {"step": "clinch"},
            {"step": "condition", "cond": "prone"}],
 "on_miss": [{"step": "condition", "on": "self", "cond": "prone"}]}
```

A submission (the step carries today's `submission` object; `true` becomes `{"step": "submission"}`, all defaults):

```json
{"id": "choke", "name": "choke hold", "category": "grapple", "target": "opponent", "range": ["clinch"],
 "cost": 3, "attack": "TEC", "defense": "END",
 "requires": {"target_pinned_by_self": true, "min_stat": {"TEC": 5}, "self_type": ["humanoid"]},
 "on_hit": ["winded"],
 "submission": {"lock_at": 2, "escape_penalty": 3, "hold": {"stamina": 1},
                "pass_out": {"at": 3, "turns": 3, "check": "END", "dc": 10}, "yield_check": true}}
```
```json
{"id": "choke", "name": "choke hold", "category": "grapple", "target": "opponent", "range": ["clinch"],
 "cost": 3, "roll": {"attack": "TEC", "defense": "END"},
 "requires": {"target_pinned_by_self": true, "min_stat": {"TEC": 5}, "self_type": ["humanoid"]},
 "on_hit": [{"step": "condition", "cond": "winded"},
            {"step": "submission", "lock_at": 2, "escape_penalty": 3, "hold": {"stamina": 1},
             "pass_out": {"at": 3, "turns": 3, "check": "END", "dc": 10}, "yield_check": true}]}
```

A compulsion:

```json
{"id": "compel_duel", "name": "call them out", "category": "dirty", "target": "opponent", "range": ["apart"],
 "cost": 1, "attack": "WIT", "defense": "NRV",
 "requires": {"min_stat": {"WIT": 7}, "self_type": ["humanoid"], "target_type": ["humanoid"]},
 "compel": {"actions": ["close_in"], "target": "actor", "turns": 1, "fallback": "free",
            "resist": {"stat": "NRV", "dc": 8}}}
```
```json
{"id": "compel_duel", "name": "call them out", "category": "dirty", "target": "opponent", "range": ["apart"],
 "cost": 1, "roll": {"attack": "WIT", "defense": "NRV"},
 "requires": {"min_stat": {"WIT": 7}, "self_type": ["humanoid"], "target_type": ["humanoid"]},
 "on_hit": [{"step": "compel", "actions": ["close_in"], "target": "actor", "turns": 1, "fallback": "free",
             "resist": {"stat": "NRV", "dc": 8}}]}
```

And a thrown object: `throw_object` (`held_damage: true, held_after: "drop"`) becomes `"always": [{"step":
"throw_held"}], "on_hit": [{"step": "damage", "held": true}]`.

### 2. The full mapping

Every field of `schema.Action` and its nested models:

| Today | V2 | Notes |
|---|---|---|
| `id`, `name`, `description`, `narration`, `category`, `target`, `range`, `cost` | unchanged | action level |
| `allow_prone`, `allow_pinned` | unchanged | action level: they waive a core check, they aren't requirements or effects |
| `requires` | unchanged shape | predicates, Decision 4 |
| `attack`, `defense`, `to_hit` | `roll.attack`, `roll.defense`, `roll.to_hit` | |
| `auto: true` | no `roll` | |
| `vs_clinchers: true` | `roll.against: "clinchers"` | self action, `requires.clinched` |
| `charge: true` | `roll.charge: true` | +1 attack; the `damage` step adds +1 when charged |
| `damage`, `damage_stat` | `on_hit: {"step": "damage", "dice", "stat"}` | an inert `damage_stat` (no dice, no held damage) is dropped |
| `held_damage: true` | `{"step": "damage", "held": true, "stat"?, "dice"?}` | `dice`: used when nothing is held, as today |
| `held_after: "break_if_breakable"` | `on_hit: {"step": "break_held"}` | |
| `held_after: "drop"` | `always: {"step": "throw_held"}` | thrown dice for the damage step, the throw range check |
| `on_hit` entries | `on_hit: {"step": "condition", "cond", "turns"?, "min_margin"?}` | one step per entry; `bleeding` twice is two steps |
| `on_crit` entries | the same in `on_crit` | |
| `on_miss_self` entries | `on_miss: {"step": "condition", "on": "self", ...}` | |
| `self_conditions` entries | `on_hit: {"step": "condition", "on": "self", ...}` | |
| `remove_self_conditions` | `on_hit: {"step": "remove", "on": "self", "conds"}` | |
| `remove_target_conditions` | `on_hit: {"step": "remove", "conds"}` | |
| `set_range: "clinch"` | `on_hit: {"step": "clinch"}` | adds the clinch relation (#5) |
| `set_range: "striking"` | `on_hit: {"step": "unclinch"}`, or `{"step": "throw"}` when `landing_action()` | ends the relations between the pair; `throw` also lands the defender next to the thrower |
| `set_range: "apart"` | `on_hit: {"step": "slip_away"}` | with `push` today it does nothing: dropped by the migration |
| (derived) `closing(a)` | `before: {"step": "close_in"}` | written by the migration where `closing()` is true |
| `move: "dash"` | `before: {"step": "dash"}` | |
| `move: "disengage"` | `on_hit: {"step": "disengage"}` | |
| `push: N` | `on_hit: {"step": "push", "cells": N}` | |
| `drag: N` | `on_hit: {"step": "drag", "cells": N}` | |
| `flee: true` | `on_hit: {"step": "flee"}` | |
| `heal` | `on_hit: {"step": "heal", "dice"}` | |
| `stamina_gain: N` | `on_hit: {"step": "catch_breath", "stamina": N}` | self action |
| `self_damage: N` | `on_hit: {"step": "self_damage", "hp": N}` | |
| `disarm: true` | `on_hit: {"step": "disarm"}` | |
| `picks_up: true` | `on_hit: {"step": "pick_up"}` | self action; the command's `object` |
| `submission` (`true` or object: `lock_at`, `escape_penalty`, `hold` {`stamina`, `damage`, `conditions`}, `pass_out` {`at`, `turns`, `check`, `dc`}, `yield_check`) | `on_hit: {"step": "submission", ...same keys}` | `hold` stays an object (applied at the end of the held one's turns, no roll) |
| `interrupt` {`range`, `min_margin`} | `on_hit: {"step": "break_holds", "range", "min_margin"}` | |
| `compel` {`category`, `actions`, `target`, `turns`, `min_margin`, `fallback`, `resist` {`stat`, `dc`}, `broken_by_damage`} | `on_hit: {"step": "compel", ...same keys}` | `min_margin` is the base field |

`requires` keys, each a predicate class (stage: when `why_not()` checks it, Decision 4):

| Key(s) | Predicate | Stage | Fixture refusal |
|---|---|---|---|
| `self_type`, `target_type` | creature type | actor / target | |
| `self_tags`, `self_tags_any`, `self_tags_not`, `target_tags`, `target_tags_any`, `target_tags_not` | tags (`tags_problem()`) | actor / target | |
| `min_stat` | stats | actor | |
| `self_has`, `self_not`, `target_has`, `target_not`, `target_has_any` | conditions | actor / target | |
| `env_tag` | scene tag | actor | |
| `holding_tag`, `not_holding`, `target_holding` | hands | actor / target | |
| `not_clinched`, `clinched`, `not_in_reach` | grapple relations (#5) | own | |
| `self_near`, `target_near` | map features (`near_problem()`) | own / target | |
| `target_pinned_by_self` | grapple relation | target | grappled |
| `target_pins_someone` | grapple relation | target | |

Core checks that belong to no field stay in `why_not()`: the actor alive and awake, the cost, prone or pinned
against `allow_*`, a defender present and alive, the range band, line of sight, a compulsion on the actor.

### 3. Step types and their order

`src/fights/engine/steps/`: `base.py` (the `Step` base, `StepCtx`, `Expect`), `harm.py` (`damage`, `heal`,
`self_damage`, `catch_breath`), `conditions.py` (`condition`, `remove`), `place.py` (`clinch`, `unclinch`,
`slip_away`, `throw`, `close_in`, `dash`, `disengage`, `push`, `drag`, `flee`), `objects.py` (`disarm`, `pick_up`,
`throw_held`, `break_held`), `holds.py` (`submission`, `break_holds`), `mind.py` (`compel`), `requires.py` (the
predicates), `query.py` (questions about an action, Decision 7), `migrate.py` (Decision 8), `__init__.py` (the
registries `STEPS`, `PREDICATES`, the order `SLOTS`, `run()`, `checks()`).

A step class:

```python
class Push(Step):
    kind = "push"
    Params = PushParams  # pydantic Strict model: cells: int >= 1, min_margin
    lists = ("on_hit", "on_crit")  # where it may go
    targets = ("opponent",)  # which actions may carry it
    once = True  # at most one per action
    against_fixed = "moved"  # a fixed defender refuses it: "moved" | "grappled" | "compelled" | None
    uses = ()  # command fields it reads: "to", "away", "land", "object", "compel_target"
    carries_movement = False  # splits(): the turn's movement can't be split around the action
    conflicts = ("dash", "disengage", "drag")

    def validate(self, p, a) -> str | None: ...  # rules needing the whole action (Decision 6)
    def check(self, p, ctx) -> str | None: ...  # legality it adds, with today's reason
    def apply(self, p, ctx) -> None: ...  # changes ctx's working state, emits events
    def describe(self, p, view) -> list[str]: ...  # words; `view` has the actor and target when known
    def expected(self, p, ctx) -> list[Expect]: ...  # Decision 9
    def arrange(self, p, sc) -> None: ...  # balance.scenario() setup (Decision 10)
```

Where each type may go (`lists`), as today's fields allowed and no more: `before`: `dash`, `close_in`; `always`:
`throw_held`; `on_miss`: `condition` on self; `on_crit`: `condition`; `on_hit`: every type but `dash`,
`close_in` and `throw_held`. Widening a type's lists later is a one-line change plus its slot's meaning (a crit-only
push, say).

Steps take their params as the raw dict (`p`); the `Params` model validates only. Classes are stateless singletons
in `STEPS = {kind: instance}`. `StepCtx` holds the working state, the command, `dice`, `emit`, the actor and
target ids, the outcome (`auto`, `hit`, `crit`, `miss`), the margin, `charged`, and a small queue shared by the
slots of one resolution (the rolled damage, the held object's extra conditions, the object in flight).

**The order** is a property of the engine, not of the data: `resolve()` runs fixed slots, and within a slot the
steps of `on_hit` then those of `on_crit` (on a crit), in list order. The migration and the editor write steps in
slot order, so a file reads in the order it plays. This reproduces `_resolve()` line for line:

| # | Slot | Today |
|---|---|---|
| 1 | core: `start_turn()` | `_resolve()` |
| 2 | `before`: `dash` (pays the cost, walks up to twice the speed) | `_approach()`, dash branch |
| 3 | core: the free move to `to` (not for a step that `uses` `to`) | `_approach()` |
| 4 | `before`: `close_in` (from 2 cells, steps next to the defender) | `_approach()`, closing step-in |
| 5 | core: the cost (unless `dash` paid it), `charged`, stopped on the way: `interrupted`, the turn ends | `_approach()`, `_resolve()` |
| 6 | core: the roll: none (`auto`); `against: clinchers` (a loss ends here); attack against defense, stances | `_contest()`, `contest_clinchers()` |
| 7 | core: `Flew` when a step flies (`throw_held`, held ranged damage, from 2+ cells); `always`: `throw_held` | `_let_fly()` |
| 8 | miss: `on_miss` steps; the turn closes | the miss branch |
| 9 | `damage` (rolls now: action or held dice, stat, +2 crit, +1 charged, at least 1; queues the object's dazed/bleeding), `break_held` | `_damage()`, `_held_hit()` |
| 10 | core: whether the defender was out cold | `was_out` |
| 11 | `clinch`, `unclinch`, `slip_away`, `throw`, `drag`, `disengage`, `push`; core: a fall over an edge | `_hit_moves()` |
| 12 | `condition` on the target (all entries and the queued object conditions in one `apply_all()`), `disarm`, `remove` on the target | `_hit_target()` |
| 13 | `break_holds` | the interrupt |
| 14 | `condition` on self (one `apply_all()`), `remove` on self, `self_damage`, `catch_breath`, `pick_up` | `_hit_self()`, `_resolve_self()` |
| 15 | core: `Knockdown` when the target went prone; soft ground takes its share of the damage | `_cushion()` |
| 16 | `heal` | `_blow_lands()` |
| 17 | core: the damage is dealt (`hurt()`: the nerve check; waking a defender out cold by 4+) | `_blow_lands()` |
| 18 | `submission`, `compel`, `flee` | `_blow_lands()` |
| 19 | core: `close_turn()` (the move after, cell effects, `end_turn()`) | `close_turn()` |

A self action is the same table with no defender: slots 1-6, then 14. Two of today's quirks are kept exactly: a
`remove` on self in a self action deletes the condition and emits `ConditionRemoved`, while in an opponent action it
releases a pin through `release_pin()` and emits nothing (Open Questions); `condition` steps of one side are applied
together, so a condition listed twice keeps its longest timer and bleeding stacks per entry, as `apply_all()` does.

*Alternative:* the data's list order is the apply order. More expressive, but authors would need to know the
engine's phases (damage is rolled before the shove and dealt after it, because soft ground and falls change it),
and today's order is what keeps the seeds. A later change can add slots; the files are already written in slot
order.

### 4. Requirements and checks, in today's order

`why_not()` walks one ordered list, `CHECKS`, of core checks, predicates and step checks, and returns the first
reason, so every reason and its precedence stays as today (the `options` listing, the fight screen, the tests):

| # | Check | Kind |
|---|---|---|
| 1 | the free move to `to`, the move after (`then`) | core |
| 2 | alive, awake; the cost; prone or pinned against `allow_*` | core |
| 3 | `self_type`, self tags, `min_stat`, `self_has`, `self_not`, `env_tag`, `holding_tag`, `not_holding` | predicates, stage actor (where the actor stands doesn't matter: `skip_base`, cached across cells) |
| 4 | `not_clinched`, `clinched`, `not_in_reach`; `slip_away` / `flee` while rooted; `self_near`; `pick_up` (needs an object, within reach, can handle it) | predicates and step checks, stage own |
| 5 | (self action: legal here) a defender, alive | core |
| 6 | `throw_held`: too far to throw; the range band; `close_in`: too far, can't move, no room; line of sight (not for an action carrying the actor's own movement: `dash`, `disengage`, `close_in`) | step checks and core, stage range |
| 7 | `target_type`; a fixed defender: moved (`drag`, `throw`), grappled (`clinch`, `submission`, a `pinned` condition, `target_pinned_by_self`), compelled (`compel`); target tags; `target_near` | predicates and `against_fixed` |
| 8 | `target_has`, `target_not`, `target_has_any`; `target_pinned_by_self`, `target_holding`, `target_pins_someone` or a `break_holds` step | predicates and step check |
| 9 | `dash` / `disengage`: somewhere to go; `drag`: a cell to drag to; `compel`: the chosen target | step checks |
| 10 | a compulsion on the actor (`compelled_block()`) | core |

A predicate class: `keys`, `Params`, `stage`, `against_fixed`, `check(v, ctx)`, `describe(v)` ("defender: prone",
the details pane's "Needs:"), `arrange(v, sc)`.

### 5. Seeds stay identical

Achievable, and required: the steps reach every die in today's order (attack, defense, the contests, cell effects on
the way, damage in slot 9, falls in slot 11, heal in 16, the nerve check in 17, pass-out and yield in 18, then the
turn's end), under #2's names. Two safety nets:

- **A golden test recorded before the engine changes** (`tests/test_steps_golden.py`, a syrupy snapshot): every
  fixture action (common pool, creatures, sheets of `tests/fixtures/data/`) set up by `balance.scenario()` against
  every-stat-5 baselines, resolved with seeds 0-19, plus a few hand-made scenes (a throw onto soft ground, a push over
  an edge, a drag over a trap, a choke to pass-out, a compel `choose`, a scramble-up against two clinchers, a pick-up),
  each outcome's events and the state afterwards. It must pass unchanged after the migration and the new engine.
- **`tests/test_frozen_ai.py` untouched.** The AI reads actions through `steps.query` (Decision 7) and decides the
  same; no snapshot refreeze and no roster rating rerun. A difference is a bug in the port, not a refreeze.

### 6. Validation

`schema.Action` holds the action level, `Roll`, `Requires` (unchanged) and the five lists, each a discriminated
union on `step` built from the registry (`Annotated[Union[*STEP_MODELS], Field(discriminator="step")]`). The rules:

- per step model: its own fields (`cells >= 1`, dice like `1d6`, a known condition, ...);
- per step class: `lists`, `targets`, `once`, `conflicts`, and `validate(p, action)` for the rest. Today's
  cross-field rules land in the step that needs them: `drag` needs range `[clinch]`; `flee` needs range `[apart]`
  and `requires.not_in_reach`; `against: clinchers` needs a self action and `requires.clinched`; `close_in` needs
  `apart` in the range; a `clinch`, `unclinch` or `throw` step on an action usable `apart` needs a `close_in` (what
  `closing()` implied); `dash` / `disengage` / `drag` don't combine with each other, with `push`, or with the
  relation steps (today's "move and set_range", "move and push", "drag with move, push or set_range"); `throw` needs
  range `[clinch]` and a `prone` condition step; `break_held` needs a held `damage` step; `submission`'s
  `pass_out.at` not before `lock_at`; `compel` names a category or actions and has `resist`;
- `targets` turns today's silently inert combinations into errors: a heal, a push, a `set_range` or an `on_hit`
  condition on a self action did nothing (`_resolve_self()` never reads them). No shipped or fixture action has one
  (checked at `bf60e19`); the builder already refused heal and disarm on self actions;
- warnings (lint, not errors): `on_crit` or a `min_margin` on an action without a roll (inert, as today).

Messages name the list, index and step: `on_hit[1] push: cells must be an integer >= 1`, `on_hit[0]: unknown step
'zap'`, `on_miss[0] damage: can't go in on_miss`, `on_hit[2] catch_breath: only on a self action`, `push appears
twice`. The load-time check (`LooseAction`) keeps its scope on the new shape: condition steps' `cond`, a submission
hold's conditions, `narration`, the tag predicates. The field sets (`ACTION_FIELDS`, `REQUIRES_FIELDS`, `ROLL_FIELDS`,
`STEP_KINDS`, each step's fields) come from the models and the registry.

### 7. `steps.query`: one place that reads an action

`query.py` answers what the rest of the code asked fields for: `rolls(a)`, `roll(a)`, `steps(a, kind, lists=...)`,
`has(a, kind)`, `conditions(a, lists, on="target", margin=None)` (what `cond_entries()` did), `damage(a)`,
`closing(a)`, `slipping(a)`, `landing(a)`, `splits(a)`, `aimed(a)`, `submission(a)`, `compel(a)` (today's
`compel_spec()`), `interrupt(a)`, `removes_own(a, cond)` (`escape_penalty()`), `uses(a)` (which choices the
fight screen and the CLI must ask: landing cell, drag cell, slip-away cell, object, compel target), `flies(a, held)`,
`thresholds(a)` (every `min_margin` its steps use, for #7). `ai.py`, `fight.py`, `ui/fight/actions.py`,
`balance.py` and `rating.py` read actions only through it. #7 deletes most of the AI's uses; the module stays as
the engine's own vocabulary.

### 8. Migration: on read always, on disk once

`migrate.py` is pure and stdlib-only (no `fights` imports), with one function, `migrate_action(a) -> dict`:
idempotent, returns a new dict in the new shape, keys in the canonical order, steps in slot order, unknown keys
kept (so the full schema still reports them). An action is old when it has an old-only key or a list entry without
`step`; a new action passes through unchanged.

- **On read:** every loader runs it: `load_entries()` (common actions and creature templates), `R.load()` (sheets),
  `balance` (`--sheet`), the editor's raw load, `build_character.py` (drafts). The cost is once per load. This is
  how old sheets, old creature files, sheets built by an old copy of the skill and `main`'s action edits keep
  loading, and it is permanent (the plan's "old files still load"), not a shim to remove.
- **On disk, once:** `uv run fights-migrate-actions [PATH ...] [--dry-run]` (entry point in `migrate.py`'s `main()`;
  default paths: `data/common/actions/`, `data/common/creatures/`, `data/fighters/`, the skill's
  `references/common_actions/`) rewrites each file in place with its own indent, newline and final newline, sets a
  sheet's `schema_version` to 2, and prints what it changed. The change runs it on `data/` and on
  `tests/fixtures/data/` (and the loose fixtures in `tests/fixtures/`), in its own commit.
- **The editor** opens an old-format file migrated in memory, marked unsaved, with a notice ("old action format:
  save to rewrite it"); the byte-for-byte round trip holds for files in the new format.
- **Merging `main` into `v2`** after this change: take `main`'s data file, run `fights-migrate-actions` on it, commit
  (until then the on-read migration loads it anyway).
- **Tests:** `conftest.action(**kw)` builds its dict and migrates it, so the ~165 calls with old keywords
  (`action(on_hit=["prone"], set_range="clinch")`) keep working; the few hand-written action dicts passed straight
  to `why_not()` / `resolve()` are rewritten. New tests use the new shape.

*Alternatives:* migrate on read only (the data, the mirror and the editor would stay old forever, and the editor
round trip would rewrite files on every save); rewrite once and reject old files (breaks the plan's rule and
`main`'s merges); a `format` version key on every action (the shape tells already).

### 9. `expected()`

`Expect(event, p=1.0, dist=())`: an event the step would emit, its chance, and for a number its exact distribution
(the event's number holds the mean). `expected(p, ctx)` is asked within one outcome class (#7's margin bands: the
`ctx` carries the outcome and a representative margin), reads the state without changing it, and draws no dice:
`damage` gives `Damaged` with the dice's exact sum distribution after the stat, crit and charge bonuses (soft ground
is applied by the core slot, as in `apply()`); `condition` its `ConditionApplied`; `push` / `drag` / `throw` /
`slip_away` the `Pushed` / `Dragged` / `Landed` / `Moved` they would emit with the cells; `submission` its
`SubmissionProgress`, `Locked` and the pass-out and yield checks' chances; `compel` `Compelled` with the expected
obeyed turns from its resist check; `heal`, `catch_breath`, `self_damage`, `disarm`, `pick_up`, `throw_held`,
`break_held`, `break_holds`, `flee` their events. `R.expect()` and the margin bands are #7's; this change delivers
the per-step functions and a test that each agrees with `apply()` (Decision 11).

### 10. Balance

- `scenario()` keeps its placement (`_place_at_range()`, `_place_near_features()`, `_charge_run_up()`), then runs
  every predicate's `arrange()` and every step's `arrange()` in registry order: `min_stat` raises the stat,
  `self_type` / tags / conditions / holdings as today, `break_holds` pins a bystander, `pick_up` lays an object next
  to the attacker, `compel` with `target: choose` names the bystander, `roll.charge` sets the run-up, `close_in`
  places the defender 2 cells away. Notes are unchanged. The rule "a new `requires` key must be taught to
  `balance.scenario()`" becomes "a new predicate or step implements `arrange()`" (a registry test fails for a class
  without it, unless it declares `arranged = False` with a reason).
- `rolls(a)` is `"roll" in a`; `reach()` reads `dash`, `disengage`, `close_in`, `throw_held` through `query`;
  `builder_score()` is (mean of the `damage` step's dice + 1.5 × the target `condition` steps in `on_hit` +
  `roll.to_hit`) / cost; `simulate()` tallies events as #4 left it. The figures don't change (the balance tests).

### 11. The editor's action form

- **Field rows stay** for the action level and `requires` (`fields.SECTIONS`: Basics, Roll (a toggle: on = rolled),
  Requirements, Stance). The rows of today's Damage and effects, Attacker, Objects, Submission, Compel, Interrupt and
  Special sections go.
- **`StepList`** (new, `src/fights/ui/editor/steps.py`, beside `CondList` in `dialogs.py`), one per list the
  action may have (`before`, `always`, `on_hit`, `on_crit`, `on_miss`; a self action without a roll shows only `On
  success` for `on_hit`): a block per step with its type, its `describe()` line as the block's title, a remove
  button, and its fields as `FieldRow`s generated from the step's `Params` (nested models by dotted path:
  `hold.stamina`, `pass_out.dc`, `resist.stat`); `+ step` opens a type picker filtered by the list, the action's
  target and `once`; a new step is inserted at its slot. The margin box (`min_margin`) shows where a roll decides,
  as today's condition rows. Help texts come from each `Params` field's `description`, written once and read by the
  editor, the manual and the skill's reference.
- **Writes only what was touched**: a list is written back as a whole when one of its steps changes; an emptied list
  is removed. Removing a step and adding the same type again in the same list during the session brings its last
  values back (today's toggle-section stash).
- The JSON tab is unchanged. Lint shows the step-scoped messages. `EditorApp` keeps its coupling bound: the step
  list lives in its own module.

### 12. The skill and the manual

- `build_character.py` stays stdlib-only. Its key tables become the step tables (kinds, params, lists, targets), and
  its checks follow Decision 6 (its guideline bounds unchanged: cost 0-6, to-hit −3..3, lock_at ≤ 5, ...). It
  imports `migrate_actions.py`, a copy of `src/fights/engine/steps/migrate.py` kept equal by
  `tests/test_shipped_data.py` (like the common folders' mirror), so a draft written the old way still builds.
- `action_schema.md` and `SKILL.md`'s example draft are rewritten; the step table in `action_schema.md` is generated
  (`<!-- generated: action-steps -->`, the same section as the manual's).
- `docs/manual/generate.py`: `action-fields` (the form's sections, as today) and a new `action-steps` section (per
  step type: what it does, the lists it may go in, its fields with kind and help). `actions.md` is rewritten around
  the new anatomy.

## Risks / Trade-offs

- **Order subtleties** (damage rolled in slot 9 and dealt in 17; one `apply_all()` per side; the two `remove`
  semantics; on_hit before on_crit within a slot; the queued object conditions after the action's own). Mitigation:
  the golden test, recorded before any engine change, and the untouched frozen AI snapshots.
- **Speed.** Dispatch adds lookups to every `resolve()` and `why_not()` the AI makes. Steps are singletons working on
  the raw dicts; `steps.plan(a)` (the action's steps by slot) is cached per action dict if `bench_grid.py --check`
  shows a cost (on demand, not a gate).
- **Parallel specs.** #3-#5 modify some of the same requirements (legality, distance, grappling). The delta specs
  here are written against `bf60e19`; they are rebased on the archived #3-#5 before implementing (task 0). The
  requirements elsewhere that name old fields (grappling, compulsion, objects, grid-movement, narration-output)
  read through the data-validation requirement "Old action fields map to steps"; the archive commit renames them.
- **`main` keeps editing actions.** Loaded through the on-read migration; the merge procedure runs the script.
- **One-line messages change** (`on_hit: unknown condition 'x'` becomes `on_hit[0] condition: unknown condition
  'x'`). Tests and the manual's examples follow.
- **A vendored migration in the skill** can drift. A test keeps it equal.
- **Generic `min_margin`** allows tiers on any step, which nobody uses yet. It costs nothing in the order and is the
  natural tier mechanism for later content.

## Migration Plan

1. Record the golden outcomes on the base commit.
2. Route every outside read through `steps.query` (old format still): no behaviour change.
3. Land the steps, the predicates, the new schema and the on-read migration; delete the old branches of
   `resolve()` / `why_not()`; the golden test and the frozen AI pass.
4. Rewrite `data/`, the skill mirror and the test fixtures with `fights-migrate-actions` (its own commit).
5. Editor, skill, docs. Rollback at any point is reverting the branch; old files load throughout.

## Open Questions

None left.

- **The two `remove` semantics**: Decided (2026-10-29): both kept, for identical seeds and logs. Not unified unless it causes a
  problem in play.
- **Cell effects as steps**: Decided (2026-10-29): not in this change. #7 adds `R.expect_cells()`; a follow-up after #7 turns cell
  effects into steps only if that duplicates the `condition` and `damage` steps.
- **`on_crit` as a list**: Decided (2026-10-29): yes, a list of its own.
- **Names**: Decided (2026-10-29): `step` for the key, `on_miss` for the list.
- **Stricter validation** (combinations that do nothing today are refused) and **old field names in other specs
  renamed at archive** (task 10.4): Decided (2026-10-29): both as designed.

## What changed in practice

Written after the implementation; each item is a place where the code differs from the plan above, and why.

- **Task group 0.** The delta specs already named the same requirements the archived specs have (checked by listing
  each MODIFIED requirement's scenarios against the current spec: the scenarios the deltas dropped are the ones the step
  shape replaces). The names of #3-#5 are the ones this change uses (`Events`, `Outcome`, `band_between()`,
  `grapple_scene()`, `state.grapples`, `make_clinch()`, `end_grapples()`, `release_pin()`, the named rolls). Task 0.4:
  `fight.py`, the editor's `main()` and `balance.main()` no longer rebind `R.COMMON_*_PATH`; they build a `Library` from
  their options and make it the default (`R.use_library()`, kept across `reload_library()`); `conftest` resets it.
- **`steps.query` has more, and different, functions than Decision 7 lists.** Each reads one concept, with the answer
  the field used to give (`Q.damage_dice()`, `Q.damage_stat()`, `Q.held_damage()`, `Q.thrown()`, `Q.push()`, `Q.drag()`,
  `Q.move()`, `Q.set_range()` (derived from `clinch` / `unclinch` / `throw` / `slip_away`), `Q.conditions(a, slot, on)`,
  `Q.removes()`, `Q.submission()`, `Q.compel()`, `Q.interrupt()`, `Q.affects_target()`, ...), so the AI and the screens
  changed by renaming a read, not by being rewritten (group 2 was done on the old shape first and passed the frozen
  snapshots untouched; group 3 only changed the module's body). `Q.plan(a)` remembers each action's first step of every
  type by identity (the AI asks millions of times: without it the AI tests were 55% slower, with it 7%); an action
  edited in place needs `Q.forget(a)` (`balance.lint()` and `scenario()` call it).
- **The order is decimal slots.** A step class has `SLOT`, or `slot(p, where)` where it depends on the list or on `on`
  (`condition`: 8 on a miss, 12 on the defender, 14 on the actor). The conditions of a side are queued by the step and
  applied together by `_flush()` in the core (the held object's extra conditions go after the action's own, and the
  flush runs even when the action has no condition step). `_resolve()` was split (`_resolve_hit()`) for the statement
  bound. Seeds are identical: `test_steps_golden.py` was recorded before the engine changed and passes untouched, and so
  do `test_frozen_ai.py` and `test_narration_golden.py`.
- **Helpers that stayed in `resolve.py`.** `submit()`, `compel()`, `flee()`, `hurt()`, the geometry (`push()`, `walk()`,
  `drag_paths()`, `fall()`) and the grapple helpers are rules, not action reads: the steps call them. Removed:
  `apply_set_range()`, `_approach()`'s branches, `_resolve_self()`'s, `_damage()`, `_held_hit()`, `_land()`, `_drag()`,
  `_disengage()`, `_push_back()`, `_hit_moves()`, `_hit_target()`, `_break_holds()`, `_hit_self()`, `_heal()`,
  `_catch_breath()`, `_let_fly()`, `fixture_problem()`, `_pickup_problem()`, `drag_problem()`, `closing()`, `slipping()`,
  `splits()`, `landing_action()`, `compel_spec()`, `submission_spec()`. `movement_problem()`, `compel_target_problem()`,
  `base_problem()` and `why_not_free()` stay as thin entries (the AI and `test_ai_speed.py` call them).
- **Legality is `steps.problem(stage, check)`.** The stages (`actor`, `own`, `range_first`, `range_apart`, `kind`,
  `conditions`, `hold`, `late`) and the order inside each are `CHECKS`; every reason and its precedence is as before.
  `Check` is a dataclass carrying the command's choices. Each action remembers (`Q.notes()`) which checks can say
  anything about it, so the walk costs a few lookups.
- **Migration notes.** `migrate_action()` also drops `min_margin` from `on_miss_self` entries (they never counted),
  an `auto` action's `charge` (nowhere to put it: `charge` lives in `roll`), and a self action's attack and defense
  without `vs_clinchers` (inert). `fights-migrate-actions` keeps each file's indent, newline and final newline and sets
  a sheet's `schema_version` to 2; the editor does the same when it opens an old sheet. The skill's vendored copy is
  `scripts/migrate_actions.py`, byte-equal to `steps/migrate.py` (a test), which has a shebang so ruff doesn't call
  the script folder a namespace package.
- **Messages.** `_at_least()` is a before-validator, so `"far"` for `cells` reads `cells must be an integer >= 1` like
  the spec says. Step errors are `list[index] type: ...` (`schema.step_place()`), `unknown keys` of a step name the step.
- **Details pane.** The wording is unchanged (`On hit: ...`, `Self gains: ...`, `Defender loses: ...`, the hold and
  compulsion lines), now each step's `describe()` through `steps.describe()`; `requires_text()` is `steps.needs()`
  (a predicate's words, key by key in the order written). No screenshot but the editor's changed.
- **The editor.** A block's rows write into its step only after `fill()` ran (`ready`): the widgets' own initial events
  would otherwise overwrite the step (a `Select` without a blank takes its first option on mount). The step lists of a
  self action with no roll hide but `On success`. `PRUNE` is `("requires",)`; the old toggle sections are gone.
- **The skill's builder** keeps its guideline bounds; its step tables are `STEPS`, `CONFLICTS`, and one small checker per
  step type (`STEP_CHECKS`), reached through a `Ctx` tuple.
- **ruff.** One house-convention ignore: `T201` (print) for `steps/migrate.py`, the command that says what it
  rewrote. The `Step` interface's unused `p` / `ctx` carry `# noqa: ARG002  the Step interface`.
- **pyscn on `src/`:** grade B (80) on the branch, B (83) on `v2`; the sub-scores are equal but dependency (70 to 50:
  the step modules import `resolve`, which imports the registry) and architecture (89 to 91).
- **Not done here, as designed:** the AI keeps its own harm model (`expected()` is delivered and tested, #7 uses it);
  cell effects and falls stay out of the steps; the archive commit renames the old field names in the other specs.
