# Grid movement: the plan

Fighters stand on a square grid instead of only having a pairwise distance. A turn is **move, then act**. This note
is the map of the work: what was decided, how it splits into OpenSpec changes, and what comes after v1. Each
change carries its own design; this page only holds what spans all of them.

## Why

Range is a relation between pairs (`current_status.range`, `set_range()`), not a place. With two fighters that's
enough. With three or more it can't stay consistent (A clinched with B, B striking C, A apart from C), and it can't
answer "where is the bottle", "who is between me and the door", "can the wolves surround her". Scene tags (`wall`,
`open`, `tree`) are true for the whole room, never for a spot. The aim is the tactical side: positioning, flanking,
pinning someone against the bar, cutting off the door. The engine then turns movement back into words for the
narrator.

## Decisions (agreed 2026-10-15)

| Topic                 | Decision                                                                                       |
|-----------------------|------------------------------------------------------------------------------------------------|
| Space                 | Square grid, 1 m cells, small rooms (12×8, 10×10). Chebyshev distance (8 directions, diagonal = 1) |
| Source of truth       | `current_status.position` per fighter. Range is **derived**: clinch = a pair relation (adjacent), striking = distance 1, apart = distance ≥ 2 |
| Turn                  | Move (free, up to `speed`), then the action. Act-then-move is v2 (`add-act-then-move`)         |
| Speed                 | Optional `speed` on sheets/templates, else `2 + AGI // 3` (AGI 3–5 → 3, 6–8 → 4, 9–11 → 5)     |
| Movement cost         | Free up to speed. `dash` (2× speed, no attack) and `disengage` are actions that pay their cost |
| Zone of control       | Starting next to an enemy who can act: 1-cell step only. Entering a cell next to an enemy stops the move. No attacks of opportunity |
| Clinch / pin          | Clinched or pinned fighters don't move. New `drag` moves a clinched pair                       |
| Flanking              | v1: an ally of the attacker opposite them around the target gives +1 attack                    |
| Layout                | Per fight: a map file plus placing fighters on it (fight.settings, placement screen, CLI `place`) |
| No map given          | A default walled arena (`data/maps/arena.json`), so there is a single code path                     |
| Obstacles             | v1: blocking cells only (walls, bar, tables). Slow terrain, vaulting, cover, line of sight later |
| Narrator              | Movement told relative to people and named map features ("backs off toward the door"), no coordinates |
| Balance               | Rebuilt: speed formula, dash/disengage costs, roster rerated on the default arena              |
| AI                    | Moves offered as intents (a few good cells per action and target), not every reachable cell. Bigger rooms need `optimize-grid-ai` |

## The changes

```
 v1  ┌─ add-grid-movement ──────┐   map + positions + derived range + move-then-act + ZOC + speed
     │                          │   dash/disengage/push, closing moves, CLI --map/--to/place,
     │                          │   default arena, minimal movement sentence
     ├─ add-grid-fight-screen ──┤   map pane, placement screen, destination cursor/mouse, settings
     ├─ add-grid-features ──────┤   positional requires (near wall/tree/exit), objects on cells,
     │                          │   flee via exits, flanking, drag, charge, throw landing, shove into walls
     ├─ add-grid-ai ────────────┤   intent-based moves, positional value terms, lookahead with moves,
     │                          │   default arena for ratings, roster rebalance
     └─ add-grid-narration ─────┘   movement sentences: features, circling, flanking, being driven back
 v2     add-act-then-move           split the move budget around the action
 later  add-grid-terrain            slow cells, vaulting, cover, line of sight, reach weapons
        optimize-grid-ai            big fights (50×50, up to 50 fighters): advance and path distance, exact speed-ups,
                                    budget profiles, cheaper lookahead, strength gates
        add-grid-viewport           next after optimize-grid-ai: scrolling map window, minimap, off-screen markers,
                                    status table and placement for many fighters
```

Order: `add-grid-movement` first (everything builds on it). `add-grid-fight-screen` right after, since a grid
nobody can see isn't playable in the TUI (the CLI works from the first change). `add-grid-features` and
`add-grid-narration` can go in parallel after that. `add-grid-ai` last, because it has to know every positional
rule, and the rebalance only makes sense once the rules have stopped moving. Until `add-grid-ai` lands, the AI moves
only through movement actions (dash, disengage), which keeps it legal but weak positionally. The rating numbers in
that window are not meaningful.

## What stays

- `get_range(a, b)` keeps its signature and meaning, so the range-gated actions, `why_not`, `clinchers`, `not_in_reach`
  and the AI keep reading it.
- Movement draws no dice, so `ScriptedRNG`'s draw order is unchanged.
- One `act` is still one whole turn; the engine still never decides when a fight ends.
- The summary still has no digits and no "turn".
