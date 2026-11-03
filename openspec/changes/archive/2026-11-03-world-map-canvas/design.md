## Context

The world form (`src/fights/ui/editor/worlds.py`, about 1080 lines, plus `world_groups.py`, `npcs.py`,
`world_arcs.py`) is a `VerticalScroll` of sections: the world's fields and roster, the Maps section (a map selector,
the map's fields, its entry rows `wdentry`, its group selector and group box), the Places section (a selector and the
place box), the Roads section (a selector, the road box, the end rows), then NPCs and arcs. Every cell and zone input
has a `pick` button that opens `MapPickScreen` (`mappick.py`), a modal `FittedMap` that shades and numbers the world's
entries, road ends and group homes on that map (`WorldForm.marks_on()`).

The scenario form already has the pattern this change wants: `ScenarioPlacer(FittedMap)` in `scenarios.py` draws the
scenario on its map, keys add and move entries, a list beside it selects, the selected entry's fields show under the
list, and the placer sits beside the list or above it when the map is too wide. `FittedMap` gives the viewport, the
cursor that stays put, the two-corner `anchor` and the mouse drag.

The world file's shape doesn't change and neither does the engine or the lint (`balance.world_lint()`).

## Goals / Non-Goals

**Goals:**

- The map shown is drawn with what lies on it, and a location is made in one gesture: mark a zone, pick a scenario.
- A place and its entry are seen and edited as one thing.
- Every existing field stays editable from the form (or the JSON tab, as today for dialogues).

**Non-Goals:**

- Editing the map file's cells from the world form (the map painter does that).
- Dragging an existing zone to move it (`z` re-marks it).
- A whole-world graph view of the tree of maps.
- NPCs and arcs on the placer (their sections stay as they are; an NPC's home is in a place, not on the overworld).
- Changing an entry's `to` from the details (made with `p`/`m`, or the JSON tab): the place or map it leads to is part
  of what the entry is.

## Decisions

**A new widget, `WorldPlacer(FittedMap)`, in `src/fights/ui/editor/world_placer.py`.** It mirrors `ScenarioPlacer`:
the owner (the world form) fills it (`grid`, `rows`, `marks`, `start`, `selected`) and answers its keys through
callbacks or messages; the placer knows nothing of the world file. Alternative: grow `PickMap` into the placer. Rejected:
the picker is a modal one-shot with a different key set, and the scenario placer is the closer sibling. The drawing of
numbered marks (`PickMap.numbers()`, `marked()`, `describe_cell()`) moves to a small shared helper both use, so a
picker and the placer number one map's things alike. `marks_on()` becomes the single list of a map's things for both:
each item carries its kind (`entry`, `road`, `group`) and index, not only a label, so a number on the map, a row of the
list and the details all point at the same thing.

**Selection is a `(kind, key)` value on the form**, `("entry", entry_id)`, `("road", road_id, end_index)`,
`("group", group_id)`, `("place", place_id)` or `("map", map_id)` for the unplaced. Ids, not list indices, so an edit
that reorders or removes a list can't leave the selection on the wrong thing (a stale selection becomes none). It
replaces `at_place`, `at_road` and the group form's index; `at_map` stays (the map shown).

**The details are one `ContentSwitcher` under the list** with a pane per kind (place entry, map entry, road, group,
unplaced place, unplaced map, none). The existing place box, road box and group box are moved into it nearly as they
are, with their widget ids, so their handlers (`on_input_changed`, `road_input`, `group_input`, `pick_scenario`,
`pick_group_scenario`) keep working; the entry's own three or four inputs go above the place or map pane. The entry
rows (`refresh_entries()`, `entid:i` names) and the Places/Roads selectors go away.

**Making a thing is a little state machine on the form**: `p`/`m`/`r`/`g` set `making = kind` and start the placer's
marking; the placer's "zone marked" callback then pushes the next screen (`StepScenarioPickScreen`,
`MapFilePickScreen`, a list of the other maps, then `MapPickScreen` twice for a road), and the last callback applies
one `edit()` that adds every record together, so undo of the editor's change history (where it exists) and the lint
see one change. Esc at any step clears `making`. Ids come from the existing `free_id()` over `self.ids()`, and the
snake_case from `docs.slug()` (already "Back Alley" → `back_alley`); its fallback `map` is fine for a name with no
letters.

