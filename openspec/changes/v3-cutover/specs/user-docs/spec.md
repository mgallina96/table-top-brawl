## MODIFIED Requirements

### Requirement: Generated screenshots
The manual's screenshots SHALL be PNG files in `docs/manual/images/`, written by `docs/manual/screenshots.py`, which serves each recipe's program on the web host and drives it in Playwright's Chromium at the recipe's size in cells, from a list of recipes: a name, the program and its arguments, a size in cells, and steps (keys to press, a click at a cell, a call on the session, a condition to wait for). Every recipe uses a fixed seed, the `dark` tileset, and motion and callouts off unless the shot shows them, and waits on the paint that answers each step, never on a timed pause. `--only NAME` regenerates one shot; with no option every shot is regenerated. The shots cover at least the scenario picker, the slot screen, placement, the fight screen mid-fight at 160×45, a move preview, the big map with its log strip, the overview, an overlay, an AI suggestion, the keys screen, the editor on an action with its balance figures, a fighter's strength panel, the map painter and the scenario placer. The repository SHALL hold no other screenshot folder and no SVG screenshot: the Textual SVGs are removed.

#### Scenario: Regenerating one shot
- **WHEN** `uv run python docs/manual/screenshots.py --only keys` runs
- **THEN** only `docs/manual/images/keys.png` is rewritten

#### Scenario: Same code, same picture
- **WHEN** the script runs twice on unchanged code on one machine with the same Chromium
- **THEN** the PNGs it writes are identical

#### Scenario: The size in cells
- **WHEN** the `fight` recipe (160×45) is shot
- **THEN** the PNG's width and height are 160 and 45 times the client's cell width and height in pixels

#### Scenario: Every image is used
- **WHEN** `docs/manual/images/` is listed
- **THEN** every PNG in it is referenced by at least one manual page and has a recipe

#### Scenario: No old screenshots
- **WHEN** the repository is listed after this change
- **THEN** `docs/screenshots/` doesn't exist and `docs/manual/images/` holds no SVG

### Requirement: The screenshot script is tested
`tests/test_manual.py` SHALL run one cheap recipe of `docs/manual/screenshots.py` into `tmp_path` and check that it writes a non-empty PNG of the recipe's size, without touching `docs/manual/images/`; the test SHALL carry `web`. The full run is offline, by hand.

#### Scenario: A broken recipe is caught
- **WHEN** a change renames a component the tested recipe waits for
- **THEN** `uv run pytest tests/test_manual.py` fails

#### Scenario: Images untouched by tests
- **WHEN** the test suite runs
- **THEN** no file under `docs/manual/images/` is written
