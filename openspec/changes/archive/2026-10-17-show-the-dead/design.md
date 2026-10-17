## Context

`resolve.bury(c, others)` (called from `cleanup()` for every `dead()` character) relates the dead to everyone as
`apart`, releases pins, clears holds and pops `current_status.position`. From then on the dead are invisible to the
grid: `on_grid()` is false, `occupied()`/`reachable()` skip them, `sync_ranges()` leaves their pairs alone, and
`mapview.map_text()` builds `at = {position: c}` from placed fighters only, so the body disappears from the map pane.
`tests/test_simulation.py` asserts after every turn that the dead have no cell. `fight.py` keeps the dead in
`self.chars` (they are saved, listed last in the status table, and `label_of()` already counts their names).

## Goals / Non-Goals

**Goals:**
- The map shows where each dead fighter fell, for the rest of the fight and after a resume.
- Zero change to the rules, the AI, ratings, simulations and `tests/frozen_ai.json`.

**Non-Goals:**
- Bodies as obstacles, cover, or things to pick up or search.
- Showing the fled (they left the room).
- Narration of the bodies (`add-grid-narration` may mention them later).
- A schema field for `died_at` (see Decisions).

## Decisions

1. **A separate `died_at` key, not keeping `position`.** Keeping `position` on the dead would make every grid reader
   (`occupied()`, `reachable()`, `enemies_adjacent()`, `flank_ally()`, `ai.exposure()`, `ai.neighbourhood()`, path
   caches, the simulation invariant, the CLI's "not placed" check, `misfits()`) need a `dead()` guard. A key nobody in
   the engine reads keeps the rules untouched by construction. `bury()` writes it only when the fighter still had a
   position (`if (p := st(c).get("position")) is not None: st(c)["died_at"] = list(p)`), before popping it; a second
   `bury()` finds no position and leaves it alone (idempotent, as today).
   - Alternative: a module-level registry in the fight screen. Rejected: lost on resume, invisible to the CLI.

2. **No schema change.** `schema.Status` is `extra="allow"` (fight-time keys like `knockdowns`, `submission_hold`), so
   a sheet with `died_at` loads and lints. `STATUS_FIELDS` is "the keys every status has" and must not include it.
   A shape check (like `position`'s `_position`) would be cheap but adds a data-validation delta for a key only the
   engine writes; left out, settled: no schema rule (user decision).

3. **Reset clears it for free.** Every reset copies `starting_status`, which never has `died_at` (a dead sheet's
   starting status was written before the fight). `cmd_reset`, `fight.py --reset`, the roster's join-with-reset and the
   editor's "Reset current status" need no code, only tests (CLI reset at least). The editor's `sheet_to_save()`
   re-reads `current_status` from disk, so it keeps a `died_at` mid-fight.

4. **Drawing order in `map_text()`.** Per cell: a living (placed) fighter, then the cursor's ghost, the empty
   destination `[]`, the empty away cell `<>`, then a dead fighter, then a ground object, then the feature/floor. The
   markers beat the body because the cell is free to walk on and the user must see where they are going. Bodies:
   `dead_at = {tuple(died_at): c}` built from `chars` in scene order, skipping cells not in `grid["cells"]` or whose
   cell blocks (a resume on a reshaped map file, or a hand-edited sheet); when two died on the same cell, the later
   one in `chars` wins (deterministic). Style `DEAD_STYLE` (`"dim strike #9e9e9e"`, grey whatever the side) plus the cell's background; never
   reversed or underlined (a dead fighter is never the actor, and `[AI]` doesn't matter any more). The label is
   `label_of(c["name"], names)` with `names` = every fighter in `chars`, which already includes the dead: a dead
   `Wolf` and a living `Wolf 2` stay `W1` and `W2`.
   - Grey, not the side color (user decision): a body is out of every side, and a grey struck label stays distinct
     from a downed fighter (their side color, dimmed) even where strikethrough isn't rendered. `side_color()` is not
     called for bodies, so the order in which sides get their colors is unchanged. Fighters on their own are grey
     too (`NO_SIDE_COLOR`), but bold, not dim.

5. **Legend.** `legend_text()` adds `Text.assemble(("Xx", DEAD_STYLE), " dead")` (`DEAD_STYLE = "dim strike
   #9e9e9e"`, a fixed grey sample) after the sides (the last item), when at least one body would be drawn on
   the map (same filter as `map_text()`, whole map, not just the window: the legend doesn't change while panning).
   The sides list keeps skipping the dead. The parallel change `fight-screen-two-columns` caps the in-pane legend at
   2 lines ending in "…" (the full legend is in the expanded map); the `dead` item, last, is subject to that cap and is
   the first to fall under the "…" on a crowded pane. Whichever change lands second rebases its legend code.

6. **Overview and off-screen counts ignore bodies.** The overview paints by priority (actor, fighter, feature, floor)
   in half blocks; a corpse would look like a dimmed living fighter there. `offscreen()` already skips the dead.

7. **Strikethrough isn't everywhere** (macOS Terminal.app ignores it): the grey color, the dimming and the legend
   entry carry the meaning. A downed fighter is dimmed in their side's color, so the two stay distinct without it.

8. **Map picker clears bodies.** `use_map()` already unplaces every fighter with a recorded cell; it also pops
   `died_at` from every fighter (the bodies were on another map). `drop_misfits()` (a resume or `--map`) leaves
   `died_at` alone: a body off the new map or on a wall is simply not drawn (decision 4).

9. **CLI `status`.** `band()` gains `"died_at": s.get("died_at")` next to `"position"`. `band()` also builds the
   outcome's `actor_state`/`target_state`; they gain the key (null while alive). The summary never reads it.

## Risks / Trade-offs

- [`band()` grows a key in every outcome JSON] → tests that compare a whole `actor_state` dict would fail; the
  implementer checks `tests/test_cli.py` / `test_resolve.py` and updates them. Alternative: add it in `cmd_status`
  only, if that churn is large.
- [A living fighter standing on a body hides it] → by design; it shows again when they step off.
- [Two bodies on one cell show only one] → rare (a fighter must step on a body, then die there); the later one wins.
- [Frozen AI picks] → the AI never reads `died_at`; `tests/test_frozen_ai.py` guards it.

## Open Questions

None. Resolved with the user: bodies are grey (`dim strike #9e9e9e`), not their side's color, with a matching legend
sample; `died_at` gets no schema rule (no data-validation delta).
