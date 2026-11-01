## ADDED Requirements

### Requirement: The pack and weight in the editor

The sheet form SHALL edit a fighter's starting `pack` as a list of objects, each chosen from the common objects or
kept as the sheet's own object as for the held object, with the load against capacity in the field's help line; an
empty list SHALL remove the key. The object form SHALL have a `weight` row (an integer of at least 1; empty removes it,
and the derived weight shows as the placeholder). The tags' help SHALL explain `bulky`. The sheet lint SHALL show the
pack's errors (over capacity, a bulky item).

#### Scenario: Packing a sheet

- **WHEN** the user adds a bandage and a pocket knife to Aida Grassi's starting pack and saves
- **THEN** the sheet's starting status has `"pack"` with the two common records, and nothing else in the file changed

#### Scenario: A weight of its own

- **WHEN** the user sets the iron pipe's weight to 4 and saves
- **THEN** the file's iron pipe has `"weight": 4`; emptying the field and saving removes it, and the placeholder shows 5

#### Scenario: Too much to carry

- **WHEN** a sheet with STR 2 gets a dumbbell in its starting pack
- **THEN** the lint shows the pack's error and ctrl+s refuses
