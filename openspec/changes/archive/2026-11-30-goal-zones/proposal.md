## Why

The AI only ever goes after enemies: a fighter with nobody near marches on the nearest foe, and one who can shoot
stays where it is and fires. Scenarios have no way to send a group somewhere. On the Battlefield the platoons now
hold their trench and trade fire with the colossus, where the scenario wants them to wade the river and take the
far bank. A `reach` objective decides who wins, but nothing steers anyone towards its zone.

## What Changes

- A scenario preset and a wave fighter take an optional `goal`: a zone, written like `zone` (`[x1, y1, x2, y2]`, an
  optional level). A fighter whose entry has none takes its side's first `reach` objective's zone, if there is one.
- The AI scores progress towards a fighter's goal: every path step a move gains towards the zone's nearest cell is
  worth a steady amount ("advancing on the goal"), on every move (a move then an action, and a pure move). A
  fighter advances while it fights (a step forward and a shot in the same turn) but still takes a clearly better
  blow.
- A fighter inside its goal holds it: a move that ends outside the zone costs ("leaves the goal"), so it stays and
  fights from there.
- A fighter with a goal it isn't in marches on the goal instead of the nearest enemy when nobody is near, and also
  while it only shoots from afar.
- Attitudes still apply: passive, avoiding and follow keep their meaning and ignore the goal; aggressive and
  defensive fighters with a goal advance on it.
- The playouts play every fighter with their own goal, as they do with attitudes.
- Goals are part of a fight's settings (by fighter id, like attitudes), so a resumed fight keeps them. Waves bring
  their fighters' goals in.
- The scenario editor edits a preset's and a wave fighter's goal on the map, the way it edits a zone. The scenario
  lint reports a goal that leaves the map, is badly shaped or has no free cell.
- Content: the modern-city Battlefield gives its west platoons and their reinforcements a goal on the east bank (the
  colossus's trench and the field behind it). Its objectives stay as they are.
- The manual's scenarios page describes `goal` and the fallback on `reach`.

## Capabilities

### New Capabilities

- `goal-zones`: a fighter's goal zone (where it comes from, holding it) and the AI's pull towards it: progress
  scored on every move, the march on the goal, attitudes over goals, goals in the playouts.

### Modified Capabilities

- `scenarios`: presets and wave fighters accept `goal` (validated and linted like a zone); the fight's settings keep
  the goals, so a resumed scenario keeps them.
- `fight-ai`: the march (fighters far from everyone advance, a far shooter with no lookahead) heads for the goal of
  a fighter who has one and isn't in it, instead of the nearest enemy.
- `editor`: the scenario editor edits a preset's and a wave fighter's `goal` on the map.

## Impact

- `src/fights/engine/ai.py`: a goals context (like `attitudes_in()`), the goal parts of a move's value, the march
  towards a goal, the playouts' goals.
- `src/fights/engine/schema.py`: `goal` on scenario fighter and wave entries; `objectives.py` (the side's `reach`
  zone as the fallback); `balance.py` / scenario lint.
- `src/fights/engine/playout.py` (`setup()`, `Playout`, waves), `fightfiles.py` (the settings' `goal`),
  `src/fights/present/fight/setup.py` and `logic.py` (scenario goals into the fight, waves, the AI call in
  `auto.py`).
- `src/fights/present/editor/scenarios.py`, `scnform.py`, `mappick.py`: the goal field and its map picker.
- `data/settings/modern-city/scenarios/5e378afa-ec68-4a14-8ace-d10bec8ce34c.json` (Battlefield).
- `docs/manual/scenarios.md` (and the generated field reference), `docs/dev/` for the AI's goal parts.
- The frozen AI snapshots should not move (no other shipped scenario has a goal or a `reach` objective that steers
  its fighters); they are refrozen if they do.
