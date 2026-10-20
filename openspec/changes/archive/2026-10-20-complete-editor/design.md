## Context

The editor (`editor.py`, about 4200 lines) loads every file raw into a model and writes nothing before ctrl+s:

- `Source` is one file, keeping its indent, newline style, final newline, `layout` and dirty flag.
- `Owner` holds an action list: a common file, a creature template or a sheet.
- `MapDoc` and `ScenarioDoc` are a map or a scenario, with undo and redo stacks.

ctrl+s refuses while anything changed has lint errors (`blocking_errors()`). The tree has "Common actions",
"Creatures", "Fighters", "Maps" and "Scenarios" groups. `mode` (action, sheet, creature, map, scenario) picks the middle
panel's form in `#forms`. New, Copy, Delete and ctrl+n act on actions, or create and copy maps and scenarios. Delete
refuses maps and scenarios. The matchup lists name characters by their position in `self.owners`.

What the editor can't reach today:

- **Common objects** (`data/common/objects/*.json`, `{"objects": [...]}`, `schema.GameObject`, loaded by
  `R.common_objects()` through `R.load_entries()`, with names unique in any case).
- **Scenario objectives and waves** (`schema.Objective`, `Wave`, `Trigger`, `WaveFighter`) and the preset `id`. They are
  summarized by `objective_lines()` / `wave_lines()`, but can only be edited in the JSON tab. `balance.lint_scenario()`
  already lints them (`objective_errors()`).
- **Legend effects** (`schema.CellEffect`), `spent_name`, `light` and `light_color`: summarized by `terrain_words()`,
  JSON tab only.
- **Tilesets** (`data/tiles/*.json`, `schema.Tileset`, loaded by `engine/tilesets.py`'s `load_tileset()` and cached
  in `_TILESETS`).
- **Creating and deleting characters**; deleting objects, maps and scenarios.

## Goals / Non-Goals

**Goals:**

- Every record the game reads can be created, edited, duplicated and deleted in the editor, with the existing rules:
  - nothing is written before ctrl+s;
  - lint errors block the save;
  - each file keeps its own format;
  - each edit to a map, scenario or tileset is one undo step.
- A new record is valid at once: the engine loads it, or its lint names what is still missing.
- The game's own references between files stay checked:
  - a scenario naming a deleted map, sheet, creature or object shows a lint error;
  - a map naming a deleted tile shows a lint warning.

**Non-Goals:**

- Generating a new fighter's own actions or prose (reasons, notes): that stays the skill's job.
- Moving a creature or an object between files, or renaming files (a rename changes the record, not the path).
- An editor for `fight.state` or `fight.settings`: saved fights are never written.
- New engine rules: the engine already reads every field this change edits.

## Decisions

1. **One change, one PR, commits per area.** The order, each with its tests:
   1. stable matchup keys and the New / Copy / Delete dispatch;
   2. characters;
   3. objects;
   4. deleting maps and scenarios;
   5. preset ids, objectives and waves;
   6. legend effects and lights;
   7. tilesets;
   8. the placer fix;
   9. docs and the manual.

   The areas share `editor.py`'s save, dirty and dispatch code, which is why they come in one change. New forms may live
   in new modules under `ui/` (for example `ui/editor_tiles.py`) when that keeps `editor.py` readable. They import
   Textual, so never under `engine/`.

2. **Create and delete on save.** Every record kind gets the flags `MapDoc` already has:
   - `new`: no file yet, written on ctrl+s;
   - `deleted`: hidden from the tree and every list, and its file or entry is removed on ctrl+s.

   Quitting without saving leaves the disk untouched.
   - A record that lives inside a file (a creature template, an object): deleting it removes its entry, and the file is
     written on save.
   - A record that is the whole file (a sheet, map, scenario or tileset): the file is unlinked.
   - Deleting the last entry of a creature or object file keeps the file, with an empty list.

   Rationale: the editor has never written before ctrl+s. A user who deletes the wrong thing can quit without saving.

3. **One dispatch for New / Copy / Delete.** `action_new`, `action_copy` and `action_delete` look at what is
   highlighted in the tree, else at `mode`:
   - an action or a category: actions, as today;
   - a fighter, a creature or their group: characters;
   - an object or the Objects group: objects;
   - a map, a scenario or their group: as today, plus delete;
   - a tileset or the Tilesets group: tilesets;
   - a tile in the tileset form: tiles.

   ctrl+n follows the same rule. A delete always confirms (`ConfirmScreen`) and says it happens on save.

