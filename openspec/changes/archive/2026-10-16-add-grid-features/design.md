## Context

`requires.env_tag` checks the scene's tag set (`--env`, the TUI's scene tags). Today five common actions use it:
`flee` (open), `wall_slam` and `press` (wall), `throw_dirt` (blinding), `bark_rub` (tree). `add-grid-movement` gave
maps with legend tags (`wall`, `exit`, ...), positions, `push()` with `push_blocked`, closing actions and sides in the
engine. The ground pool (`R.POOL`) is a list of object dicts with no place.

## Goals / Non-Goals

**Goals:**

- Walls, doors and trees matter where they are.
- Objects are somewhere: walking to the bottle is part of the turn.
- Teamwork in space pays: flanking, dragging someone to the wall or out of the door.

**Non-Goals:**

- Line of sight, cover, slow terrain, vaulting, reach weapons (`add-grid-terrain`).
- The AI using any of this well (`add-grid-ai`); here it only stays legal.
- Rich narration of positions (`add-grid-narration`), beyond the flags and feature names in the outcome.

## Decisions

### Near a feature

`near(c, tag, grid)`: the character's own cell or one of its 8 neighbours has `tag` among its legend tags.
`requires.self_near` / `target_near` take a list of tags, all required (`["wall"]`). Checked in `why_not` from the
actor's cell after the move. Message: "defender isn't next to a wall", "not next to an exit".

`env_tag` keeps its meaning (a tag of the scene), and the scene's tags become `--env` ∪ the map's optional `tags`
(a dark club: `"tags": ["dim"]`). Alternative: read `env_tag: wall` positionally. Rejected: the same key would mean two
things, and `blinding` is truly scene-wide.

### Fleeing through an exit

`flee` becomes `requires: {not_in_reach: true, self_near: ["exit"]}`: run to the door (the free move), then get out
(the AGI roll). The default arena has a door, so flee stays possible in rated duels exactly when an exit is
reachable. The compulsion spec's "nowhere to run" refusal changes accordingly.

### Objects on cells

Pool entries gain `at: [x, y]` (runtime only, never in templates). `drop_held()` puts the object on the holder's cell;
a thrown object lands on the target's cell, hit or miss; a broken one is still destroyed. Pick-up needs `at` on the
actor's cell or adjacent (after the move); the TUI picker lists only those, the CLI `--object` for a new scene object
takes `at` too (default: the actor's cell). Objects never block movement. `objects.json` entries without `at` (older
files) get the free cell nearest the map's centre, in order. `THROW_RANGE = 6` caps `throw_object` (Chebyshev).
`range_mod` keys may be a range word or `far` (distance ≥ 6, checked before `apart`).

### Flanking

```
      F F F        attacker A attacks defender D;
      . D .        an ally of A who can act on any F cell (the cell opposite A around D, or
      . A .        its two neighbours) gives A +1 attack. One bonus at most.
```

Computed by direction: `opposite = D + (D − A)`, plus the two cells next to it on D's ring. Only opposed rolls
(not `auto`), only `target: opponent`. Reported `flanked_by: name` and in `beat`. `balance.roll_bonuses()` gains a
`flanked` input so `odds()` stays exact. Cheap: a constant number of cell lookups per attack.

### Drag

`drag: N` (int ≥ 1): needs clinch with the defender (the action's `range` says so), opposed as declared. On a hit
the actor moves up to N cells to `to` (free cells, no ZOC: they're carrying someone), and the defender ends on the
last cell the actor left, so they stay adjacent and clinched. Pins and holds survive the drag. Common `drag`: "drag",
STR vs STR|AGI, cost 2, `drag: 2`, open to both creature types (wolves drag prey). Not usable while pinned
(`allow_pinned` false). On a miss nobody moves.

### Charge

`charge: true` on a closing or clinch-setting action: if this turn's move went at least 2 cells in a straight line
(same direction every step) and ended next to the defender, the attack gets +1 and the damage +1 (`ev["charged"]`).
Since only the end cell is given, the engine checks whether a straight path of that length exists from the start
cell in one of the 8 directions and is free. `tackle`, `ram` and `lunge` get it.

### Pushed into a wall

When `push()` stops because the next cell blocks and is tagged `wall`, the defender gets `cornered` and the flag
`<name>:driven_back` with `ev["against"] = feature name` ("the bar"). Stopped by another fighter: just stops (domino
pushes stay an open question).

### Throw landing

`throw` (clinch → striking, defender prone) places the defender on a free cell adjacent to the thrower: `land=(x, y)`
when valid, else the first free cell clockwise starting behind the thrower (opposite the defender). No free cell →
they land where they stood. The CLI takes `--land X,Y`, the TUI reuses the away picker.

## Risks / Trade-offs

- [`flee` needing an exit makes it rarer] → that is the point; maps without exits can't be fled, like a scene without
  `open` today.
- [Flanking makes packs much stronger] → +1 only, no stacking; the rebalance in `add-grid-ai` reruns wolves.
- [Charge geometry from an end cell is ambiguous] → any free straight run of ≥ 2 to that cell counts; deterministic.
- [Old `objects.json` without positions] → placed on load; tests monkeypatch `R.POOL_PATH` as today.

## Open Questions

- Domino pushes into other fighters?
- Should a `table` feature allow `wall_slam`-like moves (slammed onto the table)? Easy data addition later:
  `target_near: [table]`.
