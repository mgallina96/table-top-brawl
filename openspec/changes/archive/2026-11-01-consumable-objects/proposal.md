## Why

Objects today only hurt: they are swung, thrown, shot or broken. A fight has no bandage to stop the bleeding, no
painkillers to stay on your feet, no antidote, no flask to get your breath back, so a scenario can't hand out supplies
and a sheet can't start with them. Consumables are the first step of the item track (inventory and equipment come
next and build on them), and they fit the object record as it is: an object in hand, used up.

## What Changes

- **An object can be a consumable**: a new `use` record says what using it does to whoever it is used on, good and
  bad together — `heal` (dice of hit points, lifting a downed fighter back up like `help`), `stamina` (points back, or
  taken when negative), `remove` (conditions it ends: bleeding, poisoned, dazed ...), `gives` (conditions it gives,
  hastened or slowed alike, a name or `{cond, turns, check}`) and `hurt` (HP it costs, never below 1) — and `uses`
  (how many times, default 1) counts down. A consumable carries the tag `consumable`; the schema refuses a `use`
  without the tag and the tag without a `use`.
- **A downside can be resisted**: a `gives` entry or `hurt` may carry a `check` (`{stat, dc}`, the shape cell effects
  use): the person rolls d10 + the stat, and meeting the DC avoids it (moonshine poisons unless END meets 9).
- **A new effect step `use_held`**: in a self action it applies the held object's `use` to the actor, in an opponent
  action to the target; then one use is spent, and the last use takes the object out of the hand (gone, not dropped).
  A new event `ItemUsed(by, on, item, left)` reports it, with the narrator's words ("Aida uses the bandage on Bruno";
  the last use adds "the last of it"); a check is the existing `Checked` with the roll `use_check`.
- **Two common actions**: `use_item` (self, cost 1, humanoid, holding something consumable) and `use_item_on`
  (adjacent, cost 2, automatic, humanoid, works on a downed fighter, like `help`).
- **Common consumable objects**: `bandage` (2 uses, ends bleeding), `field dressing` (heals 2d4 and ends bleeding,
  but slows), `painkillers` (heals 2d4), `antidote` (ends poisoned), `smelling salts` (2 uses, ends dazed, rattled and
  unconscious: nothing else clears your head), `hip flask` (3 uses, 3 stamina each), `moonshine` (6 stamina, poisons
  unless an END check meets 9) and `adrenaline shot` (4 stamina and hastened, costs 2 HP).
- A consumable is an ordinary object otherwise: it lies on the ground, is picked up, starts in a sheet's hands, is
  dropped on a knockdown with its uses left (the whole record is copied), can be thrown or swung if its tags say so.
- **The AI** sees `use_held`'s `expected()` (healing, stamina, conditions removed and given, HP lost, each downside
  weighted by the chance of failing its check) and prices it with what it already uses for `help`, `catch_breath`,
  `remove` and harm; it uses a consumable when the trade is its best move.
- **Editor and fight screen**: the object form gets `uses` and `use` fields; the fight screen shows the uses left
  beside a held consumable ("bandage ×2"); the details pane says what using it does.

## Capabilities

### New Capabilities

<!-- none: consumables are objects, specified in `objects` -->

### Modified Capabilities

- `objects`: the object record gains `use` and `uses` and the `consumable` tag; a new requirement for using a held
  consumable (the `use_held` step, spending uses, the last use); the common objects and actions gain the consumables
  and `use_item` / `use_item_on`.
- `action-resolution`: the `use_held` step in the engine's slot order, its event `ItemUsed`.
- `narration-output`: the words for `ItemUsed` (summary with no digits).
- `fight-ai`: the AI weighs using a consumable by its expected effects.
- `editor`: the object form's `uses` and `use` fields.
- `fight-screen`: the uses left on a held consumable.

## Impact

- Engine: `schema.py` (`GameObject.use`, `uses`, `UseEffect`, the `UseHeld` params, `ItemUsed`), `steps/objects.py`
  (`UseHeld`), `steps/__init__.py` registry and slot table, `events.py`, `narration.py`, `resolve.py` (healing shared
  with `Heal`), `ai.py` / `expect.py` (pricing), `balance.py` (`scenario()` gives a consumable through
  `holding_tag`; the object lint).
- Data: `data/common/objects/objects.json`, `data/common/actions/actions.json`, the skill's mirrored
  `references/common_objects/` and `references/common_actions/`, `tests/fixtures/data/common/`.
- UI: `ui/editor/fields.py` (object form), the fight screen's held-object line and details.
- Docs: `docs/manual/objects.md`, `docs/manual/actions.md` (generated step and event lists), `docs/dev/engine.md`
  (objects section). AI snapshots refrozen if decisions change.
