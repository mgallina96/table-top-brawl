## Context

A fighter's status has one object slot, `holding` (`schema` status, `R.st(c)["holding"]`). Every way of losing it goes
through `R.drop_held()`: `knock_down()`, `pass_out()`, `apply("prone")`, death in `settle()`, `disarm`, `throw_held`.
`pick_up` (slot 14.4) takes an object from the ground by index (`Command.object`) and needs `not_holding`. Consumables
(`use_held`, slot 16.5) read the held object's `use`. Actions find objects through `requires.holding_tag`, and
`balance.scenario()` arranges them with `object_with(tag)`. `copy_status()` deep-copies every nested status key it
doesn't know, and an older `fight.state` gets a new key through the migration chain (`session.py`, `STATE_VERSION`),
not through `.get()` at the readers. The AI values a held object with `weapon_worth()` and a pick-up by what it adds
to bare hands.

## Goals / Non-Goals

**Goals:**
- A pack beside the hand, limited by weight against STR, with draw, stow, stash and use-from-pack as ordinary common
  actions with fixed costs.
- Same seed, same outcome for every fight where nobody has a pack (no change to existing actions' legality or dice).
- The AI handles the pack without special turn logic: each new action is a move whose worth comes from its effects.

**Non-Goals:**
- No equipment or passive effects (next change), no encumbrance, no per-sheet `carry` override.
- No looting a living or downed fighter's pack, no stealing, no trading between fighters.
- No throwing or shooting from the pack. No pack for non-humanoid creatures.
- Campaigns carrying packs between scenarios belong to the campaigns change.

## Decisions

**1. `pack` is a status key: a list of whole object records.** Order is the order things went in; a command names an
item by its index (`Command.item`), as a pick-up names a ground index. Same dict shape as the ground and the hand, so
moving an object between them copies the record whole (`uses` left included) and drops `at`. `fresh_status()` keeps
the sheet's starting pack; the status schema has `pack: list[GameObject] = []`. *Alternative:* a dict of named slots
(belt, back). Rejected for now: equipment may want slots, and it can add them on top of a list; a list is all the
weight rule needs.

**2. Weight and capacity are derived, with one optional field.** `R.weight(o)`: its `weight` if set, else 1 if
`light`, 8 if `heavy`, else 1 + its STR requirement, at least 2 (a bat 5, a katana 2, a big stone 6, a dumbbell 8).
`R.capacity(c) = 2 × STR + 2` from the sheet's STR (conditions don't change it); `R.pack_load(c)` sums the pack. The
hand doesn't count: what you hold you hold. A fit check `R.pack_problem(c, o)` gives the one reason used everywhere:
"chair is too bulky to stow", "no room for baseball bat (5): pack 7/10". *Alternative:* weight on every object as a
required field. Rejected: 40 objects to edit and the requirements already say how heavy a thing is.

**3. `bulky` is a tag, checked before weight.** Chair, bar stool, water bucket, big stone, pool cue and basketball
get it in the common objects. A bulky object is held normally and never stowed or stashed. A sheet's starting pack
with a bulky object or over capacity is a lint error (`balance.lint_sheet()`), not a schema error, so the editor can
show it while the sheet is being written.

**4. Four new steps, each one owning one move.** All `targets = ("self",)`, `on_hit`, after `pick_up` in the slot
table:
- `stow` (14.5): the held object goes into the pack (`ItemStowed(who, item, source="hand")`); check `pack_problem`.
- `draw` (14.6): pack item `item` into the hand; what was held goes into the pack first in the same step; check: an
  item index in range, and the held object fits (`pack_problem` counting the drawn item as gone). `ItemDrawn(who,
  item, stowed)` with `stowed` the name put away or None.
- `pick_up` gains `into: "hand" | "pack"` (default hand): into the pack it checks `pack_problem` instead of a free
  hand and reports `ItemStowed(source="ground")`. The common `stash` uses it.
- `use_held` gains `from: "hand" | "pack"` (default hand): from the pack it reads pack item `item`, spends its use
  there, and an item used up leaves the pack. Its `check` says "nothing to use in the pack" for an index without a
  `use`.

