## Context

Objects are whole records (`GameObject`), copied between the ground, the hand and the pack; a pack's load is the sum of
its items' integer weights (`R.weight()`, `R.pack_load()`), against `2 × STR + 2`. When a fighter dies their pack
drops on their cell (`PackDropped`); a fighter who is down keeps it. Picking up (`PickUp`, `into: "pack"` for `stash`)
moves one ground entry. Settings (`engine/settings.py`) are folders with a `setting.json` (`name`, `extends`,
`hide`), resolved as a chain. A peaceful place's facts (`peace-mode`) save its `ground` pool per place in the
chronicle, and replace the scenario's ground with it on the next visit; in peace a pick-up is played through the rules
and writes a `take` entry.

The user decided: one currency per setting; looting is only picking up what was dropped (no frisk, no theft); locks
open on a check.

## Goals / Non-Goals

**Goals:** money that counts, weighs sensibly, drops with the dead and is named in the setting's currency; stacks of
any object; containers with contents and locks, remembered by the place; the party's purse on the world screen.

**Non-Goals:** frisking or stealing from a living fighter; tools for locks (a crowbar); breaking containers open;
shops and prices (`npcs-and-shops`); giving or dropping part of a stack on purpose (no "give" or "drop" action exists
today; a later change can add one).

## Decisions

**The currency lives in `setting.json`.** `currency: {one, many}`, both short words. The chain is walked from the
active setting to the root and the first `currency` wins, like any inherited item; a chain with none uses
`{"one": "coin", "many": "coins"}`, so the flat fixture root and old settings work unchanged. *Alternative:* a
currency object per setting (rejected: the name is a word for screens and the narrator, not an item; one object
`money` with the setting's words keeps every rule about money independent of the setting).

**Money is one common object, `money`.** `{"name": "money", "tags": ["light", "stackable", "money"], "weight": 1,
"bundle": 100}`: up to a hundred weigh 1. Its record name stays `money` in every setting; only the words change.
Screens show `<count> <many>` (or `1 <one>`); the narrator, which has no digits, says "a <one>", "a few <many>",
"some <many>" or "a fat roll of <many>" by count (1, 2–9, 10–99, 100+), so "Aida Grassi picks up some dollars." The
tag `money` is what the purse and the narrator look for; a setting may hide `money` and define its own with the tag
(gold pieces with a different `bundle`).

**Stacks: `stackable`, `count`, `bundle`.** `count` (≥ 1, default 1) and `bundle` (≥ 1, default 1) are legal only on
an object tagged `stackable` (lint). A stack's weight is `weight × ceil(count / bundle)` (its `weight`, or the derived
one). Two records are the *same stack* when both are stackable and equal once `count` and `at` are set aside. Merging
happens wherever a record is added to a list that holds the same stack: a pack (stow, stash, loot, a starting pack is
merged at join), a cell of the ground (a drop, a death, `put_in` of a stackable into a container merges into its
contents), a container's contents. A pick-up of a stack takes as much as fits (in the pack: the largest count whose
weight fits; in the hand: all of it, the hand has no load) and leaves the rest where it was, with its count lowered;
`ItemStowed`/`picked` report the count taken. *Alternative:* a fractional `weight` (rejected: weights are integers
everywhere, the lint and the editor too; `bundle` keeps them so).

**Looting is picking up.** No new action takes from a fighter. A dead fighter's pack already drops; with stacks, a
dead fighter's money merges with any money already on that cell. A fighter who is down, out cold or prone keeps
their pack, as today. In peace the party picks up what's on the floor as `peace-mode` already offers.

**Containers are ground objects.** An object tagged `container` has `contents` (a list of object records, possibly
empty); the tag needs the field and the field the tag. A container is never picked up, thrown, stowed or broken: the
pick-up refuses it ("the till stays where it is"), and the lint refuses `container` with `breakable`, `throwable` or
a `use`/`wear`. It lies on a cell of the ground pool like any object, so it is saved with the fight state, and with a
peaceful place's facts, with no new chronicle field. Its contents are named by index: the command gets a `content`
choice (`fights-resolve --content N`), and the fight screen lists a container's contents when one is the chosen
object. *Alternative:* containers as map cells (legend entries) (rejected: cells are terrain shared by every visit
of the map, contents are a place's state; the ground is already where a place's state lives).

