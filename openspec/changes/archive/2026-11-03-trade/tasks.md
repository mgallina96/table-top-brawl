## 0. Before starting

- [x] 0.1 Check `money-and-loot` is merged; read its archived design's "What changed in practice" and rename this
  change's hooks to match (the money object and its tag, stacks' `count`/`bundle`, merging helpers, the currency's
  words, the purse)

## 1. Data and lint

- [x] 1.1 `schema.py`: `value` on objects (integer >= 0, refused on an object tagged `money`), `pack` on scenario
  presets; field help for the manual's generated references
- [x] 1.2 `balance.py`: the preset `pack` checked as a starting pack (capacity, bulky); the warning about an object
  without a `value` in a preset's pack; base's common objects all valued (shipped-data check)
- [x] 1.3 Join: a preset's `pack` replaces the sheet's or creature's starting pack, stacks merged
- [x] 1.4 Tests, one per scenario: a stack's worth, money has no price, stock behind the bar, free stock

## 2. The exchange (engine)

- [x] 2.1 `src/fights/engine/trade.py`: `partners()` (peace and world map rules), `price()`, `problem()` (afford, room,
  bulky, money with a non-party partner, the session's moves counted), `apply()` (items into the receiver's pack,
  stacks merged and split, money paid pack first then hand)
- [x] 2.2 `session.py`: a `trade` op in the fight log (the two statuses' changes), replayed and undone like the
  others
- [x] 2.3 `world.py`: the `trade` chronicle entry (peace: with `fight_seq` and the place's name; world map: applied to
  the party's statuses), its words in `told()` (counts in words, buys/sells/gives, no amount), undo
- [x] 2.4 `peace.py`: trade partners offered in peace; `packs` in `facts()`, `setup()` giving remembered presets their
  held object and pack; the load check dropping packs of presets gone from the scenario
- [x] 2.5 Tests, one per scenario of `trade`, `chronicles` and `peace-mode`: the barman serves, not with the angry ones,
  not with a dog, too far, companions on the road, buying painkillers, selling a knife, too dear, he can't pay, no
  room, worthless, not for sale, bought and put back, the narrator at the bar, between companions, taken back, sharing the money,
  sold out

## 3. The panel

- [x] 3.1 `src/fights/ui/fight/trade.py`: the trade panel (two columns, prices, money on top, greyed items with the
  reason on the status line, how many for a stack, Enter settles, Escape puts back)
- [x] 3.2 `PeaceApp`: `T` (Trade, shown only in peace, a partner picked when several); the world screen: `r` (Trade
  with a companion); `test_panel_keys` tables
- [x] 3.3 Tests (`tui_fight`): two bandages for Zoie, changed her mind, a round at the bar
- [x] 3.4 The editor: `value` in the object form; a preset's pack in the scenario form (or the JSON tab, if the form
  has no list editor)

## 4. Content and docs

- [x] 4.1 Values on every base common object (sensible, in coins; `money` and containers none); mirror the folder into
  the skill's `references/common_objects/`
- [x] 4.2 The Lantern's barman: a preset `pack` with drinks (hip flasks, moonshine), painkillers and money; the
  setting's lint clean
- [x] 4.3 Manual: objects (`value`), scenarios (a preset's `pack`), worlds and fight screen (trading in peace and on
  the map, the panel, keys); rerun `uv run python docs/manual/generate.py`; a screenshot recipe for the panel
- [x] 4.4 `docs/dev/scenarios.md`: why trade isn't a rules action, one entry per panel, presets' packs in the facts
- [x] 4.5 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
