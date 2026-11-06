## MODIFIED Requirements

### Requirement: Icon files

An icon SHALL be the file `icons/<name>.svg` of the first setting along the chain that has it. `icons.load(name)`
SHALL read it as the root `svg` with `viewBox="0 0 100 100"` and, in document order and through any `g` without a
transform, `path` (`d`), `circle` (`cx`, `cy`, `r`), `ellipse` (`cx`, `cy`, `rx`, `ry`) and `rect` (`x`, `y`,
`width`, `height`, optional `rx`) elements, each with a class of exactly one of `body`, `shade`, `line`, `cut`,
optionally followed by `dots` (`class="body dots"`: the browser draws what the shape covers in braille dots); and
return them as `(class, tag, attrs, dots)`, `dots` a bool. Any other element or attribute, a transform, a style or a
script, or a missing, unknown or extra class token SHALL be an error naming the file and the element.

#### Scenario: A valid icon

- **WHEN** a fixture icon holds a `body` circle and a `cut` rect
- **THEN** `icons.load()` returns `(("body", "circle", {cx, cy, r}, False), ("cut", "rect", {x, y, width, height},
  False))`

#### Scenario: A shape in dots

- **WHEN** a fixture icon holds a `path` with `class="body dots"`
- **THEN** `icons.load()` returns it as `("body", "path", {d}, True)`

#### Scenario: A bad class token

- **WHEN** an icon file holds a `path` with `class="body wings"`
- **THEN** `icons.load()` raises an error naming the file and `path`

#### Scenario: A script in an icon

- **WHEN** an icon file holds a `<script>` element
- **THEN** `icons.load()` raises an error naming the file and `script`

#### Scenario: A shape without a class

- **WHEN** an icon file holds a `path` with no class
- **THEN** `icons.load()` raises an error naming the file and `path`

### Requirement: The shipped icons

The base setting SHALL ship `dragon`, `drake`, `cyclops` and `siege_mech`, and its Dragon, Drake, Cyclops and Siege
mech templates SHALL name them. The dragon's two wings (their `body`, `shade` and `line` shapes), the cyclops's club
and the siege mech's missile pod SHALL be marked `dots`. Every shipped icon SHALL load.

#### Scenario: Shipped icons load

- **WHEN** `test_shipped_data.py` loads every icon of every setting
- **THEN** each loads, and each shipped template's `icon` is found

#### Scenario: The dragon's wings in dots

- **WHEN** the base `dragon` icon is loaded
- **THEN** exactly four of its shapes have `dots` true, and the cyclops's and the siege mech's have one each
