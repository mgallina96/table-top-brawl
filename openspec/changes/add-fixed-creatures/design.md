## Context

- **The common pool:** `R.all_actions(c)` merges the common pool with the sheet's own actions and drops common actions
  whose `requires.self_type` excludes the character's type. 18 common actions have no `self_type`, so they reach every
  creature.
- **Creature types:** `vocab.CREATURE_TYPES = ("humanoid", "beast")`.
- **Templates:** `CreatureTemplate` (schema) is copied to instances by `creature_sheet()`.
- **Movement:** `speed()` is the sheet's `speed`, else 2 + AGI // 3, with a schema minimum of 1. `move_block()` gives
  the reasons a fighter can't move.
- **Zone of control** is `enemies_adjacent()` (enemies who `can_act()`); `flank_ally()` uses allies who can act.
- **Nerve:** after damage, below 30% HP, `hurt()` rolls a d10 NRV check (`low_hp_checked`) and may call
  `want_to_yield()`.
- **The fight screen** ends when fewer than two fighters are alive or nobody is standing (`begin_turn()`,
  `main()`), and the roster lets standing fighters leave.

## Goals / Non-Goals

**Goals:**
- A creature that stays on its cell, uses only its own actions, and doesn't distort the fight: no zone of control, no
  flanking, no fight-ending weight.
- No special-casing in the AI's scoring beyond exposure.

**Non-Goals:**
- Traps triggered by stepping on a cell (`add-trap-cells`).
- Hidden creatures.
- Traps that rearm.
- Triggers other than taking a turn: a fixed creature acts on its initiative like anyone.

## Decisions

### 1. One flag, `fixed`, read through `fixed(c)`

`fixed(c) = bool(c.get("fixed"))`. It is set on the template, copied by `creature_sheet()`, and allowed on sheets too
(a statue NPC). Every rule below reads `fixed(c)`, so one place says what fixed means.

*Alternative:* separate flags (`immobile`, `no_common`, `fearless`). Rejected for now: every trap wants all of them,
and they can be split later if a creature needs only some.

### 2. Only its own actions

`_all_actions(c)` returns only the own actions for a fixed character, tagged `source: character`. A fixed creature
with no own actions can't do anything: `lint_creature()` rejects it. Its turn can then be "no legal move", and the
fight screen's usual handling skips it.

The AI's `moves()` also offers no `wait` (it isn't in the pool). When nothing is legal, the fight screen and the duel
loop already run `upkeep()`.

### 3. Never moves, never moved

- **Its own movement:** `move_block()` returns "fixed" first, so `reachable()` gives only its own cell and a `to` is
  refused.
- **Pushes:** `push()` on a fixed target moves nothing and reports `push_blocked` = N. It isn't `driven_back`.
- **Drags:** a drag on a fixed target is refused in `why_not()` with "<name> can't be moved". `landing_action()`
  (throws) likewise.
- **What still works:** closing steps and slip-aways move the actor, not the fixed one.

### 4. No grapples, no compulsions

`why_not()` refuses, with a fixed target:

- an action whose `set_range` is `clinch`, or with `requires.target_pinned_by_self`, a `submission`, or a `drag`:
  "<name> can't be grappled";
- an action with `compel`: "<name> can't be compelled".

`apply()` never gives `pinned` to a fixed character, so a hit's `on_hit` pin is ignored. Interrupts aimed at a fixed
holder can't happen, since it holds nobody.

### 5. No zone of control, no flanking, no nerve

- **Zone of control and flanking:** `enemies_adjacent()` and `flank_ally()` leave out fixed characters.
- **Nerve:** `hurt()`'s low-HP check is skipped for a fixed character, so no die is drawn. The `ScriptedRNG` order
  note says so.
- **`want_to_yield()`** is never called for one.

### 6. The fight screen

- **Ending the fight:** the end checks count only non-fixed fighters: alive ones for "fewer than two", standing ones
  for "nobody standing". The same goes for `main()`'s refusal to start ("need at least two characters" counts
  non-fixed sheets and creatures).
- **The roster:** it doesn't list fixed fighters for leaving.
- **Placement:** like anyone (the placement screen, `--place`, auto-placement). A fixed creature spawned from the
  roster is placed through the placement screen with the cursor on the spawn cell rule (`entry_cell()`), which the
  user will usually override.
- **The status table** shows them with "fixed" after their range.

### 7. Ratings

`rate()` returns `{"error": "fixed creatures aren't rated: they don't duel"}` for a fixed character. The CLI prints the
reason, the editor's strength panel shows it, and `test_every_creature_rates` skips fixed templates and checks the
refusal instead.

### 8. The AI

- **Playing one:** a fixed creature's `moves()` are its own actions from its cell. `suggest()` and `choose()` work
  unchanged.
