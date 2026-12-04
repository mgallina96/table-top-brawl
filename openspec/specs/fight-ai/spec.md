# fight-ai Specification

## Purpose

The fight AI (`ai.py`) scores every legal move for a fighter in HP-like terms and picks or suggests one. The same
scoring plays both sides of the strength-rating duels (heuristic only) and powers the fight screen's suggestion,
which also plays the best few moves out on copies of the scene. It never acts on its own.
## Requirements
### Requirement: Sides decide allies and enemies

The system SHALL decide a fighter's side from, in order: the fight's override by fighter id, the sheet's `side`, a
shared `pack:<creature id>` for spawned creatures of one template, and otherwise no side (on their own). Two
fighters SHALL be allies only when they share a non-empty side; a fighter is always allied with itself. Every other
per-fighter map the AI keeps (lethality overrides, the anti-loop history, the recent moves, the stall clock, its
caches) SHALL be keyed by id; ties between fighters SHALL still be broken by name, so no decision depends on ids.

#### Scenario: Override beats the sheet

- **WHEN** a sheet says `side: "bar"` and the fight's overrides map that fighter's id to `"cops"`
- **THEN** the fighter's side is `"cops"`

#### Scenario: Creatures of one template stick together

- **WHEN** two wolves spawned from the `wolf` template have no `side`
- **THEN** both are on side `pack:wolf` and are allies

#### Scenario: No side means everyone is an enemy

- **WHEN** three fighters have no side, no override and no template
- **THEN** each treats the other two as enemies

#### Scenario: Ids don't move a decision

- **WHEN** the same seeded scene is suggested once with sheets whose stems equal their names and once with
  uuid-named copies of them
- **THEN** the ranked moves and their scores are identical

### Requirement: Lethality limits how far an enemy is taken

The system SHALL read a fighter's lethality from the fight's override, else the sheet's `lethality`, else `down`
(an unknown value falls back to `down`). An enemy SHALL count as done at that level: `unconscious` when they can't
act, `down` when their HP is 0 or less, `dead` when they are dead. A harmful move on a done enemy SHALL cost a large
penalty (50) so the AI turns elsewhere.

#### Scenario: Default stops at down

- **WHEN** an attacker with no lethality setting considers stomping an enemy who is already down
- **THEN** the move gets the "already down (lethality down)" penalty and is ranked below moves on others

#### Scenario: Dead keeps going

- **WHEN** the attacker's lethality is `dead` and the enemy is down but not dead
- **THEN** harming the downed enemy gets no penalty

#### Scenario: Finishing respects the goal

- **WHEN** an expected hit would bring an enemy to the lethality's goal HP (0, or below -max/2 for `dead`)
- **THEN** the move gets a "can finish them" bonus

### Requirement: Moves are scored by what they do to the target, signed by side

The system SHALL estimate a move's effect on its target from the rules' expectation of it (damage with exact hit and
crit odds from the current state, conditions weighted by `HARM`, disarm, a hold, a compulsion; healing, waking and
helpful conditions count negative, each as the change it makes to the target's trouble or as its strategy override)
and add it for an enemy and subtract it for an ally. The actor's own costs and gains (stamina, conditions on a miss,
self conditions, self damage, escaping a pin, range changes) SHALL count whoever the target is. The score SHALL come
with labelled parts that add up to it. The AI SHALL NOT offer an attack on an ally (an action of category strike,
grapple, dirty or improvised, or a movement that shoves, drags or gives a harmful condition), whatever the stall or
the position would add; help (recovery actions, a helpful condition), getting away (`break_free`, `back_off`,
`flee`) and closing in stay on offer. The rules still let a player do it.

#### Scenario: Never attacks an ally

- **WHEN** a fighter has an ally and an enemy within reach
- **THEN** no strike on the ally ranks above a strike on the enemy, and the parts of every suggestion add up to its
  score

#### Scenario: No attack on a packmate in a stall

- **WHEN** two copies of one creature template stand side by side, their enemy is out of reach and the fight has
  stalled
- **THEN** no move the AI ranks for one of them attacks the other (no grab, no strike), and `help` on the packmate is
  still offered when she is down

#### Scenario: Helps a downed ally up

- **WHEN** an ally is down and `help` can heal them back above 0 HP
- **THEN** `help` on the ally scores positively

#### Scenario: Unknown condition gets a weight

- **WHEN** a condition is not in `HARM`
- **THEN** its weight is derived from its attack and defense modifiers

### Requirement: Submission hits are worth a share of the payoff

The system SHALL value a submission hit as its share of the payoff (8 for the lock, plus 10 when the hold can
choke them out) over the hits still needed to reach the end (the pass-out point, else the lock). Progress made
by someone else SHALL not count.

#### Scenario: First squeeze of a choke

- **WHEN** a choke (lock at 2, pass out at 3) has no progress yet on a pinned enemy
- **THEN** the hit is worth 18/3 = 6 times the hit chance, enough to rank above a jab

### Requirement: Picking up an object is worth what it adds to bare hands

The system SHALL value a pick-up by the average hit with the object (thrown, if throwing is the actor's only use for
it) minus bare hands (2), at least 0.5 and at most 12, times 1.5 for a ranged object the actor can shoot, and 0 when
none of the actor's actions can use it. A pick-up with nothing to pick up, or while holding something, SHALL be
penalised.

#### Scenario: Best object they can lift

- **WHEN** a small stone and a big stone (STR 5 to lift) lie on the ground
- **THEN** a STR 6 fighter's best pick-up is the big stone, and a STR 3 fighter's is the small stone

#### Scenario: A gun beats a stone

- **WHEN** a pistol and a small stone are on the ground for a humanoid with `shoot`
- **THEN** the pistol is worth more than the stone; to a beast both are worth nothing

### Requirement: Compulsions are worth the turns they add times what obeying costs

The system SHALL value a compulsion as the expected obeyed turns it adds (the first turn always obeyed, then a
resist check after each turn but the last; minus what is left of a compulsion already running, since a new one
replaces it) times what obeying costs the defender: their best free move against their best obedient move, or the
whole turn when nothing obeys and the fallback is `skip`. The defender's moves SHALL be scored with a flat
compulsion rate to avoid recursion.

#### Scenario: Compelling the compelled is worth little

- **WHEN** an enemy is already under a fresh 3-turn `fear`
- **THEN** using `fear` on them again is worth less than a third of using it on them fresh

### Requirement: A "choose" compulsion is tried on everyone it may name

The system SHALL offer a `choose` compulsion once per living character it may name (the actor first) and add, per
obeyed turn, +1 when the named character is an enemy of the actor, 0 for the actor, -1.5 for an ally. When the
playout can't tell the options apart, the heuristic SHALL decide.

#### Scenario: Turning an enemy on their own ally

- **WHEN** the actor can compel C to strike, and C's ally D and the actor are both possible names
- **THEN** the top-ranked option names D

### Requirement: Buffs on allies depend on whether the ally can use them

The system SHALL scale a helpful condition given to an ally by 0.2 when the ally can't act, 1.5 when an enemy is
within the ally's reach, and 1 otherwise.

#### Scenario: Buffing an ally who is out

- **WHEN** the actor could bolster an unconscious ally or one clinched with an enemy
- **THEN** bolstering the clinched ally scores higher

### Requirement: Someone held down struggles while stamina lasts

The system SHALL treat stamina above half the maximum as spare for a fighter who is pinned or in a submission hold:
a move's stamina cost SHALL not count against them when they would still have half their stamina after paying. An
escape attempt (a move removing `pinned`) from a submission hold SHALL add its hit chance times what the hold would
cost them from then on (three turns of its end-of-turn damage, stamina and conditions, plus 10 when the holder's
move can choke them out), as a part about later turns.

#### Scenario: A 1% escape beats waiting

- **WHEN** a fighter in a bear hug has 15 of 17 stamina and break free has about a 1% chance
- **THEN** the suggestion is break free

#### Scenario: Low stamina waits

- **WHEN** the same fighter has 4 stamina
- **THEN** the suggestion is to wait

### Requirement: Several enemies bring focus and rescue

The system SHALL, when the actor has two or more living enemies, add a bonus for harming the more hurt enemy (share
of HP lost), and SHALL add a large bonus (8 times the hit chance) for an interrupt that pulls a holder off an ally.

#### Scenario: Pull the holder off a pinned ally

- **WHEN** an enemy pins the actor's ally and `pull_off` is legal
- **THEN** `pull_off` on the holder is the suggestion

### Requirement: Legal moves are listed per action, target, object and named character

The system SHALL list legal (destination, action, target, object, named character) moves for the actor using the
engine's legality check: self actions once per destination, a pick-up once per kind of object within reach of a
destination (by name), opponent actions once per living target other than the actor and destination, the targets being
the actor's neighbourhood in the `FIGHT` profile. For each
action and target it SHALL keep at most 3 destinations from which the action is legal, the best by a positional score
(flanking, fewest other enemies adjacent, a wall next to the target for wall moves, a straight run-up for charges,
fewest steps), and it SHALL add pure movement moves: stay, advance towards the nearest enemy, the safest cell, toward
the nearest exit, toward the best object, next to an ally who is held. The checks that do not depend on the actor's
cell SHALL be made once per action and those that do once per cell, giving the same answers as the single check. A
free mode SHALL ignore any compulsion the actor is under.

#### Scenario: One pick-up per kind

- **WHEN** two small stones and a brick lie within reach
- **THEN** the pick-up is offered twice: one small stone and the brick

#### Scenario: Every suggestion is legal

- **WHEN** suggestions are listed for any scene
- **THEN** the engine's legality check accepts each one as given, destination included

#### Scenario: Walk up and punch

- **WHEN** the only opponent stands 3 cells away and the actor has speed 4
- **THEN** jab is offered from cells next to the opponent

#### Scenario: The split check agrees

- **WHEN** every action is checked for every cell by the split check and by the single check, on random scenes
- **THEN** the answers are the same

### Requirement: Suggestions play the best moves out