4. **Stable matchup keys.** Matchup values become `sheet:<path>` and `creature:<file>#<id>`. `rebuild_matchups()` runs
   after every add, delete and rename. A deleted selection falls back to `base:5`.

5. **New fighter through the builder.** `NewFighterScreen` asks for a name, a tier and a style. The draft has every
   stat at the tier's average and no own actions. `balance.builder().build()` fills it in. Without the skill,
   `balance.derived()` and the tier budget do it.

   The file is `<fighters>/<R.file_slug(name)>.json`. These are refused: an empty name, a name another sheet uses (any
   case) and an existing file.

   **New creature.** `NewCreatureScreen` asks for an id, a name, a creature type and a file: an existing creatures file
   or a new name, created as `{"creatures": [...]}`. The template gets every stat at 5 and no actions. These are
   refused: a non-snake_case id and an id another creature uses.

   **Copy.** A fighter's copy is "<name> copy" (numbered when taken) with its own file, the same stats and actions, and
   a fresh status. A creature's copy is `<id>_copy`, in the same file.

   **Deleting a sheet** that scenarios name asks once, listing those scenarios. They then show the lint error
   "fighters: sheet 'x' not found".

6. **Objects as records in files.** An `ObjectDoc` holds an object's dict (the very dict inside its `Source`'s
   `objects` list) and the `Source`. The "Objects" group comes after Fighters, with one node per object, plus the file
   when there is more than one.

   The form is generated from `OBJECT_SECTIONS` (the same `Field` machinery):
   - `name` (text);
   - `tags` (csv, with the known tags `OBJECT_TAGS` in the help);
   - `requires` (a stat-minimum row per stat, empty = removed);
   - `damage` (dice);
   - `damage_stat` (stat spec);
   - `bleeds` (flag, default false);
   - `range_mod` (rows of distance and modifier, empty = removed).

   `test_form_covers_every_field` extends to `schema.GameObject` (every field but `at`, which a template can't have).
   Lint is the new `balance.lint_object(o, other_names)`.

   On save:
   - the file goes to the mirror's `common_objects/`, the sibling of the actions mirror (`Path(mirror).parent /
     "common_objects"`; `--no-mirror` turns both off);
   - `R._COMMON_OBJECTS` is reset.

   Scenarios name objects by name, so a rename or delete leaves them with "objects: unknown object 'x'" (or the
   objective's error). The rename's lint warning and the delete's confirmation list those scenarios. A sheet's
   `starting_status.holding` is a copy, not a reference, so it is not affected.

7. **Deleting maps and scenarios.**
   - A map's confirmation lists:
     - the scenarios the editor holds that name it, which then get the lint error "map 'x' not found";
     - the saved fights in `paths.LOGS` whose `fight.settings` `map` is that file's absolute path. This is read-only:
       a resume would fail.
   - A scenario's confirmation needs nothing more. Saved fights keep their objectives and waves in `fight.settings`.

8. **Preset ids, objectives and waves in the scenario form.**
   - **Preset id:** the selected preset's fields get `id` (snake_case, unique in the scenario, empty = removed).
   - **Objectives:**
     - The section is a list of rows, one per objective, in file order (the first met wins), with up and down
       buttons, add and remove.
     - Each row: `type` (a `Select` of `OBJECTIVE_TYPES`), `side` (a `Select` of the sides the scenario has, presets,
       slots and waves, plus free text) and `text`.
     - Then only the fields `schema.OBJECTIVE_TAKES[type]` lists:
       - `who`: a multi-select of the presets' ids;
       - `rounds` and `count`: integers;
       - `zone`: shown as `x1,y1–x2,y2` and marked on the placer;
       - `object`: a `Select` of the common objects, the editor's in-memory ones.
     - Changing the type drops the fields the new type doesn't take, in one undo step.
     - With no objectives, the section says the default: "last side standing, for every side".
   - **Waves:**
     - The section is a list of waves: trigger kind (`round`, `entered`, `down`) with its fields, and the message.
     - Its fighters appear in the placer's entry list as "Wave 1: Wolf (pack) 38,11", selectable like presets, with
       side, AI, lethality, and a cell, a zone or neither (by an exit).
     - The placer draws the selected wave's fighters with their side colour and a `W` marker, dimmed when another wave
       is selected. A trigger's `entered` zone and an objective's `reach` zone are drawn on `ZONE_BG` while their row
       is selected.
   - **Placer keys** (`HELP_GROUP` "Scenario", added to the keys reference):
     - `w` adds a wave (round 1, a placeholder message the lint flags until it is written);
     - with a wave selected, `f` adds a fighter to it on the cursor cell;
     - `z` marks the selected row's zone: a slot, an objective, a trigger or a wave fighter.
   - **Lint:** `lint_scenario()` already checks every rule: unknown ids, sides nobody is on, zones off the map, a digit
     in a message, wave cells. The editor passes it the in-memory sheets, creatures, objects and maps, as today.

9. **Legend effects and lights.** Each `LegendRow` gets a "more…" button (labelled "effects (N)" when it has any). It
   opens `LegendDetailScreen`, a modal for that entry:
   - `effects` as rows: `when` (a `Select` of `EFFECT_WHEN`), check stat and DC (both or neither), conditions (the
     `conds` rows the action form uses, margin hidden), damage (dice), text, once, avoid text;
   - `spent_name`;
   - `light` (1–`LIGHT_MAX`) and `light_color` (`#rrggbb`, with a swatch).

   Apply writes the entry as one undo step, and only the keys that were touched (the form's rule). The schema's
   messages (an effect with no conditions and no damage, a digit in a text, a hidden entry with light,
   `light_color` without `light`) show in the modal and block Apply. The row's tooltip and the summary keep using
   `terrain_words()`. This replaces the "effects are edited in the JSON tab" clause of the legend requirement.

10. **Tilesets.**
    - **Loading:** `--tilesets DIR` (default `paths.TILES`, a new `TILESETS_PATH` constant set from it) is loaded raw
      into `TilesetDoc`s: a `Source` with `kind="tileset"`, undo and redo stacks, the `new` and `deleted` flags. The
      "Tilesets" group comes last, one node per file.
    - **Form:**
      - a tile list (an `OptionList`, each prompt the tile drawn in its own colours, then its name);
      - the selected tile's fields: glyph (2 characters, checked with wcwidth as the schema does), fg, bg (`#rrggbb`
        or `default`), variants (csv of 2-character glyphs), checker, join (snake_case group), lines (`Select`
        double, single, heavy, unset), light, light_color;
      - sections for the floor tile (a `Select` of the tiles), the default rules and the object rules (rows: tags,
        blocks, tile / glyph and fg, with up, down, add and remove; the last rule stays catch-all, as the schema
        requires), the side colours (rows of colours), `side_sample`, `braille` and the overview colours;
      - a preview strip drawing the floor, every tile and every object rule, so a change shows at once.
    - **Tiles:**
      - New tile asks for a name (snake_case, not taken), with a tick "add to every tileset" (default on). Each copy
        starts from the floor tile's colours and the glyph `??`.
      - Rename asks once and applies to every tileset that has the tile, their `floor` and default rules, and every map
        the editor holds whose legend names it (those maps are marked unsaved).
      - Delete is refused for the floor tile and for a tile a default rule names. Otherwise the confirmation lists the
        maps that name the tile; they then draw it as their default, with the existing lint warning.
      - Copy duplicates a tile as `<name>_copy` in the same tileset.
    - **Tilesets:**
      - New tileset is a copy of the highlighted one under a new name (`<slug>.json`).
      - Delete is refused for `tilesets.TILESETS` (dark, light, ascii), which the fight screen and the editor pick by
        theme.
    - **Drawing with unsaved edits:** when the editor holds the tileset `--tiles` names, the map painter, the placer
      and the tile pickers draw with the in-memory record. On save, `tilesets.forget(path)` (new: drops the cached
      entries for that name and path) and the mapview layout caches are cleared, as for maps.
    - **Lint:** the new `balance.lint_tileset(data, others=())`:
      - errors: every `schema.Tileset` message;
      - warnings: a tile another of `others` (the editor's other tilesets, ascii aside) has and this one lacks
        ("tile 'pool_table' isn't in light: drawn as its default there"), and a default rule that can never match
        because an earlier rule with a subset of its tags catches it first.

11. **The placer shows whole maps.**
    - `ScenarioPlacer` draws the full map (`map_text()`) whenever 2 x w by h fits its content size, and falls back to
      the overview only when it doesn't.
    - Today Night Alley (32x12) is cut off at 200x50: the implementer reproduces it in a test at that size first, then
      fixes the fit (the pane's size, or the `Viewport` fitted before the pane has its final size).
    - The fix keeps the existing behaviour for maps that don't fit (the warehouse at 80x24).

## Risks / Trade-offs

- **The size of the change:** it touches most of `editor.py`.
  - Commits go area by area, each with its tests green.
  - `uv run pytest -n auto` and `tests/stress.sh` run after each TUI area.
  - New forms may go in `ui/` modules.
- **Deleting a file a fight or scenario still uses:** confirmations name the scenarios and saved fights. Scenario lint
  then shows the error, and nothing is written before ctrl+s.
- **Duplicate names and ids:**
  - Fighter names: names are identities in fights.
  - Creature ids and object names (any case): `R.load_entries()` refuses the whole folder on a duplicate.
  - All are refused in the dialogs, and the lint keeps checking edits.
- **A tile rename spreading over files:** one confirmation lists every tileset and map it changes, and they are all
  marked unsaved, so quitting undoes it.
- **Live tileset edits redrawing big maps:** the redraw is debounced like the map lint (0.2 s).
- **Tests writing real data:** the `data` fixture copies `data/common/objects/` and `data/tiles/` too, and
  `make_app()` passes `--tilesets` and a mirror inside `tmp_path`.

## Open Questions

None.

## What changed in practice

- **Deleted records leave their lists.** Instead of a `deleted` flag every list and picker would have to check, a
  delete moves the record from its live list (`owners`, `objects`, `maps`, `scenarios`, `tilesets`) to the editor's
  `trash` (the flag is set too). Everything that lists records skips it for free; ctrl+s unlinks the whole-file ones
  and rewrites the files of the entries. The scenario lint's hooks treat a trashed sheet or map as gone, since its file
  is still on disk until the save.
- **Objectives and waves are entries, not separate sections.** The scenario form already has a selection model (the
  placer's entry list and the fields under it), and `z` must work on an objective's or a trigger's zone while the
  placer is in view. So objectives, waves and each wave's fighters are entries of that list ("Objective 1: players:
  survive 8 rounds", "Wave 1: round 4", "Wave 1: Guard dog 4 (dogs, AI) 11,10"), edited in the entry fields; `+
  objective`, `+ wave`, `↑`, `↓` and `x` sit above the fields. With no objectives a dimmed line in the list says the
  default.
- **Sides are typed with suggestions.** An objective's, a trigger's and an entry's side is an Input that suggests the
  scenario's sides as you type (`SuggestFromList`), rather than a Select plus free text.
- **Wave fighters on the placer.** Only the selected wave's fighters are drawn (while the wave or one of its fighters
  is selected), on `WAVE_BG`; the other waves aren't drawn at all, rather than dimmed: several waves on top of the
  presets were unreadable.
- **A new wave's placeholder.** Its message names the wave's number, so the digit lint flags it; but a new wave has no
  fighters yet, so the schema's "waves.fighters: must not be empty" shows first, until `f` adds one.
- **The placer's fit was the pane, not the Viewport.** At 200x50 the placer had 46 columns beside the 44-column entry
  list (Night Alley needs 66). When the map fits the form's width but not beside the list, the body is now stacked: the
  placer above, as tall as the map, the entry list and its fields side by side below. A map too big for either (the
  warehouse, the park at 200x50) stays beside the list, through the window or the overview, as before.
- **`lint_object()`'s damage warning** also accepts `ranged`: a ranged object's damage is its shot (the pistol).
- **The legend's button** sits right after the glyph, so it stays visible in the narrow legend box; it reads "more…",
  "effects (N)" or "light".
- **Tiles in every tileset** means every tileset the editor holds, ascii included (ascii's copy draws the glyph `??`
  with its floor's colour until it is given a look). The tileset lint compares against the other tilesets but ascii,
  and lints ascii against none (it lacks every coloured tile on purpose).
- **The live drawing tileset** follows the in-memory record only while the schema accepts it; while it has an error
  (a bad colour being typed) the painter keeps drawing with the file.
- **One dialog class.** The new dialogs (`NewFighterScreen`, `NewCreatureScreen`, `NewObjectScreen`,
  `NewTileScreen`, `NewTilesetScreen`, `RenameScreen`) are thin subclasses of one `AskScreen` (rows of `Ask`, a
  `check(values)`), in `ui/editor_dialogs.py` with `Tick`, `CondRow` and `CondList`. The legend dialog is
  `ui/editor_legend.py`, the tileset form `ui/editor_tiles.py`.
- **A new creature** writes its `creature_type` even when it is `humanoid`, so the template says what it is.
- **A tileset's variants** are written as quoted strings in their field (`"· ", "  ", " ."`): a variant's spaces count,
  and a plain comma list can't keep them.

## Results

- **Tests:** `uv run pytest -n auto` green on Windows (2459 passed, 1 xfailed); `tests/stress.sh 5` over the TUI
  files green.
- **No AI decision changed:** no strength gate or rating rerun.
