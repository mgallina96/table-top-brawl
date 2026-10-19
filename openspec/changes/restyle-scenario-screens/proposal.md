## Why

The two screens a player sees first, the scenario picker and the slot screen, look unfinished next to the fight screen and the editor:
- **No common frame:** there's no header bar, no footer with keys, and no titled panes.
- **The picker:**
  - its list box stops after three rows and leaves the rest of the column black;
  - its preview is a plain text dump with a small half-block thumbnail of the map;
  - it never shows the objectives or the waves, which are what make a scenario a scenario.
- **The slot screen:**
  - a column of labels on the far left and the selects on the far right, with the whole width empty between them;
  - the Start button floats at the bottom;
  - nothing tells you who the chosen fighter is or where the slot stands on the map.

## What Changes

- **A common frame for both screens:** a header (`Brawl` and what the screen is for), titled rounded panes like the fight screen's (`Fighters`, `Details`), and a footer with the screen's keys and the command palette.
- **Scenario picker, map first:**
  - a `Scenarios` pane on the left, full height, two lines per scenario: the name, then the sides and slot count (`pack · 3 slots`); a broken file is dimmed with "unusable";
  - the map on the right, as large as the pane allows, drawn with the fight screen's tiles. The slots' cells and zones are lit in their side's colour and the presets drawn as the fight's markers. When the map doesn't fit at full size it falls back to the overview drawing. The pane title is the map's name and size;
  - a `Briefing` pane under the map: the briefing, the objectives (their text, by side), the waves (when and what arrives), who's in the scene (name, side, AI or player) and the slots;
  - Enter plays, Esc quits, `?` shows the keys.
- **Slot screen in the same frame:**
  - a `Slots` pane with one block per slot: label, side and place on one line, the sheet select under it;
  - the map pane with the highlighted slot's cell or zone lit;
  - a `Fighter` pane showing the sheet chosen in the focused slot: name, tier, style, stats, HP and stamina, initiative, speed, and the number of own actions;
  - Start bound to Enter and shown in the footer, not as a floating button. The "already in the scene" refusal stays and shows in the footer area.
- **The keys screen (`?`) bug:** every row is underlined, not just the group headings. `KeysScreen.compose()` builds each group as `Text(name + "\n", "bold underline")`, which makes "bold underline" the base style of the whole text, so every key row appended after it inherits it. The heading gets its style as a span instead, so only the headings are bold and underlined.
- No change to what the screens do: the same scenarios, the same refusals, nothing written when quit, the same result handed to the fight.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `scenarios`: the picker and the slot screen requirement describes the new layout and what each pane shows.

## Impact

- `fight.py`: `ScenarioPickScreen`, `SlotScreen`, `scenario_preview()` (split into the map and the briefing), `ScenarioApp` (header/footer), a small sheet summary for the Fighter pane; map drawing reused from `ui/mapview.py` (no new drawing code beyond lighting the slot zones).
- `fight.py` `KeysScreen.compose()`: the heading styled as a span.
- Tests: `tests/test_fight.py` / `tests/test_scenarios.py` picker and slot tests (ids change; behaviour tests stay), new tests for the panes' content.
- Manual: `docs/manual/playing.md`, `getting-started.md`; screenshots `scenario-picker`, `slot-screen` and `keys` rerun (`docs/manual/screenshots.py --only ...`); `docs/manual/generate.py` for the keys.
- `docs/dev/scenarios.md` / `fight-screen.md`: the screens' structure.
