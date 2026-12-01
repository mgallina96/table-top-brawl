## Context

`_ScenarioEntry` in `schema.py` is the base of `ScenarioFighter` (a preset) and `WaveFighter`. Only a preset has `pack`.
`R.preset_status(c, entry)` turns a preset's `pack` (and a peaceful place's remembered `holding`) into the fighter's
starting status, on `fresh_status(c)`; `present/fight/setup.py` and `playout.py`'s setup use it.

Waves don't go through it. `FightLogic.bring_wave()` calls `self.join(sheet, reset=True, place=...)` or
`self.spawn_creature(...)`, and `playout.Playout.bring_wave()` joins with `R.fresh_status(c)`.

`R.expand_counts()` copies an entry once per clone, so a field on the entry reaches every clone. The lint runs on the
expanded record (`balance.lint_scenario()`), so a problem repeats per clone. `preset_pack_problems()` checks a preset's
pack through `pack_errors()`, and `_preset_source()` finds its sheet or creature.

The sheet editor's fields already do this job: `codec.py` has a `holding` kind (`holding_parts()`, `holding_options()`:
a choice of common objects, a personal object kept as an option of its own) and a `pack` kind (`pack_parts()`,
`pack_value()`: common objects by name, comma separated, personal ones kept by name), the latter also used for `worn`.

## Goals / Non-Goals

**Goals:** an author sets what a preset or a wave fighter holds, carries and wears, in the file and in the form; clones
share it; the fight, the simulated fights and the lint agree.

**Non-Goals:** per-clone differences within one `count` entry; changing a creature template from the scenario form;
slots (players bring their own); editing a personal object's fields from the scenario form; changing "Attack on the
Dragon"; a way to say "carries nothing" from the form (a file's `"pack": []` already says it).

## Decisions

### Three fields on the shared base, each independent

`holding`, `pack` and `worn` go on `_ScenarioEntry`, so a preset and a wave fighter both have them; `pack` moves there
from `ScenarioFighter` with its validator. `holding` is an object record (no `at`) and `worn` a list validated as `_pack`
is. A field left out keeps that part of the default, so an author can arm the women and leave their pockets alone.

A `holding: null` in a file is refused: its absence is what "their own" means, and a null would look like "empty
hands". A peaceful place's remembered `holding`, which may be None, is put on the entry after validation
(`peace.setup()`), so it isn't affected.

### One function, both wave paths

`R.preset_status()` learns `worn` (and keeps `pack`, `holding`, `asleep`), and is the one place a loadout becomes a
status. It returns None when the entry has nothing to apply, so an entry without a loadout takes the same path as
today. Both `bring_wave()`s pass its result along: `FightLogic.join()` and `spawn_creature()` gain an optional status,
and `Playout.bring_wave()` uses it in the place of `R.fresh_status(c)` when it isn't None. A sheet that has already
joined still doesn't come in twice. The status is recorded by `Session.join()`'s log as any joiner's is, so a replay and
a resume need nothing new.

### The lint checks what the fighter would really carry

The load limit is over the pack and what is worn together, so the check uses the entry's field or, where it has none,
the sheet's or creature's own (`pack_errors()`, `worn_errors()`, on a `starting_status` built that way). A wave
fighter's source is found as a preset's is. `lint_scenario()` reports each identical message once, since the lint runs
on the expanded record and six clones would otherwise say the same thing six times. A wave fighter's pack gets no "not
for sale" warning: the warning is about a preset you can trade with.

### The form reuses the sheet editor's kinds

Three lines under `count`, shown for a preset or a wave fighter (not a slot or an object): a `holding` choice whose
blank means "their own", and `pack` and `worn` text fields whose empty means the same. They go through `codec.py`'s
`to_parts`/`from_parts`, not new parsing. A name that isn't an object yet isn't written, as in the sheet form. A
personal object already in the file is kept by name (`holding`: its own option), so opening and saving doesn't lose it.

## Risks / Trade-offs

- [The form can't say "carries nothing"] → empty means default, which is what an author wants nearly always; a file can
  still say `"pack": []`.
- [Three more lines in an already long form] → shown only for presets and wave fighters.
- [A sheet's own loadout is replaced only for that scenario] → that is the point, and "A preset's pack" already works
  so.

## Migration Plan

None: the fields are optional and existing files are unchanged.

## Open Questions

(none)

## What changed in practice

- `FightLogic.join()` and `spawn_creature()` take the wave's `entry`, not a ready status: they are the ones that load or
  spawn the sheet, so the status can only be made from the sheet inside them. `R.preset_status()` is still the one place
  a loadout becomes a status.
