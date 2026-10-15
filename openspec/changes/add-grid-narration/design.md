## Context

`summary()` builds the narrator's line from the outcome: the action's name with its narration or description,
severity words, `FLAG_TEXT`, filtered by `still_matters()`. `add-grid-movement` adds `ev["moved"]` and one sentence;
`add-grid-features` adds `push_blocked`, `against`, `driven_back`, `flanked_by`, `charged`, drags and landings. Maps
name their features in the legend ("the bar", "the door").

## Goals / Non-Goals

**Goals:**

- A narrator who never saw the map can tell where everyone is and how they moved.
- Plain sentences, no coordinates, no digits, no "turn"; the place's own vocabulary.

**Non-Goals:**

- Distances in metres or steps. Directions like "north" (the room has no compass for the narrator); use features and
  people instead.

## Decisions

### Where someone is: `where(c, chars, grid)`

The nearest named feature within 1 cell (`by the bar`), else within 3 cells (`near the door`), else `in the middle
of the room`. Floor and walls named "the wall" count only at distance 1 (`against the wall`). Ties: legend order.

### How someone moved: `describe_move(ev, actor, target, chars, grid)`

Picked in this order, first that applies:

| Situation (start → end)                                                  | Sentence                                    |
|--------------------------------------------------------------------------|---------------------------------------------|
| ends on or next to an exit, nobody in reach                              | "Marco makes for the door."                 |
| ends next to the target, started 2+ away, straight run                   | "Marco charges at Dario." (with `charged`)  |
| ends next to the target, started farther                                 | "Marco closes in on Dario."                 |
| next to the target before and after, angle around the target ≥ 90°       | "Marco circles around Dario."               |
| ends next to the target, opposite an ally (flanking)                     | "Marco steps in behind Dario."              |
| ends between the target and the exit                                     | "Marco cuts Dario off from the door."       |
| ends next to a ground object                                             | "Marco goes for the bottle."                |
| ends farther from the target                                             | "Marco backs off toward the bar." (feature in the direction of the move, if any) |
| otherwise                                                                | "Marco moves over by the tables." (`where()` of the end cell) |

Pushes: "drives Dario back" + " against the bar" when `against`. Drags: "hauls Dario toward the door". Throws: the
landing as "Dario lands by the tables". Flanking on the action sentence: "..., with Lucia at his back" (pronouns: the
summary uses names, so "at Dario's back").

### Positions line

`positions_prose(chars, grid)`: one clause per living fighter in turn order, `where()` plus who they're close to
("close to Dario", "locked up with Dario" for clinch, "pinned under Dario"). `resolve.py status --prose` prints it;
the TUI's `s` copies it before the summaries when the "with positions" toggle is on (`P`).

### Checking the words

The simulation's no-digits/no-"turn" check runs on the new sentences after removing names, action names and
descriptions, and feature names too; `test_data.py` checks shipped maps' feature names have no digits.

## Risks / Trade-offs

- [Too chatty] → one movement sentence per move at most; nothing when the actor didn't move.
- [Ambiguous features (two tables)] → the nearest one; a map can give distinct names ("the corner table").

## Open Questions

- Should the summary mention bystanders' positions when they matter (someone blocking the door)?
