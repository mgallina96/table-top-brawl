## Context

`src/fights/engine/paths.py` gives one folder per kind, all under one data root (`DATA`, from `FIGHTS_DATA` or the
project's `data/`). The modules copy those folders into their own constants at import (`resolve.COMMON_PATH`,
`MAPS_PATH`, `FIGHTERS_PATH`, `SCENARIOS_PATH`, ..., `tilesets.TILES_PATH`, `editor.FIGHTERS_PATH`), and the command
lines reassign them from their options (`--maps DIR`, `--common DIR`, ...).

Two shapes of data:

- **Pools**: `common/actions`, `common/objects`, `common/creatures`. Any number of files, each `{"<kind>": [...]}`;
  `resolve.load_entries()` merges them and refuses a repeated entry (action `id`, object `name` ignoring case,
  creature `id`). `resolve.library()` caches one `Library` per triple of folders.
- **One-file items**: sheets, maps, tilesets, scenarios, tournaments, campaigns, each a `<uuid4>.json` anywhere under
  its folder (subfolders allowed); `FN.find_by_name()` finds one by stem or `name`, `FN.find_moved()` finds a file
  again by its uuid stem when a stored path broke.

Links between files are strings: a scenario's `map` (`maps/<uuid>.json` or a stem) and presets' `sheet`
(`fighters/<uuid>.json`) resolve against `scenario_map_bases()` / `scenario_sheet_bases()` (the maps folder, `DATA`,
`ROOT`); saves (`fight.settings`, `tournament.json`, `campaign.json`) hold absolute sheet and map paths, rescued by
`find_moved()` under the fighters folder. The skill mirror copies `data/common/actions` and `objects`.

## Goals / Non-Goals

**Goals:**

- Several settings, each a library that can extend one parent: add, override, hide.
- Today's content split into `base` and `modern-city` with no file renamed and no save lost.
- Every program works in one active setting, chosen by option, environment or default.
- Tests keep their flat fixture root untouched.

**Non-Goals:**

- Worlds and chronicles (`world-and-chronicle`), rest and risk (`rest-and-risk`): they build on this.
- Several parents (`extends` is one setting or none). A diamond adds merge-order questions nothing needs yet.
- Field-level overrides (patching one field of an inherited action): an override replaces the whole entry or file.
- Editing `setting.json` in the editor beyond hiding on delete (name, parent and unhide are edited by hand).
- Remembering the last picked setting across runs (`FIGHTS_SETTING` does it for a shell).
- Splitting the common creatures by setting (the man, the woman, the siege mech stay in `base`; a setting hides what
  it doesn't want). That is a content decision for later.

## Decisions

**A setting is a folder; its id is the folder name.** `data/settings/<id>/setting.json` holds `name` (display),
optional `extends` (a parent id) and optional `hide` (a list), plus `_` notes. Folder names are readable and stable
(`base`, `modern-city`); uuid names buy nothing here, since nothing renames a setting and saves need a readable id.
Alternative considered: settings as `<uuid4>.json` files pointing at folders. Rejected: two things to keep in step.

**Layers, top first.** The chain `modern-city → base` gives, for each kind, an ordered list of folders
(`modern-city/maps`, `base/maps`). A new value `settings.Layers` (an ordered tuple of folders plus the hidden keys of
that kind, with `.own` the first folder: the write target) replaces each single-folder constant. Functions that took a
folder (`load_entries`, `data_files`, `find_by_name`, `files_named`, `find_moved`, `library`) accept a `Layers` as
well as a plain folder; a plain folder is a one-layer `Layers` with nothing hidden, which is what a per-folder option
(`--maps DIR`) gives, as today.

**Merge keys.** One-file items merge by file **stem** wherever they sit under the folder: a child file
`modern-city/maps/<uuid>.json` overrides `base/maps/<uuid>.json`, even in another subfolder. Pool entries merge by the
identity the loader already uses (action `id`, object `name` ignoring case, creature `id`): a child entry replaces the
parent's entry with that key, wherever the parent had it. Within one layer a repeat is still an error (two files of
the same setting defining `jab`). Alternative considered: overriding by path. Rejected: moving a file inside a setting
would silently un-override it.