The system SHALL rank every legal move by the heuristic, then play the profile's `top` best moves `runs` times each (both profiles: the
3 best, 10 runs; `SIM_TOP` 5 and `SIM_RUNS` 100 when the profile leaves them unset) through the
engine on the scene's state as the actor sees it (a state value, which resolving never changes), run i using the
same seed for every move, and score each by the average change of an evaluation of the scene. In every profile a move SHALL stop
being played once, after at least `RACE_RUNS` (20) runs, it is apart from the best by more than the noise the ranking
already uses; with both profiles at 10 runs no move reaches that point today, so every played-out move gets all its runs.
The evaluation SHALL count the potentials of the fighters within the actor's neighbourhood, cached by the
neighbourhood's state. The played-out moves SHALL come first, ordered by that score plus their later-turn parts,
followed by the rest by heuristic. The given state SHALL be unchanged.

#### Scenario: Played out first

- **WHEN** suggestions are listed with the `DUEL` profile
- **THEN** the first three are marked `simulated` and keep their heuristic score aside; the rest keep heuristic order

#### Scenario: Lookahead leaves the scene alone

- **WHEN** suggestions are computed with an object on the ground
- **THEN** both fighters' sheets and the given state (statuses, ground, traps) are exactly as before

#### Scenario: Repeatable suggestions

- **WHEN** the same scene is asked twice
- **THEN** the ranking and scores are identical

#### Scenario: A clearly worse move stops early

- **WHEN** a profile plays more than 20 runs and a move trails the best by far more than the noise after 20, in a
  two-fighter scene or a crowd
- **THEN** it is not played further, and the best moves keep all their runs

#### Scenario: No early stop at 10 runs

- **WHEN** suggestions are listed with the `DUEL` or `FIGHT` profile (10 runs)
- **THEN** every played-out move is played all 10 runs

### Requirement: The evaluation counts trouble on both sides

The system SHALL evaluate a scene from the actor's side as the enemies' trouble minus the trouble of the actor and
their allies, where trouble is HP lost, the `HARM` of their conditions (bleeding, burning and poison per stack), 6 for being pinned, 8
for being caught in a hold, 5 per point of submission progress against them, minus stamina (spare stamina not
counted when held) and a held weapon's worth. An enemy the actor is done with SHALL count as just done, however much
more they took, and a kill beyond the actor's lethality SHALL cost the large penalty. A move after which the actor
fled SHALL score -20. The evaluation SHALL also add the position term: `POSITION_WEIGHT` times the potential of the
actor's side minus the potential of their enemies, where a fighter's potential is zero if they can't act, else the
best value (a shallow value, as for compulsions) of their moves with one free move (from up to `POTENTIAL_CELLS`, 2,
candidate cells; no dash and no pure moves) that target an opponent and don't set the range, or zero if they have
none. The evaluation SHALL be computed with the scene's
tags, since the legal moves depend on them.

#### Scenario: Choke beats a jab when played out

- **WHEN** the actor pins an enemy and has both a choke and a jab available
- **THEN** the choke ranks above the jab

#### Scenario: Closing in is worth it for the stronger fighter

- **WHEN** a fighter who hits hard at striking range (the stronger there) and one who hits weakly are apart
- **THEN** the stronger one's suggestions rank closing in above taunting and covering up, and the weaker one's do not

#### Scenario: Position doesn't change duels

- **WHEN** `choose()` picks for a duel
- **THEN** the pick and every rating are what they were before the position term existed

#### Scenario: A fighter who can't act has no potential

- **WHEN** an enemy is unconscious or down
- **THEN** they add nothing to the position term

### Requirement: Close playouts are ties the heuristic breaks

The system SHALL treat played-out moves whose run-by-run difference from the best is within two standard errors as
tied with it; tied moves SHALL be ordered by heuristic ahead of the rest and marked `tied`.

#### Scenario: Different dice draws are not a win

- **WHEN** break free and waiting differ by less than their noise in the playout
- **THEN** the heuristic order decides between them and the runner-up is marked `tied`

### Requirement: Suggestions explain themselves

The system SHALL turn a suggestion into one line: the action, the target, the named character if any, the score, and
the biggest parts; played-out ones say "played out" (and "too close to call" when tied) with the heuristic score.

#### Scenario: Explaining the pick

- **WHEN** the best suggestion is explained
- **THEN** the line starts with the action's name and lists its largest parts in parentheses

### Requirement: Position is part of a move's worth

A move's value SHALL subtract the exposure of its destination (enemies who can act and could reach a cell next to it
on their next move, weighted by their threat: their hardest opening blow's mean damage times 0.6; one who must move
to get there counts half, unless already next to the actor), SHALL count the flanking bonus through the exact odds, and SHALL
compute potentials from the destination with one free move. Movement toward an object or an exit SHALL be worth its
use next turn, marked `LATER`.

#### Scenario: Don't stand between two wolves

- **WHEN** jab is legal on Wolf from a cell next to both wolves and from a cell next to one of them
- **THEN** the cell next to one wolf scores higher

#### Scenario: Flank

- **WHEN** an ally stands next to the target and the actor can reach the opposite cell or a side cell
- **THEN** the opposite cell scores higher for an opposed attack

### Requirement: A spent fighter rests

What a move makes possible next turn SHALL count only the blows the actor can pay for then (`ready_threat()`: their
opening actions costing no more than their stamina now, less the move's cost, plus the turn start's 1 unless winded):
the worth of closing in with a dash and of advancing on an enemy SHALL use it, so a fighter too spent for their blows
gains little by walking up. Catching breath when low SHALL be worth at least `LOW_BREATH` (5), and `NEXT_TURN` (0.8)
times what it raises that next-turn threat by when that is more, so a spent fighter rests rather than walks about.

#### Scenario: The threat they can pay for

- **WHEN** a fighter whose hardest blow costs 6 has 1 stamina
- **THEN** their `ready_threat()` is below their `threat()`, equal to it with 10 more stamina to come, and equal to it
  at full stamina

#### Scenario: Closing in spent

- **WHEN** that fighter stands 7 cells from an enemy, once on 1 stamina and once on 20
- **THEN** their best "closer for the next turn" part on 1 stamina is smaller than on 20

#### Scenario: Resting to strike again

- **WHEN** that fighter on 1 stamina stands 7 cells from an enemy
- **THEN** catching breath (6 back) is worth more than `LOW_BREATH`, a 1-stamina breath that unlocks nothing is worth
  `LOW_BREATH`, and their best suggestion (no playouts) is to catch their breath

### Requirement: Fighters far from everyone advance

The system SHALL offer, for an actor who can move, a pure movement move towards the nearest enemy (by path steps):
the reachable cell with the fewest path steps to that enemy, ties broken towards the straight line, then fewest steps.
While no blow is possible this turn, that move SHALL score above waiting where the actor stands, so a fighter with no
enemy in reach approaches instead of guarding, resting or taunting. That SHALL hold after the march's own risk: its
advancing part plus its exposure to the other enemies and its terrain SHALL net at least `ADVANCE_FLOOR` (1.0), even
when the march walks towards a pack. A dash and a disengage SHALL choose their destination the same way (path steps,
then the straight line), not by lowest row.

#### Scenario: Far apart on an open map

- **WHEN** two enemy fighters stand 45 cells apart on an open 50×50 map and nothing else is in the scene
- **THEN** each one's best suggestion moves them towards the other, and they are within reach of each other in at most
  12 turns

#### Scenario: Dash along the line

- **WHEN** A at 2,25 dashes towards B at 47,25 on an open map
- **THEN** the destination is on row 25

#### Scenario: Walking towards a pack

- **WHEN** a wolf at full stamina stands 6 path steps from the nearest of six people, with the others behind them, and
  no blow is possible this turn
- **THEN** its march scores at least 1.0 net of exposure, and above `catch_breath`, `cover up` and waiting

#### Scenario: No standoff between packs

- **WHEN** six people and twenty wolves play 14 rounds on the big open map, for each seed from 1 to 8
- **THEN** at most 10% of the turns are idle (wait, catch breath, guard or brace, with no move and no one hurt), and
  blows land

### Requirement: Goals are measured in path steps

