## Context

The AI (`src/fights/engine/ai.py`) builds every legal move with `moves()`, values them, plays the best few out and
picks one (`choose()`, `suggest()`). Who it fights comes from the sides; how far it goes from the lethality, a
by-id override dict (`lethal`) passed alongside `sides` through the AI, over the sheet's `lethality`
(`lethality_of()`). The fight screen keeps that dict in `fight.settings`, edits it in the sides screen (`g`) and
takes it from `--lethality`; a scenario preset or wave entry's `lethality` fills it at setup.

Two existing pieces do most of what the non-fighting attitudes need:

- **Wanting to yield** (`want_to_yield()`): for three turns the fighter may only break free, back off or run for it,
  and `moves()` already offers it a `wait` that walks towards the exit.
- **Run for it** (`flee`): legal on or next to an exit with nobody in reach; the fighter leaves the fight.

Nothing remembers who attacked whom: the state has no record of it.

## Goals / Non-Goals

**Goals:**

- Five attitudes the AI plays: aggressive (today), defensive, passive, avoiding, follow.
- Set like lethality: sheet or template, scenario entry, sides screen, `--attitude`, saved with the fight.
- Aggressive is the default and plays exactly as today, so ratings, duels and the frozen snapshots don't move.

**Non-Goals:**

- A neutral side (a fighter nobody is hostile to). Sides stay as they are; the AI only turns to harmless foes last.
- Following a named leader (a scenario field `follows`): the nearest eligible ally is the leader. A later change can
  add a name.
- Attitudes that change by themselves during a fight (a passive bystander turning defensive when hit). The user
  changes it in the sides screen.
- Any change to what a human-played fighter may do: an attitude only shapes the AI's picks.

## Decisions