**Hide.** Entries are `"<kind>/<key>"`, kinds `actions`, `objects`, `creatures` (key: the entry's id or object name)
and `fighters`, `maps`, `tiles`, `scenarios`, `tournaments`, `campaigns` (key: the file stem). A hide removes the
inherited item from the setting's merged view and so from every descendant's; a descendant can define the key again
itself. A hide never removes the setting's own item (the lint warns about such a hide).

**No explicit override marker, so no "override of a missing parent entry".** A child item whose key the parent lacks
is simply an addition. Marking overrides (`"overrides": true`) would let the lint catch a parent entry that went
away, but it doubles the bookkeeping for a case that only changes what a setting shows. The lint reports instead what
can actually break: an unknown `extends`, a cycle, a malformed or useless `hide`, and, as today, links and action ids
that don't resolve in the merged view (a scenario on a hidden map, a sheet using a hidden action).

**The active setting.** `--setting NAME` (id or `name`, ignoring case), else `FIGHTS_SETTING`, else `default` in
`data/settings.json`; with no `settings.json` and exactly one setting, that one; otherwise an error asking for
`--setting`. `settings.activate(setting)` reassigns the module constants the command lines already reassign
(`R.COMMON_PATH`, `R.MAPS_PATH`, ..., `tilesets.TILES_PATH`) to the setting's `Layers` and calls
`R.reload_library()`. Every program calls it once after parsing, before its per-folder options, so `--maps DIR` still
wins for its kind. The start menu calls it again when the player picks another setting.

**The flat root is one implicit setting.** A data root without `settings/` is the setting `default`: its own folders
are the root's `common/`, `fighters/`, ... and it has no parent. So `tests/fixtures/data/` and any old `FIGHTS_DATA`
folder work unchanged, and the dozens of tests that build paths from `paths.FIGHTERS` keep them. Inheritance is
tested on a small separate tree, `tests/fixtures/settings/` (`settings/base`, `settings/child`, a `settings.json`),
which tests point `paths` at through a fixture. Alternative considered: converting the fixtures into a settings tree.
Rejected: a large test churn for no extra coverage.

**Logs and exports stay shared at the data root.** `data/logs/` holds every setting's runs; each save records its
setting id (`fight.settings` `setting`, `tournament.json` and `campaign.json` `setting`). Resume reads it and
activates that setting (a `--setting` naming another one is refused: "this run belongs to modern-city"). One folder to
look in keeps the start menu's Resume and `--resume DIR` simple, and a save's setting is a fact about the save, not
about where it sits. A save without `setting` belongs to the default setting. A save naming a setting that no longer
exists is refused with its id.

**Links resolve through the layers.** A relative link (`maps/<uuid>.json`, `fighters/<uuid>.json`, a bare stem) is
tried against each layer's setting folder, top first, then the uuid search across the layers' folders; a hidden item
is never found. So an override wins for every scenario that links the file, in the child and in its descendants. An
absolute path in a save is used as is when the file exists (a save keeps what it played); when it doesn't (every save
from before the split), `find_moved()` looks for its uuid stem through the active setting's layers. Shipped files are
all uuid-named, so old saves of shipped content resume. A base file never links up into a child: base is linted on its
own, and such a link fails there.

**Mirror follows `base`.** The skill builds sheets on the common pool every setting shares, so its
`references/common_actions/` and `references/common_objects/` mirror `data/settings/base/common/actions/` and
`objects/`. The editor mirrors when it saves into `base`'s own folder; a save into another setting's common files
doesn't mirror. `test_shipped_data.py` compares the mirror with `base`.

**`test_shipped_data.py` runs per setting.** For every shipped setting: its merged library loads, its lint has no
error, and the smoke fights run on its maps with its fighters; the setting lint of the whole tree has no error.

**The editor.** `--setting` (default as above) and the header names the setting. Lists show the merged view; an
inherited record is dimmed with "from base". Saving an inherited one-file record writes a copy with the same file name
into the same relative subfolder of the active setting's own folder; saving an inherited pool entry writes it into
the setting's own pool file (`common/actions/actions.json`, created when missing). A new record goes into the own
folder, as now. Delete of an own record that overrides an inherited one removes the file (the inherited one shows
again); delete of an inherited record asks "Hide <name> in this setting?" and adds it to `hide`. The editor's other
roots (`--maps DIR`, ...) keep working as one-layer `Layers`.

**`fights-uuid-names`.** With `--data` holding `settings/`, it plans per setting folder; links stay within the
setting chain (a child's scenario may name a base map). Flat roots as today.

## Risks / Trade-offs

- [Module constants reassigned at runtime miss a copy somewhere] → `activate()` is the one place, listed against
  every constant in `paths.py`; a test activates a setting and checks each loader reads its layers.
- [The move breaks links in saves or files] → file names don't change and links are relative or uuid-found; a task
  resumes a pre-split save in a test (fixture save with absolute `.../data/fighters/<uuid>.json`).
- [Library cache keyed by folders confuses two settings sharing `base`] → `library()` keys by the full `Layers`
  (folders and hidden keys), not by a single folder.
- [A hidden action is still used by a sheet in the child] → the sheet's lint error ("unknown action") names it, as for
  any missing action; nothing new to build.
- [Editing `base` from a child by mistake] → the editor always writes to the active setting; editing base means
  `--setting base`.
- [The skill sees only `base`'s pool] → a setting's own common actions are invisible to the skill. Acceptable now;
  the skill targets the shared pool.

## Migration Plan

1. `git mv data/common data/tiles data/settings/base/`; `git mv data/fighters data/maps data/scenarios
   data/tournaments data/campaigns data/settings/modern-city/`; add the two `setting.json` and `data/settings.json`.
2. Point the skill mirror at `base`; fix the paths in CLAUDE.md, the skill's SKILL.md and the manual.
3. Old fight folders in `data/logs/` resume through `find_moved()` without rewriting; no migration script.

Rollback: move the folders back; saves written in between carry a `setting` key that older code may need to drop.