**Delete unplaces, `remove place` removes.** An entry is the location's position; the place is what NPC homes, arcs
and dialogue effects name. Deleting the entry keeps the place (listed as unplaced, ready to be put somewhere else, the
way to move a place to another map); removing the place is a separate, explicit button. The same for a map below:
deleting its entry never deletes a subtree of maps. The lint already reports an unplaced place or map ("not reached"),
so the author can't forget one.

**Renames follow the reference** for the ids the placer shows together: a place id (its entry's `to`, NPC homes, arc
`places` and `start.enter`) and a map id (entries' `to`, `start.map`, road ends). Each keystroke renames old → new in
the same `edit()`. Dialogue effects (`reveal_place`) are left to the lint: they live in the JSON tab's dialogue.
Entry, road and group ids aren't referenced elsewhere in a world file.

**Layout as the scenario placer's**: placer and list side by side when the map's width plus the list fit the form,
else stacked; the same CSS approach and resize hook. The placer's height fits the map, capped so the details stay in
reach, with the overview (`v`) for big maps.

**Keys** (bound on the placer, so they don't collide with the form's inputs): `p` place, `m` map below, `r` road,
`g` group, `s` start, `z` re-mark / place the unplaced, Delete remove, `<` / `>` up / down the tree, `v` overview,
Enter or a click select (and mark corners while marking), Esc cancel. `HELP_GROUP = "World map"` so the help screen and
the manual's generated keys list them.

## Risks / Trade-offs

- [The world form tests drive the removed rows (`entid:0`, `#wd-place`, `#wd-road`)] → rewritten to drive the placer
  and details; the behaviour they check (fields saved, lint refused) is kept in the MODIFIED scenarios.
- [The middle panel is narrow for a 20-wide map plus a list] → stacked layout, as the scenario placer; overview for
  larger maps.
- [A place with no entry is now only reachable through the unplaced list] → the list is always shown when not empty,
  and `--open world:W/place` selects it there.
- [Renaming on each keystroke may rename into a colliding id mid-typing] → the rename maps only references equal to
  the old id; the lint flags the duplicate while it lasts, as it does today for any id.

## Migration Plan

None: no data change. The manual's editor and worlds pages and the new screenshot land with the code.

## What changed in practice

- **The details are display-toggled boxes, not a `ContentSwitcher`.** An entry into a place shows two boxes at once
  (the entry's fields and the place's), so `#wd-details` holds `#wd-keys`, `#wd-mapnote` (an unplaced map),
  `#wd-entrybox`, `#wd-placebox`, `#wd-roadbox` and `#wd-groupbox`, each shown or hidden by `refresh_details()`. The
  moved boxes kept their widget ids (`#wd-placebox`, `#wd-roadbox`, `#wd-groupbox`, `#wd-premove` is now the place's
  `remove place`).
- **The details sit under the placer and the list, full width**, not in the list's column: the place and road boxes
  have many inputs and a 40-wide column would cramp them. Side by side the list column holds the list and the
  unplaced list; stacked, everything is one column (`fit_body()`, the placer `min(h + 2, 24)` rows tall).
- **Nothing is selected** when a world opens or another map is shown (`show_map()`); the details then list the keys.
- **Delete on an entry selects what it led to**, now unplaced (the place or the map), so `z` puts it back at once and
  `remove place` is one press away. Delete on an unplaced place or map changes nothing and says which button removes
  it (`remove place`, or the Maps section's `remove`).
- **`>` on something that is not an entry into a map**: "a place has no map below" for an entry into a place, "select
  an entry into a map first" otherwise.
- **The road's near arrival** is the zone's first cell, row by row, that isn't `solid` on the map's grid (else its
  first cell). Its name is "<near map file's name> to <far map file's name>".
- **The picker's labels changed** with the shared `Mark` list: an entry is named by its name, as on the placer ("The
  Anchor → place anchor", was "bar_door → place anchor"), and group homes are numbered in the picker too.
- **Panel keys**: `M` (the Map panel) serves the world placer as well (`painter|placer|wd-placer`). The placer's `p`
  and `g` are also the People and Glyphs panel keys; those panels never show with the world form, so
  `test_panel_keys.py` lists them in `SHARED`, as the painter's `e` was.
- **Tests**: "A pack for the woods" runs on Ashford's `region` (the fixture world has no `county`); "A second way into
  the town refused" applies the JSON tab, as the scenario says. `GroupFields` lost `add_group()`, the group selector and
  its buttons (`g` and Delete replace them); its `group()` reads the form's selection.
- **Not changed, noticed**: opening Harbor County marks it unsaved, because the arcs section rewrites an arc's
  `campaign` from the campaign's name to its file stem on the first refresh (it predates this change).
