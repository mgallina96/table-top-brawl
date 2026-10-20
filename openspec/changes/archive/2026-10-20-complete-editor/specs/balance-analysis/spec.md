## ADDED Requirements

### Requirement: Object lint

`balance.lint_object(o, other_names=())` SHALL return `(errors, warnings)` for a common object template without any UI
code.
- Errors SHALL be:
  - the message `R.check_object(o, template=True)` gives;
  - "two objects are named 'x'" when one of `other_names` matches the name in any case.
- Warnings, given only when there are no errors, SHALL be:
  - a tag outside the known object tags (light, heavy, swingable, throwable, breakable, sharp, ranged);
  - `damage` on an object that is neither swingable nor throwable;
  - `range_mod` on an object that isn't ranged.

Every shipped object SHALL lint with no errors.

#### Scenario: Shipped objects

- **WHEN** every object of `data/common/objects/` is linted against the others' names
- **THEN** none has errors

#### Scenario: A duplicate name in another case

- **WHEN** a new object is named "Brick" and `other_names` holds "brick"
- **THEN** the errors include "two objects are named 'Brick'"

#### Scenario: A typo in a tag

- **WHEN** an object has the tags `["throwabel"]`
- **THEN** a warning names the unknown tag `throwabel`

### Requirement: Tileset lint

`balance.lint_tileset(data, others=())` SHALL return `(errors, warnings)` for a tileset record (notes, `_`-prefixed
keys, aside) without any UI code.
- Errors SHALL be every message `schema.Tileset` gives (what `tilesets.load_tileset()` refuses).
- Warnings SHALL be:
  - for each tile that one of `others` has and this tileset lacks: "tile 'x' isn't in <name>: drawn as its default
    there";
  - a default rule that can never be reached because an earlier rule matches every entry it would.

The shipped dark and light tilesets SHALL lint with no errors and no warnings against each other.

#### Scenario: Shipped tilesets

- **WHEN** `data/tiles/dark.json` is linted with light as `others`, and light with dark
- **THEN** neither has errors or warnings

#### Scenario: A tile only dark has

- **WHEN** dark gains a tile `pool_table` and light is linted with dark as `others`
- **THEN** a warning says "tile 'pool_table' isn't in light: drawn as its default there"

#### Scenario: A double-width glyph

- **WHEN** a tile's glyph is an emoji
- **THEN** the errors include the schema's message that the glyph is not single-width
