## Context

After `money-and-loot`, money is a stackable common object tagged `money` (named in the setting's currency), stacks
have `count` and `bundle`, a stack's weight is `weight × ceil(count / bundle)`, and a pick-up of a stack takes as much
as fits. A pack's load is checked against `2 × STR + 2` (inventory). In a peaceful place (`peace-mode`) the place's
state is a fight `Session` in peace (`ScenarioState.peace`); peace actions are whole `Session.act()` calls, and the
chronicle gets only meaningful entries (`talk`, `take`, `unlock`, `brawl`, `calm`, `leave_place`), each carrying the
place's name and the fight log's `fight_seq`. A place's facts (`dead`, `gone`, `hostile`, `ground`, `map`) are written
at `calm`, `leave_place` and a lost `place_result`, and a later visit is set up from them (`peace.setup()`); NPCs'
cells and HP are not remembered. On the world map the party's statuses live in the chronicle state, and the map's
`use` plays a limited recovery action on them.

The user's design: one generic trade, with any party member or non-hostile NPC, in a panel with both inventories side
by side; free with a party member, priced with anyone else; greyed out what can't be afforded.

## Goals / Non-Goals

**Goals:** giving between companions, buying and selling with NPCs, at symmetric prices, in peace and (between
companions) on the world map; NPCs' stock and money remembered by the place; one chronicle entry per trade.

**Non-Goals:** haggling, markups, shop restocking and dialogue-opened trades (`npcs-and-shops`); trading in a fight;
stealing; the AI trading; worn equipment in a trade (take it off first: the panel lists the held object and the pack
only); containers in the panel (looting is `money-and-loot`'s).

## Decisions

**Defaults announced to the user, kept:** objects get `value` (setting currency; absent = worthless: it can be given
and sells for nothing); trade is offered in peace (at reach) and on the world map between party members (no
adjacency, like `use`), never in a fight; the acting fighter pays from their own money and an NPC buys only with the
money it carries; prices are symmetric (no markup; haggling later with `npcs-and-shops`); moving part of a stack asks
how many; an item that doesn't fit the receiving pack is greyed out too; creatures without packs simply have nothing to
trade; what an NPC owns after a trade is remembered per place; trades are chronicle entries narrated with no digits;
undo takes a trade back; the AI never trades.

**`value` is a field on the object record**, an integer ≥ 0, per unit for a stackable object (a stack of 3 bandages
at 4 is worth 12). A consumable's value doesn't drop with its uses left: simple, and a half-used kit at full price is a
fair complaint for haggling later. Money has no `value` (the lint refuses one on an object tagged `money`): it is the
measure. Values are numbers, the currency is a word, so `modern-city` reads base's values as dollars with no override.
*Alternative:* a price list per setting (rejected: a price belongs to the object, and a setting can override an
object anyway).

**Trade is not a rules action.** It has no roll, no target in range of a strike, no step to play; it moves records
between two statuses. So it is a pure module, `engine/trade.py`: `partners()` (who a fighter may trade with),
`price()` (an item's value × count, or 0 between party fighters), `problem()` (why an item can't move: can't afford,
no room, bulky, money with a non-party fighter, a worn item), `apply()` (an exchange applied to two statuses: items
moved, stacks merged and split, money paid). *Alternative:* a common action with a `trade` step (rejected: a step
plays inside a turn, while a trade is a whole session of moves settled at once; an action in the pool would also show
in fights and to the AI, which must never trade).

**Who can trade with whom.** The actor is a party fighter who is up and humanoid. In peace a partner is a fighter
present, up, humanoid, at striking or clinch distance, and either a party fighter or a non-hostile one: not among the
place's `hostile` presets and with an attitude (the fight's override, else the sheet's, as `ai-attitudes` reads it)
other than `aggressive`. Passive, defensive, avoiding and follow NPCs all trade: in peace nobody is being chased, and
defensive is exactly a shopkeeper. On the world map a partner is any other living party fighter, wherever they stand.
A beast (not humanoid) is never offered: "creatures without packs have nothing to trade" becomes "only humanoids
trade", which needs no pack check.

**The panel.** `ui/fight/trade.py`, a Textual screen: two columns, the actor's on the left, the partner's on the
right, each listing the held object then the pack items, with each item's price beside it (none between party
fighters), and the money of each side on top. Moving the highlighted item to the other side: Enter (or the arrow
towards the other column); a stack asks how many (default all). A greyed item can't be moved, and the panel says why
on the status line (`can't afford: 12 dollars, Aida has 7`, `no room: pack 9/10`). Between party fighters money is a
stack like any other and moves the same way; with an NPC it is shown but not movable, and changes only as payment.
The bottom shows the running balance. `ctrl+enter` / a "Done" key closes and settles; Escape closes and puts
everything back. The panel works on copies of the two statuses and hands back the exchange; nothing touches the state
until it settles. The same screen serves the peaceful place (`PeaceApp`) and the world screen. Keys: in peace `T`
("Trade", a `PeaceApp` binding beside `y` talk, shown only in peace, as peace-mode's keys are); on the world screen
`r` ("Trade", `x` and `t` are taken). The implementer checks both against the panel-key tests.

**Where the money goes and what the receiver gets.** A moved item goes into the receiver's pack, never into a hand
(the hand stays as the fighter chose; an item taken from someone's hand leaves it empty). Its weight must fit the
receiver's capacity, counting what has already moved in this session (a bulky object can't go into a pack, so a held
chair never moves). Paying moves money from the payer's pack (then hand) to the payee's pack, merged as a stack. An
item can't be afforded when the payer's money, after what this session already moved, is less than its price.

**One chronicle entry per closed panel.** The settled exchange is the net of the session: which items went each way
(name, count) and how much money each way. In peace it is one fight-log entry (a new `Session` op, `trade`, carrying
the two statuses' changes, replayed by applying them) and one chronicle entry `trade` (fighter, partner as a fighter id
or a preset id, `who`/`whom` names, the items each way, the money each way, the place's name, `fight_seq`). On the
world map it is the chronicle entry alone, applied to the party's statuses. A panel closed with nothing moved writes
nothing. *Alternative:* one entry per move (rejected: a shopping trip would fill the log and the narration with "buys,
puts back, buys again"; the panel's own Escape is the undo while it is open).

**Undo.** In peace, undo takes back the last fight-log entry as it does a pick-up; a `trade` op takes its chronicle
`trade` entry with it (peace-mode's `fight_seq` pairing). On the world screen, undo takes back a `trade` entry like a
`use`.

**The place remembers its presets' packs.** peace-mode's facts gain `packs`: for each preset still present and alive
at `calm`, `leave_place` or a lost `place_result`, its held object and pack (as records, `uses` and `count` kept).
`peace.setup()` gives each remembered preset that held object and pack instead of its starting ones. A dead preset's
pack has dropped onto the ground already (and the ground is remembered); a gone one took theirs away. HP and cells are
still not remembered. The load check drops the packs of presets the scenario no longer has, with the dead/gone/hostile
ids.

**A preset's `pack`.** A scenario preset takes an optional `pack` (a list of object records, like a sheet's starting
pack, stacks merged at join) that replaces its sheet's or creature's starting pack in that scenario. The scenario lint
checks it as a sheet's pack is checked (capacity, bulky). It works everywhere a scenario does, not only in peace: a
guard can carry a key or money in a straight fight too.

**Words.** The `trade` entry's words, one line per direction, counts in words (`money-and-loot`'s rules for money:
"a few dollars"; for other stacks: "a bandage", "two bandages", "a few bandages"): "Aida Grassi buys painkillers from
the barman.", "Aida Grassi sells a kitchen knife to the barman.", "Aida Grassi gives two bandages to Zoie Ross.",
"Zoie Ross gives Aida Grassi a few dollars." Several items in one direction are listed with "and". No digits, never
"turn". The amount paid is not told (it is on the screen).

## Risks / Trade-offs

- [Worthless items could be taken from an NPC for nothing] → an item with no `value` on a non-party side is "not for
  sale" (it can be given to them, never taken); every common object gets a value, and the lint warns about an object
  without a `value` in a preset's `pack` ("barman: hip flask has no value: it is not for sale").
- [Selling everything to the barman for his last coins] → he buys only with what he carries; his money is remembered,
  so a party that drains him finds him broke next visit (restocking comes with `npcs-and-shops`).
- [Symmetric prices make buy-and-sell loops pointless but also make profit impossible] → fine until haggling and
  markups exist; listed for `npcs-and-shops`.
- [Presets' packs replace the starting pack after one visit, so editing the scenario's pack later doesn't show in a
  visited place] → the same trade-off as peace-mode's saved ground; clearing a place's memory is for `dm-tools`.

## Migration Plan

None: `value`, a preset's `pack` and the facts' `packs` are optional; old chronicles load with no packs remembered.

## Open Questions

None: haggling, markups and restocking are `npcs-and-shops`' questions.

## What changed in practice

- **The hooks, matched to money-and-loot's code.** The stack helpers are `resolve.py`'s (`split_stack()`, `add_to()`,
  `with_count()`, `merged()`, `fits_count()`, `count_of()`, `stackable()`), money is `R.is_money()` with
  `R.money_carried()`, `R.money_label()` (the panel) and `R.money_words()` (the words), the load is `R.pack_load()` of
  `R.capacity()`. The money tag's constant is `schema.MONEY` (beside `STACKABLE` and `CONTAINER`).
- **Money with a `value` is a schema error**, not only a lint one (`GameObject`'s validator, the message naming the
  object: "money: money has no value: it is what values are counted in"), so a loader refuses it as it refuses the
  other tag rules; the lint reports it through `schema.check_object()`.
- **The panel's keys.** The design gave Enter (or the arrow) to move an item and `ctrl+enter`/Done to settle, while the
  spec says Enter closes and settles. The spec wins: the arrow towards the other column (or space) moves the
  highlighted item, Enter settles, Escape puts back. `a` and `b` focus the two columns (the panel keys); a stack asks
  how many on a small `CountScreen` (default all); several partners are picked on a `PartnerScreen`.
- **`T` in peace shares its key with the fight's target picker** (in a fight `T` still picks the target from a list),
  with the same two-bindings pattern as `F`. `r` on the world screen was free.
- **Who is hostile in peace**: the place's `hostile` presets, plus anyone a party fighter provoked during this visit
  (`provoked_by`, as `facts()` would write them at the next calm), plus an aggressive attitude. A fixture never
  trades. On the world map both companions must be humanoid too.
- **What the panel lists**: the hand then the pack, worn gear never. With someone outside the party money stays in the
  list but greyed ("money moves only as payment"), and each side's total is on top. Payment money goes into the
  payee's pack with no capacity check (a hundred dollars weigh 1; refusing a sale for the coins' weight would be odd).
- **"Nothing changed"** is judged by the net exchange (names and counts each way, the money), not by the statuses: a
  thing bought and put back lands at the end of the pack, which changes the order but writes nothing.
- **The entries.** A `trade` entry carries `fighter`, `partner` (a party fighter's id, or the preset's id), `who`,
  `whom`, `preset: true` for a preset (the words say "the barman"), `free: true` between companions, `gave` and `got`
  (`[{name, count}]`, money as `{name: "money", count, money: true}` between companions), `paid` and `received`; on the
  world map also `statuses` (both, after the trade), applied like a `use`'s. The fight log's op is `trade` with both
  statuses (`Session.trade()`), replayed by setting them; peace's undo takes it back with its chronicle entry.
- **Words**: a count is "a"/"an" for one (none for a name ending in "s": "painkillers"), "two", "a few" up to nine,
  "some" from ten; a gift of money alone reads "Zoie Ross gives Aida Grassi a few dollars.", any other gift "Aida
  Grassi gives two bandages to Zoie Ross.".
- **The place's memory**: `facts()`'s `packs` holds `{holding, pack}` per preset present and alive; `setup()` hands
  them back as the preset's `pack` and an in-memory `holding` (the scenario file has only `pack`), and
  `R.preset_status()` starts any preset with an own `pack` or `holding` from them (`scenario_setup()` and the playout
  both use it). The load check drops the packs of presets the scenario no longer has, with a note.
- **The editor** has no list editor for a preset: a preset's `pack` is written in the scenario's JSON tab (task 3.4's
  fallback); the object form has the `value` field.
- **Content**: values on every base common object (small and big stones 0; money and the containers none), mirrored;
  the Lantern's barman sells two hip flasks, two moonshines and two painkillers and has 60 dollars. The panel's title
  names the partner by their fighter name ("Man 1" for the Lantern's barman); only the chronicle's words say "the
  barman".
