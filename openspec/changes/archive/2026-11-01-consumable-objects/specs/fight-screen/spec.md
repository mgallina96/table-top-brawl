## ADDED Requirements

### Requirement: Consumables on the fight screen

The fight screen SHALL show a held consumable with the uses it has left when more than one ("bandage ×2") wherever it
shows what a fighter holds, and the details of `use_item` and `use_item_on` SHALL say what the held object does
("heals 2d4", "ends bleeding", "3 stamina", "hastens", "slows", "costs 2 HP"), a downside with a check with what
avoids it ("poisons, END 9 avoids"), and how many uses it has left.

#### Scenario: A bandage in hand

- **WHEN** the fighter whose turn it is holds a bandage with 2 uses and `use_item` is highlighted
- **THEN** the fighter's line shows "bandage ×2" and the details say it ends bleeding, with 2 uses left

#### Scenario: Moonshine's details

- **WHEN** the fighter whose turn it is holds moonshine and `use_item` is highlighted
- **THEN** the details say "6 stamina" and "poisons, END 9 avoids"

#### Scenario: The last one

- **WHEN** they use the bandage twice
- **THEN** after the first use the line shows "bandage" with no count, and after the second they hold nothing
