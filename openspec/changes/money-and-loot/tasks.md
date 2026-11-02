## 1. Data and lint

- [ ] 1.1 `schema.py`: `count` and `bundle` (only with `stackable`), `contents` (with `container`, and the reverse),
  `lock` (`{stat, dc}`) and `tried` on objects; a container never `breakable`, `throwable`, with a `use` or a `wear`;
  field help for the manual's generated references
- [ ] 1.2 `settings.py`: `currency` (`{one, many}`) in `setting.json`, the setting's currency through its chain,
  coin/coins by default; the setting lint refuses a half currency
- [ ] 1.3 Tests, one per scenario: dollars in the city, inherited, none anywhere, a half currency, not stackable, a
  till

## 2. Stacks (engine)

- [ ] 2.1 `resolve.py`: a stack's weight (`weight × ceil(count / bundle)`), `same_stack()`, merging when a record is
  added to a cell of the ground, a pack or a container's contents; a starting pack's stacks merged at join; the dead's
  pack merging on their cell
- [ ] 2.2 Pick-up and stash of a stack: all of it into the hand, the largest count that fits into the pack, the rest
  left with its count lowered; the events carry the count; undo restores the stack exactly
- [ ] 2.3 Tests: two piles become one, stashed into a purse, only what fits, light money, a purse in two pockets, down
  not dead

## 3. Containers and locks (engine)

- [ ] 3.1 The command's `content` choice (`R.Command`, `fights-resolve --content N`); a pick-up refuses a container
  ("the till stays where it is")
- [ ] 3.2 Steps `unlock`, `loot`, `put_in` in `engine/steps/objects.py` (check, apply, describe, arrange, an empty
  `expected()`), following the step recipe in `docs/dev/engine.md`; the roll `lock_check` in `dice.ROLLS`; events
  `Unlocked`, `LockHeld`, `Looted`, `PutIn` with their words (`docs/dev/narration.md`: no digits, counts in words)
- [ ] 3.3 `balance.scenario()`: a container next to the actor (locked for `unlock`, one light object inside for
  `loot`); the lint's step checks
- [ ] 3.4 Base data: `money`, `till`, `locker` in the common objects; `unlock`, `loot`, `put_in` in the common
  actions; mirror both folders into the skill's `references/common_objects/` and `references/common_actions/`
- [ ] 3.5 The AI: no value for the three steps nor for picking up money (check the pick-up valuation); the frozen
  snapshots must not move
- [ ] 3.6 Tests: not to be carried off, forced open, it holds, someone else tries, emptying the till, locked, stash the
  bat, the AI leaves the till alone

## 4. Money and words

- [ ] 4.1 Money's name on screens (`37 dollars`, `1 dollar`) and in the narrator's words (a / a few / some / a fat roll
  of), from the active setting's currency
- [ ] 4.2 Tests: on screen, in words

## 5. Peace and the chronicle

- [ ] 5.1 `peace.py`: `unlock`, `loot` and `put_in` offered on containers within reach, played outside a turn as a
  pick-up is
- [ ] 5.2 `world.py`: the `unlock` entry (fighter, container, met or missed), `take` with `count` and `from`; `told()`
  words for both; undo in peace takes back an `unlock` with its fight-log entry
- [ ] 5.3 Containers in a place's saved `ground` (contents, lock, `tried`), nothing new to store
- [ ] 5.4 Tests: the till behind the bar, the till stays empty, robbing the till, a quiet visit (unchanged)

## 6. Screens

- [ ] 6.1 The fight screen: a container as the chosen object lists its contents to pick (`content`); the action
  details for the three actions
- [ ] 6.2 The world screen: each party line's money and the purse line
- [ ] 6.3 The editor: `count`, `bundle`, `contents`, `lock` in the object form (contents edited as a list of objects,
  like a pack); a scenario's ground objects can be containers
- [ ] 6.4 Tests (`tui_fight` / `tui_editor`): the party's money; looting a till on the fight screen; a container in
  the object form

## 7. Content

- [ ] 7.1 `base/setting.json`: coin/coins; `modern-city/setting.json`: dollar/dollars
- [ ] 7.2 Money in the starting packs of a few modern-city sheets and creature templates (thugs, the man and the
  woman)
- [ ] 7.3 The Lantern: a till behind the bar with some money; a locked locker in a Harbor County place (its back room
  or Dogs in the Alley); `fights-balance --lint` clean

## 8. Docs

- [ ] 8.1 Manual: objects (stacks, containers, locks), inventory (a stack's weight), settings (`currency`), worlds and
  fight screen (the purse, looting in peace), the common objects and actions; rerun `uv run python
  docs/manual/generate.py` and the screenshots that show the party lines or a container
- [ ] 8.2 `docs/dev/engine.md`: stacks merge only when a record is added (indices never move under a command);
  containers are ground objects so a place remembers them for free
- [ ] 8.3 `uv run ruff format . && uv run ruff check --fix .`, then `uv run python tests/select.py --run`