**Name: `attitude`.** "Stance" is taken by guarding and bracing (`STANCES`, the manual's Stances section). The
values live in `vocab.py` as `ATTITUDES = ("aggressive", "defensive", "passive", "avoiding", "follow")` with
`DEFAULT_ATTITUDE = "aggressive"`, next to `LETHALITY`.

**Carried like lethality, not in the state.** A by-id override dict `attitudes` sits next to `lethal`: saved in
`fight.settings` (`attitude`), filled by scenario setup, edited by the sides screen, passed into the AI where `lethal`
is. `attitude_of(c, attitudes)` reads override, then the sheet's `attitude`, then aggressive; an unknown value is
aggressive. *Alternative:* a `FightState` field like `sides`, changed by a log entry. Rejected: the rules never read
an attitude, and lethality, the closest thing, already lives in the settings; following it keeps one pattern.

**Filter in `moves()`, goals as intents.** Each attitude is a filter on the candidate moves plus, where it needs one,
an extra intent move (the `wait` that walks somewhere), so `choose()`, the playouts and the reasons work unchanged:

| Attitude | May use | Walks towards |
| --- | --- | --- |
| aggressive | everything | as today |
| defensive | everything, but a move that harms an enemy only against one in reach (striking or clinch) or in its `provoked_by`; no move that ends nearer an enemy unless that enemy is in `provoked_by` | its provokers; else stays |
| passive | only harmless moves (below) | away from the enemies within reach |
| avoiding | harmless moves, and `flee` | the nearest exit, away from the enemies |
| follow | harmless moves, and `flee` once its leader has left | a cell next to its leader |

A **harmful** move is one whose action targets an opponent who is an enemy with category strike, grapple, dirty or
improvised, or an area action whose area holds an enemy. `break_free`, `back_off`, `pull_off` on someone holding an
ally, `help`, `shake_awake` and every self action stay harmless. Passive has no `flee`: a bystander who freezes stays
until they want to yield. *Alternative:* a style weight (like `dodger`). Rejected: a weight leans, and a bystander
who throws a haymaker once in a while is the bug this change fixes.

**Passive yields when cornered.** When a hit lands on a passive fighter who is cornered or pinned, they want to yield
at once, with no nerve roll. From there the existing yield play takes over: back off, break free, walk to the exit,
run for it.

**Avoiding reuses the yield intent.** The "towards the exit" intent `moves()` builds for someone who wants to yield is
built for an avoiding fighter too. On a map with no exit, the intent is the safest cell.

**The leader of a follower.** The nearest fighter on the map on the follower's side whose attitude is aggressive or
defensive, ties broken by id. When the leader runs for it, the follower may run for it from the same exit; with no
leader on the map the follower plays as avoiding.

**`provoked_by`: a status key.** A list of fighter ids, in the order they first attacked. It is added to on every
rolled attack against the fighter: an opponent action, or an area action whose area held them. The attacker counts
whether the attack hit or missed, unless the attacker is a fixture (`R.fixed()`): a trap is never a grudge. It lives
in `fight.state` with the rest of the status, replays with the log, and is never cleared during a fight. It follows
the "new status key" recipe in `docs/dev/engine.md`.

**Harmless foes last.** `live_foes()` leaves out enemies whose attitude is passive, avoiding or follow while any other
live foe is on the map, so the AI's focus, its march and its "enemy within the horizon" skip bystanders until the
fight with the real enemies is over. Lethality still decides what happens after that.

**Playouts.** The AI already passes `lethal` into its rollouts; `attitudes` goes in beside it, so a rollout plays a
bystander as a bystander and the AI doesn't brace against a passive man's punch.

**Ratings and duels ignore attitudes.** `rating.duel()` passes no `attitudes`, so every fighter there is aggressive.
That matches how the rating already ignores styles.

## Risks / Trade-offs

- [Another dict threaded through many AI signatures] → It goes everywhere `lethal` goes. A default of `None` means
  aggressive everywhere, so untouched callers keep today's behaviour.
- [A defensive fighter caught between two enemies, one of whom never attacks] → It hits the one in reach anyway (in
  reach is enough); the rest wait for `provoked_by`.
- [A follower blocking a corridor in front of its leader] → The intent cell is next to the leader, preferring cells
  behind the leader (farther from the nearest enemy); a blocked follower still steps aside, through the usual safest
  cell intent.
- [Bystanders beaten up once the heroes are down] → This is intended: lethality and sides decide it, and the program
  only raises flags. A scenario author who wants otherwise puts the bystanders on the attackers' side.

## Migration Plan

None. A missing `attitude` is aggressive, so old sheets, scenarios and fight folders load and play as before. A
`fight.settings` without `attitude` reads as an empty override.

## Open Questions

- Should suggestions (`i`) for a human-played fighter respect that fighter's attitude? The plan is yes: the
  suggestion is "what the AI would do", and the AI would respect it. Revisit if it feels wrong in play.

## What changed in practice

- **The overrides travel in a `ContextVar`.** Rather than one more parameter through every function `lethal` reaches,
  the entry points (`suggest()`, `moves()`, `choose()`, `play_turn()`, `play_turn_scene()`) take `attitudes=` and set
  them with `ai.attitudes_in()`; `attitude_of()` reads them, so the playouts inherit them. Same behaviour, a fraction
  of the signatures.
- **Ratings**: `rating.duel()` runs inside `ai.all_aggressive()`, so a sheet or template `attitude` (the shipped man
  and woman are passive) doesn't reach a rating either, not only the fight's overrides.
- **The passive yield reads the sheet.** Wanting to yield is a rule (a compulsion, a narrator event), and the rules
  never see the fight's overrides, so `R.freezes()` reads the sheet's `attitude` only: a passive sheet or template
  cornered or pinned and hit wants to yield at once with no nerve die; a fighter made passive only in the sides
  screen or a scenario entry keeps the nerve check.
- **`provoked_by` skips the escapes.** `flee`, `back_off` and `break_free` are rolled against someone; getting away
  from someone is no grudge, so those three (`YIELD_COMPEL["actions"]`) don't add to it. It is absent from a fresh
  status (no `fresh_status()` key, no state version, no migration: absent reads as nobody), and the steps golden
  leaves it out of its dumps (`LATER_KEYS`), since it is not what the steps do.
- **Harmful** also counts a movement action that shoves, drags or gives the target a harmful condition (shove, trip,
  press), and the non-fighting attitudes are never offered a closing-in move (a dash or `close_in`) on an enemy, nor
  a march. Harmless foes last also drops an attack on a harmless foe while someone who fights back is in the scene or
  the march (otherwise the thug would still hit the bystander next to him on the way to the brawler).
- **Scenario setup**: `scenario_setup()` keeps its return value (many callers unpack it); `fight.scenario_attitudes()`
  reads the presets' attitudes from what it returns (presets first, in file order). Slots take no `attitude` (they are
  the player's fighters), presets and wave fighters do; the editor shows the field for those two only.
- **Settings**: `fight.settings` gets `attitude` only when a fight has an override; the sides screen keeps a fighter's
  own sheet attitude out of it.
- **Manual**: the fight command's flags live in `playing.md` (with `--lethality`), so `--attitude` and the sides
  screen's column are there; `command-line.md` is the `fights-resolve` page and `fight-screen.md` has no sides screen
  section, so neither changed.