**Three steps, three common actions.**
- `unlock` (common action `unlock`, "try the lock": self, cost 1, humanoids, not in a clinch, a container within
  reach that has a `lock`): the actor rolls `lock_check` (d10 + the lock's stat, the higher of `A|B`) against its
  `dc`. Met: the `lock` is removed from the container record for good (`Unlocked`). Missed: the actor's id is added to
  the container's `tried` (`LockHeld`), and the step refuses a fighter who has tried that lock ("Aida Grassi can't
  open this lock"). *Why once per fighter:* in peace there are no turns, so free retries would make every lock a
  formality; one try each makes the party's best hand matter. The `tried` list is part of the record, so it is
  remembered with the place.
- `loot` (common action `loot`, "take from it": self, cost 1, humanoids, not in a clinch, an unlocked container within
  reach, `content` naming one of its contents): that content goes into the actor's pack (as much of a stack as fits),
  out of the contents (`Looted`). Refused when locked ("the locker is locked"), when nothing fits ("no room for ...").
- `put_in` (common action `put_in`, "put it in": self, cost 1, humanoids holding something, an unlocked container
  within reach): the held object goes into the contents (merging a stack) (`PutIn`). No capacity on containers.
All three reach a container as a pick-up reaches a ground object (`R.out_of_reach()`).

**The AI ignores them.** The three steps' `expected()` return nothing, and money's pick-up is never valued (the AI's
pick-up value comes from what an object does in a fight, and money does nothing): a fight's AI never unlocks, loots,
puts in or picks up money. No snapshot moves. `balance.scenario()` learns to put a container (locked for `unlock`,
with one light object in it for `loot`) next to the actor.

**In peace.** `peace-mode`'s offer grows: `unlock`, `loot` and `put_in` on containers in reach, played through the
rules outside a turn like a pick-up. They write chronicle entries: `take` (as today, plus `from`: the container's
name when it came from one) for a `loot`, a new `unlock` (fighter, container, met or missed); `put_in` writes none
(nothing worth telling). Undo in peace takes them back as it takes back a pick-up.

**The purse.** The world screen's party lines show each fighter's money (`37 dollars`), and a purse line the party's
total. Money held in the hand counts too.

**Narration.** Events `Unlocked`, `LockHeld`, `Looted`, `PutIn` with their words ("Aida Grassi gets the locker open.",
"The locker's lock holds against Aida Grassi.", "Aida Grassi takes some dollars from the till.", "Aida Grassi puts the
bat in the locker."); the chronicle's `told()` tells `unlock` and `take ... from`. Counts become words as above; no
digits, never "turn".

## Risks / Trade-offs

- [A lock nobody in the party can open stays shut for that party] → the dc is the author's dial (a till: 7, a locker:
  9); `dm-tools` can clear `tried` later. Listed for the user.
- [Merging changes list indices] → commands name pack items by index already; a merge happens only when an item is
  added, after the command has resolved, so no command's index moves under it.
- [A stack's partial pick-up leaves a smaller stack] → the ground entry stays the same entry (its `count` lowered), so
  an undo restores it exactly from the log.
- [Old saves] → records without `count` are a count of 1; nothing to migrate.

## Migration Plan

None: every new field is optional, and the default currency covers settings without one.

## Open Questions

None left from the proposal: one currency per setting; only what was dropped is looted; locks open on a check, one try
per fighter.

## What changed in practice

- **The hooks, matched to the code.** The currency is `Setting.currency` (read in `settings._setting()`), walked by
  `settings.currency_of()`; `settings.currency()` is the active one (coin/coins with no setting active and no currency
  in the chain). The stack helpers are in `resolve.py` (`count_of()`, `same_stack()`, `with_count()`,
  `split_stack()`, `add_to()`, `add_to_ground()`, `merged()`, `fits_count()`), kept apart from the steps so the
  `trade` change can give and split stacks with them. `weight()` became the stack's weight and `unit_weight()` the old
  one.
- **One new event besides the four**: `PickedUp` (who, item, count, money) for a pick-up into the hand, which had no
  event, so that "the events of a pick-up say how many were taken"; `ItemStowed` got `count` and `money`. Every event
  about an object carries `money`, which is how the narrator knows to say "some dollars" (it never reads tags). A try
  at a lock also emits the ordinary `Checked` (`lock_check`), which the fight screen's log prints. The steps golden
  moved for that (pick_up, stash, stow and the three new actions); no narration golden moved: plain objects keep their
  words, only money and stacks get the new sentences ("picks up some dollars", "pockets some dollars").
- **A scenario's object can carry its own `count`, `contents` and `lock`** (`ScenarioObject`, laid over the common
  object's by `spawn_object(fields=)`, checked by the scenario lint). Scenario objects were names only, and "a till
  behind the bar with some money" needed a filled till while the common `till` is empty.
- **A creature template takes `pack`** (each spawned one's starting pack, a field in the creature form): templates had
  no starting status, and "money on the thugs, the man and the woman" needed one.
- **The fight screen** doesn't list a container's contents after picking the container: the object line of `loot`
  ("Take") lists every content of every open container in reach ("till: 80 dollars"), one entry naming both the
  container and the content; for `unlock` and `put_in` ("Container") it lists the containers ("till (locked)").
- **The purse** is a line of the world screen's info pane ("Purse: 42 dollars"); each fighter's money already shows in
  their party line, inside "holding ..." or "pack: ...", since `held_label()` names money by its count and currency.
- **A peace `take` entry** carries `count` (a stack of more than one) and `money: true`, and `from` for a loot;
  `unlock` carries `container` and `opened`. Peace's undo takes back an `unlock` with its fight entry as it does a
  `take`. The `take` is now written from the outcome's events, not by comparing the ground's names before and after
  (a partial pick-up leaves the name on the ground).
- **Content.** The Lantern's till (85 dollars, the common lock) stands at the end of the bar, behind the counter but
  in reach from the gap in it, so robbing it doesn't step into the staff-only trigger zone; Dogs in the Alley has a
  locked locker in its corner (45 dollars and a field dressing). Aida Grassi, Zoie Ross, Luz Avalos and Pete Rammer
  carry money, and so do the thug, the man and the woman.
- **A fixed bug on the way**: the fight screen's log sorted every `Checked` by an order that had no `use_check` or
  `gear_check`, so it would have raised on one; it now prints only the checks it has words for (and `lock_check`).
- `tests/test_editor.py`'s object-field coverage leaves out `tried` with `at`: it is a place's fact, not a template's.
