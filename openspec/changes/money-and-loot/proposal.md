## Why

A party that travels needs money, and it should be lootable: dropped by the dead, taken from the downed, found in a
till. Today nothing in the engine counts: an object is one object, only a dead fighter's pack drops, nobody can be
searched, and nothing on a map holds things.

## What Changes

- **Quantities on objects**: a stackable object carries a `count`; equal stackable objects merge in a pack and on the
  ground, split when some are given or dropped, and weigh per unit. Useful beyond money: ammunition, a stack of
  bandages.
- **Coins**: a common stackable object (light, a tiny weight per coin), in the pack like anything else: it drops with
  the pack when its owner dies, can be picked up and stashed. A sheet can start with some.
- **Frisking**: a common action, `frisk`, on a fighter who is down or out cold, at grapple range: takes their pack's
  contents (or one chosen item) into the actor's pack, capacity permitting. Narrated.
- **Containers**: a map object that holds things (a till, a chest, a locker): open it (an action at reach, maybe a
  check if locked), take from it, put in it. Its contents are part of the place's facts in the chronicle, so a looted
  till stays empty.
- **The party's purse** on the world screen: what each fighter carries, and the party's total.

## Capabilities

### New Capabilities

- `money`: coins, the purse, what the chronicle keeps.

### Modified Capabilities

- `objects`: stackable objects and `count`; containers.
- `inventory`: stacks in the pack (merge, split, weight per unit); frisking.
- `chronicles`: containers' contents per place.

## Dependencies

`world-and-chronicle`; best after `peace-mode` (looting a place at peace). Comes before `npcs-and-shops`.

## Open questions

- One currency per setting (named in `setting.json`: dollars, gold crowns), or always "coins"?
- Can a conscious fighter be robbed (a grapple-based steal), or only the downed?
- Locks: a check, a tool (a crowbar), or both?
