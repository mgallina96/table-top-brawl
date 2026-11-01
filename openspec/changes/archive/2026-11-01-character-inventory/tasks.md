## 1. Record, weight and state

- [x] 1.1 `schema.py`: `GameObject.weight` (≥ 1, with its `Field` description); the status's `pack: list[GameObject] = []`
- [x] 1.2 `resolve.py`: `weight()`, `capacity()`, `pack_load()`, `pack_problem()` (design Decision 2, the reasons of the
  inventory spec); `fresh_status()` keeps the starting pack
- [x] 1.3 `STATE_VERSION` 6 and the version-5 → 6 migration in `session.py` (`pack: []`); `Command.item`, carried into
  the command log and back
- [x] 1.4 `balance.lint_sheet()`: a starting pack over capacity or with a bulky item
- [x] 1.5 Tests: Scenarios "A heavy sack", "A sheet starts with supplies", "An old sheet", "Derived weights", "An
  overloaded sheet", "A version-5 fight resumed", "A draw replayed"

## 2. Steps, predicates and events

- [x] 2.1 `events.py`: `ItemDrawn(who, item, stowed)`, `ItemStowed(who, item, source)`, `PackDropped(who, items)`, each
  with its `TELL` entry (design Decision 10)
- [x] 2.2 `steps/objects.py`: `Stow` (14.5) and `Draw` (14.6) with params models, registry lines and `arrange()`;
  `pick_up` gains `into`, `use_held` gains `from` (both default to today's behaviour) and `uses` `"item"` where it reads
  one; the slot table in `docs/dev/engine.md`
- [x] 2.3 `steps/requires.py`: `pack_tag` and `pack_not_empty` predicates (check, describe, arrange through
  `balance.scenario()`: the item goes into the actor's pack)
- [x] 2.4 `settle()`: death drops the pack after the hand, one `PackDropped`
- [x] 2.5 Tests (a new `tests/test_inventory.py`): Scenarios "Room for one more", "Too bulky", "Swapping weapons", "No
  room to swap", "Draw with an empty hand", "Loot with a weapon in hand", "Can't stash a chair", "Into the pack", "A
  bandage from the belt", "Not a consumable", "Knocked down", "Killed"; the steps golden snapshot changes only by the
  new fixture actions; `test_steps.py`'s registry checks pass

## 3. Data

- [x] 3.1 `data/common/objects/objects.json`: `bulky` on chair, bar stool, water bucket, big stone, pool cue,
  basketball; `data/common/actions/actions.json`: `stow`, `draw`, `stash`, `use_packed`, `use_packed_on` (design
  Decision 6)
- [x] 3.2 Mirror both folders into the skill's `references/common_objects/` and `common_actions/`; the skill's
  `action_schema.md` gets the new steps, `into`, `from` and the two predicates, and the skill's sheet docs the `pack`
- [x] 3.3 `tests/fixtures/data/common/`: the five actions, `bulky` on the fixtures' chair
- [x] 3.4 Tests: Scenario "A bulky chair"; `balance.scenario()` makes every new action legal
  (`test_scenarios_make_every_shipped_action_legal`); `tests/test_shipped_data.py` green

## 4. Words, AI, CLI, screens

- [x] 4.1 Narration of the three events; tests: Scenarios "A swap in words", "Loot in words"
- [x] 4.2 AI: moves per pack item and per ground object, the worths of design Decision 9, `SWAP_PRICE`; tests:
  Scenarios "Draw the better weapon", "No swapping back", "Bandage from the belt", "Nothing to stash"
- [x] 4.3 `fights-resolve`: `--item N|NAME`, the pack in `status`; tests: Scenarios "Drawing by name", "Not in the pack"
- [x] 4.4 Fight screen: the pack on the fighter's line and details, the pack pick list for actions that take an item;
  tests (`tui_fight`): Scenarios "Supplies on the line", "Choosing what to draw"
- [x] 4.5 Editor: the sheet form's `pack` row, the object form's `weight` row, `bulky` in the tags' help; tests
  (`tui_editor`): Scenarios "Packing a sheet", "A weight of its own", "Too much to carry"; the object and sheet round
  trips stay byte equal
- [x] 4.6 `uv run pytest tests/test_frozen_ai.py` — refreeze with `--snapshot-update` (that file only) if it moved

## 5. Docs and finish

- [x] 5.1 `docs/manual/objects.md`: an Inventory section (the pack, weight and capacity, `bulky`, the five actions,
  death drop); `characters.md` (a sheet's starting pack); `fight-screen.md` (the pack line and the pick list);
  `editor.md` (the two new rows); `command-line.md` (`--item`)
- [x] 5.2 `uv run python docs/manual/generate.py`; `uv run python docs/manual/screenshots.py --only editor-object`
  (the weight row); no fight-screen shot changes unless a recipe's fighter carries a pack
- [x] 5.3 `docs/dev/engine.md` Objects section: the pack is the same record as the hand and the ground, the one fit
  check `pack_problem()`, why `stow` has no AI worth, the state version; `docs/dev/ai.md` the swap price
- [x] 5.4 `uv run ruff format . && uv run ruff check --fix .`; `uv run python tests/select.py --run` green
