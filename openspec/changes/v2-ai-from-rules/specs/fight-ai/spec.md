## ADDED Requirements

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
out), a compulsion's worth (`compel_worth()` times the expected obeyed turns, `TURNED` per turn for a named
character), a pick-up's full `weapon_worth()`, getting up (8), catching breath when low (5, else 0.3), off balance in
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

### Requirement: Exact-chance playouts

The system SHALL play a move out by enumerating its dice through `resolve()` instead of sampling: `BranchDice`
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

## MODIFIED Requirements

### Requirement: Moves are scored by what they do to the target, signed by side

The system SHALL estimate a move's effect on its target from the rules' expectation of it (damage with exact hit and
crit odds from the current state, conditions weighted by `HARM`, disarm, a hold, a compulsion; healing, waking and
helpful conditions count negative, each as the change it makes to the target's trouble or as its strategy override)
and add it for an enemy and subtract it for an ally. The actor's own costs and gains (stamina, conditions on a miss,
self conditions, self damage, escaping a pin, range changes) SHALL count whoever the target is. The score SHALL come
with labelled parts that add up to it.

#### Scenario: Never attacks an ally

- **WHEN** a fighter has an ally and an enemy within reach
- **THEN** no strike on the ally ranks above a strike on the enemy, and the parts of every suggestion add up to its
  score

#### Scenario: Helps a downed ally up

- **WHEN** an ally is down and `help` can heal them back above 0 HP
- **THEN** `help` on the ally scores positively

#### Scenario: Unknown condition gets a weight

- **WHEN** a condition is not in `HARM`
- **THEN** its weight is derived from its attack and defense modifiers

### Requirement: Suggestions play the best moves out

The system SHALL rank every legal move by the heuristic, then play the profile's `top` best moves out (both
profiles: the 3 best) through the engine by exact branches (see "Exact-chance playouts"), and score each by the
weighted mean change of an evaluation of the scene. The evaluation SHALL count the potentials of the fighters within
the actor's neighbourhood, cached by the neighbourhood's state. The played-out moves SHALL come first, ordered by
that score plus their later-turn parts, followed by the rest by heuristic. The original scene SHALL be unchanged.

#### Scenario: Played out first

- **WHEN** suggestions are listed with the `DUEL` profile
- **THEN** the first three are marked `simulated` and keep their heuristic score aside; the rest keep heuristic order

#### Scenario: Lookahead leaves the scene alone

- **WHEN** suggestions are computed with an object on the ground
- **THEN** the fight state, both fighters and the ground are exactly as before

#### Scenario: Repeatable suggestions

- **WHEN** the same scene is asked twice
- **THEN** the ranking and scores are identical

### Requirement: Close playouts are ties the heuristic breaks

The system SHALL treat played-out moves whose score is within `EPS` (1e-9) of the best as tied with it; tied moves
SHALL be ordered by heuristic ahead of the rest and marked `tied`, and the whole group `tie_group`.

#### Scenario: Who a compulsion names

- **WHEN** two `choose` compulsion moves differ only by the named character and their playouts score the same
- **THEN** the heuristic order decides between them and the runner-up is marked `tied`

#### Scenario: A real difference is no tie

- **WHEN** break free and waiting differ by 0.01 in the playout
- **THEN** the better one comes first and neither is marked `tied`

### Requirement: Playouts roll the fight forward

The system SHALL, in each branch of a playout, resolve the actor's move and then play up to `depth` more turns in
turn order (the order the caller passes, else initiative order), every fighter picking with `choose()` through the
shared turn step `ai.play_turn()`, before evaluating the scene; a branch SHALL stop early once one side has nobody
able to act or the actor fled. Each played turn SHALL branch on its dice as the move does. `depth` SHALL come from
the profile: both `DUEL` and `FIGHT` play depth 2 (the reply and the actor's next move) of the 3 best moves, with today's
evaluation (chosen by measurement, recorded in the change's design); `depth=0` SHALL be the one-move playout. In a pruned scene only the
neighbourhood's members SHALL take turns in a playout. The original scene SHALL be unchanged.

#### Scenario: The reply is seen

- **WHEN** A's best one-move option leaves A open to a counter that drops A, and the playout depth is 2
- **THEN** the counter is played in the branches and that option scores below a safer one

#### Scenario: Depth zero is the move alone

- **WHEN** a suggestion is computed with depth 0
- **THEN** each played-out score is the weighted mean change of the evaluation over the move's own branches

#### Scenario: A decided fight stops

- **WHEN** the actor's move takes the last enemy down in a branch
- **THEN** that branch plays no further turns

#### Scenario: Repeatable

- **WHEN** the same scene is asked twice with depth 4
- **THEN** the ranking and scores are identical

### Requirement: Someone held down struggles while stamina lasts

The system SHALL treat stamina above half the maximum as spare for a fighter who is pinned or in a submission hold:
a move's stamina cost SHALL not count against them when they would still have half their stamina after paying. An
escape attempt (a move removing `pinned`) from a submission hold SHALL add its hit chance times what the hold would
cost them from then on (three turns of its end-of-turn damage, stamina and conditions, plus 10 when the holder's
move can choke them out), as a part about later turns, the facts the hold step reports. The played-out suggestion
counts the escape's exact chance, however small.

#### Scenario: A 1% escape beats waiting

- **WHEN** a fighter in a bear hug has 15 of 17 stamina and break free has about a 1% chance
- **THEN** the suggestion is break free

#### Scenario: Low stamina waits for the heuristic

- **WHEN** the same fighter has 4 stamina
- **THEN** the heuristic ranking (without playouts) puts waiting first; played out, the 1% escape, worth a hold, a pin
  and the choke, may still come first
