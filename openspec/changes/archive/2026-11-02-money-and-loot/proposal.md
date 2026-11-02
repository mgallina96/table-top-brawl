## Why

A party that travels needs money, and it should be lootable: dropped by the dead, found in a till, locked in a
locker. Today nothing in the engine counts: an object is one object, a pack can't hold a pile of coins without each
one weighing as much as a knife, nothing on a map holds things, and nothing is locked.

## What Changes

- **A currency per setting**: `setting.json` takes an optional `currency` (`{one, many}`: "dollar", "dollars"),
  inherited from the parent setting unless the setting names its own; a setting with none anywhere in its chain uses
  "coin", "coins". Screens and the narrator name money in the setting's currency.
- **Stackable objects**: an object tagged `stackable` carries a `count` (default 1) and an optional `bundle` (how many
  weigh as one, default 1): a stack weighs `weight × ceil(count / bundle)`. Equal stacks (the same record but for
  `count`) merge in a pack and on a cell; a pick-up takes as much of a stack as fits and leaves the rest. Useful beyond
  money: ammunition, a stack of bandages.
- **Money**: a common object `money` in `base` (light, stackable, `bundle` 100, tagged `money`), carried in the pack
  like anything else, named on screen as "42 dollars". A sheet or a creature template starts with some by putting it in
  its starting pack.
- **Looting is picking up what was dropped**: no frisking and no stealing. Money changes hands because a dead
  fighter's pack already drops on their cell, and anything on the ground can be picked up or stashed, in a fight and in
  peace. A fighter who is only down keeps their pack, as today.
- **Containers**: an object tagged `container` with `contents` (a till, a locker): it lies on the map like any
  object, is never picked up, and the common actions `loot` ("take from it", into the pack) and `put_in` ("put it in",
  from the hand) move things in and out at reach.
- **Locks are opened by a check**: a container's optional `lock` (`{stat, dc}`, stat may be `A|B`); the common action
  `unlock` ("try the lock") rolls the new named roll `lock_check` (d10 + the stat); meeting the dc removes the lock for
  good, missing it means that fighter can't open that lock (the container remembers who tried); someone else may try.
- **Places remember containers**: a container is part of the ground, which a peaceful place's facts already save, so
  a looted till stays empty and an opened locker stays open. In peace, unlocking, looting and putting in are offered
  and written to the chronicle.
- **The party's purse** on the world screen: each fighter's money and the party's total.
- The AI never values money, unlocking, looting or putting in: it never does them in a fight.
- **Content**: the currency of `base` (coins) and `modern-city` (dollars); money on a few modern-city sheets and
  creatures; a till behind The Lantern's bar and a locked locker in a Harbor County place.

## Capabilities

### New Capabilities

- `money`: the currency of a setting, the `money` object, how it is named, the purse.

### Modified Capabilities

- `objects`: stackable objects (`count`, `bundle`, merging, partial pick-ups); containers (`contents`), locks (`lock`)
  and the steps `unlock`, `loot`, `put_in`; the common containers and actions.
- `inventory`: a stack's weight in the pack; stacks merging when stowed, stashed or looted; a dead fighter's stacks
  merging on their cell.
- `settings`: `setting.json`'s `currency`.
- `peace-mode`: unlocking, looting and putting in offered in peace; containers in the place's ground.
- `chronicles`: the `take` entry names a container it came from; a new `unlock` entry.

## Dependencies

`settings`, `world-and-chronicle`, `peace-mode` (all merged). Comes before `npcs-and-shops` (shops trade in the
currency and need stacks).

## Impact

- `src/fights/engine/schema.py` (`count`, `bundle`, `contents`, `lock` on objects; `currency` on a setting),
  `src/fights/engine/settings.py` (the currency through the chain), `src/fights/engine/resolve.py` (stack weight,
  merging in the pack and on the ground, partial pick-ups, the pack dropped on death), `src/fights/engine/steps/objects.py`
  (`unlock`, `loot`, `put_in`), `src/fights/engine/dice.py` (`lock_check`), `events.py` and `narration.py` (`Unlocked`,
  `LockHeld`, `Looted`, `PutIn`), `balance.py` (lint, `scenario()`), `src/fights/engine/world.py` and `peace.py` (the
  entries, what peace offers), the command's new `content` choice and `fights-resolve --content`.
- The fight screen (choosing a container's content), the world screen (the purse), the editor (the new fields, the
  setting's currency is edited by hand like its other fields).
- Data: `data/settings/base/` (money, till, locker, the actions, the currency) mirrored into the skill's references;
  `data/settings/modern-city/` (the currency, money on sheets and creatures, The Lantern's till, a locker).
- Docs: the manual's objects, inventory, settings, worlds and fight-screen pages and generated references;
  `docs/dev/engine.md` (stacks, containers).