- **Facing one:** for others, `exposure()` (in `ai.py`) counts a fixed enemy's threat for a cell only when one of its
  actions can reach the cell from where it stands (`dist` within its action ranges, and sight for ranged ones), not
  "within its speed".
- **Neighbourhoods:** `neighbourhood()` treats fixed enemies like others.
- **Lethality:** `lethality_of()` applies. A `down` trap is "done with".

### 9. The shipped templates

`common_creatures/traps.json`:

- **`blade_trap`** "Blade trap":
  - type `construct`, `fixed: true`, side `traps`, hp 30, initiative 4;
  - stats STR 6, AGI 5, END 8, TEC 0, WIT 0, NRV 10;
  - action `swing`: opponent, range `[striking]`, attack AGI vs AGI, damage 1d8 + STR, cost 0, `on_crit: [bleeding]`.
- **`crossbow_turret`** "Crossbow turret":
  - type `construct`, `fixed: true`, side `traps`, hp 20, initiative 6;
  - stats STR 2, AGI 6, END 6, TEC 6, WIT 0, NRV 10;
  - action `bolt`: opponent, range `[apart, striking]`, attack TEC vs AGI, damage 1d6 + 2, cost 0. Line of sight comes
    from `add-grid-terrain`.

Stamina is irrelevant with cost 0 actions. `catch_breath` isn't in the pool.

## Risks / Trade-offs

- **Fixed creatures can't run out of moves gracefully:** a turret with no line of sight has nothing legal and its turn
  is skipped. That's intended.
- **The AI may waste turns on a trap with lots of HP.** That's a scoring matter: damage to an enemy with 30 HP is
  worth its share like anyone's. If it looks silly in play, a later change can add a "not worth fighting" lethality for
  traps.
- **Sides:** a template's side `traps` makes it everyone's enemy except other traps. A fight can override it (`g`).

## Open Questions

None.

## Implementation notes

- **Task 0.1:** `add-grid-terrain` is merged and archived (`openspec/changes/archive/2026-10-17-add-grid-terrain`);
  the branch starts from main after it.
- **Exposure (Decision 8):** since `add-grid-terrain`, `exposure()` has no ranged term: on foot, enemies count for
  the cells within their move, and a shooter's sight only gives a cover discount (a cell within `THROW_RANGE` it
  can't see counts `REACH_SHARE` of its shot less). The decision is adapted to that: a fixed enemy has no reach
  (`foe_rows()` already gives 0 to anyone `move_block()` stops, and "fixed" is the first reason), so only the cells
  next to it count; and `shoots()` / `shot_threat()` treat a fixed creature with an own damaging action usable
  apart as a shooter (`fixed_shot()`: that action's mean damage), so the turret's threat follows sight the way a
  sling's does. Nothing changes for a fighter who isn't fixed: `tests/frozen_ai.json` passes untouched and the
  rating code is the same for every rated character.
- **Drag (Decisions 3 and 4):** the two decisions name different reasons for a drag; it is refused with "<name>
  can't be moved" (the spec's sentence for drags and throws), checked before the grapple reasons. In practice a drag
  or a throw needs a clinch, which no action can make with a fixed creature.
- **Where the refusals go:** `fixture_problem()` runs in `why_not_free()` right after the `target_type` check, so
  `arm_bar` on a trap still says "defender is not humanoid" (the spec scenario), and before the range check so
  that tackle at two cells says "can't be grappled". An action whose `on_hit` / `on_crit` pins counts as a grapple
  too (`pin`).
- **A trap needs its own actions:** the rule is in the schema (`CreatureTemplate` and `Sheet` validators), so
  loading the folder refuses such a template too and `lint_creature()` / `lint_sheet()` report it as an error
  through the schema, as the other template rules.
- **Nothing to do (Decision 2):** "the fight screen's usual handling" didn't exist for a fighter with no legal
  action (only for the down, the unconscious and the compelled with fallback skip; auto-play paused on "no legal
  move"). `R.fixed_idle()` (a fixture that can act with no legal action on anyone) is the new test: `begin_turn()`
  skips the turn through `upkeep()` ("is fixed with nothing in reach, and skips the turn"), and the simulation does
  the same.
- **The turret's bolt (Decision 9):** damage specs are dice only (`1d6 + 2` isn't one), so the bolt does `2d4`
  (mean 5, against 5.5) with no `damage_stat`. The templates also say `willing_to_yield: false` (redundant with no
  nerve, but honest in the editor).
- **Fight-end start check:** `main()` refuses one sheet plus a trap before spawning anything, counting the templates'
  `fixed`; the later "already over" check counts only non-fixed fighters too.
- **Creatures aren't mirrored** into the brawl-character skill (only `common_actions/` and `common_objects/` are), so
  `traps.json` has no copy.
