## 0. Before starting

- [ ] 0.1 `money-and-loot` and `trade` are merged: read their designs' "What changed in practice" and match this
  change's hooks to the real code (the money object and stacks, `trade.py`'s panel and settlement, the place's `packs`,
  a preset's `pack`, the `take` entry)

## 1. Data and lint

- [ ] 1.1 `schema.py`: a world's `npcs` (id, name, sheet | creature, home `{place, preset}` | `{place, at, side}`,
  attitude, dialogue `{start, nodes}`, shop `{markup, discount, money, stock, haggle_dc}`), field help for the
  manual's generated reference
- [ ] 1.2 `balance.py`: the world lint's NPC, dialogue, effect and shop checks; the flag warnings
- [ ] 1.3 `dice.py`: `haggle` in `ROLLS`
- [ ] 1.4 Tests, one per scenario: the barman is a person, two Vinces, a choice going nowhere, a bad stock line, a home
  that isn't there, a flag nobody sets

## 2. NPCs

- [ ] 2.1 New `src/fights/engine/npcs.py`: an NPC's fighter (sheet or creature, name, attitude, what it carries), its
  placement in its home place (replacing a preset or on its own cell and side), fates and carry from a place's end,
  the lazy restock
- [ ] 2.2 `world.py`: state `flags` and `npcs`, written at `calm`, `leave_place` and a place's result; the place's own
  facts never list an NPC; the load check
- [ ] 2.3 The place setup (`peace.py`, the place's app): NPCs at home, hostile ones aggressive and opening in a fight,
  joined/dead/gone ones absent
- [ ] 2.4 Tests: Vince behind the bar, the scenario on its own, Vince is dead, gone everywhere, Dez holds a grudge,
  Vince was deleted

## 3. Dialogue

- [ ] 3.1 New `src/fights/engine/dialogue.py`: the provider interface (`ctx`, `reply()`), `AuthoredProvider`,
  conditions (hidden, greyed with a reason), effects all-or-nothing, `validate()`
- [ ] 3.2 The talk screen grows into the dialogue: nodes, greyed choices with reasons, `trade` opening the panel,
  `start_fight`, `join` (the party grows; full at six)
- [ ] 3.3 `world.py`: the `talk` entry with the node, line, choice and effects' results; replay applies results; undo
  reverses them, refusing a join or a fight
- [ ] 3.4 Narration: `told()` words for a talk's effects (a flag stays silent; given, taken, joined, a place
  revealed), no digits, never "turn"
- [ ] 3.5 Tests: a word with Vince, already heard it, not enough money, the rumour, he has none left, let's see, a
  provider that lies (a test provider), the tree as a provider, Dez comes along, two choices two entries, taking back
  a rumour

## 4. Shops and the panel

- [ ] 4.1 `trade.py`: a shopkeeper's prices (selling, buying, haggled for the visit), greying on the running net,
  settlement on the net exchange at Enter
- [ ] 4.2 The trade panel: prices in each direction, `h` to haggle (once per visit per shop), the `haggle` entry
  written at once and planned with the seed's dice for its entry number
- [ ] 4.3 Tests: Vince's prices, price tags, changed her mind, back and forth is free, a new day, same day, a good
  talker, once is enough, same roll

## 5. Screens and editor

- [ ] 5.1 The world screen's DM view lists the world flags and the NPCs' fates
- [ ] 5.2 The editor's world form: the NPC list and form, the shop block and its stock line, the dialogue outline
  beside the JSON tab, the lint live
- [ ] 5.3 Tests (`tui_fight` / `tui_editor`): the talk screen with a greyed choice, the haggle key, stocking up, the
  outline

## 6. Content and docs

- [ ] 6.1 Harbor County: `vince` (barman, shop: hip flask ×3 daily, painkillers ×2, money 40; the dialogue with
  `heard_about_alley` and `reveal_place back_alley`) and `dez` (bouncer, a one-node dialogue); the setting lint clean
- [ ] 6.2 Manual: the worlds, peace and trade pages (NPCs, dialogue, shops, haggling), the generated references, the
  talk and trade screenshots rerun (`docs/manual/screenshots.py --only NAME`); `docs/dev/scenarios.md` (NPCs vs
  presets, the provider interface, why restock is lazy, net settlement)
- [ ] 6.3 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