`uses` gains `"item"` on `draw` and `use_held` (from the pack) so the fight screen and the AI know to offer a choice.
*Alternative:* `draw` and `stow` as command options of a single `swap` action. Rejected: an action with fixed cost and
requirements is what the action list, the AI and `balance` already understand.

**5. Two requirement predicates.** `pack_tag: TAG` (an item in the pack has that tag; with a command `item`, that one
must) and `pack_not_empty: true`. `balance.scenario()` arranges both by putting `object_with(tag)` (or a light stone)
into the actor's pack.

**6. Common actions** (humanoid, not clinched unless said):

| id | name | target | cost | requires | steps |
|---|---|---|---|---|---|
| `stow` | put it away | self | 1 | holding something | `stow` |
| `draw` | draw from the pack | self | 1 | `pack_not_empty` | `draw` |
| `stash` | grab and stash | self | 1 | not clinched | `pick_up` into pack |
| `use_packed` | use from the pack | self | 2 | `pack_tag: consumable` | `use_held` from pack |
| `use_packed_on` | use it on them, from the pack | opponent, striking/clinch, automatic | 3 | `pack_tag: consumable` | `use_held` from pack |

`draw` and `stow` work in a clinch (a hand to the belt); `stash` doesn't, like `pick_up`. None has `allow_prone`.

**7. Death drops the pack.** In `settle()`, when a fighter dies: the hand drops as now, then every pack item drops on
their cell (`died_at` stays the cell) and one `PackDropped(who, items)` reports the names. Going down, out cold or
prone drops only the hand. A fighter who leaves the fight (flees) keeps the pack.

**8. `fight.state` version.** `STATE_VERSION` moves up by one; the migration adds `pack: []` to every fighter status
that lacks it. Sheets need none: a missing starting `pack` is empty.

**9. The AI.** Moves are listed per pack item for `draw` and `use_packed*`, per ground object for `stash`.
- `draw` is worth `weapon_worth(drawn) − weapon_worth(held)` minus `SWAP_PRICE` (0.5), so it swaps only for a real
  gain and doesn't swap back.
- `stow` alone is worth only what it unlocks; it is offered, not valued, and the AI's existing "a pick-up while
  holding is penalised" becomes "stow then pick up" naturally only when the lookahead sees it. No special case.
- `stash` is worth half the object's `weapon_worth()` (it may be drawn later) or, for a consumable, its worth to the
  actor now times 0.5; nothing when it doesn't fit.
- `use_packed*` reuse `use_held`'s expectations: the extra cost is already priced as stamina.
Nobody in the frozen fixtures carries a pack, so the snapshots should not move; if they do, refreeze.

**10. Words.** `ItemDrawn`: "A draws the kitchen knife" (", putting the bat away" when something was stowed);
`ItemStowed`: "A puts the bandage away" / "A grabs the brick and stashes it"; `PackDropped`: "A's things spill on
the floor". No summary notices (the summary is about the fight, not the luggage), no digits.

**11. Screens.**
- Fight screen: the fighter's line in the roster and details adds "pack: bandage, kitchen knife · 3/10" when the pack
  isn't empty; an action whose step `uses` `item` opens a pick list of the pack (as a pick-up lists the ground), with
  items that wouldn't fit dimmed (`draw`) and items without a `use` left out (`use_packed`).
- Editor: the sheet form's starting status gets a `pack` row (a list of common objects by name, or a personal
  object as for `holding`), with the load against capacity in its help line; the object form gets `weight` (empty: the
  derived weight, shown as the placeholder). `bulky` joins the tags' help text.

## Risks / Trade-offs

- [The AI dithers between draw and stow] → `SWAP_PRICE` and `stow` having no worth of its own; a test plays three AI
  turns and checks no swap back.
- [A command index into the pack goes stale on undo or replay] → the index is resolved against the state the command
  is resolved on, as the ground index is; replay reproduces the same packs.
- [Same seed, same outcome] → the new predicates and steps are only on new actions; `pick_up` and `use_held` keep
  their default `into` / `from`. The steps golden snapshot gains entries for the new fixture actions only.