The system SHALL measure progress towards an exit, an object, a holder of an ally and an enemy to approach in path
steps (the engine's distance field, cells and corners as movement allows), not in straight-line distance, so a goal
behind an obstacle is approached through the gap. Reach, range, adjacency and zones of control SHALL stay geometric.

#### Scenario: Round the wall

- **WHEN** a wall crosses the whole map except a gap 37 rows away, and two enemies stand 10 cells apart on opposite
  sides
- **THEN** each approaches along the path to the gap and they meet within 40 turns

#### Scenario: The exit is behind a wall

- **WHEN** an actor who wants to yield has the exit 20 cells away with a wall between them in a straight line
- **THEN** the move towards the exit follows the path round the wall

### Requirement: Budget profiles

The system SHALL take a budget profile for suggestions. The `DUEL` profile (ratings, duels, and scenes with at most 6
fighters within the actor's horizon) SHALL use no pruning. The `FIGHT` profile, in a scene with more than 6 fighters within the horizon (`2 × (speed + 1)`
cells of the actor, plus a throw's reach, `R.THROW_RANGE`), SHALL consider as targets only the actor's neighbourhood:
the 5 nearest enemies (by path steps, ties by threat), the 2 nearest allies, the 3 nearest allies who need help (down,
held down or compelled), the 2 most hurt allies, the 2 enemies with the lowest share of their HP, whoever holds an
ally down, whoever holds, is held by or is clinched with any of those, and whoever the actor is compelled to go
after; and SHALL score, play out and evaluate that
neighbourhood only. An actor with no enemy within the horizon SHALL take the advance move without moves
enumeration or lookahead. A fixed actor (`fixed: true`) never moves, so it SHALL have no horizon: every fighter on the
map is within it. A moving actor who can hurt from afar (a ranged weapon in hand, or a usable own action that does
damage from apart, not a closing move or a throw) SHALL count every enemy in their sight as within the horizon, and
an own area action SHALL reach its aim range plus its size: they are shot at from where the actor stands, not
marched on, and while none of their enemies is within the walking horizon their moves SHALL be ranked without a lookahead (as a march has none); an enemy out of sight stays beyond. When the neighbourhood leaves no move (a fixture's shots at its own side counting as none), the
suggestion SHALL look at everyone.

#### Scenario: Small scenes are unchanged

- **WHEN** a suggestion is asked for a scene of 6 fighters in the `FIGHT` profile
- **THEN** it is identical to the `DUEL` profile's, move for move and score for score

#### Scenario: A crowd

- **WHEN** an actor has 24 fighters within the horizon
- **THEN** the moves list targets only the neighbourhood, and the cost of the suggestion no longer grows with the
  number of fighters beyond it

#### Scenario: A far fighter marches

- **WHEN** the nearest enemy is 30 cells away
- **THEN** the suggestion is the advance move, computed without a lookahead

#### Scenario: A turret shoots past the horizon

- **WHEN** a crossbow turret, with an allied turret near it, sees its only enemy 34 cells away in the `FIGHT` profile
- **THEN** the suggestion is a bolt at that enemy

#### Scenario: A far shooter shoots what it sees

- **WHEN** an actor with an own action that does damage from apart sees its only enemy 45 cells away in the `FIGHT`
  profile
- **THEN** a shot at that enemy is among the moves; with a wall between them, the actor marches instead

#### Scenario: The holder of an ally stays a candidate

- **WHEN** a sixth-nearest enemy holds an ally down
- **THEN** that enemy is among the targets

### Requirement: Speed does not cost strength

The system SHALL keep the `FIGHT` profile not measurably weaker than the unpruned `DUEL` one: in at least 150 mirror
fights (6 a side, sides swapped, 20×20, draws adjudicated by remaining HP) the 95% interval of the `FIGHT` win share
SHALL reach 50% or above. Decision agreement and regret against `DUEL` SHALL be reported by the quality run as
information, not required. A suggestion that exceeds the work budget SHALL tighten the lossy limits before it reduces
playouts, and SHALL say so in its explanation (`budget cut`).

#### Scenario: Non-inferiority

- **WHEN** at least 150 mirror fights are played, `FIGHT` against `DUEL`
- **THEN** the 95% interval of the `FIGHT` win share reaches 50% or above

#### Scenario: Agreement is reported

- **WHEN** the quality run compares the profiles on the corpus
- **THEN** it prints top-1 agreement and regret, and passes or fails on self-play only

#### Scenario: A cut is visible

- **WHEN** a suggestion's estimated cost exceeds the work budget
- **THEN** its explanation contains `budget cut` and the same scene gives the same suggestion on every run

### Requirement: Duel choice is the best move

The system SHALL, in `choose()`, return the best-valued option (ties by the order of the options), without any random
pick and without playouts.

#### Scenario: Repeatable duels

- **WHEN** the same duel is played twice with the same seed
- **THEN** the same moves are chosen

#### Scenario: No second-best

- **WHEN** `choose()` is called with options whose best is jab, for any rng state
- **THEN** it returns jab

### Requirement: Repeat avoidance is part of the AI

The system SHALL provide the repeat avoidance as `ai.Repeats`: a history of (fighter, action, situation) counts, the
situation's fingerprint (the names, HP, cells, condition names and the grapples among the fighter and their
neighbourhood, ignoring timers, `guarding` and `bracing`), and a re-ranking that subtracts `0.5 * n * (n + 1) / 2`
from each played-out move already played `n` times in that situation by that fighter, keeping `tied` moves at the
best's score. The fight screen SHALL use one per fight; rating duels SHALL NOT use it.

#### Scenario: Three plays

- **WHEN** a fighter has played cover up three times in one situation in the fight screen
- **THEN** cover up loses 3.0 in that fighter's ranking

#### Scenario: A new grip is a new situation

- **WHEN** a fighter has covered up twice at striking distance and the opponent then grabs them, with nobody moving
- **THEN** the next cover up counts in a new situation, with no repeats

### Requirement: AI changes are tracked by a frozen reference

The system SHALL keep the AI's picks on a fixed set of scenes in syrupy snapshots of `tests/test_frozen_ai.py` (under
`tests/__snapshots__/`), which that test compares against on every test run, so that no change to the AI's decisions goes unnoticed. A change that alters them
on purpose SHALL refreeze the reference with one command (`uv run pytest tests/test_frozen_ai.py --snapshot-update`), with no justification
required and no roster rerating. Mirror self-play (`tests/bench_quality.py --what versus`) and the timing benchmarks
(`tests/bench_grid.py --check`) MAY be run on demand. A strength threshold, agreement with an earlier AI and unchanged
ratings SHALL NOT be requirements: odd AI behaviour is fixed as it shows up in play.

#### Scenario: An unintended change

- **WHEN** a refactor of `ai.py` changes a pick on one of the frozen scenes
- **THEN** `tests/test_frozen_ai.py` fails

#### Scenario: An intended change

- **WHEN** a change makes the AI pick differently on purpose, with the reference refrozen and no rating or mirror duels run
- **THEN** nothing else is required for it to land

### Requirement: Playouts roll the fight forward

The system SHALL, in each playout of a suggestion, resolve the actor's move and then play up to `depth` more turns in
turn order (the order the caller passes, else initiative order), every fighter picking with `choose()` through the
shared turn step `ai.play_turn()`, before evaluating the scene; a playout SHALL stop early once one side has nobody
able to act or the actor fled. Run i SHALL use one random generator seeded `SIM_SEED + i` for the whole playout.
`depth` SHALL come from the profile: both `DUEL` and `FIGHT` play depth 1 (the reply), 10 runs of the 3 best moves,
with today's evaluation (chosen by measurement, recorded in the change's design); `depth=0` SHALL be the one-move
playout. In a pruned scene only the neighbourhood's members SHALL take turns in a playout. The original scene
and ground pool SHALL be unchanged.

#### Scenario: The reply is seen

- **WHEN** A's best one-move option leaves A open to a counter that drops A, and the playout depth is 2
- **THEN** the counter is played in the playouts and that option scores below a safer one

#### Scenario: Depth zero is today's playout

- **WHEN** a suggestion is computed with depth 0
- **THEN** its scores equal the one-move playout's for the same seed

#### Scenario: A decided fight stops

- **WHEN** the actor's move takes the last enemy down in a run
- **THEN** that run plays no further turns

#### Scenario: Repeatable

- **WHEN** the same scene is asked twice with depth 4
- **THEN** the ranking and scores are identical

### Requirement: One turn step for duels and playouts

The system SHALL provide `ai.play_turn(actor, scene, rng, sides, lethal, env, grid)`: for a fighter who can't act or
is stuck by a compulsion, `upkeep()` then `cleanup()`; otherwise the move `choose()` picks among `moves()`, resolved,
then `cleanup()`; returning the outcome or nothing for a skipped turn. Rating duels SHALL play their turns through it
with unchanged results.

#### Scenario: Same duel as before

- **WHEN** a fixed-seed rating duel is played through `play_turn()`
- **THEN** every move, the winner and the turn count equal those of the duel loop it replaces

### Requirement: Terrain in the AI's judgement

The AI SHALL take terrain into account through the engine (movement costs and crossable cells in the cells it can
reach and in path distances, line of sight in legality); its exposure of a cell SHALL count an enemy's ranged threat
only when that enemy can see the cell; and the expected cost of a destination's `enter` and `stay` effects (each
condition's harm and the mean damage, times the chance of failing the check) SHALL lower that destination's score.
Since a fall on the way ends the turn before the action, a move with a destination (`to`, an action other than a
movement action) SHALL also lose the chance that the way stops it times what the action is worth: the stop chance
is 1 − the product, over the known `enter` effects on the engine's path to the destination (`R.move_path()`, the
destination included) whose conditions incapacitate (prone, pinned, unconscious), of (1 − the chance of failing their
check), and the part, labelled "terrain: may not get there", is −(stop chance × the action's own worth from that cell,
when positive). It SHALL not be marked `LATER` (the playouts see the fall). The way after the action is left to the
playouts.

#### Scenario: Behind the crowd

- **WHEN** an enemy with a ranged object stands across a crowd that blocks sight from cell X and not from cell Y, both
  otherwise equal
- **THEN** X's exposure is lower than Y's

#### Scenario: Not through the glass

- **WHEN** two destinations next to the target are equal except that one is broken glass
- **THEN** the AI prefers the other

#### Scenario: Round the wall

- **WHEN** the AI's best target can only be shot through a wall
- **THEN** no shoot move is offered from the current cell, and a move to a cell that sees the target is among the
  suggestions

#### Scenario: A chair may cost the jab

- **WHEN** on the bar map Pete Rammer (AGI 3) on 4,8 can jab Zoie Ross on 6,8 from 5,9 (a chair: AGI vs 6 or prone) or
  from 5,7 (floor)
- **THEN** the jab from 5,9 has a "terrain: may not get there" part of −0.2 × the jab's worth (fail chance
  (6 − 3 − 1) / 10) and the jab from 5,7 scores higher

#### Scenario: Plain floor costs nothing

- **WHEN** a move's way and destination have no effects
- **THEN** its score has no "may not get there" part

### Requirement: The AI doesn't know hidden traps

The AI SHALL leave unrevealed hidden cells out of its hazard scoring, and their effects SHALL NOT trigger inside the
AI's playouts and rollouts; revealed cells SHALL count like any terrain effect. The real turn SHALL still trigger
them.

#### Scenario: Walking into it

- **WHEN** the only path to a target crosses an unrevealed plate
- **THEN** the AI's suggestion and its scores are the same as on the map without the plate

#### Scenario: Once bitten

- **WHEN** the plate has been revealed and is not spent
- **THEN** a destination on it scores lower than an equal one off it

### Requirement: Done-with enemies are not goals

