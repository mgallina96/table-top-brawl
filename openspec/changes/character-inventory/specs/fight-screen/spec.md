## ADDED Requirements

### Requirement: The pack on the fight screen

The fight screen SHALL show a fighter's pack, when it isn't empty, wherever it shows what they hold: the items by
name (a consumable with its uses left as "×N") and the load against capacity ("pack: bandage ×2, kitchen knife ·
3/10"). Highlighting an action whose step takes a pack item (`draw`, `use_packed`, `use_packed_on`) SHALL list the
pack to choose from, as a pick-up lists the ground, with items the action can't take dimmed (a draw whose swap
wouldn't fit, an item without a `use`), and pass the chosen index as the command's `item`.

#### Scenario: Supplies on the line

- **WHEN** the fighter whose turn it is, STR 4, holds a bat and has a bandage with 2 uses and a kitchen knife in the
  pack
- **THEN** their line shows "holding baseball bat" and "pack: bandage ×2, kitchen knife · 3/10"

#### Scenario: Choosing what to draw

- **WHEN** `draw` is highlighted for that fighter and the kitchen knife is chosen
- **THEN** the command has `item` 1, and after the turn the line shows "holding kitchen knife" and the pack has the
  bandage and the bat