- [Death drop crowds a cell] → objects never block movement; many on one cell is already allowed.
- [Old fight folders] → the migration gives everyone an empty pack; `tests/test_session_undo.py`-style old-state
  fixtures load.

## Migration Plan

`fight.state` gains a version with `pack: []` filled in by the migration chain; sheets, objects and scenarios need no
migration (`pack` and `weight` are optional).

## Open Questions

None blocking. Equipment (next) decides whether worn items are a separate list or pack items with a `worn` flag.

## What changed in practice

- **A status without `pack` carries nothing; `fresh_status()` adds none.** Decision 1 had every status hold a pack.
  Giving every fresh status `pack: []` changed the statuses of every fight (the steps golden snapshot, the
  creature and CLI status tests compare statuses to the sheet's starting one) although nobody carried anything, which
  the Risks section rules out ("same seed, same outcome", "the golden snapshot gains entries for the new fixture
  actions only"). So a status gets `pack` from a sheet's starting pack or the first thing put away, and every reader
  goes through `R.pack_of()`. The version-5 → 6 migration (`_with_packs()` in `session.read_state()`) still gives
  everyone in an older `fight.state` an empty pack, so the spec's "A version-5 fight resumed" holds as written; it
  runs only on records older than version 6, never on a current one (reloading a v6 state would otherwise add keys
  the in-memory state hasn't).
- **A pack item travels as the command's object, not as a new field through the engine.** `Command.item` is the
  index the log keeps; `_command_object()` turns it into the actor's own pack entry, which the steps read as
  `ctx.obj` / `Check.obj` (the field a pick-up's ground object uses). The AI's moves, the playouts and the screens
  carry it as they carry a pick-up's object; `R.pack_slot()` finds it in the pack by identity, else by equality (the
  AI scores on copies of the scene). An index outside the pack is `NO_ITEM`, so the step says "no such item in the
  pack"; no item at all is "needs --item", which the AI treats like "needs --object" (`CELL_BOUND`).
- **`pack_tag` checks only that something in the pack has the tag.** Requirement predicates run in the "actor" stage
  (`base_problem()`), before the command's item is known, so "that one must" is the step's check: `use_held` with
  `from: "pack"` refuses an item without a `use` ("nothing to use in the pack"), as the spec's "Not a consumable"
  says. A pack with nothing consumable is refused earlier ("nothing consumable in the pack").
- **`from` is a keyword**, so `UseHeldStep` is built with `pydantic.create_model()`; the editor's step rows, the
  manual and the skill's schema read it as any other field. `Step.uses_of(p)` (default: the class's `uses`) lets
  `use_held` say it reads `item` only when it reads the pack.
- **The narrator's frozen fights play from the pool they were frozen with.** The seeded random fights of
  `tests/invariants.py` pick among every legal action, and a pick-up action (`stash` is one) draws a random object of
  its own, so the new common actions moved every later choice of every seed: the words changed although no word
  did (checked by running the golden tests with the old pool: byte-identical), and the grapple pool's six seeds no
  longer reached a knockdown. `invariants.frozen_pool()` leaves the five pack actions out for
  `tests/test_narration_golden.py`; the other random fights play them. The steps golden snapshot gained the five
  new actions' entries only.
- **The fight screen dims, not hides**, the items an action can't take (a draw whose swap wouldn't fit, an item with
  no `use`), as the fight-screen spec says (Decision 11 said "left out" for `use_packed`).
- **The skill's builder** (`build_character.py`) learned the new steps and predicates, the `consumable` and `bulky`
  tags, an object's `use`, `uses` and `weight`, and a draft's `starting_pack` (names or objects, checked against
  2 × STR + 2 and `bulky`). It hadn't learned `use_held` or consumables in the previous change either.
- `MANY_CHOICES` in `docs/manual/generate.py` went from 8 to 10: with `bulky` the object tags are nine, and the field
  reference would have called them "the conditions".
- The frozen AI snapshots did not move. The editor and fight-screen screenshots whose action lists or tree counts show
  the new actions were rerun.