The AI SHALL consider only live foes (enemies on the grid it isn't done with at its lethality for them) when it values
closing in with a dash, when it marches towards an enemy, and when it decides that no enemy is within its horizon; a
dash towards a done-with enemy SHALL get no closing-in worth.

#### Scenario: No dash to a body

- **WHEN** Zoie's only enemies within reach are down and her lethality for them is down
- **THEN** no suggestion of hers has a "closer for the next turn" part toward them

#### Scenario: A body doesn't stop the march

- **WHEN** Lola's only enemy within the horizon is down and a live enemy is 30 cells away
- **THEN** her suggestion is the advance toward the live enemy

### Requirement: Idle moves

The AI SHALL classify a move as idle when it is a self-targeted action with no move, flee, pick-up, heal or removal of
a harmful condition (an action that gains stamina only while the actor's stamina is at least half its max), or a move
whose destination isn't closer by path steps to the nearest live foe than the start; opponent actions SHALL never be
idle. A march (the move towards the nearest enemy, carrying its "advancing on" part) SHALL never be idle, even when it
was scored on a neighbourhood that doesn't include that enemy.

#### Scenario: Cover up variants

- **WHEN** a sheet's own self action only gives `guarding`
- **THEN** it is idle

#### Scenario: A march to someone far away

- **WHEN** a fighter in a big fight marches towards an enemy beyond their horizon
- **THEN** the march is not idle, and the stall pressure doesn't lower it

#### Scenario: Getting up is not idle

- **WHEN** a prone fighter uses get_up
- **THEN** the move is not idle

#### Scenario: Resting when spent

- **WHEN** a fighter at a quarter of their stamina uses catch_breath
- **THEN** the move is not idle

### Requirement: Stall pressure

The fight screen SHALL keep a stall clock. Only harm makes a turn active: a living fighter lost HP, went down or out
cold, or became pinned or held, or the gap reached a new low for the fight: the smallest path distance between a
fighter on the map who can act and one of their 3 nearest live foes (by straight distance). Harm done by a fixed
creature alone (a turret's bolt, a chain's bind, a blade's cut) SHALL NOT make a turn active, nor SHALL harm done to a
fixed creature. Words SHALL NOT (a taunt's `rattled`, a compulsion); `quiet` SHALL count the full rounds of quiet turns
in a row. An idle move is one that doesn't head for or harm a foe, and also any move whose only effect on its target
is words (a taunt's `rattled`, a compulsion), whatever it is aimed at. From two quiet rounds on, every idle move's
score SHALL lose one point per quiet round beyond the first (`STALL_STEP × (quiet − QUIET_ROUNDS + 1)`), shown as a
"stalling" part, until an active turn resets the clock; duels and ratings SHALL NOT use it.

#### Scenario: A standoff breaks

- **WHEN** two lone fighters 6 cells apart both keep covering up and catching breath
- **THEN** within a few quiet rounds one of them closes in

#### Scenario: Back and forth is still quiet

- **WHEN** a fighter steps toward an enemy and back again each turn and nothing else happens
- **THEN** the clock keeps counting quiet rounds

#### Scenario: Taunts are no progress

- **WHEN** two fighters trade taunts that land and nobody is hurt
- **THEN** the clock keeps counting quiet rounds, and from the second quiet round the taunts get a "stalling" part

#### Scenario: The turrets don't keep it going

- **WHEN** a turret's bolt hurts a fighter and nothing else happens in the round
- **THEN** the round is quiet

#### Scenario: A fight in progress

- **WHEN** a fighter's blow hurt someone this round
- **THEN** no move gets a stalling part

#### Scenario: Not weaker

- **WHEN** at least 150 mirror fights are played with stall pressure on against off
- **THEN** the 95% interval of the on side's win share reaches 50% or above

### Requirement: Close calls are shuffled

The AI SHALL offer a varied pick (`pick_varied()`) for the fight screen: among the played-out moves tied with the best
or scoring within `CLOSE_MARGIN` of it, one SHALL be drawn with the caller's random generator, each weighted by
`exp((score − best) / CLOSE_TEMP)`; with a single candidate, or a forced pick, the best SHALL be taken. `suggest()`
itself SHALL stay deterministic, and ratings and duels SHALL NOT use the varied pick.

#### Scenario: Two equal strikes

- **WHEN** jab and cross are tied for the best over 100 fight-screen turns in the same situation
- **THEN** both are picked, each a substantial share of the turns

#### Scenario: A clear winner

- **WHEN** the best move leads the next by 3.0 and nothing was used recently
- **THEN** the best move is picked every time

### Requirement: Recently used actions weigh a little less

Before the varied pick, a played-out move whose action the fighter used on their last turn SHALL lose `RECENT_STEP`,
and one used the turn before that half of it, in any situation, shown as a "used last turn" part; the fighter's
recent actions SHALL be noted after each of their real turns and SHALL NOT be saved.

#### Scenario: Alternating

- **WHEN** jab leads cross by 0.5 and the fighter used jab last turn
- **THEN** cross is the best after the adjustment

#### Scenario: Still the best

- **WHEN** a choke leads everything by 4.0 and was used last turn
- **THEN** the choke is still picked

### Requirement: Fixed creatures are hazards, not goals

The AI SHALL NOT treat a fixed creature (`fixed: true`, such as `blade_trap` or `crossbow_turret`) as a goal: it SHALL leave fixtures out of the enemies a fighter walks towards (`live_foes()`, `advance()`, `idle()`), out of the enemies whose trouble and done-with state count in the evaluation, out of the targets that make up a fighter's potential, and out of the sides that decide whether a playout's fight is over. A fixture SHALL still count as a threat: the cells it hits, its shot and its own potential against the side it reaches are judged as before.

#### Scenario: Death Match

- **WHEN** Death Match is played with both slots AI-played (Red at 14,1, Blue at 15,18, blade traps at 12,9 and 17,10)
- **THEN** each fighter advances towards the other, not towards a blade, and fewer than 10% of the acts over 100 seeded fights are aimed at a fixture

#### Scenario: Not a reason to keep playing

- **WHEN** a playout reaches a point where only one side's fighters and a blade trap can act
- **THEN** the playout is over

#### Scenario: A trap far away

- **WHEN** a blade trap stands where nobody of the actor's side is in its reach, and the actor could walk up and hit it
- **THEN** hitting it is worth nothing, and the AI chooses another move

### Requirement: Breaking a trap is worth the threat it removes

The AI SHALL value harm on a fixed enemy only as the share of its threat that the blow removes: the expected share of its HP taken away times its threat to the actor's side (its threat or shot, times the number of the actor's side it can reach now) over `TRAP_TURNS` turns, plus that threat in full when the blow would break it. It SHALL NOT count the damage or conditions themselves.

#### Scenario: Next to a blade

- **WHEN** the actor stands next to a blade trap that hits them every turn, can't step out of its reach this turn, and no fighter is in reach
- **THEN** the AI attacks the blade trap

#### Scenario: A fighter beats a trap

- **WHEN** the actor is next to both a blade trap and an enemy fighter
- **THEN** the AI attacks the fighter (unless the trap's threat removed outweighs every move on the fighter)

### Requirement: A trap in the way is a goal

When no real enemy can be walked to and a fixed creature blocks every path to one, the AI SHALL treat the fixture on the shortest path as a goal to walk to and break, valued as if it threatened the actor.

#### Scenario: A corridor plugged by a trap

- **WHEN** the only way to the enemy runs through a one-cell corridor holding a blade trap
- **THEN** the actor marches to the trap and attacks it, and once it is broken walks on to the enemy

### Requirement: Moves after the action

The AI's moves (`moves()`) SHALL include, for opponent actions and pick-ups that split, moves with a second
destination (`Move.then`): its candidate cells SHALL be those the actor could move to after the action if the action
changed nothing (`R.then_cells()` with the actor on the action cell, everyone else where they stand, the speed left
after the first move, one cell for a fighter caught at the start), each scored by the exposure of the final cell
against that of the action cell, less the final cell's terrain hazard; only cells that gain SHALL count, and at most
2 (`THEN_PER_ACTION`) such moves SHALL be kept per (action, target, object, named character), the best by that gain,
added to the moves without a second destination. Such a move's `LATER` exposure part SHALL be the final cell's, its
`terrain` part the action cell's `enter` hazard plus the final cell's. The action SHALL still be judged from its own
cell. `choose()`, `play_turn()`, `lookahead()` and `suggest()` SHALL carry and play `then`; `describe()` SHALL add
", then moves to X,Y" (just "then moves to X,Y" for a move with no `to`).

#### Scenario: Throw, then get out of reach

- **WHEN** on the arena Aida Grassi on 2,4 holds a beer bottle and Zoie Ross (speed 4) stands on 7,4
- **THEN** the moves include throw_object on Zoie Ross with a `then` cell in column 1 (six cells from Zoie Ross, out
  of her next move's reach), and that move's `LATER` exposure part is the one of its `then` cell

#### Scenario: Two at most

- **WHEN** many cells after a throw lower the exposure
- **THEN** at most 2 throw_object moves on that target carry a `then`

#### Scenario: Caught, no second move after moving

- **WHEN** the actor starts next to an enemy who can act
- **THEN** no move has both a `to` other than their cell and a `then`

#### Scenario: Every suggestion is legal, the second move included

- **WHEN** suggestions are listed for any scene
- **THEN** the engine's legality check accepts each one as given, `to` and `then` included

#### Scenario: Played out with the second move

- **WHEN** `play_turn()` or a lookahead run plays a move with a `then`
- **THEN** it is resolved with `then=`, and the actor ends on that cell when the action left it legal

#### Scenario: Said in the explanation

- **WHEN** the top suggestion is a throw from 2,4 with `then` 1,4
- **THEN** its explanation names the move after it: "then moves to 1,4"

### Requirement: Fighting style shapes the AI's move scores

The AI SHALL scale the parts of a move's score by the actor's fighting style: damage, grappling (holds, pins,
clinching), debuffs (conditions inflicted, compulsions), defense (stances, backing off, conditions avoided on self),
risk (penalties for missing and self-damage) and stamina cost. The factors SHALL stay within 0.7 to 1.5. A part with no
style factor SHALL count as it does today.

#### Scenario: Grappler and brawler in the same position

- **WHEN** a grappler and a brawler with the same stats stand in a clinch with the same opponent, with both a strike and
  a grapple legal
- **THEN** the grappler's top-scored move is a grapple and the brawler's is a strike

#### Scenario: A careful dodger

- **WHEN** a dodger compares a wild swing (a condition on the attacker on a miss) with a safer strike of similar damage
- **THEN** the safer strike scores higher for the dodger than for a brawler

### Requirement: Where the style comes from

The AI SHALL read the style from the sheet's optional `ai_style`, else from its `style`; a sheet with neither, or with a
value that isn't one of the styles (brawler, grappler, dodger, trickster, tank), SHALL play neutral. Neutral SHALL give
exactly the scores the AI gives without styles.

#### Scenario: Override

- **WHEN** a sheet has `style: tank` and `ai_style: trickster`
- **THEN** the AI plays it as a trickster

#### Scenario: Neutral is unchanged

- **WHEN** a sheet has no style
- **THEN** every move's score equals the score without the style feature

### Requirement: Suggestions keep their judgement neutral

The suggestion's lookahead SHALL judge played-out outcomes without the style, and SHALL add to each played-out move the
difference its style makes to the heuristic score, so the style still shows in the ranking.

#### Scenario: Style survives the lookahead

- **WHEN** a grappler's suggestion plays out a grapple and a strike whose outcomes are judged equal
- **THEN** the grapple ranks first

### Requirement: Suggestions name the style

The explanation of a suggestion SHALL say which style the actor played as, when it isn't neutral.

#### Scenario: Explained

- **WHEN** a grappler asks for a suggestion
- **THEN** the explanation line says "as a grappler"

### Requirement: Ratings ignore style

The strength rating's duels SHALL score moves with the neutral style, so a sheet's rating doesn't depend on its style.

#### Scenario: Same rating

- **WHEN** the same sheet is rated with `style: grappler` and with no style
- **THEN** both ratings are identical

### Requirement: The style override is validated and editable

`ai_style` SHALL be optional; when present it SHALL be one of the styles, else loading and the editor's lint SHALL
reject the sheet. The editor's sheet form SHALL offer it.

#### Scenario: Bad value

- **WHEN** a sheet has `ai_style: ninja`
- **THEN** loading it fails with a message saying `ai_style` must be one of the styles

### Requirement: Cover in the AI's judgement

The AI SHALL include the defender's cover in the hit odds of a move used from 2 or more cells away, judged from the
cell the actor will act from, and SHALL count a cell with cover against a shooter who can see it as safer than open
ground: the shooter's threat there reduced by `COVER_SHARE` (0.25) per point of cover. A cell out of the shooter's sight
SHALL stay safer than any cover.

#### Scenario: Shooting into cover

- **WHEN** the AI weighs shooting B, who has high cover, against shooting C, who stands in the open, with the same stats
- **THEN** the shot at B has the lower hit chance and the lower worth

#### Scenario: Ducking behind the bench

- **WHEN** a fighter facing a crossbow within throw range can reach either an open cell or a cell behind a bench (on the shooter's line), both equally far from the shooter
- **THEN** the cell behind the bench has the lower exposure

### Requirement: Shoving into hazards is worth the harm

The AI SHALL score an action that moves its target (a `push`, a `drag`, a throw's landing) with a part for the
`shoved` effects of the cells the engine would move the target through and onto, the blocking cell a push ends against
included: for each such effect, its expected harm to the target (each condition's harm and the mean damage, times the
chance of failing its check, as for the AI's own cells), all of it times the action's chance to hit, counted through
the same lethality and done-with rules as the action's damage. The part SHALL be labelled "terrain: shoved into
<the cell's name>" (the worst cell named). A cell the AI doesn't know (hidden and not revealed) SHALL count as plain
ground. A push SHALL not count as backing off, and SHALL have no range part: the actor stays where they are, and whether the
target ends in striking range or apart counts for neither.

#### Scenario: The stairwell behind

- **WHEN** on a map whose stairwell cell has a `shoved` effect of 2d6 and prone, a fighter can shove an enemy standing
  between them and the stairwell
- **THEN** the shove's score has a "terrain: shoved into the stairwell" part greater than zero, and the shove scores
  higher than the same shove on a copy of the map whose stairwell has no effects

#### Scenario: Not backing off

- **WHEN** a fighter in striking range shoves an enemy one cell back
- **THEN** the shove's parts have no "backing off"

#### Scenario: A hidden hazard

- **WHEN** the cell behind the enemy is a hidden, unrevealed trap with a `shoved` effect
- **THEN** the shove's score has no terrain part

#### Scenario: Done with them

- **WHEN** the enemy is down and the fighter's lethality is `down`
- **THEN** the terrain part is zero

### Requirement: The AI picks where a throw lands and a drag ends

The AI SHALL offer a throw with each landing cell the engine allows (`land`) and a drag with each end cell it allows
(`to`) when they differ in hazard worth, and SHALL keep the best of each by its score; when they don't differ, it SHALL
leave the choice to the engine as today.

#### Scenario: Thrown into the glass

- **WHEN** a fighter who can throw has two landing cells next to them, one a glass table with a `shoved` effect
- **THEN** the suggested throw lands on the glass table

#### Scenario: Plain floor all round

- **WHEN** every landing cell is plain floor
- **THEN** the throw has no `land` and lands where the engine puts it

### Requirement: Standing by a hazard is exposure

A cell's exposure SHALL include the harm of being shoved into a hazard from it: for each enemy who could shove (push)
the fighter standing there next turn, the enemy's chance to hit times the expected harm of the `shoved` effects on the
cells that push would move the fighter through and onto, the worst enemy counted.

#### Scenario: Back to the window

- **WHEN** two cells next to an enemy are otherwise equal, and from one the enemy's shove would put the fighter through
  a window with a `shoved` effect
- **THEN** that cell's exposure is higher, and the AI prefers the other

### Requirement: Slide, darkness and soft ground in the AI's judgement

The AI SHALL see a push's slide through the same cells the engine would move the target (so a slide into a hazard is
worth that hazard); SHALL count a dark map's unlit cells like cover in a cell's exposure to an enemy's ranged threat
and in the defense it expects against its own ranged actions; and SHALL lower the damage it expects from a hit that
lands, pushes or knocks the target down onto a soft cell by the cell's `soft`.

#### Scenario: A slide into the ropes

- **WHEN** a shove's slide would end with the target slammed into ropes with a `shoved` effect
- **THEN** the shove's terrain part names the ropes and is greater than zero

#### Scenario: Out of the light

- **WHEN** on a dark map an enemy has a ranged object, and two cells are equal except that one is unlit
- **THEN** the unlit cell's exposure is lower

#### Scenario: Not onto the mat

- **WHEN** a fighter can throw an enemy onto a mat (`soft: 2`) or onto plain floor
- **THEN** the throw onto the plain floor scores higher

### Requirement: Levels in the AI's ranged judgement

On a map with levels the AI SHALL count an enemy's ranged threat to a cell on another level when the enemy can see it
and it is within throw range by the cross-level distance, with the high-ground modifier on the enemy's roll; SHALL
consider cells on another level from which it can see and reach a target as places to act from; and SHALL value high
ground for its own ranged actions (the "from above" bonus in its chance to hit, and a place-score part for a cell
above its target). Fall landings it foresees SHALL follow the engine's landing rule, obstacles included.

#### Scenario: Up to the mezzanine

- **WHEN** an AI fighter holding a bottle stands on the ground by the stairs, the enemy is on the ground in sight of the
  mezzanine's edge, and the mezzanine is within reach
- **THEN** a move to the mezzanine's edge and a throw down is among the suggestions, with a "from above" part in its
  chance to hit

#### Scenario: Exposed from above

- **WHEN** an enemy with a ranged object stands on the mezzanine, and two ground cells are equal except that one is in
  the enemy's sight through the open air
- **THEN** that cell's exposure is higher

### Requirement: Perches as goals

The AI SHALL consider perches as goals on a map with levels: an AI fighter who can't reach an enemy this turn and
holds a throwable or ranged object, or can pick one up on its way, SHALL weigh perches beside the enemy as goals: cells on a higher level than the enemy, from
which the fighter would see the enemy within throw range (cross-level distance). A perch's goal score SHALL weigh the
path steps to reach it against the steps to close in, plus the worth of throwing from above (the "from above" bonus and
the lower exposure to an enemy below); when a perch is no farther than closing in, or only a little farther, a
fighter with something to throw SHALL head for it. A fighter with nothing to throw SHALL ignore perches.

#### Scenario: Up to throw

- **WHEN** an AI fighter holding a bottle stands on the ground four steps from the stairs, the enemy is eight steps
  away on the ground in sight of the mezzanine's edge, and the edge is within throw range of the enemy
- **THEN** the fighter's move heads for the stairs (its goal is the edge), not straight at the enemy

#### Scenario: Nothing to throw

- **WHEN** the same fighter holds nothing and no throwable lies on its way
- **THEN** it heads straight for the enemy

#### Scenario: Close enough to hit

- **WHEN** the enemy can be reached and hit this turn
- **THEN** perches don't change the choice

### Requirement: Out of sight is no safer than out of reach

A cell's exposure to an enemy's or fixture's ranged threat SHALL be the same whether the enemy can't see the cell or
the cell is beyond its reach: no cell SHALL get a lower exposure than a cell the threat can't reach at all, for that
threat.

#### Scenario: Behind the hoarding

- **WHEN** a turret's range covers cell X, a wall hides X from it, and cell Y is beyond the turret's range, both
  otherwise equal
- **THEN** X's and Y's exposure to the turret are equal

### Requirement: Control is a threat

The AI SHALL count, in an enemy's or fixture's threat (exposure, menace and a trap's worth), the actions that do no
damage but snare, knock down, pin or bind: each by the expected harm of its conditions (as the AI values those
conditions on its own side) times its chance to land. Breaking free of such a hold SHALL be worth the threat it ends.

#### Scenario: Next to the chains

- **WHEN** a fixture whose only actions snare and bind stands next to cell X, and cell Y is out of its reach
- **THEN** X's exposure is higher than Y's

#### Scenario: Breaking free

- **WHEN** a fighter is held by such a fixture and can break free
- **THEN** breaking free scores more than its stamina cost alone

### Requirement: A sunk repeat promotes another move

The AI SHALL play out one more move when repeats sink the others: when the repeat penalty leaves every played-out move
below the best move that wasn't played out (by the heuristic), that move is played out too and the AI chooses among
them all.

#### Scenario: Taunts all penalised

- **WHEN** the three played-out moves are taunt variants, each penalised for repeats below the heuristic score of a
  slap that wasn't played out
- **THEN** the slap is played out and is the AI's choice when its playout beats them

### Requirement: No taunt loop on The Bridge

The AI SHALL not get stuck trading taunts on a deck with turrets and chains: AI-vs-AI fights there SHALL not loop on
taunts and retreats to cells the turrets can't see. (Two fighters both pinned by the chains at low stamina can still
run long: that comes from the chains' rules, not from the AI's choices.)

#### Scenario: The regression

- **WHEN** two fighters, one held by a snare-and-bind fixture and two cells from the other, play AI-vs-AI with stall
  pressure and repeats on, with a turret whose range covers a hidden cell behind them (a fixture map)
- **THEN** a blow lands or the fight ends within 30 rounds

### Requirement: The AI asks the rules what a move does

The system SHALL score what a move does only from the rules: the quick score from `R.expect(state, command)`, which
returns the move's outcome classes (stopped on the way or not; each margin band of the attack pair, from 0, 5 and
every `min_margin` its steps check), each with its exact weight and the typed events its effect steps' `expected()`
report, numbers as expectations and damage with its exact distribution; the playouts from exact branches through
`resolve()`. The attack and defense modifiers SHALL come from `R.opposed()`, the function `resolve()` rolls them
with, and `balance`'s exact odds SHALL use it too. `ai.py` SHALL hold no model of an action's effects (no reading of
an action's damage, condition, push, hold or compulsion fields to estimate them). For every common action, the
weights and the expected damage of `R.expect()` SHALL equal those of the depth-0 branches through `resolve()`.

#### Scenario: A haymaker between baselines

- **WHEN** `R.expect()` is asked for a haymaker (STR vs AGI, `1d8`, `dazed` at margin 3) between two every-stat-5
  baselines next to each other
- **THEN** it returns four classes, miss 0.55, hit by 1-2 0.17, hit by 3-4 0.13 and crit 0.15, `dazed` in the last
  two (0.28 in all), and an expected 4.5 damage in each hit class

#### Scenario: Expectation agrees with the branches

- **WHEN** every action of the test fixtures' common actions is asked on its `balance.scenario()` both through
  `R.expect()` and through depth-0 branches
- **THEN** the class weights and the expected damage are equal

#### Scenario: A new step needs no AI code

- **WHEN** a test step type that adds `slowed` on a hit is added to an action, with no change to `ai.py`
- **THEN** the action's score has a `slowed` part equal to its chance times `harm_of("slowed")` (1.5)

#### Scenario: One source for the modifiers

- **WHEN** a STR-vs-AGI strike is analysed between every-stat-5 fighters
- **THEN** `balance.odds()` on `R.opposed()`'s modifiers gives 45% to hit and 15% to crit, as before

### Requirement: The heuristic and the evaluation share one scale

The system SHALL value each event a move is expected to cause as the change it makes to the `trouble()` of whoever it
happens to (HP, the `HARM` of conditions, 6 for a pin, 8 for a hold, `STAMINA_WEIGHT` per stamina point, half a held
weapon's worth), added for an enemy and subtracted for the actor and allies, except for a closed list of strategy
overrides that replace it: a submission hit's share of the payoff (8 for the lock, plus 10 when it can choke them
out), a compulsion's worth (the compel step's gain times the expected obeyed turns, `TURNED` per turn for a named
character), a pick-up's full `weapon_worth()`, getting up (8), catching breath when low (5, or more when it unlocks blows: see "A spent fighter rests"; else 0.3), off balance in
reach (−1), the range intents (into a clinch 0.5, out of their grip, backing off −2, going to help 2) and fleeing (6
for one who wants out, −20 otherwise). The lethality parts, "can finish them" (6 times the chance the damage reaches
the goal HP), focus, rescue, ally readiness, the `LATER` parts and the style knobs SHALL be added as before.

#### Scenario: A condition is worth its trouble

- **WHEN** a move is expected to leave an enemy `dazed` with chance 0.28
- **THEN** its `dazed` part is 0.28 × 2.5 = 0.7, and adding `dazed` to that enemy raises their `trouble()` by 2.5

#### Scenario: Every default event matches trouble

- **WHEN** each event type without an override is applied to a `make_char` scene
- **THEN** its worth equals the change of `trouble()` it causes

#### Scenario: Finishing is a chance

- **WHEN** an enemy has 3 HP and a strike (STR against AGI between baselines: 45% to hit, 15% to crit) does `1d8`, `+2`
  on a crit, lethality `down`
- **THEN** "can finish them" is 6 × the chance the damage of the class it lands in reaches 3: 0.30 × 6/8 for a hit (rolls
  of 3 or more) plus 0.15 × 1 for a crit (every roll is enough)

### Requirement: Exact-chance playouts are available

The system SHALL be able to play a move out by enumerating its dice through `resolve()` instead of sampling (`Budget.exact`, off
by default: the sampled playouts stay the default, measured at the checkpoint): `BranchDice`
answers named rolls from a script and stops `resolve()` at the first unscripted roll; the attack and defense pair
SHALL expand into the margin classes of `R.opposed()` weighted by their share of the 100 pairs, a roll of several
dice into its exact sum distribution, and any other roll into its values. Branches whose states are equal SHALL be
merged; branches whose states differ only in HP and stamina SHALL be cut into at most `DAMAGE_BANDS` (2) weight bands,
each kept as the branch nearest its weighted mean with the band's weight. Beyond `MAX_BRANCHES` (16) branches a move
SHALL drop its lightest branches, renormalise, and say "pruned" in its explanation. No random generator SHALL be
used, and the scene SHALL be unchanged.

#### Scenario: A jab's weights

- **WHEN** a jab (TEC vs AGI) between two every-stat-5 baselines is played out at depth 0
- **THEN** its branch weights sum to 1 and its hit branches weigh 0.45 in all

#### Scenario: A d10 check folds to pass and fail

- **WHEN** a branch reaches a nerve check of d10 against a difficulty
- **THEN** the ten values merge into one pass and one fail branch with their exact weights

#### Scenario: Thresholds survive coarsening

- **WHEN** a `2d6` blow can take an enemy on 5 HP to 0 or below
- **THEN** the branches where they go down are kept apart from those where they stay up

#### Scenario: The cap

- **WHEN** a move's branches exceed `MAX_BRANCHES`
- **THEN** the lightest are dropped, the rest sum to 1, and the explanation says "pruned"

#### Scenario: No dice drawn

- **WHEN** a suggestion is computed
- **THEN** no random generator is created or drawn from, and asking `random()` of `BranchDice` raises

### Requirement: Fire and water in the AI's judgement

The system SHALL price the new conditions in `HARM` per instance (`burning` 3.5, `poisoned` 2.0) and `wet` 0.5, count the
instances of every stacking kind in the trouble of a fighter, and count the removal of a stacking kind at the worth of
all its instances. The expectations of a condition (a `condition` step, a cell effect, a held object's conditions) SHALL
follow the cancel rule: giving `wet` to a burning fighter also expects the removal of their burning; giving `burning` to
a wet fighter expects the removal of `wet` and no burning. A held object's conditions (`inflicts`, and the bleeding of a
sharp object) SHALL be part of a held-damage step's expectation. Fire cells SHALL be hazards like any cell effect.

#### Scenario: Putting itself out

- **WHEN** a fighter with two burning instances and enough stamina has no attack that downs an enemy
- **THEN** `put_out` ranks above waiting and above a 1d4 jab, and with one instance it does not outrank an attack

#### Scenario: A bucket for a friend

- **WHEN** an ally burns and the actor holds a `water bucket` beside them
- **THEN** throwing the bucket at the ally is worth more than throwing it at a dry ally, and at an enemy not burning it
  is worth little

#### Scenario: A torch on a wet enemy

- **WHEN** the actor swings a `torch` at a wet enemy
- **THEN** its expected facts are the damage and the dried-off removal of `wet`, no burning

#### Scenario: Around the oil

- **WHEN** two paths to an enemy are equally long and one crosses a burning-oil cell
- **THEN** the AI takes the other

### Requirement: A consumable is worth what it does

The system SHALL value using a consumable by the effects its `use_held` step expects on the person it is used on, on
the same scale as any other move: the healing counted only up to the HP that person is missing, getting back up as
the harm of being down, stamina gained or taken as stamina, each condition ended by its harm, and each downside (a
condition given, HP lost) by its harm times the chance that person fails its check (1 without a check). Using it on a
foe SHALL count as helping the foe.

#### Scenario: Painkillers when hurt

- **WHEN** an AI fighter at 4 of 20 HP holds painkillers and no foe is within reach
- **THEN** its move is `use_item`

#### Scenario: Painkillers at full health

- **WHEN** an AI fighter at full HP holds painkillers
- **THEN** `use_item` is worth nothing to it and is not its move

#### Scenario: Moonshine for the sturdy

- **WHEN** two AI fighters out of reach of any foe, at 1 of 10 stamina, each hold moonshine (6 stamina, poisoned
  unless END meets 9), one with END 8 and one with END 1
- **THEN** the END 8 fighter's move is `use_item`, and the moonshine is worth less to the END 1 fighter than to the
  END 8 one

#### Scenario: Not for the enemy

- **WHEN** an AI fighter holds smelling salts next to an unconscious foe
- **THEN** its move is not `use_item_on` that foe

### Requirement: The pack is worth what it adds

The system SHALL list `draw` and `use_packed` moves per pack item and `stash` moves per ground object, and value
them on the scale of every other move: a draw as what the drawn object adds over the held one (`weapon_worth`) less a
swap price of 0.5; a stash as half what the object would be worth in hand, or half a consumable's worth to the actor
now, and nothing when it doesn't fit; a use from the pack as the consumable's worth from the hand, its higher cost
counted as stamina. A `stow` SHALL have no worth of its own.

#### Scenario: Draw the better weapon

- **WHEN** an AI fighter with STR 6 holds nothing, has a baseball bat in the pack, and a foe two cells away
- **THEN** its move is `draw` of the bat, or a move that ends holding it

#### Scenario: No swapping back

- **WHEN** an AI fighter holding a baseball bat with a kitchen knife in the pack plays three turns against a foe
- **THEN** it never draws the knife

#### Scenario: Bandage from the belt

- **WHEN** an AI fighter holding a bat, bleeding, with a bandage in the pack and no foe within reach
- **THEN** its move is `use_packed` of the bandage

#### Scenario: Nothing to stash

- **WHEN** an AI fighter with a full pack stands on a bandage
- **THEN** no `stash` of the bandage is among its moves' worths above nothing

### Requirement: The AI plans with footprints

The AI SHALL choose a big fighter's moves among the top-left cells its footprint can reach, measure reach, threat,
flanking and zone of control from every cell of a footprint, and never list an action the size rules refuse.

#### Scenario: Around the gap

- **WHEN** an AI cyclops can reach its foe only through a 2-cell-wide opening, with a 1-cell gap nearer
- **THEN** its move goes through the 2-cell opening

#### Scenario: No throwing the giant

- **WHEN** an AI medium fighter is clinched with a large cyclops
- **THEN** none of its listed moves throws, drags, pins or holds the cyclops

#### Scenario: Ganging up

- **WHEN** two AI fighters on one side attack a large cyclops
- **THEN** they may stand on any cells next to its footprint, and both count for flanking it

### Requirement: The AI reckons with gear

The AI SHALL see equipment through the rules it already asks: the roll parts in its odds, the target's resistance and
immunity by damage type in the damage it expects, and the chance a condition gets through immunity and resistance in
the harm it expects. It SHALL list `wear` for an equipment piece in its pack whose slot is free, worth the piece's
estimated value, only when no foe is within reach, and SHALL give `take_off` no worth.

#### Scenario: Not poisoning the masked

- **WHEN** an AI fighter holding a poisoned dagger faces a foe wearing a gas mask
- **THEN** the expected harm of a hit includes no poisoning

#### Scenario: Armour lowers the expected damage

- **WHEN** an AI fighter's shot with a pistol is weighed against a foe without gear and against the same foe in a
  kevlar vest
- **THEN** the expected damage against the vest is half, rounded down per roll and at least 1

#### Scenario: Gearing up

- **WHEN** an AI fighter has a motorcycle helmet in the pack, nothing on the head and no foe within reach
- **THEN** its move is `wear` of the helmet

### Requirement: An area is worth everyone it catches

The system SHALL list an area action's moves per candidate aim (a burst at the cells within its `aim_range` that
catch a foe, a line or a cone toward each foe and the eight directions, an around once) and value each as the sum over
the fighters caught of the action's one-target worth against that fighter, a foe's counting for the AI's side and an
ally's against it, each computed as for an opponent action with that one defender. In the `FIGHT` profile the
actor's own ranking SHALL aim and count an area among everyone in the scene, not only the neighbourhood (the
playouts still play the neighbourhood only).

#### Scenario: Into the crowd

- **WHEN** an AI fighter holding a molotov sees two foes standing together 4 cells away and no ally near them
- **THEN** its move is `lob_firebomb` aimed so that both are caught

#### Scenario: Not on a friend

- **WHEN** the only aims that catch a foe also catch an ally who is worth more to its side than the foe's harm
- **THEN** it doesn't lob the firebomb

#### Scenario: A blast into a pack

- **WHEN** an actor with a burst of size 1 sees a pack of nine foes 3 by 3, 39 cells away, in the `FIGHT` profile
- **THEN** its blast at the pack's middle counts all nine, though the neighbourhood keeps fewer

#### Scenario: Two for one

- **WHEN** an AI fighter with `sweep` and `jab` has two foes next to it
- **THEN** the sweep is worth about what the jab is worth against each, added, less the cost difference

### Requirement: Harmless foes come last

The AI SHALL leave out of its live foes every enemy whose attitude is `passive`, `avoiding` or `follow` while any
other live foe is on the map. Once none is left, those enemies SHALL count as live foes again, within the actor's
lethality.

#### Scenario: The thug ignores the bystander

- **WHEN** an aggressive thug has a passive woman two cells away and an aggressive brawler six cells away
- **THEN** the thug's live foes are only the brawler, and its move ends nearer the brawler

#### Scenario: Nobody else left

- **WHEN** the brawler is down and the thug's lethality is down
- **THEN** the passive woman is among the thug's live foes

### Requirement: Playouts respect attitudes

The AI's playouts SHALL play every fighter at their own attitude, read from the same overrides as the actor's.

#### Scenario: No fear of a bystander

- **WHEN** the AI plays out a move of a thug next to a passive man
- **THEN** in every rollout the man makes only harmless moves

### Requirement: The march heads for a goal

A fighter with a goal (goal-zones) who is not in its zone SHALL march on the goal instead of the nearest enemy:
when no enemy is within its horizon, and while every enemy in its view is only within its far reach (shot at from
afar, no lookahead), its advancing move SHALL go to the reachable cell with the fewest path steps to the zone, worth
at least `ADVANCE_FLOOR` as a march is. In its zone with no enemy near, it SHALL wait there.

#### Scenario: Wading for the far bank

- **WHEN** a rifleman with a goal 40 cells east has no enemy within his horizon
- **THEN** his suggestion is a move towards the goal, computed without a lookahead

#### Scenario: Shooting on the way

- **WHEN** a rifleman with a goal 40 cells east sees an enemy within his far reach and none within a walk
- **THEN** his pick ends nearer the goal than where he stands

### Requirement: The AI jumps

The AI SHALL list jump moves among a fighter's legal moves: from the take-off cells it considers (the start and the
ends of the free moves it keeps), to aims whose flight crosses open air, a cell with known `enter` effects or a
crossable obstacle, or that save path steps over walking to the same cell. It SHALL value a jump as the expectation
over its landings: the distance check met or missed by each amount (each short landing), the precision check met or
scattered onto each candidate neighbour, each landing scored with the place parts a move ending there gets (terrain,
falls, goal progress) and, for a fall, the fall's damage and prone chance as a shove off a ledge is scored.

#### Scenario: Over the gap to the finish

- **WHEN** a runner (AGI 6, speed 4) with a goal across a one-cell gap of open air on level 1 stands at its edge (a jump of
  length 2, 80% on distance), and the only walking way round is 20 steps through the street
- **THEN** the AI's pick is the jump across the gap

#### Scenario: Not a leap of faith

- **WHEN** a runner (AGI 3, speed 3) stands at a two-cell gap of open air, the jump of length 3 having a 10% distance
  chance (DC 13), and a fire escape leads round in 8 steps
- **THEN** the AI's pick walks towards the fire escape

#### Scenario: Over the plate

- **WHEN** an AI fighter's straight way to an enemy crosses a revealed pressure plate it can jump over
- **THEN** the AI lists the jump, and the jump's value counts no harm from the plate on a met jump

### Requirement: Goals across gaps

The path steps that measure a fighter's progress towards their goal SHALL count a jump: on the fighter's level, from a
standable cell across open air or effect cells to a standable cell up to the fighter's jumping reach away (agility's
reach, not this turn's movement) whose distance check is at least 30% likely, at a cost of its length plus 10 steps for
each failed try a success takes on average ((1 - p) / p, p the distance chance, rounded). The field SHALL be computed
per goal and per those costs. Reach, range, adjacency, zones of control and every other path-step measure SHALL stay as
they were.

#### Scenario: The far roof is near

- **WHEN** a runner with AGI 10 (jumping reach 4, 40% on a jump of length 4) has a goal on a roof across a three-cell
  gap of open air, the walk round being about 30 steps
- **THEN** the runner's path steps to the goal count the gap as 19 steps (4, and 15 for the risk)

#### Scenario: Too wide to count

- **WHEN** the gap is five cells and the runner's jumping reach is 4
- **THEN** the path steps go the walking way round

### Requirement: An aimed area is worth where it may land

The AI SHALL value an area aimed at a cell as its precision chance times its worth on the aimed cell, plus the rest
times the average worth over at most 8 cells of its spread, picked evenly and the same for the same aim. An area
that draws no precision check SHALL be valued as before.

#### Scenario: A sure throw

- **WHEN** an actor's precision chance for an aimed burst is 100%
- **THEN** the burst is worth what it is worth on the aimed cell

#### Scenario: A wild shot near friends

- **WHEN** an aimed burst 40 cells away has a 0% precision chance and an ally stands within its spread of the aim
- **THEN** the burst is worth less than the same burst aimed with a 100% chance

### Requirement: Potentials are cached on the fighter's surroundings

The AI SHALL cache a fighter's `potential()` under a key made of everything that potential can read: the fighter's
own status, cell, held object and pack; the id, cell, status and held object of every fighter of the scene within
the fighter's radius (its farthest reach plus its speed plus the footprints); the grapples, ground objects and
terrain state within that radius; and the scene-wide facts the computation reads (sides, lethality, attitudes, goals,
env, the map, and whether someone in the scene fights back). A cached potential SHALL equal the value a fresh
`potential()` call returns for the same scene. A cache hit SHALL charge the work units the computation cost when it
was stored, so the work limit cuts a suggestion in the same places whether the cache is warm or cold. With
`FIGHTS_AI_CHECK_CACHE=1` every hit SHALL be recomputed and a difference SHALL raise an error naming the fighter.

#### Scenario: A far change keeps the potential

- **WHEN** a rifleman's potential is cached, and then a fighter 40 cells away, beyond the rifleman's sight and
  radius, loses 5 HP
- **THEN** the rifleman's potential for the new scene is a cache hit, and equals a fresh `potential()` call

#### Scenario: A foe walking into reach changes it

- **WHEN** a brawler's potential is cached with no foe within its radius, and then a foe moves next to it
- **THEN** the brawler's potential for the new scene is a cache miss, and is above 0

#### Scenario: A grapple or a dropped object nearby changes it

- **WHEN** a fighter's potential is cached, and then the fighter is clinched, or a knife is dropped on the cell next
  to it
- **THEN** the potential for the new scene is a cache miss, and equals a fresh `potential()` call

#### Scenario: The check mode catches a stale entry

- **WHEN** `FIGHTS_AI_CHECK_CACHE=1` is set and a cache entry is altered by hand to a wrong value under its key
- **THEN** the next hit on that key raises an error naming the fighter

### Requirement: The potential cache lasts the fight

The fight screen SHALL keep one potential cache per fight, passed to every suggestion it asks for (an auto turn and
`i`), so the potentials of fighters a turn didn't touch are reused by later suggestions. The cache SHALL be bounded
(`POTENTIAL_CACHE_SIZE` entries, the least recently used dropped first) and SHALL be new for a new fight, a reset or a
resume. A suggestion with a lasting cache SHALL be identical to the same suggestion with a fresh one: the same moves
in the same order with the same scores and the same `budget cut` marks. Callers that pass no cache (duels, ratings,
the CLI) SHALL get a fresh one per suggestion, as before.

#### Scenario: A warm cache changes nothing

- **WHEN** in a 30-fighter fixture scene the `FIGHT` suggestions of three other fighters are asked with one lasting
  cache, and then the suggestion of a fourth
- **THEN** the fourth suggestion equals the one asked with no cache, move for move and score for score

#### Scenario: The cache is bounded

- **WHEN** more than `POTENTIAL_CACHE_SIZE` distinct potentials are stored
- **THEN** the cache holds `POTENTIAL_CACHE_SIZE` entries, the least recently used ones dropped

### Requirement: Big suggestions play out on persistent workers

The system SHALL play a pruned `FIGHT` suggestion's playouts on a persistent pool of worker processes when one is
given: each played-out move's runs (the race stage, the rest for the leaders, a promoted move) as one task, the
values returned in the in-process order. The pool SHALL be created once per program, on first use, with
`FIGHTS_AI_JOBS` workers (default `min(4, cpu_count - 1)`); with 1 or fewer, or when the pool can't start or breaks,
suggestions SHALL run in-process. A suggestion with a pool SHALL be identical to the same suggestion without one. The
fight screen's suggestions SHALL use the pool of the pick process when they run there (ai-pick-process), and the
shared pool of the screen's own process only when they fall back to running in-process; duels, ratings, skirmishes,
the CLI and the tests that don't ask for one SHALL run in-process, and a scene with at most `SMALL` fighters near
SHALL never use the pool.

#### Scenario: The pool changes nothing

- **WHEN** a pruned `FIGHT` suggestion in a 30-fighter fixture scene is asked with a pool of 2 workers and without
  one
- **THEN** both give the same moves in the same order with the same scores

#### Scenario: One job means in-process

- **WHEN** `FIGHTS_AI_JOBS` is `1`
- **THEN** no pool is created and the suggestion is played out in-process

#### Scenario: A broken pool falls back

- **WHEN** the pool's workers have died before a suggestion
- **THEN** the suggestion is played out in-process and equals the one without a pool, and later suggestions don't
  use the broken pool

#### Scenario: Small scenes stay in-process

- **WHEN** a `FIGHT` suggestion in a 6-fighter scene is asked with a pool
- **THEN** no task is sent to the pool

### Requirement: The work count is per suggestion

The AI SHALL keep a suggestion's work count (`_WORK`) per execution context, so suggestions running at the same time
in different threads or processes neither share nor reset each other's count.

#### Scenario: Two threads at once

- **WHEN** two `FIGHT` suggestions for two fighters of a pruned scene run at the same time in two threads
- **THEN** both finish without an error, and each equals the same suggestion run alone

### Requirement: Falls are priced with their landing

The AI's expected events of a fall SHALL include the `shoved` effects of the cell the fall lands on (`fall_landing()`'s
cell), as the rules apply them, besides the fall's damage, its prone chance and an obstacle's `shoved` effects.

#### Scenario: Not onto the spikes

- **WHEN** an AI fighter can shove an enemy off a ledge onto a plain floor, or off another ledge onto spikes (`shoved`:
  1d6), both falls one level
- **THEN** the shove onto the spikes is worth more

#### Scenario: A runner minds the spikes

- **WHEN** a runner chooses between two equally long jumps whose short landings fall onto spikes on one side and onto
  a plain floor on the other
- **THEN** the jump over the plain floor scores higher

### Requirement: Push traps are priced by where they push

The AI's expected events of a cell effect with `push` SHALL be the effect's own events, plus the `shoved` events along
the push's way from that cell (a fall when it ends in open air), weighted by the chance that the effect applies (1, or
1 minus the check's chance). Hidden cells SHALL stay unknown to the AI.

#### Scenario: Round the plate

- **WHEN** a runner on a walkway can step on a visible spring plate (enter: AGI against 7, push 2 into open air) or
  jump over it with an 80% chance
- **THEN** the AI's pick is the jump

#### Scenario: A plate against a wall

- **WHEN** a visible plate pushes into a wall cell (no cell covered) and has no damage or condition
- **THEN** stepping on it is priced as harmless

### Requirement: Dropping when it is the shorter way

The path steps towards a fighter's goal SHALL count drop links: from a standable cell next to open air on its level, to
the cell a fall from that open air lands on, at a cost of `DROP_STEPS` (6) per level fallen. The AI SHALL list a drop
(a jump aimed at adjacent open air) only when the drop's landing has fewer path steps to the goal than the take-off
cell's way without that drop, and SHALL value it as one sure landing: the fall's events and the goal progress from the
landing cell. A fighter with no goal SHALL never be offered a drop by the field.

#### Scenario: Can't make the pillars

- **WHEN** a runner (AGI 2, jumping reach 2) stands at the start of a pillar section whose first gap needs a jump of
  length 3, and the section's pit leads by a stair to the section's end
- **THEN** the AI's pick is a drop into the pit, then the walk to the stair

#### Scenario: Can make the pillars

- **WHEN** a runner with AGI 8 stands at the same place
- **THEN** the AI's pick is a jump onto the first pillar

#### Scenario: No goal, no drop

- **WHEN** a brawler with no goal stands on the Loft's mezzanine next to its open edge, with an enemy on the ground
  floor
- **THEN** no drop is among the AI's listed moves

### Requirement: A kill that sets off a death action is priced

The AI SHALL add to a move's worth, for each fighter with a death action that the move's expected outcome brings below
the death line (`R.dead()`: HP below minus half the max HP), a part labelled for the blast ("sets off <action name>"):
the sum, over every fighter the death action would catch if fired from the dying fighter's cells at the end of the
move (the actor at the cell the move leaves them on), of that fighter's expected harm from it (its attack against
their defense, its steps' expected facts, its `always` steps such as a `spill` on their cells), signed by side as any
harm in a move's worth (a foe's harm a gain, the actor's and an ally's a cost), times the move's chance to kill.
Which fighters are caught SHALL be decided by the same area rules the death action fires with. A scene with no
fighter bearing a death action SHALL score every move as before.

#### Scenario: Out of the blast

- **WHEN** a fighter with a melee strike and a thrown weapon faces a foe `siege_mech` fixture 1 HP above the death
  line, the strike from next to it and the throw from 3 cells away (outside its `around` 2) each sure to kill
- **THEN** the AI picks the throw from outside the blast

#### Scenario: A small burst doesn't scare

- **WHEN** a fighter with only a melee strike stands next to a foe blobling fixture (`around` 1, 1d3 acid) 1 HP above
  the death line
- **THEN** the AI strikes it

#### Scenario: Into the crowd

- **WHEN** a fighter can kill a foe mech fixture with a ranged shot from outside its blast and two of the fighter's
  foes stand next to the mech
- **THEN** the move's `explain()` has a "sets off" part with a positive amount, and the move is worth more than the
  same shot on a mech fixture without a death action

#### Scenario: An ally in the blast

- **WHEN** the same shot would kill the mech with one of the fighter's allies next to it and nobody else caught
- **THEN** the "sets off" part has a negative amount

#### Scenario: No kill, no blast

- **WHEN** a fighter's blow on a full-HP mech fixture can't bring it below the death line
- **THEN** the move has no "sets off" part

### Requirement: Standing in a blast is exposure

A cell's cost in a move's place score SHALL include, for each other fighter with a death action whose area (fired
from their cells) would catch a fighter standing on the cell, the expected harm of that death action to the fighter
times that bearer's ripeness: the chance the bearer dies before the fighter's next turn, 0 for one whose HP is further
above the death line than the harm their foes can do in a round (by `threat()`), rising to 1 for one already below 0
HP and losing HP each round (bleeding). The bearer's side SHALL NOT matter: an ally's blast hurts as much. A move that
kills the bearer SHALL NOT also pay this for that bearer (the kill's own part prices it).

#### Scenario: Away from the bleeding mech

- **WHEN** a fighter with a ranged attack stands next to a foe mech fixture that is down and bleeding, 1 HP above the
  death line, and another foe stands in its range outside the blast
- **THEN** the AI's move ends on a cell outside the mech's blast

#### Scenario: A healthy mech is just a foe

- **WHEN** a mech fixture at full HP stands next to a cell
- **THEN** that cell's place score has no blast cost

#### Scenario: Nothing changes without death actions

- **WHEN** the frozen AI snapshots (whose fixtures have no death action) are checked
- **THEN** they match without a refreeze

