"""The fight AI: scores every legal move for a fighter and suggests the best one.

One brain for two jobs: rating.py plays both sides of its duels with it, and fight.py's "AI suggest" (key i)
picks an action and a target for the fighter whose turn it is (you still confirm with Act or Dry run).

The AI holds no model of the rules. What a move does comes from the rules themselves: R.expect() (expect.py) gives
the move's outcome classes (stopped on the way, a miss, each band of the attack margin) with their exact weights and
the facts each effect step expects in them (damage with its exact distribution, a condition, a hold, a compulsion, a
shove onto a cell that bites ...), and the playouts resolve the move through resolve() over every way its dice fall
(BranchDice, lookahead()). What stays here is strategy: who is an ally or an enemy, how far to take an enemy
(lethality), what an event is worth, where to stand, which fights to think about, what to do when a fight stalls.

How a move is scored (value()): roughly in HP of damage, one move ahead.
- Who the target is matters: allies (same side) and enemies. side_of(): the fight's override, else the sheet's
  `side`, else spawned creatures of one template share a side ("pack:<id>"), else everyone is on their own.
- Each fact the rules expect is worth() the change it makes to trouble() of whoever it happens to (HP lost, HARM of a
  condition, 6 for a pin, 8 for a hold, a point of stamina, half a held weapon's worth), added for an enemy and
  subtracted for an ally, so the quick score and evaluate() share one scale (a short list of strategy parts replaces
  that: a submission hit's share of the payoff, a compulsion's worth, picking an object up, getting up, catching
  breath, fleeing, a rescue). The actor's own costs and gains count whatever the target. Conditions take their
  weight from HARM (positive = bad for whoever gets it; guarding, bracing, bolstered and hastened are negative). A
  helpful condition on an ally is worth more when the ally is in reach of an enemy, little when they can't act.
- Someone held down with stamina to spare doesn't count what a move costs (stamina_cost()), and an escape attempt from
  a submission hold is worth its chance times what the hold would cost them from now on (hold_cost()): even a long
  shot beats waiting.
- A compulsion is worth the turns it is expected to last (the resist check, minus what is left of one already
  running) times what obeying takes away from the defender: their best move against their best obedient one
  (compel_worth_of(), which looks at the defender's options). A "choose" compulsion is tried on everyone it may
  name; sending the defender after an enemy of the actor is best.
- Lethality: how far a fighter takes an enemy (lethality_of(): the fight's override, else the sheet's
  `lethality`, else "down"). unconscious = stop when they can't act, down = stop when they're down (beating an
  unconscious one down is fine), dead = keep going on the downed. Harmful moves on an enemy who is done get
  DONE_PENALTY, so the AI turns to someone else (or waits) instead.
- With more than one enemy: the more hurt one is a better target (focus), and pulling a holder off an ally is
  worth a lot (rescue).

Where to stand (the grid): moves() lists Moves, an action with the cell the actor walks to first (free movement,
up to their speed), not only options() from where they stand. For each action and target it keeps the
DEST_PER_ACTION best cells by place_score() (a flank, a charge's run-up, a wall behind a shoved target, fewer enemies
able to reach them), a dash or a disengage with destinations of its own, and a few pure moves (a `wait` that goes
somewhere: the safest cell among several enemies, towards the exit for someone who wants to yield, towards the best
object, towards whoever holds an ally down). value() judges the move from its cell (the range, the flank and charge
bonuses through the odds) and adds Move.extra: the exposure of the end cell (exposure(): the enemies who can reach
it, by threat()) and what the move makes possible next turn, both marked LATER. potential() is what a fighter could
do this turn from where they stand with one free move.

suggest() ranks every legal (action, target) with the parts of each score, for explaining the pick, and then plays
the best SEARCH_TOP of them out through resolve() over every way the dice can fall (lookahead(): branches with exact
weights, equal ones merged, alike ones cut into DAMAGE_BANDS, at most MAX_BRANCHES), scoring the outcome with
evaluate(): that catches what the heuristic can't see (a pin now for a choke next turn, a wild swing that leaves the
actor exposed). Nothing is drawn: a suggestion is the same every time, and moves are tied only when their scores are
(within EPS). choose() is the duel version: heuristic only, always the best-valued move (measured in stronger-ai: the
lookahead bought no strength in duels at 8x the cost).
"""

from __future__ import annotations

import math
import os
import uuid
from collections import OrderedDict, namedtuple
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import expect as X
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.engine.steps.base import Expect
from fights.engine.steps.base import mean as dist_mean
from fights.engine.steps.objects import fail_chance, use_facts

if TYPE_CHECKING:
    import random
    import threading
    from collections.abc import Callable, Collection, Iterable, Iterator, Sequence

    from fights.engine.playpool import PlayoutPool
    from fights.engine.state import FightState

LETHALITY = R.LETHALITY
DEFAULT_LETHALITY = "down"
ATTITUDES = R.ATTITUDES
DEFAULT_ATTITUDE = R.DEFAULT_ATTITUDE
HARMLESS = frozenset(("passive", "avoiding", "follow"))  # attitudes that never attack: foes the AI turns to last
LEADS = frozenset(("aggressive", "defensive"))  # attitudes a follower follows (leader_of())
HARMFUL_CATEGORIES = frozenset(("strike", "grapple", "dirty", "improvised"))  # harmful(): on an enemy, an attack
ESCAPES = frozenset(("break_free", "back_off", "flee"))  # getting away from an enemy is never an attack (harmful())
FOLLOW_WORTH = 2.0  # a follower's walk to a cell next to their leader
AWAY_WORTH = 0.5  # a passive or avoiding fighter's step away from the enemies (beyond what the exposure says)
# what a condition is worth to whoever gets it, in HP of damage: positive = bad for them (a rough guide, not a rule)
HARM = {
    "dazed": 2.5,
    "winded": 1.5,
    "off_balance": 1.0,
    "blinded": 2.5,
    "rattled": 0.8,
    "cornered": 1.0,
    "prone": 3.0,
    "bleeding": 2.0,
    "burning": 3.5,  # per instance: more than bleeding, since it spreads and a cell can light it again
    "poisoned": 2.0,  # per instance, like bleeding
    "wet": 0.5,  # slippery; what it is worth against a fire comes from the burning it removes
    "pinned": 4.0,
    "unconscious": 10.0,
    "compelled": 2.0,
    "down": 10.0,
    "wounded": 3.0,
    "guarding": -0.3,
    "bracing": -0.2,
    "bolstered": -2.0,
    "slowed": 1.5,
    "rooted": 2.0,
    "hastened": -1.0,  # a gain: a sprint's burst of speed
    "bloodlust": -3.0,  # a gain: a stronger bolstered (a trait)
    "demoralized": 2.0,  # a loss: -2 to attack (a trait)
    **{f"{R.RESIST_PREFIX}{kind}": -1.5 for kind in R.DAMAGE_TYPES},  # a gain: a ward against one damage type
}
STAMINA_WEIGHT = 0.2  # value of one stamina point spent
DONE_PENALTY = 50.0  # harming an enemy who is already as far gone as the actor's lethality allows
RESCUE = 8.0  # pulling a holder off an ally
FOCUS = 1.0  # times the share of HP an enemy has lost: finish the hurt ones first (only with 2+ enemies)
BARE_HANDS = 2.0  # what a hit does without an object, roughly: an object is worth what it adds to that
MAX_WEAPON = 12.0
SIM_TOP = 5  # moves suggest() plays out when a profile leaves `top` unset
SIM_RUNS = 100  # runs per move (the same seeds for every move, so they are compared on the same dice)
SIM_SEED = 7919
NOISE = 2.0  # standard errors: closer playouts than this are a tie, which the heuristic breaks
RACE_RUNS = 20  # runs every played-out move gets before the ones clearly behind the best stop
TURNED = {"enemy": 1.0, "actor": 0.0, "ally": -1.5}  # per obeyed turn: who a "choose" compulsion sends them after
LOCK_WORTH = 8.0  # a submission locked on an enemy
PASS_OUT_WORTH = 10.0  # ... and choking them out (a submission with pass_out)
HOLD_TROUBLE = LOCK_WORTH  # being caught in a submission hold, for evaluate()
PROGRESS_TROUBLE = 5.0  # per point of submission progress against them (a step towards a lock or passing out)
PIN_TROUBLE = 6.0  # pinned by someone, on top of the condition: the setup for a choke or a beating
POSITION_WEIGHT = 1.0  # evaluate(): how much each side's potential at the current range counts, against trouble
HOLD_TURNS = 3  # turns a submission hold is expected to keep hurting someone who doesn't get out of it
LATER = "later: "  # a part of value() about the turns after this one: lookahead() can't see it, so it is added on
DEST_PER_ACTION = 3  # destinations kept for each (action, target): the best by place_score()
THEN_PER_ACTION = 2  # moves after the action kept for each (action, target, object, named): the best by exposure gained
MAX_CELLS = 10  # candidate cells (near a target or an object) tried per turn, before the legality check
POTENTIAL_CELLS = 2  # ... and when a potential() looks for the best cell to act from
FLANK_WORTH = 1.0  # place_score(): an ally on the far side of the target (+1 to hit, through the odds in value())
WALL_WORTH = 0.5  # place_score(): a shove from here ends against a wall (plus what that wall does: shoved_harm())
CHARGE_WORTH = 1.0  # place_score(): a charge with a straight run-up (+1 to hit, +1 damage)
EXPOSURE_WEIGHT = 0.5  # what each enemy who can reach the end cell costs, times their threat()
REACH_SHARE = 0.5  # ... for one who has to move to get next to it (one already adjacent counts in full)
COVER_SHARE = 0.2  # exposure(): a shot's threat taken off per point of the cell's cover against that shooter (below
#                    REACH_SHARE / 2: out of sight stays safer than high cover; never below out of reach)
THREAT_HIT = 0.6  # the chance threat() assumes for an enemy's best blow
# conditions that hold someone down or in place: an action with no damage that gives one is still a threat (control,
# threat_of()), by the condition's HARM
CONTROL = frozenset(("prone", "pinned", "rooted", "slowed"))
SNARE_HARM = HARM["rooted"]  # control: an action without damage that pulls the target into a clinch holds them there
GRIP_PART = LATER + "out of their grip"  # value(): breaking free of a clinch ends the holder's control (hold_threat())
WORDS = frozenset(("rattled", "compelled"))  # conditions that are only words: a move giving nothing else is idle
STEP_TIE = 0.01  # place_score(): fewer steps win a tie
HIGH_GROUND_WORTH = 0.5  # place_score(): a shot from a level above the target ("from above": +1 to hit, in the odds)
SHOT_CELLS = 2  # moves(): cells on another level than a target, in its sight and throw range, tried on top of `cells`
PERCH_SLACK = 3  # steps: a march heads for a perch (high ground to throw from) no more than this farther than the enemy
PERCH_WORTH = 1.0  # ... and that march is worth this much more than advancing on the enemy (a throw from above)
PERCH_MAPS = 4  # maps whose perches are kept (perches()); emptied when full
_PERCHES: dict = {}  # id(grid) -> (grid, {enemy cell: [perches]})
THROWN = frozenset(("throwable", "ranged"))  # an object with one of these tags can be thrown or shot from a perch
HAZARD_WEIGHT = 1.0  # place_score(): times the expected cost of the destination's cell effects (0 = ignore terrain)
EXIT_WORTH = 2.0  # per speed's worth of ground gained towards an exit, for someone who wants to yield
OBJECT_DISCOUNT = 0.5  # an object that is a turn or more away is worth this share of its weapon_worth() per turn
SWAP_PRICE = 0.5  # a draw is worth what the drawn object adds over the held one, less this: no swapping back and forth
STASH_SHARE = 0.5  # a stash is worth this share of what the object would be worth in hand (it may be drawn later)
# gear_worth(): what wearing a piece is worth, per damage type it halves, per damage type it stops, of a roll mod and
# of a stat bonus, and an immunity's share of the harm of the condition it stops (a resistance: that times its pass
# chance). Worn for the rest of the fight: twice the design's first figures, so a helmet beats a turn's walk towards a
# distant enemy
GEAR_RESISTANT, GEAR_TYPE_IMMUNE, GEAR_MOD, GEAR_STAT, GEAR_IMMUNE = 3.0, 5.0, 0.8, 0.6, 0.4
RESCUE_DISCOUNT = 0.5  # getting next to whoever holds an ally down: this share of RESCUE
DRAG_DISCOUNT = 0.7  # a drag to a wall: this share of what the slam it sets up is worth
NEXT_TURN = 0.8  # what a blow that a move makes possible next turn counts, against one this turn
CLOSE_FLOOR = 0.5  # closing in is worth at least this share of the actor's own threat(), even against a harder hitter
YIELD_FLEE = 6.0  # fleeing for someone who wants to yield, when the exit is at hand
SMALL = 6  # fighters within the horizon (the actor included) up to which the FIGHT profile prunes nothing
K_ENEMIES = 5  # the FIGHT profile's neighbourhood: this many nearest enemies (by path steps) ...
K_ALLIES = 2  # ... and this many nearest allies, plus whoever holds or is held by them
K_HELP = 3  # ... and this many nearest allies who need help (down, held down, compelled)
K_HURT = 2  # ... the most hurt allies (a heal is worth walking to) ...
K_WEAK = 2  # ... and the weakest enemies (their hit points as a share of the maximum)
WIDE = 1  # FIGHT: a move is also played out among the shooters (1) and the fighters near where it ends (2): play_view()
# FIGHT: work (value() and playout calls) one suggestion may cost before it cuts back (the benchmark scenes use at
# most about 20_000)
MAX_UNITS = 15_000
ADVANCE_WORTH = 1.0  # walking up to the nearest enemy: as much as a dash's closer-for-next-turn worth, times this
ADVANCE_FLOOR = 1.0  # ... and at least this while no blow is possible this turn: a free move beats waiting
QUIET_ROUNDS = 2  # the fight screen's stall clock: from this many quiet rounds in a row, idle moves cost more
STALL_STEP = 1.0  # ... STALL_STEP per quiet round from QUIET_ROUNDS on (1, 2, 3 ...): suggest(..., stall=)
STALLING = "stalling"  # the part an idle move loses while the fight stalls (added to its playout runs too)
SCENERY = True  # fixtures (R.fixed(): a blade trap, a turret) are hazards, not goals (False: the AI before
# ai-traps-as-scenery, kept for the strength gate: `--param SCENERY=false,true`)
TRAP_TURNS = 3  # breaking a fixture: the turns its threat would otherwise go on, what its HP taken away is worth
TRAP_PART = LATER + "breaks the trap's threat"  # value()'s one part for harm on a fixture (the playouts can't see it)
EPS = 1e-9  # a score part smaller than this is rounding noise
LOW_STAMINA = 3  # catching breath: stamina at or below this is low (or below a third of the maximum)
STEP_IN_DIST = 2  # a closing action from this far (cells) steps in before the roll (engage_cell())
NEAR_TARGET = 2  # moves(): cells this close to a target are candidates (cells)
LATER_DEPTH = 2  # play_out(): a rollout shallower than this keeps the LATER parts (it doesn't see those turns)
CUT_TOP = 3  # suggest_near(): the moves a sampled suggestion over its work limit still plays out, at the fewest
CUT_BRANCHES = 4  # suggest_near(): the branches a suggestion over its work limit still keeps, at the fewest


# A budget profile says how much of the scene one suggestion looks at and how hard it plays. DUEL is the whole scene,
# no pruning (the CLI, small scenes, tests). FIGHT looks at the fighters within the
# horizon only (twice the actor's speed plus a step, plus `pad`, a throw's reach) and, when more than `small` of
# them are there, at the `k_enemies` nearest enemies, the `k_allies` nearest allies and whoever holds or is held by
# them; `race` stops the playouts of a move that falls clearly behind where it prunes (beyond `small`), `race_small`
# in the scenes it doesn't prune too; `max_units` is the work it may cost where it prunes. `top` moves are played out
# `runs` times each, sampled on a seeded `Dice` with named rolls (None: SIM_TOP / SIM_RUNS as they are when it plays).
# A playout goes on for `depth` more turns after the actor's move (play_turn(), everyone on choose(); 0: the move
# alone), and is scored by evaluate() with these switches: `later` False drops value()'s LATER parts once the rollout
# sees those turns (depth >= 2), `weight` is the position term's (None: POSITION_WEIGHT), `score` "trouble" (today)
# or "hp" (the control: HP shares only, no position, no LATER). `exact` plays the moves out by exact branches instead
# (lookahead_exact(): no seeds, no runs; at most `branches` (MAX_BRANCHES) of them, alike ones cut into `bands`
# (DAMAGE_BANDS)): measured at v2-ai-from-rules' checkpoint, it stays off (design.md).
Budget = namedtuple(
    "Budget",
    "name k_enemies k_allies small pad race max_units top runs race_small depth later weight score"
    " exact branches bands",
    defaults=(None, None, False, 0, True, None, "trouble", False, None, None),
)
# the sampled playouts chosen at deeper-ai-search's checkpoint, kept at v2-ai-from-rules: the reply is played (depth 1),
# 10 runs of the 3 best moves, today's evaluation
SEARCH_DEPTH, SEARCH_RUNS, SEARCH_TOP = 1, 10, 3
MAX_BRANCHES = 16  # exact playouts: branches a played-out move keeps (after merging and coarsening); the lightest go
DAMAGE_BANDS = 2  # ... alike branches (same but for HP and stamina) are cut into at most this many weight bands
EXACT_DEPTH = 2  # ... the depth that measured best with them
DUEL = Budget(
    "duel",
    None,
    None,
    0,
    0,
    race=False,
    max_units=None,
    top=SEARCH_TOP,
    runs=SEARCH_RUNS,
    race_small=True,
    depth=SEARCH_DEPTH,
)
FIGHT = Budget(
    "fight",
    K_ENEMIES,
    K_ALLIES,
    SMALL,
    R.THROW_RANGE,
    race=True,
    max_units=MAX_UNITS,
    top=SEARCH_TOP,
    runs=SEARCH_RUNS,
    race_small=True,
    depth=SEARCH_DEPTH,
)
# inside suggest(): [units], what value() and the playouts count; per context, so two suggestions in two threads
# (or a pool worker and its caller) never share or reset each other's count
_WORK: ContextVar[list[int] | None] = ContextVar("work", default=None)
# inside suggest(..., cancel=): the flag a caller sets to stop it (checked where the work is counted: Cancelled)
_CANCEL: ContextVar[threading.Event | None] = ContextVar("cancel", default=None)
# inside rank_moves() for a march: (the actor, the far enemies they walk to)
_MARCH: ContextVar[tuple | None] = ContextVar("march", default=None)

# a legal move: the action, who it is aimed at, the object to pick up, who a "choose" compulsion names; `to` is the
# cell the actor moves to first (for a dash or a disengage, where it takes them; for a drag, where it goes), `away`
# and `land` the slip-away and landing cells (None: the engine's pick); `extra` the (label, amount) parts the move's
# place adds to value(), `note` how explain() names the move; `then` the cell the actor moves to after the action;
# `aim` the cell an area action is aimed at (its target is None: it catches whoever is in the area); `targets` and
# `aims` each hit's target and each shell's aim of an action of several hits that spreads them (None: all on the one)
Move = namedtuple(
    "Move",
    "action target object compel_target to away land extra note then aim targets aims",
    defaults=(None, None, None, (), None, None, None, None, None),
)


def harm_of(cond: str) -> float:
    """What condition `cond` is worth to whoever gets it, in HP (HARM, else judged by its modifiers)."""
    if cond in HARM:
        return HARM[cond]
    atk, dfn, _ = R.CONDITIONS.get(cond, (0, 0, None))  # a new condition: judge it by its modifiers
    return -(atk + dfn) / 2 if atk or dfn else 0.5


def dmean(spec: str | None) -> float:
    """The mean roll of a dice spec like "2d6" (0 for none)."""
    return dist_mean(D.sum_dist(spec)) if spec else 0.0


def repositions(a: dict) -> bool:
    """Whether a hit of `a` changes the range of the pair (a clinch, a throw, a slip, a dash, a disengage, a push)."""
    return bool(Q.set_range(a) or Q.move(a) or Q.push(a))


def hit_chance(a: dict, actor: dict, target: dict, scene: Sequence[dict] = (), grid: dict | None = None) -> float:
    """The chance `a` lands on `target` from where they stand now, exact (1 for an action with no roll)."""
    if Q.auto(a):
        return 1.0
    op = R.opposed_scene(actor, a, target, scene, grid=grid)
    return D.hit_chance(op.atk - op.dfn)


# --------------------------------------------------------------------------- sides and lethality


side_of = R.side_of  # the engine's (zone of control needs them); kept here for the AI's callers
allied = R.allied


def lethality_of(c: dict, lethal: dict | None = None) -> str:
    """How far `c` takes an enemy: the fight's override (by fighter id), else the sheet's `lethality`, else down."""
    v = (lethal or {}).get(R.fid(c)) or c.get("lethality") or DEFAULT_LETHALITY
    return v if v in LETHALITY else DEFAULT_LETHALITY


def done_with(target: dict, level: str) -> bool:
    """`target` is as far gone as an attacker with this lethality takes anyone."""
    if level == "unconscious":
        return not R.can_act(target)
    if level == "down":
        return R.st(target)["hp"] <= 0
    return R.dead(target)


def goal_hp(target: dict, level: str) -> float:
    """HP the target has to reach for the attacker to be done with them (0 = down, below -max/2 = dead)."""
    return -R.st(target)["max_hp"] / 2 - 1 if level == "dead" else 0


def real_foe(actor: dict, o: dict, sides: dict | None = None) -> bool:
    """Whether `o` is an enemy to fight: not allied, and not a fixture.

    `o` is an enemy to fight: not allied, and not a fixture (R.fixed(): a trap is part of the ground, worth
    avoiding, worth breaking only for the threat it takes away, see trap_worth()). allied() is still what says who
    threatens whom and who can be attacked: a trap is an enemy for exposure, threat and legality.
    """
    return not allied(actor, o, sides) and not (SCENERY and R.fixed(o))


def live_foes(actor: dict, scene: Sequence[dict], sides: dict | None = None, lethal: dict | None = None) -> list:
    """The real enemies on the grid the actor isn't done with: the ones worth walking towards.

    The real enemies (real_foe(): no fixtures) on the grid the actor isn't done with (done_with() at the actor's
    lethality): the ones worth walking towards. A body nearby is no goal, and doesn't count as an enemy within the
    horizon; nor does a trap.
    """
    level = lethality_of(actor, lethal)
    return harmless_last(
        [o for o in scene if o is not actor and R.on_grid(o) and real_foe(actor, o, sides) and not done_with(o, level)]
    )


# --------------------------------------------------------------------------- attitudes (ai-attitudes)

_ATTITUDES: ContextVar[dict | None] = ContextVar("attitudes", default=None)  # the fight's overrides (attitudes_in())
_ALL_AGGRESSIVE: ContextVar[bool] = ContextVar("all_aggressive", default=False)  # inside all_aggressive()


@contextmanager
def attitudes_in(attitudes: dict | None) -> Iterator[None]:
    """The fight's attitude overrides (by fighter id) for everything the AI does inside; None keeps the ones in force.

    The entry points (suggest(), moves(), choose(), play_turn() ...) take them as `attitudes` and set them here, so
    the playouts and everything else below read them without a parameter of their own.
    """
    if attitudes is None:
        yield
        return
    token = _ATTITUDES.set(attitudes)
    try:
        yield
    finally:
        _ATTITUDES.reset(token)


_AREA_SCENE: ContextVar[Sequence[dict] | None] = ContextVar("area_scene", default=None)  # inside area_scene_in()


@contextmanager
def area_scene_in(scene: Sequence[dict] | None) -> Iterator[None]:
    """Everyone an area may catch, for the actor's own ranking inside (None: the scene each call is given).

    A FIGHT suggestion scores its moves among the neighbourhood only (neighbourhood()); an area aimed into a crowd
    would then count the few members it catches and none of the rest. suggest_near() sets the whole scene here
    around the actor's ranking (never around the playouts: they play copies of the members only), so area_moves()
    aims and area_parts() counts as the blast would land.
    """
    token = _AREA_SCENE.set(scene)
    try:
        yield
    finally:
        _AREA_SCENE.reset(token)


def catchable(scene: Sequence[dict]) -> Sequence[dict]:
    """Whom an area may catch: the scene area_scene_in() set, else `scene`."""
    wide = _AREA_SCENE.get()
    return scene if wide is None else wide


@contextmanager
def all_aggressive() -> Iterator[None]:
    """Every fighter plays aggressive while inside, whatever the sheets and the overrides say (the strength rating)."""
    token = _ALL_AGGRESSIVE.set(True)
    try:
        yield
    finally:
        _ALL_AGGRESSIVE.reset(token)


def attitude_of(c: dict, attitudes: dict | None = None) -> str:
    """How the AI plays `c`: the fight's override (by fighter id), else the sheet's `attitude`, else aggressive.

    `attitudes` None reads the overrides in force (attitudes_in()); an unknown value is aggressive.
    """
    if _ALL_AGGRESSIVE.get():
        return DEFAULT_ATTITUDE
    over = _ATTITUDES.get() if attitudes is None else attitudes
    v = (over.get(R.fid(c)) if over else None) or c.get("attitude") or DEFAULT_ATTITUDE
    return v if v in ATTITUDES else DEFAULT_ATTITUDE


# --------------------------------------------------------------------------- goals (goal-zones)

_GOALS: ContextVar[dict | None] = ContextVar("goals", default=None)  # the fight's goal zones (goals_in())
GOAL_STEP = 0.5  # "advancing on the goal": per path step (cost) gained towards the goal zone (negative: lost)
GOAL_ARRIVE = 2.0  # "reaches the goal": a move that ends in the zone, on top of its steps
GOAL_LEAVE = 5.0  # "leaves the goal": a move out of the zone the fighter is in (more than a full move's progress)
GOAL_ADVANCE = "advancing on the goal"  # the goal's parts (Move.extra), added on to every playout run too
GOAL_REACHED = "reaches the goal"
GOAL_LEFT = "leaves the goal"
GOAL_LABELS = frozenset((GOAL_ADVANCE, GOAL_REACHED, GOAL_LEFT))


@contextmanager
def goals_in(goals: dict | None) -> Iterator[None]:
    """The fight's goal zones (by fighter id) for everything the AI does inside; None keeps the ones in force.

    A goal is a zone as a scenario writes it ([x1, y1, x2, y2] or with a 5th number, its level). The entry points
    take them as `goals` next to `attitudes` and set them here, as attitudes_in() does.
    """
    if goals is None:
        yield
        return
    token = _GOALS.set(goals)
    try:
        yield
    finally:
        _GOALS.reset(token)


def goal_of(c: dict, goals: dict | None = None) -> list | None:
    """`c`'s goal zone as the scenario writes it: the fight's (by fighter id), None for none.

    Only an aggressive or defensive fighter has one (a passive, avoiding or follow fighter plays their attitude); none
    inside all_aggressive() (a rating). `goals` None reads the ones in force (goals_in()).
    """
    if _ALL_AGGRESSIVE.get():
        return None
    over = _GOALS.get() if goals is None else goals
    zone = over.get(R.fid(c)) if over else None
    if not zone or attitude_of(c) not in LEADS:
        return None
    return list(zone)


def goal_rect(zone: Sequence[int], grid: dict) -> tuple[int, int, int, int] | None:
    """A goal zone as engine cells of `grid` (x1, y1, x2, y2, corners in order); None when the map has no such level."""
    try:
        x1, y1, x2, y2 = R.zone_to_cells(zone, grid)
    except ValueError:
        return None
    return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)


def in_goal(cell: Sequence[int] | None, n: int, rect: Sequence[int]) -> bool:
    """Whether an n x n footprint with top-left `cell` overlaps the engine rect `rect` (a 1-cell fighter: is in it)."""
    if cell is None:
        return False
    x, y = int(cell[0]), int(cell[1])
    return x <= rect[2] and x + n - 1 >= rect[0] and y <= rect[3] and y + n - 1 >= rect[1]


class GoalView:
    """moves()'s view of the actor's goal: where it is, how far they are from it, the parts of a move's end cell.

    `parts(d)`: "advancing on the goal" (GOAL_STEP per path step gained, negative for steps lost) and "reaches the
    goal" (GOAL_ARRIVE) for a fighter not in the zone, "leaves the goal" (-GOAL_LEAVE) for one in it whose move ends
    out of it; () for staying put. `worth(d)` is their sum.
    """

    def __init__(self, actor: dict, rect: tuple[int, int, int, int], grid: dict, start: tuple[int, int]) -> None:
        """The goal `rect` (engine cells) of `actor`, who stands on `start` on `grid`."""
        self.n, self.rect, self.start = R.foot(actor), rect, start
        self.field = R.zone_steps(
            grid, rect, self.n, jump=R.jump_costs(actor), drop=R.can_drop(actor)
        )  # a gap it can jump is a way across, a pit it can drop into a way down
        self.inside = in_goal(start, self.n, rect)
        self.here = self.field.get(start, R.UNREACHABLE)

    def steps(self, d: tuple[int, int]) -> int:
        """Path steps (cost) from `d` to the zone, R.UNREACHABLE for no way."""
        return self.field.get(tuple(d), R.UNREACHABLE)

    def line(self, d: tuple[int, int]) -> int:
        """How far `d` strays from the straight way in: its squared distance to the zone's cell nearest `start`.

        The walks' tie-break among cells as many path steps from the zone (moving diagonally costs a step, so there
        are many): each fighter goes in straight from where they stand, instead of a row-order tie drawing everyone
        to the map's top edge.
        """
        x1, y1, x2, y2 = self.rect
        gx, gy = min(max(self.start[0], x1), x2), min(max(self.start[1], y1), y2)
        return (d[0] - gx) ** 2 + (d[1] - gy) ** 2

    def parts(self, d: tuple[int, int]) -> tuple:
        """The goal's parts of a move that ends on `d` (see the class)."""
        d = tuple(d)
        if d == self.start:
            return ()
        if self.inside:
            return () if in_goal(d, self.n, self.rect) else ((GOAL_LEFT, -GOAL_LEAVE),)
        after = self.steps(d)
        if after >= R.UNREACHABLE or self.here >= R.UNREACHABLE:
            return ()
        out: tuple = ()
        if after != self.here:
            out += ((GOAL_ADVANCE, GOAL_STEP * (self.here - after)),)
        if in_goal(d, self.n, self.rect):
            out += ((GOAL_REACHED, GOAL_ARRIVE),)
        return out

    def worth(self, d: tuple[int, int]) -> float:
        """The sum of parts(d)."""
        return sum(x for _, x in self.parts(d))


def goal_view(actor: dict, grid: dict, start: tuple[int, int] | None) -> GoalView | None:
    """The actor's GoalView on `grid`, None with no goal (goal_of()), no cell, or a zone the map hasn't got."""
    zone = goal_of(actor)
    if zone is None or start is None:
        return None
    rect = goal_rect(zone, grid)
    return None if rect is None else GoalView(actor, rect, grid, tuple(start))


def goal_sum(parts: Sequence[tuple[str, float]] | None) -> float:
    """What the goal's parts of a move add up to (the playouts add it on: evaluate() doesn't see where a goal is)."""
    return sum(x for label, x in parts or () if label in GOAL_LABELS)


def heads_for_goal(m: Move | dict) -> bool:
    """The move gains ground towards its fighter's goal (a positive "advancing on the goal" part)."""
    parts = m.get("parts") if isinstance(m, dict) else m.extra
    return any(label == GOAL_ADVANCE and x > 0 for label, x in parts or ())


def harmless_last(foes: list) -> list:
    """`foes` without those who never attack (passive, avoiding, follow) while anyone else is among them."""
    fighting = [o for o in foes if attitude_of(o) not in HARMLESS]
    return fighting if fighting else foes


def leader_of(c: dict, scene: Sequence[dict], sides: dict | None = None) -> dict | None:
    """Whom a follower stays with: the nearest fighter on the map on their side who is aggressive or defensive.

    Ties by id; None when there is nobody (the follower then plays as avoiding: heads_out()).
    """
    pos = R.position(c)
    near = [
        o
        for o in scene
        if o is not c
        and R.on_grid(o)
        and not R.dead(o)
        and not R.fixed(o)
        and allied(c, o, sides)
        and attitude_of(o) in LEADS
    ]
    return min(near, key=lambda o: (R.dist_to_cell(o, pos) if pos else 0, R.fid(o)), default=None)


def heads_out(c: dict, scene: Sequence[dict] = (), sides: dict | None = None) -> bool:
    """Whether `c` is on the way out: wants to yield (wants_out()), avoiding, or following with no leader on the map."""
    if wants_out(c):
        return True
    att = attitude_of(c)
    return att == "avoiding" or (att == "follow" and leader_of(c, scene, sides) is None)


def victims(m: Move, actor: dict, scene: Sequence[dict], sides: dict | None = None, grid: dict | None = None) -> list:
    """The enemies move `m` attacks (harmful()): its target, or the enemies its area catches."""
    a = m.action
    if Q.area(a):
        g = grid or R.default_grid()
        cells = R.area_cells(actor, a, m.aim, g)
        caught = R.caught_in(actor, cells, R.area_origin(actor, a, m.aim), scene)
        return [o for o in caught if not allied(actor, o, sides)]
    t = m.target
    if t is None or t is actor or a.get("target", "opponent") == "self" or allied(actor, t, sides):
        return []
    return [t] if attacks(a, actor, t, scene, sides) else []


def attacks(a: dict, actor: dict, t: dict, scene: Sequence[dict], sides: dict | None = None) -> bool:
    """Whether opponent action `a` on `t` is an attack, whichever side `t` is on.

    An attack: category strike, grapple, dirty or improvised, or a movement that shoves, drags or gives a harmful
    condition (a trip, a press). Breaking free, backing off, fleeing, pulling someone off an ally of the actor and
    help (recovery: helping up, patching up, a consumable used on them, a buff) are not. victims() counts it on an
    enemy; options() never offers it on an ally.
    """
    if a["id"] in ESCAPES:
        return False
    if Q.interrupt(a) and any(_holds_ally(actor, t, o, sides) for o in scene):
        return False  # pulling someone off an ally is a rescue
    cat = a.get("category")
    if cat in HARMFUL_CATEGORIES:
        return True
    shoves = Q.push(a) or Q.drag(a)
    hurts = any(harm_of(e.cond) > 0 for slot in ("on_hit", "on_crit") for e in Q.conditions(a, slot))
    return cat == "movement" and bool(shoves or hurts)


def _holds_ally(actor: dict, holder: dict, o: dict, sides: dict | None) -> bool:
    if o is actor or o is holder or not allied(actor, o, sides):
        return False
    held = R.hold_on(o)
    return R.pinned_by(o) == R.fid(holder) or bool(held and held["holder"] == R.fid(holder))


def harmful(m: Move, actor: dict, scene: Sequence[dict], sides: dict | None = None, grid: dict | None = None) -> bool:
    """Whether move `m` attacks an enemy.

    Its action targets an enemy with category strike, grapple, dirty or improvised (or is a movement that shoves,
    drags or gives them a harmful condition: a trip, a press), or it is an area action whose area holds an enemy.
    Breaking free, backing off, fleeing, pulling someone off an ally, help and every self action are harmless.
    """
    return bool(victims(m, actor, scene, sides, grid))


def by_attitude(
    out: list[Move],
    actor: dict,
    scene: Sequence[dict],
    *,
    sides: dict | None,
    grid: dict | None,
    level: str,
    march: Sequence[dict] | None = None,
) -> list[Move]:
    """moves() as the actor's attitude allows (the design's table), harmless foes last for everyone.

    Whatever the attitude, a move whose every enemy harmed is a harmless one (passive, avoiding, follow) is left out
    while a live foe who fights back is on the map. Defensive: an attack only on an enemy within reach from where
    they stand or one in their `provoked_by`, and no move that ends nearer an enemy who isn't. Passive, avoiding and
    follow: no attack, no closing in on an enemy, no march; `flee` only on the way out (heads_out(); passive only
    when they want to yield).
    """
    pool = list(scene) + [o for o in march or () if all(o is not c for c in scene)]
    foes = [
        o for o in pool if o is not actor and R.on_grid(o) and real_foe(actor, o, sides) and not done_with(o, level)
    ]
    fights = [o for o in foes if attitude_of(o) not in HARMLESS]
    spare = {id(o) for o in foes if attitude_of(o) in HARMLESS} if fights else set()
    att = attitude_of(actor)
    if att == DEFAULT_ATTITUDE and not spare:
        return out
    keep = []
    for m in out:
        hit = victims(m, actor, scene, sides, grid) if spare or att != DEFAULT_ATTITUDE else []
        if spare and hit and all(id(o) in spare for o in hit):
            continue
        if att == "defensive":
            ok = _defensive_ok(m, hit, actor, foes, grid)
        elif att in HARMLESS:
            ok = not hit and _harmless_ok(m, actor, pool, sides, att)
        else:
            ok = True
        if ok:
            keep.append(m)
    return keep


def _defensive_ok(m: Move, hit: list, actor: dict, foes: list, grid: dict | None) -> bool:
    grudge = set(R.provoked_by(actor))
    start = R.position(actor)
    stays = m.to is None or start is None or tuple(m.to) == tuple(start)
    for o in hit:
        if R.fid(o) not in grudge and not (stays and _in_reach(actor, o, grid)):
            return False
    if Q.flee(m.action) or start is None:
        return True
    t = m.target
    closes = Q.closing(m.action) or Q.move(m.action) == "dash"
    if closes and t is not None and t in foes and R.fid(t) not in grudge and not _in_reach(actor, t, grid):
        return False  # closing in on someone who never attacked them
    end = tuple(m.then or m.to or start)
    if end == tuple(start) or heads_for_goal(m):  # a defensive fighter with a goal marches on it (goal-zones)
        return True
    return all(R.fid(o) in grudge or R.dist_to_cell(o, end) >= R.dist_to_cell(o, start) for o in foes if R.position(o))


def _in_reach(actor: dict, o: dict, grid: dict | None) -> bool:
    d = R.fighter_dist(actor, o, grid or R.default_grid())
    return d is not None and d <= 1


def _harmless_ok(m: Move, actor: dict, pool: list, sides: dict | None, att: str) -> bool:
    a = m.action
    if Q.flee(a):
        return wants_out(actor) or (att != "passive" and heads_out(actor, pool, sides))
    if marches(m):
        return False
    t = m.target
    closes = Q.closing(a) or Q.move(a) == "dash"
    return not (closes and t is not None and t is not actor and not allied(actor, t, sides))


def marches(m: Move | dict) -> bool:
    """The move walks up to an enemy: it carries advance()'s "advancing on" part (_walker_goal()).

    A big fight scores a far fighter's moves on their neighbourhood only (suggest_near()), so the enemy marched to
    may not be in that scene: the part says it is a march wherever it was scored.
    """
    parts = m.get("parts") if isinstance(m, dict) else m.extra
    return any(label.startswith(f"{LATER}advancing on") or perching(label) for label, _ in parts or ())


def perching(label: str) -> bool:
    """`label` is the part of a march to a perch (_perch_goal()): "later: up to the mezzanine to throw at B"."""
    return label.startswith(f"{LATER}up to ") and " to throw at " in label


def idle(
    m: Move | dict,
    actor: dict,
    scene: Sequence[dict] = (),
    sides: dict | None = None,
    lethal: dict | None = None,
    *,
    grid: dict | None = None,
) -> bool:
    """Whether the move brings the fight no further (a self action that gets them no closer).

    The move brings the fight no further: a self action (no move, flee, pick-up, heal, nor getting rid of a
    harmful condition; resting only while the actor has half their stamina or more) that doesn't take them closer,
    by path steps, to the nearest live foe (live_foes()). Opponent actions are not idle, unless their only effect on
    the target is words (words_only(): a taunt's `rattled`, a compulsion): those count like a self action, judged
    by where the move leaves the actor (after its move after the action, `then`). `m` is a Move or a suggest()
    entry. Structural, so a sheet's own cover up counts without being listed.
    """
    a, to = (m["action"], m.get("to")) if isinstance(m, dict) else (m.action, m.to)
    if a.get("target", "opponent") != "self":
        if not words_only(a):
            return False
        to = (m.get("then") if isinstance(m, dict) else m.then) or to
    # walking up to an enemy (marches()) or towards the goal is progress, even one beyond the scene this move was
    # scored in
    moving = (Q.move, Q.flee, Q.picks_up, Q.heal, Q.uses_held, Q.draws, Q.wears)
    if marches(m) or heads_for_goal(m) or any(f(a) for f in moving):
        return False
    if any(harm_of(c) > 0 for c in Q.removes(a, "self")):
        return False
    s = R.st(actor)
    if Q.stamina_gain(a) and s["stamina"] < s["max_stamina"] / 2:
        return False
    start = R.position(actor)
    if to is None or start is None or tuple(to) == tuple(start):
        return True
    grid = grid or R.default_grid()
    best_from = best_to = R.UNREACHABLE
    for o in live_foes(actor, scene, sides, lethal):
        field = R.path_steps(grid, R.position(o), R.foot(actor))
        best_from = min(best_from, field.get(tuple(start), R.UNREACHABLE))
        best_to = min(best_to, field.get(tuple(to), R.UNREACHABLE))
    return not best_to < best_from


def words_only(a: dict) -> bool:
    """Whether opponent action `a` does nothing to its target but words: WORDS conditions, a compulsion.

    Nothing done to them besides conditions (Q.affects_target(): damage, a move, a shove, a clinch, a hold ...) and
    every condition it gives on a hit or a crit is one of WORDS (a taunt's `rattled`);
    a compulsion is words too. An action that gives nothing at all isn't.
    """
    if Q.affects_target(a):
        return False
    conds = [e.cond for slot in ("on_hit", "on_crit") for e in Q.conditions(a, slot)]
    return bool(conds or Q.compel(a)) and all(c in WORDS for c in conds)


# --------------------------------------------------------------------------- actions


def actions_for(c: dict, pool: list[dict]) -> list:
    """Like R.all_actions, but with the common pool given (the editor's unsaved edits count)."""
    own = {a["id"]: a for a in c.get("actions", [])}
    if R.fixed(c):  # a fixture has its own moves only
        return list(own.values())
    kind = R.creature_type(c)
    merged = [
        own.pop(a["id"]) if a["id"] in own else a
        for a in pool
        if a["id"] in own or kind in a.get("requires", {}).get("self_type", R.CREATURE_TYPES)
    ]
    return merged + list(own.values())


_CACHE: ContextVar[dict | None] = ContextVar("situation", default=None)  # inside situation(): threat(), ...


@contextmanager
def situation() -> Iterator[None]:
    """One suggestion's scope: what only depends on the sheets is computed once per sheet.

    One suggestion's scope: sheets' actions and stats don't change during it, so what only depends on them
    (all_actions(), threat(), weapon_worth()) is computed once per sheet. Reentrant.
    """
    token = _CACHE.set({}) if _CACHE.get() is None else None
    try:
        with X.memo():
            yield
    finally:
        if token is not None:
            _CACHE.reset(token)


def sheet_key(c: dict) -> tuple:
    """Who a cached figure is for: the actions and stats objects forks share with their originals, and the type."""
    return id(c.get("actions")), id(c["stats"]), R.creature_type(c)


def weapon_worth(actor: dict, obj: dict, acts: list[dict] | None = None) -> float:
    """What holding `obj` is worth to `actor`: what a hit with it adds to bare hands.

    What holding `obj` is worth to `actor`: what a hit with it adds to bare hands (thrown, if the actor's only
    way to use it is throwing it), more for a ranged weapon they can shoot (it works at any range). Nothing if
    none of their actions can use it.
    """
    memo = _CACHE.get()
    if memo is None or acts is not None:
        return worth_of(actor, obj, acts)
    key = (sheet_key(actor), tuple(sorted((k, repr(v)) for k, v in obj.items() if k != "at")))
    worth = memo.setdefault("worth", {})
    if key not in worth:
        worth[key] = worth_of(actor, obj, None)
    return worth[key]


def worth_of(actor: dict, obj: dict, acts: list[dict] | None = None) -> float:
    """weapon_worth() without the cache."""
    acts = R.all_actions(actor) if acts is None else acts
    tags = set(obj.get("tags", []))
    if R.MONEY in tags or R.CONTAINER in tags:  # money does nothing in a fight; a container is never held
        return 0.0
    uses = [a for a in acts if Q.held_damage(a) and a.get("requires", {}).get("holding_tag") in (None, *tags)]
    if not uses:
        return 0.0
    thrown = all(Q.thrown(a) for a in uses)
    spec = obj.get("damage_stat") or next((Q.damage_stat(a) for a in uses if Q.damage_stat(a)), "STR")
    per_hit = dmean(R.held_dice(obj, thrown=thrown)) + (R.stat(actor, spec) - 4) // 2
    worth = max(0.5, per_hit - BARE_HANDS)
    if "ranged" in tags and any(a.get("requires", {}).get("holding_tag") == "ranged" for a in uses):
        worth *= 1.5
    return min(worth, MAX_WEAPON)


# --------------------------------------------------------------------------- what the rules expect, in worth

FINISH_WORTH = 6.0  # "can finish them": the damage brings the enemy to the goal HP
GETTING_UP = 8.0  # a prone actor getting up (tempo, not a snapshot of trouble)
LOW_BREATH = 5.0  # catching breath when low on stamina ...
SPARE_BREATH = 0.3  # ... else
BREATH = 4  # the stamina the common catch_breath gives before END: LOW_BREATH is the worth of that much when low
FLEE_AGAINST = -20.0  # fleeing from a fight one doesn't want out of

# a Part: its label, its amount for the actor, its style knob, and what it adds to the harm done to an enemy
Part = namedtuple("Part", "label amount knob harm", defaults=(None, 0.0))
# what a fact is judged against: the move's actor, its target, the scene around them and what the move is
Look = namedtuple(
    "Look", "actor target scene sides lethal a obj ct shallow grid", defaults=(None, None, None, None, False, None)
)


def dot_share(cond: str, c: dict | None) -> float:
    """The share of a damage-over-time condition's harm `c` would feel: half when resistant, none when immune."""
    kind = R.DOT_DAMAGE.get(cond)
    if kind is None or c is None:
        return 1.0
    if R.immune_to(c, kind):
        return 0.0
    return 0.5 if R.resistant_to(c, kind) else 1.0


def cond_trouble(cond: str, c: dict | None = None) -> float:
    """What the condition adds to the trouble() of `c`: its HARM, and a pin's setup on top.

    A pin also stops the stamina beyond half counting for the one held (trouble()), unless a hold keeps them held
    already.
    """
    if cond != "pinned":
        return harm_of(cond) * dot_share(cond, c)
    spare_stamina = 0.0
    if c is not None and not R.hold_lock(c):
        s = R.st(c)
        spare_stamina = STAMINA_WEIGHT * max(0.0, s["stamina"] - s["max_stamina"] / 2)
    return harm_of(cond) + PIN_TROUBLE + spare_stamina


def trouble_of(e: Expect, c: dict) -> float:  # noqa: PLR0911  one answer per kind of event
    """What the fact `e` is expected to add to the trouble() of `c`, whom it happens to (negative: takes some away).

    The default worth of an event, so the quick score and evaluate() share one scale (HP lost, the HARM of a
    condition, half a held weapon's worth, STAMINA_WEIGHT a point). Facts about strategy (a hold's payoff, what a
    compulsion takes away) have none here: worth() overrides them.
    """
    s, ev = R.st(c), e.event
    mean = dist_mean(e.dist) if e.dist else 1.0
    if ev is EV.Damaged:
        return e.p * mean
    if ev is EV.Healed:
        missing = max(0, s["max_hp"] - s["hp"])
        return -e.p * sum(min(v, missing) * q for v, q in e.dist)
    if ev is EV.BackUp:
        return -e.p * harm_of("down")
    if ev is EV.ConditionApplied:
        return e.p * cond_trouble(e.what, c)
    if ev is EV.ConditionRemoved:  # a removal takes every instance of a stacking kind
        return -e.p * cond_trouble(e.what, c) * (len(R.instances(c, e.what)) if e.what in R.STACKING else 1)
    if ev in (EV.Disarmed, EV.ObjectThrown, EV.ObjectBroke):
        return e.p * weapon_worth(c, s["holding"]) / 2 if s.get("holding") else 0.0
    if ev is EV.CaughtBreath:
        room = s["max_stamina"] - s["stamina"]
        return -e.p * STAMINA_WEIGHT * sum(min(v, room) * q for v, q in e.dist)
    if ev == "stamina":
        return e.p * STAMINA_WEIGHT * mean
    if ev is EV.Locked:
        return e.p * HOLD_TROUBLE
    if ev is EV.SubmissionProgress:
        return e.p * PROGRESS_TROUBLE
    return 0.0


def worth(e: Expect, look: Look) -> list[Part]:
    """What the fact `e` is worth to the actor: its `Part`s, signed by who it happens to.

    By default the change it makes to the trouble() of whoever it happens to (trouble_of()), added for an enemy,
    subtracted for an ally and for the actor; a few events are strategy and replace that: a submission hit's share
    of the payoff, a compulsion (compel_worth_of()), a pick-up in full, getting up, catching breath, fleeing, a
    rescue, a drag to a wall. A fact about a cell the move puts someone on is judged with the others (terrain_part()),
    the distance after the move by range_parts().
    """
    if e.event == "range" or (e.data or {}).get("terrain"):
        return []
    return _worth_self(e, look) if e.on == "self" else _worth_target(e, look)


def _worth_self(e: Expect, look: Look) -> list[Part]:  # noqa: PLR0911, PLR0912  one answer per kind of event
    """worth() of a fact about the actor: their costs and gains, whoever the target is."""
    c, ev, own = look.actor, e.event, look.a.get("target", "opponent") == "self"
    mean = dist_mean(e.dist) if e.dist else 1.0
    if ev == "stamina":
        if mean < 0:  # a gain (a consumable's): worth as much as catching breath when low
            return [Part("stamina back", e.p * stamina_gain_worth(c, -mean), "stamina")]
        return [Part("stamina", -stamina_cost(c, mean), "stamina")]
    if ev in (EV.Healed, EV.BackUp):
        return [Part("healing" if ev is EV.Healed else "back on their feet", -trouble_of(e, c))]
    if ev is EV.CaughtBreath:
        s = R.st(c)
        low = s["stamina"] <= LOW_STAMINA or s["stamina"] < s["max_stamina"] / 3
        if not low:
            return [Part("not winded", SPARE_BREATH)]
        return [Part("catching breath", breath_worth(c, mean, look.a.get("cost", 0)))]
    if ev == "picked":
        if (e.data or {}).get("into") == "pack":
            return [Part(f"stashes {e.what}", e.p * stash_worth(c, look.obj, look))] if e.what else []
        return [Part(f"picks up {e.what}", e.p * weapon_worth(c, look.obj))]
    if ev is EV.ItemWorn:
        return [Part(f"puts on {e.what}", e.p * gear_worth(c, look.obj))]
    if ev is EV.ItemDrawn:
        held = R.st(c).get("holding")
        gain = weapon_worth(c, look.obj) - (weapon_worth(c, held) if held else 0.0)
        return [Part(f"draws {e.what}", e.p * (gain - SWAP_PRICE))]
    if ev is EV.Damaged:
        return [Part("self damage", -trouble_of(e, c), "risk")]
    if ev in (EV.ObjectThrown, EV.ObjectBroke):
        return [Part("loses what they hold", -trouble_of(e, c))]
    if ev is EV.ConditionRemoved:
        if own and e.what == "prone":
            return [Part("getting up", e.p * GETTING_UP, "defense")]
        out = [Part(f"rid of {e.what}", -trouble_of(e, c), "defense")]
        if e.what == "pinned" and not own and (cost := hold_cost(c, look.scene)):
            out.append(Part(f"{LATER}out of the hold", e.p * cost, "defense"))  # even a long shot beats letting it run
        return out
    if ev is EV.ConditionApplied:
        harm = e.p * harm_of(e.what)
        if own and e.what == "off_balance" and Q.stamina_gain(look.a):  # resting in a clinch leaves them open
            return [Part("off balance in reach", -harm if R.clinched(c) else 0.0, "defense")]
        if own:
            return [Part(e.what, -harm, "defense")]
        return [Part(f"{e.what} on a miss" if (e.data or {}).get("miss") else f"self: {e.what}", -harm, "risk")]
    return []


def _worth_target(e: Expect, look: Look) -> list[Part]:  # noqa: PLR0911, PLR0912  one answer per kind of event
    """worth() of a fact about the defender: signed by side, a buff on an ally by how ready they are for it."""
    actor, t, ev = look.actor, look.target, e.event
    friend = allied(actor, t, look.sides)
    s = R.st(t)
    if ev is EV.Damaged:
        hp = (e.data or {}).get(X.HP_THEN, s["hp"])  # a later hit's: as the earlier hits of the action leave them
        goal = goal_hp(t, lethality_of(actor, look.lethal))
        if not friend and hp < s["hp"] and hp <= goal:
            return []  # the earlier hits are expected to have finished them: this one is wasted
        mean = dist_mean(e.dist)
        x = e.p * mean
        out = [
            Part(
                f"{e.p:.0%} x {mean:.1f} damage",
                _signed(x, friend=friend),
                None if friend else "damage",
                _h(x, friend=friend),
            )
        ]
        if not friend and goal < hp:
            sure = FINISH_WORTH * e.p * sum(q for v, q in e.dist if hp - v <= goal)
            out.append(Part("can finish them", sure, "damage", sure))
        return out
    if ev == "stamina":  # what a consumable gives or takes
        x = trouble_of(e, t)
        return [Part("stamina", _signed(x, friend=friend), None, _h(x, friend=friend))]
    if ev in (EV.Healed, EV.BackUp, EV.Disarmed):
        x = trouble_of(e, t)
        label = {EV.Healed: "healing", EV.BackUp: "back on their feet", EV.Disarmed: "disarm"}[ev]
        knob = "debuff" if ev is EV.Disarmed and not friend else None
        return [Part(label, _signed(x, friend=friend), knob, _h(x, friend=friend))]
    if ev is EV.ConditionApplied:
        if e.what not in R.STACKING and R.has(t, e.what):  # a stacking kind adds an instance
            return []
        return _condition_part(
            e.what, trouble_of(e, t), look, "grapple" if e.what == "pinned" else "debuff", friend=friend
        )
    if ev is EV.ConditionRemoved:
        if not (e.what == "pinned" or e.what in s["conditions"]):
            return []
        x = trouble_of(e, t)
        return [Part(f"rid of {e.what}", _signed(x, friend=friend), None, _h(x, friend=friend))]
    if ev is EV.SubmissionProgress:
        return _hold_part(e, look, friend=friend)
    if ev is EV.Compelled:
        return _compel_parts(e, look, friend=friend)
    if ev is EV.Released:
        if friend or not any(allied(actor, v, look.sides) for v in R.held_by(t, look.scene)):
            return []
        return [Part("pulls them off an ally", e.p * RESCUE)]
    if ev is EV.Dragged:
        far = drag_worth(look.a, actor, t, look.scene, look.sides, lethal=look.lethal, grid=look.grid)
        return [Part(f"{LATER}dragged to a wall", far)]
    return []


def _signed(harm: float, *, friend: bool) -> float:
    """A harm to the defender as the actor's gain: added for an enemy, subtracted for an ally."""
    return -harm if friend else harm


def _h(harm: float, *, friend: bool) -> float:
    """What a part adds to the harm the move does to an enemy (an ally's support isn't harm)."""
    return 0.0 if friend else harm


def _condition_part(cond: str, x: float, look: Look, knob: str, *, friend: bool) -> list[Part]:
    """A condition on the defender: its trouble for an enemy; for an ally, by how ready they are to use a buff."""
    if not friend:
        return [Part(cond, x, knob, x)]
    ready = ally_readiness(look.target, look.scene, look.sides)
    if x < 0 and ready != 1.0:
        return [Part(f"{cond} ({'in the fight' if ready > 1 else 'can not use it'})", -x * ready)]
    return [Part(cond, -x)]


def _hold_part(e: Expect, look: Look, *, friend: bool) -> list[Part]:
    """A submission hit: its share of the payoff (the lock, and passing out if it can) over the hits still needed."""
    progress = R.hold_progress(look.target, by=look.actor)
    end = e.data["end"]
    if progress >= end:
        return []
    payoff = LOCK_WORTH + (PASS_OUT_WORTH if e.data["pass_out"] else 0)
    x = e.p * payoff / (end - progress)
    return [
        Part(
            f"hold ({progress + 1} of {end})",
            _signed(x, friend=friend),
            None if friend else "grapple",
            _h(x, friend=friend),
        )
    ]


def _compel_parts(e: Expect, look: Look, *, friend: bool) -> list[Part]:
    """A compulsion: shallow, a flat rate; else the turns it is expected to last times what obeying takes away."""
    knob = None if friend else "debuff"
    if look.shallow:
        turns = max(v for v, _ in e.dist)
        x = e.p * 3.0 * min(3, turns)
        return [Part("compulsion", _signed(x, friend=friend), knob, _h(x, friend=friend))]
    value_, turns = compel_worth_of(e, look)
    left = " (already compelled)" if R.compulsion(look.target) else ""
    x = e.p * value_
    out = [Part(f"compulsion, {turns:.1f} more turns{left}", _signed(x, friend=friend), knob, _h(x, friend=friend))]
    if look.ct is not None and turns:
        who = "actor" if look.ct is look.actor else "ally" if allied(look.actor, look.ct, look.sides) else "enemy"
        out.append(Part(f"sends them after {look.ct['name']}", e.p * turns * TURNED[who], "debuff"))
    return out


def compel_worth_of(e: Expect, look: Look) -> tuple[float, float]:
    """The value of the compulsion `e` expects, and the obeyed turns gained.

    The value is those turns times what obeying costs the defender: their best move now against their best obedient
    one (the whole turn if nothing obeys and the fallback is skip). A compulsion already on them is replaced, so only
    the turns beyond what is left of it count (the compel step's `gain`).
    """
    gain, comp = e.data["gain"], e.data["comp"]
    if not gain:
        return 0.0, 0.0
    t, scene = look.target, look.scene
    best, comply = None, None
    acts = [b for b in R.all_actions(t) if usable(b, t, set(), scene, None)]  # base_problem() once, not per target
    for b, o, obj, c2 in options(t, scene, acts, set(), scene, free=True, skip_base=True):
        v = value(b, t, o, obj, scene, sides=look.sides, lethal=look.lethal, ct=c2, shallow=True, style=NEUTRAL)
        best = v if best is None else max(best, v)
        if R.obeys(comp, b, o):
            comply = v if comply is None else max(comply, v)
    best = max(0.0, best or 0.0)
    if comply is None:
        comply = best if comp["fallback"] == "free" else 0.0
    return gain * max(0.0, best - max(0.0, comply)), gain


def terrain_part(facts: Sequence[Expect], look: Look) -> list[Part]:
    """The harm of the cells a move puts the defender on (their `shoved` effects), as one part named for the worst.

    Counted as damage through the same harm path (signed by side, lethality and done-with, the style's damage knob).
    """
    if not HAZARD_WEIGHT:
        return []
    friend = allied(look.actor, look.target, look.sides)
    if not friend and done_with(look.target, lethality_of(look.actor, look.lethal)):
        return []  # done with them: the hazard is no gain either
    by_cell: dict[str, float] = {}
    for f in facts:
        if (name := (f.data or {}).get("terrain")) and f.on == "target":
            by_cell[name] = by_cell.get(name, 0.0) + trouble_of(f, look.target)
    total = HAZARD_WEIGHT * sum(by_cell.values())
    if total <= EPS:
        return []
    name = max(by_cell, key=by_cell.get)
    return [
        Part(
            f"{SHOVED_INTO} {name}",
            _signed(total, friend=friend),
            None if friend else "damage",
            _h(total, friend=friend),
        )
    ]


def range_parts(facts: Sequence[Expect], look: Look) -> list[Part]:
    """What the pair's distance after the move is worth: into a clinch, out of a grip, backing off, going to help."""
    actor, t = look.actor, look.target
    rng = next((f for f in facts if f.event == "range"), None)
    after, p = (rng.what, rng.p) if rng else (None, 0.0)
    r = R.band_between(actor, t)
    if not allied(actor, t, look.sides):
        out = []
        if after == "clinch" and r != "clinch":
            out.append(Part("into a clinch", p * 0.5, "grapple"))  # a step towards a pin
        if r == "clinch" and after in ("striking", "apart"):  # breaking free: what their grip threatened ends
            out.append(Part(GRIP_PART, p * hold_threat(actor, t), "defense"))
        if after == "apart" and r != "apart":
            out.append(Part("backing off", -2.0, "defense"))  # a waste unless a compulsion forces it
        return out
    return [Part("going to help", 2.0)] if after == "striking" and r == "apart" and needs_help(t) else []


def hold_cost(c: dict, scene: Sequence[dict] = ()) -> float:
    """What staying in the submission hold on `c` costs them from now on.

    HOLD_TURNS of what the hold does at the end of each of their turns (the facts X.hold_turn() reports), plus
    PASS_OUT_WORTH if it can choke them out. 0 when they aren't in a hold.
    """
    events, chokes = X.hold_turn(c, scene)
    if not events and not chokes:
        return 0.0
    return HOLD_TURNS * sum(trouble_of(e, c) for e in events) + (PASS_OUT_WORTH if chokes else 0.0)


def _rules_parts(
    a: dict,
    actor: dict,
    target: dict | None,
    obj: dict | None,
    scene: Sequence[dict],
    *,
    sides: dict | None,
    lethal: dict | None,
    ct: dict | None,
    shallow: bool,
    to: Sequence[int] | None,
    grid: dict | None,
    land: Sequence[int] | None,
    weights: dict | None,
    seen: list | None = None,
) -> list:
    """value()'s parts for `a` from what the rules expect of it (R.expect()), in the actor's view of the room.

    The facts of every outcome class, each worth() to the actor, with the chance the way stops the actor (MAY_NOT:
    the parts count for the chance they get to act) and the strategy parts of the whole move on top (done-with,
    focus, a trap's threat). `seen`, if a list, gets the expectation the parts come from.
    """
    start = R.position(actor)
    exp = X.expect_scene(actor, a, target, obj, scene, sides=sides, grid=grid, to=to, land=land, ct=ct, run_from=start)
    if seen is not None:
        seen.append(exp)
    moving = to is not None and start is not None and tuple(to) != start and not Q.move(a) and not Q.drag(a)
    parts: list = []

    def add(label: str, x: float, knob: str | None = None) -> None:
        if x:
            parts.append((label, styled(x, knob, weights)))

    look = Look(actor, target, scene, sides, lethal, a, obj, ct, shallow, grid)
    if a.get("target", "opponent") == "self":
        _fold(exp.facts(), look, add)
    else:
        with at(actor, to, grid) if moving else nullcontext():
            _opponent_parts(exp, look, add, run_from=start)
            if target is not None and R.death_actions(target):  # a kill sets its death actions off (ai-death-actions)
                p = kill_chance(exp, target)
                for label, x in blast_parts(
                    actor, target, scene, p, sides=sides, lethal=lethal, grid=grid or R.default_grid()
                ):
                    add(label, x)
    if moving and 0 < (stop := exp.stopped()) < 1:
        parts.append((MAY_NOT, -stop * sum(x for _, x in parts)))
    return parts


def _fold(facts: Sequence[Expect], look: Look, add: Callable[..., None]) -> list[Part]:
    """worth() of every fact, added to the parts; the Parts it made."""
    done = []
    for f in facts:
        for p in worth(f, look):
            add(p.label, p.amount, p.knob)
            done.append(p)
    return done


def _opponent_parts(exp: X.Expectation, look: Look, add: Callable[..., None], *, run_from: tuple | None) -> None:
    """The parts of an action aimed at someone, from where the actor will use it (value()'s body for the rules)."""
    actor, target = look.actor, look.target
    facts = exp.facts()
    mine = [f for f in facts if f.on == "self"]
    _fold([f for f in mine if f.event == "stamina"], look, add)
    if any(f.event is EV.Fled for f in facts):
        out = heads_out(actor, look.scene or (), look.sides)
        add("fleeing, as they want" if out else "fleeing", YIELD_FLEE if out else FLEE_AGAINST)
        return
    friend = allied(actor, target, look.sides)
    theirs = [f for f in facts if f.on == "target"]
    if not friend and SCENERY and R.fixed(target):  # a trap: not the harm, only the threat a blow takes away
        hit = next((f for f in theirs if f.event is EV.Damaged and not (f.data or {}).get("terrain")), None)
        per_hit = dist_mean(hit.dist) if hit else 0.0
        far = trap_worth(
            actor, target, hit.p if hit else 0.0, per_hit,
            scene=look.scene, sides=look.sides, lethal=look.lethal, run_from=run_from, grid=look.grid,
        )  # fmt: skip
        add(TRAP_PART, far)
    else:
        harm = _fold(theirs, look, add)
        terrain = terrain_part(theirs, look)
        for p in terrain:
            add(p.label, p.amount, p.knob)
        if not friend:
            _done_and_focus(look, add, total=sum(p.harm for p in [*harm, *terrain]))
    _fold([f for f in mine if f.event != "stamina"], look, add)
    for p in range_parts(facts, look):
        add(p.label, p.amount, p.knob)


def _done_and_focus(look: Look, add: Callable[..., None], *, total: float) -> None:
    """Harm to an enemy who is done with costs DONE_PENALTY; with several enemies the hurt one is the better target."""
    actor, target = look.actor, look.target
    ts, level = R.st(target), lethality_of(actor, look.lethal)
    if total > 0 and done_with(target, level):
        state = "dead" if R.dead(target) else "down" if ts["hp"] <= 0 else "out cold"
        add(f"already {state} (lethality {level})", -DONE_PENALTY)
    foes = [o for o in look.scene if o is not actor and real_foe(actor, o, look.sides) and not R.dead(o)]
    if total > 0 and len(foes) > 1:
        add("hurt already", FOCUS * (1 - max(0, ts["hp"]) / ts["max_hp"]))


def value(
    a: dict,
    actor: dict,
    target: dict | None,
    obj: dict | None,
    scene: Sequence[dict] = (),
    *,
    sides: dict | None = None,
    lethal: dict | None = None,
    why: list | None = None,
    ct: dict | None = None,
    shallow: bool = False,
    to: Sequence[int] | None = None,
    extra: Sequence[tuple[str, float]] = (),
    grid: dict | None = None,
    style: str | None = None,
    memo: dict | None = None,
    land: Sequence[int] | None = None,
    aim: Sequence[int] | None = None,
    targets: Sequence[dict] | None = None,
    aims: Sequence[Sequence[int]] | None = None,
) -> float:
    """What using `a` on `target` is worth to `actor` right now, roughly in HP of damage dealt.

    What using `a` (on `target`; `ct` = who a "choose" compulsion names) is worth to `actor` right now,
    roughly in HP of damage dealt. `why`, if a list, gets (label, amount) parts that add up to the result.
    `shallow` values a compulsion at a flat rate instead of looking at the defender's options (used for the
    defender's own moves inside compel_worth()). `to` is the cell the actor moves to first: the move is judged
    from there (the range, a flank, a charge's run-up); for a drag it is where the drag goes. `land` is where a
    throw lands (None: the engine's pick). `extra` are the parts that cell adds (Move.extra).
    `style` is the fighting style the parts are scaled by (STYLE_WEIGHTS; None: the actor's, style_of(), or
    NEUTRAL inside neutral_styles(); NEUTRAL: unscaled). `memo` (a dict one caller keeps for one scene: choose(),
    rank_moves()) reuses the parts of a move that differs from one scored before only by its `extra` (a move after
    the action is its base move plus the place parts). An area action (aimed at `aim`) is worth the sum over the
    ones it catches (area_parts()). `targets` / `aims`: an action of several hits spread over fighters / cells, worth
    the sum of its hits (split_parts()).
    """
    parts = why if why is not None else []
    if (w := _WORK.get()) is not None:
        w[0] += 1
    if (cancel := _CANCEL.get()) is not None and cancel.is_set():
        raise Cancelled
    style = style_for(actor, style)
    key = None
    if memo is not None:
        key = (
            id(a),
            id(target),
            id(obj),
            id(ct),
            tuple(to) if to is not None else None,
            shallow,
            style,
            tuple(land) if land is not None else None,
            tuple(aim) if aim is not None else None,
            tuple(id(t) for t in targets) if targets else None,
            tuple(tuple(c) for c in aims) if aims else None,
        )
        if key in memo:
            parts.extend(memo[key])
            for label, x in extra:
                if x:
                    parts.append((label, x))
            return sum(x for _, x in parts)
    weights = STYLE_WEIGHTS.get(style)
    if (targets or aims) and Q.spread(a):
        own = split_parts(
            a, actor, target, obj, scene, aim=aim, targets=targets, aims=aims, sides=sides, lethal=lethal, grid=grid,
            weights=weights, to=to,
        )  # fmt: skip
    elif Q.area(a):
        own = area_parts(a, actor, obj, scene, aim=aim, sides=sides, lethal=lethal, grid=grid, weights=weights)
    else:
        own = _rules_parts(
            a, actor, target, obj, scene, sides=sides, lethal=lethal, ct=ct, shallow=shallow, to=to, grid=grid,
            land=land, weights=weights,
        )  # fmt: skip
    if key is not None:
        memo[key] = list(own)
    parts.extend(own)
    for label, x in extra:
        if x:
            parts.append((label, x))
    return sum(x for _, x in parts)


def area_parts(
    a: dict,
    actor: dict,
    obj: dict | None,
    scene: Sequence[dict],
    *,
    aim: Sequence[int] | None,
    sides: dict | None,
    lethal: dict | None,
    grid: dict | None,
    weights: dict | None,
    lost: dict[int, float] | None = None,
) -> list:
    """value()'s parts for an area action aimed at `aim`: its worth where it may land (area_precision).

    An area aimed at a cell (a burst) is worth its precision chance times its worth on the aim, plus the rest times
    the mean of its worth on the cells of landing_sample() (the parts off the mark named so); any other area, or a
    sure one, its worth on the aim (area_parts_at()). `lost` (an earlier shell's) is judged and added to the same way:
    the damage expected on the aim and on each landing, weighed alike.
    """
    grid = grid or R.default_grid()
    kw = {"sides": sides, "lethal": lethal, "grid": grid, "weights": weights}
    p, wide = landing_odds(a, actor, obj, aim, grid)
    if not wide:
        return area_parts_at(a, actor, obj, scene, aim=aim, lost=lost, **kw)
    base = dict(lost or {})
    parts: list = []
    added: dict[int, float] = {}
    off: dict[str, float] = {}
    for i, (cell, w) in enumerate(((aim, p), *((x, (1 - p) / len(wide)) for x in wide))):
        if w <= 0:
            continue
        after = dict(base)
        sub = area_parts_at(a, actor, obj, scene, aim=cell, lost=after, **kw)
        for k, v in after.items():
            added[k] = added.get(k, 0.0) + w * (v - base.get(k, 0.0))
        if i == 0:
            parts += [(label, w * x) for label, x in sub]
            continue
        for label, x in sub:
            off[label] = off.get(label, 0.0) + w * x
    parts += [(f"off the mark: {label}", x) for label, x in off.items()]
    if lost is not None:
        for k, v in added.items():
            lost[k] = lost.get(k, 0.0) + v
    return parts


PRECISION_SAMPLE = 8  # landing_sample(): at most this many cells an aimed area off the mark is judged on


def landing_sample(aim: Sequence[int], n: int, grid: dict) -> list:
    """Where an aimed area off the mark is judged to land: a fixed sample of its spread.

    R.area_scatter_cells() within `n`, at most PRECISION_SAMPLE of them spaced evenly in reading order (the same for
    the same aim).
    """
    cands = R.area_scatter_cells(aim, n, grid)
    if len(cands) <= PRECISION_SAMPLE:
        return cands
    step = len(cands) / PRECISION_SAMPLE
    return [cands[int(i * step + step / 2)] for i in range(PRECISION_SAMPLE)]


def landing_odds(a: dict, actor: dict, obj: dict | None, aim: Sequence[int] | None, grid: dict) -> tuple[float, list]:
    """An area aimed at `aim`: (its precision chance, the cells it is judged to land on off the mark).

    (1.0, []) for an area that draws no precision check, a sure one, or one with nowhere else to land. The weapon is
    `obj`, else the one held.
    """
    if aim is None or not R.aimed_area(a) or not R.cells_of(actor):
        return 1.0, []
    held = obj if obj is not None else R.st(actor).get("holding")
    p, _, n = R.area_precision_odds(actor, a, aim, held)
    if p >= 1:
        return 1.0, []
    wide = landing_sample(aim, n, grid)
    return (p, wide) if wide else (1.0, [])


def area_parts_at(
    a: dict,
    actor: dict,
    obj: dict | None,
    scene: Sequence[dict],
    *,
    aim: Sequence[int] | None,
    sides: dict | None,
    lethal: dict | None,
    grid: dict,
    weights: dict | None,
    lost: dict[int, float] | None = None,
) -> list:
    """area_parts() for an area that lands on `aim`: the one-target worth of it on each one it catches.

    The first one caught counts the whole action (R.one_target(): the cost, the actor's own steps, the thrown
    object); each one after only what it does to them (R.bare_target()). A foe's harm counts for the actor and an
    ally's against them, as for an action on that one defender; each part is named for whom it is about. One damage
    roll dealt to every one hit changes nothing to the expected sum (the mean of a sum is the sum of the means).
    `lost`, if given (an earlier shell's: id -> HP), has each one caught judged with that HP off them, and gets the
    damage this shell is expected to deal added.
    """
    cells = R.area_cells(actor, a, aim, grid)
    caught = R.caught_in(actor, cells, R.area_origin(actor, a, aim), catchable(scene))
    parts: list = []
    for i, t in enumerate(caught):
        one = R.one_target(a) if i == 0 else R.bare_target(a)
        seen: list = []
        with hp_less(t, (lost or {}).get(id(t), 0.0)):
            if finished(actor, t, lost or {}, sides=sides, lethal=lethal):
                continue
            sub = _rules_parts(
                one, actor, t, obj, scene, sides=sides, lethal=lethal, ct=None, shallow=True, to=None, grid=grid,
                land=None, weights=weights, seen=seen,
            )  # fmt: skip
        if lost is not None:
            lost[id(t)] = lost.get(id(t), 0.0) + seen[0].mean(EV.Damaged)
        parts += [(f"{t['name']}: {label}", x) for label, x in sub]
    return parts


def split_parts(
    a: dict,
    actor: dict,
    target: dict | None,
    obj: dict | None,
    scene: Sequence[dict],
    *,
    aim: Sequence[int] | None,
    targets: Sequence[dict] | None,
    aims: Sequence[Sequence[int]] | None,
    sides: dict | None,
    lethal: dict | None,
    grid: dict | None,
    weights: dict | None,
    to: Sequence[int] | None = None,
) -> list:
    """value()'s parts for an action of several hits spread over fighters (`targets`) or an area's over cells (`aims`).

    Hit by hit (shot_parts()): the first with the cost and the actor's own steps (R.one_hit()), each later one what
    it adds (R.later_hit()), each on its own target or at its own aim, on everyone as the earlier hits leave them;
    each part is named for its blow.
    """
    n = Q.hits(a)
    order = R.hit_order(n, aims if Q.area(a) else targets, aim if Q.area(a) else target)
    parts: list = []
    lost: dict[int, float] = {}
    for i, x in enumerate(order, 1):
        one = R.one_hit(a) if i == 1 else R.later_hit(a)
        sub = shot_parts(
            one, actor, x, obj, scene, lost=lost, sides=sides, lethal=lethal, to=to, grid=grid, weights=weights
        )
        parts += [(f"blow {i}: {label}", v) for label, v in sub]
    return parts


@contextmanager
def hp_less(c: dict, lost: float) -> Iterator[None]:
    """`c` with `lost` (rounded) HP taken off for the while: a later hit judged on them as earlier ones leave them."""
    s = R.st(c)
    hp = s["hp"]
    s["hp"] = hp - round(lost)
    try:
        yield
    finally:
        s["hp"] = hp


def finished(actor: dict, c: dict, lost: dict[int, float], *, sides: dict | None, lethal: dict | None) -> bool:
    """Whether the earlier hits of the action are expected to have finished the foe `c` (inside hp_less()).

    As far gone as the actor's lethality takes anyone, by those hits (a foe already done before them is not: a blow on
    them pays DONE_PENALTY): a hit on them is wasted, worth nothing (as worth() has a later hit on one defender).
    """
    off, level = lost.get(id(c), 0.0), lethality_of(actor, lethal)
    if round(off) <= 0 or not real_foe(actor, c, sides) or not done_with(c, level):
        return False
    with hp_less(c, -off):  # as they stood before the action
        return not done_with(c, level)


def shot_parts(
    one: dict,
    actor: dict,
    x: dict | Sequence[int],
    obj: dict | None,
    scene: Sequence[dict],
    *,
    lost: dict[int, float],
    sides: dict | None,
    lethal: dict | None,
    to: Sequence[int] | None,
    grid: dict | None,
    weights: dict | None,
) -> list:
    """The parts of one hit `one` of a spread action on the fighter `x` (an area's: at the cell `x`).

    Everyone it reaches is judged with the HP `lost` says the earlier hits took (id -> expected damage, off their HP
    for the while, as X.expect_scene() does for the hits on one defender), so a blow on someone already as far gone
    as the actor's lethality takes anyone is worth what it is: little, or less than nothing. `lost` gets this hit's
    expected damage added.
    """
    if Q.area(one):
        return area_parts(
            one, actor, obj, scene, aim=x, sides=sides, lethal=lethal, grid=grid, weights=weights, lost=lost
        )
    seen: list = []
    with hp_less(x, lost.get(id(x), 0.0)):
        if finished(actor, x, lost, sides=sides, lethal=lethal):
            return []
        sub = _rules_parts(
            one, actor, x, obj, scene, sides=sides, lethal=lethal, ct=None, shallow=False, to=to, grid=grid,
            land=None, weights=weights, seen=seen,
        )  # fmt: skip
    lost[id(x)] = lost.get(id(x), 0.0) + seen[0].mean(EV.Damaged)
    return sub


SPLIT_POOL = 6  # with_splits(): the foes (an area's aims), best first, a spread action's hits may be shared among


def with_splits(
    out: list[Move], actor: dict, scene: Sequence[dict], *, sides: dict | None, lethal: dict | None, grid: dict | None
) -> list[Move]:
    """`out` with, for each action of several hits that spreads them, the move that shares them out, if any.

    Of its moves from one cell (`to`, `then`): on fighters, the SPLIT_POOL foes whose own move is worth the most; for
    an area, its SPLIT_POOL first aims (area_moves() keeps the ones catching the most foes and the fewest friends
    first). share_hits() gives each hit its foe or aim; a share that puts every hit on one adds nothing (that move is
    there already). The moves of every hit on one stay.
    """
    groups: dict[tuple, list[Move]] = {}
    for m in out:
        if Q.spread(m.action) and m.targets is None and m.aims is None and (m.target is not None or m.aim is not None):
            groups.setdefault((id(m.action), m.to, m.then, m.away, m.land), []).append(m)
    extra: list[Move] = []
    memo: dict = {}
    for ms in groups.values():
        if Q.area(ms[0].action):
            pool = list(dict.fromkeys(m.aim for m in ms if m.aim is not None))[:SPLIT_POOL]
            base = ms[0]
        else:
            best = sorted(
                (m for m in ms if real_foe(actor, m.target, sides)),
                key=lambda m: -value(
                    m.action, actor, m.target, m.object, scene, sides=sides, lethal=lethal, to=m.to, grid=grid,
                    memo=memo,
                ),
            )  # fmt: skip
            pool = list({id(m.target): m.target for m in best}.values())[:SPLIT_POOL]
            base = best[0] if best else ms[0]
        if len(pool) < 2:  # noqa: PLR2004  a share needs two
            continue
        order = tuple(share_hits(base, pool, actor, scene, sides=sides, lethal=lethal, grid=grid))
        if len({id(x) for x in order}) > 1:
            if Q.area(base.action):
                extra.append(base._replace(aim=order[0], aims=order))
            else:
                extra.append(base._replace(target=order[0], targets=order))
    return out + extra


def share_hits(
    m: Move, pool: Sequence, actor: dict, scene: Sequence[dict], *, sides: dict | None, lethal: dict | None,
    grid: dict | None,
) -> list:  # fmt: skip
    """Where each hit of `m`'s spread action goes (a foe; an area's shell, an aim): the one of `pool` it adds most to.

    One hit at a time. A hit is valued as the hits before it leave everyone (shot_parts()), so the hits stay where
    they still count and move on once those there are expected finished (finished(): as far gone as the actor's
    lethality takes anyone). The first hit carries the cost (R.one_hit()), the same wherever it goes; ties go to the
    earlier in `pool`.
    """
    a, weights = m.action, STYLE_WEIGHTS.get(style_for(actor, None))
    lost: dict[int, float] = {}
    first, later = R.one_hit(a), R.later_hit(a)
    seen: dict[tuple, tuple[float, dict]] = {}  # (hit, where, the HP off those it may reach) -> (worth, damage added)

    def gain(one: dict, x: dict | Sequence[int]) -> tuple[float, dict]:
        if Q.area(a):  # a shell may reach anyone
            key = (id(one), tuple(x), tuple(sorted((k, round(v)) for k, v in lost.items())))
        else:  # a blow only its foe
            key = (id(one), id(x), round(lost.get(id(x), 0.0)))
        if key not in seen:
            after = dict(lost)
            sub = shot_parts(
                one, actor, x, m.object, scene, lost=after, sides=sides, lethal=lethal, to=m.to, grid=grid,
                weights=weights,
            )  # fmt: skip
            seen[key] = (sum(v for _, v in sub), {k: v - lost.get(k, 0.0) for k, v in after.items()})
        return seen[key]

    order: list = []
    for i in range(Q.hits(a)):
        one = first if i == 0 else later
        x = max(pool, key=lambda x: gain(one, x)[0])
        for k, v in gain(one, x)[1].items():
            lost[k] = lost.get(k, 0.0) + v
        order.append(x)
    return order


AREA_AIMS = 6  # area_moves(): the aims kept per area action, those catching the most foes and the fewest friends first


def area_moves(
    actor: dict,
    acts: list[dict],
    env: set,
    scene: Sequence[dict],
    *,
    free: bool = False,
    sides: dict | None = None,
    grid: dict | None = None,
) -> list[Move]:
    """The Moves of the area actions in `acts`, from where the actor stands: one per candidate aim that catches a foe.

    A burst at the foes' cells and their neighbours within its `aim_range`, a line or a cone toward each foe and the
    eight directions, an around once; the aims are told apart by whom they catch (the first aim of each set is kept),
    and the AREA_AIMS that catch the most foes (then the fewest allies) are kept.
    """
    grid = grid or R.default_grid()
    mine = R.cells_of(actor)
    if not mine:
        return []
    everyone = catchable(scene)
    foes = [o for o in everyone if o is not actor and R.on_grid(o) and not R.dead(o) and real_foe(actor, o, sides)]
    if not foes:
        return []
    foe_ids = {id(o) for o in foes}
    out: list[Move] = []
    for a in acts:
        spec = Q.area(a)
        if spec is None:
            continue
        found: dict[frozenset, tuple] = {}
        for aim in _area_aims(actor, spec, foes, grid):
            cells = R.area_cells(actor, a, aim, grid)
            caught = R.caught_in(actor, cells, R.area_origin(actor, a, aim), everyone)
            key = frozenset(R.fid(c) for c in caught)
            if key in found or not any(id(c) in foe_ids for c in caught):
                continue
            if not _area_legal(a, actor, env, scene, aim=aim, free=free, sides=sides, grid=grid):
                continue
            n_foes = sum(1 for c in caught if id(c) in foe_ids)
            n_friends = sum(1 for c in caught if allied(actor, c, sides))
            found[key] = (-n_foes, n_friends, len(found), aim)
        for *_, aim in sorted(found.values())[:AREA_AIMS]:
            out.append(Move(a, None, None, None, aim=aim))
    return out


def _area_aims(actor: dict, spec: dict, foes: Sequence[dict], grid: dict) -> list:
    """area_moves()'s candidate aims for an area of `spec` (None alone for an around), nearest first."""
    if spec["shape"] == "around":
        return [None]
    mine = R.cells_of(actor)
    aims: list = []
    if spec["shape"] == "burst":
        for o in foes:
            for c in R.cells_of(o):
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        x = (c[0] + dx, c[1] + dy)
                        if x in grid["cells"] and min(R.cell_dist(m, x) for m in mine) <= spec["aim_range"]:
                            aims.append(x)
    else:
        aims += [R.nearest_cell(o, R.position(actor)) for o in foes]
        x0, y0 = R.position(actor)
        n = max(spec["size"], 1)
        aims += [(x0 + dx * n, y0 + dy * n) for dx, dy in R.DIRECTIONS.values()]
        aims = [x for x in aims if x not in mine]
    seen: set = set()
    out = []
    for x in sorted(aims, key=lambda c: (min(R.cell_dist(m, c) for m in mine), c[1], c[0])):
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _area_legal(
    a: dict,
    actor: dict,
    env: set,
    scene: Sequence[dict],
    *,
    aim: tuple | None,
    free: bool,
    sides: dict | None,
    grid: dict,
) -> bool:
    """Whether the area action `a` aimed at `aim` is legal for the actor where they stand (free: no compulsion)."""
    if free:
        return R.why_not_free(a, actor, None, env, None, others=scene, grid=grid, aim=aim) is None
    return R.why_not_scene(a, actor, None, env, None, scene, None, sides=sides, grid=grid, aim=aim) is None


NEUTRAL = "neutral"  # no style: every part as it is
KNOBS = ("damage", "grapple", "debuff", "defense", "risk", "stamina")  # what a part of value() is about
# style -> {knob: factor}, factors within 0.7-1.5 (a knob not named: 1). damage, grapple, debuff and defense are
# what a style likes: a gain is multiplied by the factor, a cost (backing off) divided by it; risk and stamina are
# costs, multiplied (above 1: more careful, more frugal).
STYLE_WEIGHTS = {
    "brawler": {"damage": 1.2, "risk": 0.7},
    "grappler": {"grapple": 1.5},
    "dodger": {"defense": 1.5, "risk": 1.5},
    "trickster": {"debuff": 1.4},
    "tank": {"defense": 1.5, "stamina": 0.7},
}
_NEUTRAL_STYLES: ContextVar[int] = ContextVar("neutral_styles", default=0)  # inside neutral_styles() (ratings)
_PLAYING_AS: dict = {}  # id(sheet) -> style, inside playing_as() (suggest(..., style=))


def style_of(c: dict) -> str:
    """How the AI plays `c`: the sheet's `ai_style`, else its `style`; NEUTRAL for neither or an unknown value."""
    s = c.get("ai_style") or c.get("style")
    return s if s in STYLE_WEIGHTS else NEUTRAL


def style_for(c: dict, style: str | None = None) -> str:
    """value()'s style: the one given, else NEUTRAL inside neutral_styles(), else style_of()."""
    if style is not None:
        return style
    if id(c) in _PLAYING_AS:
        return _PLAYING_AS[id(c)]
    return NEUTRAL if _NEUTRAL_STYLES.get() else style_of(c)


@contextmanager
def playing_as(c: dict, style: str | None) -> Iterator[None]:
    """`c` scored as `style` while inside (None: as they are)."""
    if style is None:
        yield
        return
    old = _PLAYING_AS.get(id(c), _ABSENT)
    _PLAYING_AS[id(c)] = style
    try:
        yield
    finally:
        if old is _ABSENT:
            _PLAYING_AS.pop(id(c), None)
        else:
            _PLAYING_AS[id(c)] = old


@contextmanager
def neutral_styles() -> Iterator[None]:
    """Every fighter scored without a style while inside. Reentrant.

    Every fighter scored without a style while inside (rating duels: a rating measures the sheet, not the AI's
    taste). Reentrant.
    """
    token = _NEUTRAL_STYLES.set(_NEUTRAL_STYLES.get() + 1)
    try:
        yield
    finally:
        _NEUTRAL_STYLES.reset(token)


def styled(x: float, knob: str | None, weights: dict | None) -> float:
    """A part of value() scaled by the style's `weights` for its `knob`.

    A part of value() scaled by the style's `weights` for its `knob`: a liked knob multiplies a gain and divides
    a cost, risk and stamina multiply; untagged parts and neutral styles are unchanged.
    """
    f = (weights or {}).get(knob) if knob else None
    if not f:
        return x
    if knob in ("risk", "stamina") or x > 0:
        return x * f
    return x / f


MAY_NOT = "terrain: may not get there"  # value()'s part for a way that may trip the actor before the action
SHOVED_INTO = "terrain: shoved into"  # value()'s part for the hazards a push, drag or throw puts the target into
SHOVE_RISK = LATER + "terrain: could be shoved into"  # a cell's part for the hazards an enemy's push could put them in
STOPS = ("prone", "pinned", "unconscious")  # conditions that end a move (and the turn, before the action)


def menace(
    fx: dict,
    actor: dict,
    scene: Sequence[dict],
    sides: dict | None = None,
    grid: dict | None = None,
    *,
    cell: Sequence[int] | None = None,
) -> float:
    """A fixture's threat to the actor's side now: what it deals in a turn to those within its reach.

    A fixture's threat to the actor's side now: for each of the side on the grid (the actor on `cell`, default
    where they stand) within its reach, what it deals in a turn: threat() next to it, its shot (shot_threat())
    farther off within THROW_RANGE and in its sight; 0 when it can't act.
    """
    if not R.can_act(fx) or not R.on_grid(fx):
        return 0.0
    here = R.position(fx)
    shot = shot_threat(fx)
    total = 0.0
    for c in scene:
        if not allied(actor, c, sides) or R.dead(c) or not R.on_grid(c):
            continue
        pos = tuple(cell) if c is actor and cell is not None else R.position(c)
        d = foot_gap(pos, R.foot(c), R.cells_of(fx))
        if d <= 1:
            total += max(threat(fx), shot)
        elif shot and R.shot_dist(here, pos, grid) <= R.THROW_RANGE and R.sees(here, pos, grid):
            total += shot
    return total


def trap_worth(
    actor: dict,
    fx: dict,
    p: float,
    per_hit: float,
    *,
    scene: Sequence[dict],
    sides: dict | None,
    lethal: dict | None,
    run_from: tuple[int, int] | None,
    grid: dict | None,
) -> float:
    """What a blow on the fixture `fx` is worth: the threat to the actor's side it takes away.

    What a blow on the fixture `fx` is worth: the expected share of its HP it takes away times its threat to the
    actor's side (menace(), the actor on the cell they started from: walking up to a trap doesn't make it a danger),
    over TRAP_TURNS turns, plus that threat over those turns again when the blow would break it. A fixture in the
    way to the enemy (in_the_way()) threatens the actor at least. 0 for a trap that reaches nobody of the side.
    `p` is the chance to hit and `per_hit` the mean damage of a hit (the rules' expectation of the move).
    """
    ts = R.st(fx)
    if per_hit <= 0 or ts["hp"] <= 0:
        return 0.0
    m = menace(fx, actor, scene, sides, grid, cell=run_from)
    turns = TRAP_TURNS
    foes = live_foes(actor, scene, sides, lethal)
    if not foes and (march := _MARCH.get()) is not None and march[0] is actor:
        foes = march[1]
    if in_the_way(actor, foes, scene, grid, sides) is fx:  # it stands between them and the fight: it threatens
        m = max(m, threat(fx), shot_threat(fx))  # them for as many turns as breaking it takes
        turns = max(turns, ts["max_hp"] / max(p * per_hit, 0.1))
    if not m:
        return 0.0
    removed = p * min(per_hit, ts["hp"]) / ts["max_hp"]
    worth = removed * m * turns
    if ts["hp"] - per_hit <= 0:
        worth += p * m * TRAP_TURNS
    return worth


def in_the_way(
    actor: dict, foes: list, scene: Sequence[dict], grid: dict | None, sides: dict | None = None
) -> dict | None:
    """The fixture that blocks the actor's way to the real enemies `foes`, or None.

    The fixture that blocks the actor's way to the real enemies `foes`: when none of them can be got next to on
    foot (R.reachable() with no limit, zones of control aside) but one can once the fixtures standing in `scene` are
    out of the way, the first fixture on that cheapest way; None otherwise (also for one who can't move, and when
    `scene` holds no fixture that can act). Cached per suggestion on everyone's cells.
    """
    start = R.position(actor)
    if not SCENERY or start is None or R.move_block(actor, scene) or not foes:
        return None
    fixtures = [o for o in scene if R.fixed(o) and not allied(actor, o, sides) and R.can_act(o) and R.on_grid(o)]
    if not fixtures:
        return None
    key = None
    memo = _CACHE.get()
    if memo is not None:
        key = (
            R.fid(actor),
            start,
            tuple((R.fid(c), R.position(c), R.can_act(c)) for c in scene),
            tuple(R.fid(o) for o in foes),
        )
        hit = memo.setdefault("way", {})
        if key in hit:  # the fixture of this scene: another working copy's would never be `is` one of these
            return next((o for o in fixtures if R.fid(o) == hit[key]), None)
    found = _in_the_way(actor, foes, scene, grid or R.default_grid(), sides, fixtures=fixtures, start=start)
    if key is not None:
        memo["way"][key] = None if found is None else R.fid(found)
    return found


def _in_the_way(
    actor: dict,
    foes: list[dict],
    scene: Sequence[dict],
    grid: dict,
    sides: dict | None,
    *,
    fixtures: list[dict],
    start: tuple[int, int],
) -> dict | None:
    chars = list(scene) if any(c is actor for c in scene) else [actor, *scene]
    big = 10**6

    def next_to(spent: dict[tuple[int, int], int]) -> list[tuple[int, tuple[int, int]]]:
        return [(spent[d], d) for o in foes if R.position(o) is not None for d in spent if mover_gap(actor, d, o) <= 1]

    if any(mover_gap(actor, start, o) <= 1 for o in foes if R.position(o) is not None):
        return None
    if next_to(R.reachable(actor, chars, grid, sides, budget=big, zoc=False)):
        return None
    ids = {id(o) for o in fixtures}
    spent, prev = R.reachable(
        actor, [c for c in chars if id(c) not in ids], grid, sides, budget=big, zoc=False, paths=True
    )
    ends = next_to(spent)
    if not ends:
        return None  # walls, or other fighters: not a trap's doing
    _, end = min(ends, key=lambda e: (e[0], e[1][1], e[1][0]))
    at_cell = {x: o for o in fixtures for x in R.cells_of(o)}
    for cell in R.path_to(prev, end):
        if hit := next((at_cell[x] for x in R.square(cell, R.foot(actor)) if x in at_cell), None):
            return hit
    return None


def held(c: dict) -> bool:
    """Pinned by someone or caught in a submission hold."""
    return bool(R.pinned_by(c) or R.hold_lock(c))


def spare(c: dict, stamina: int) -> bool:
    """Someone held down with `stamina` left still has plenty: all they can do with it is struggle."""
    return held(c) and stamina >= R.st(c)["max_stamina"] / 2


def breath_worth(c: dict, gain: float, cost: float = 0) -> float:
    """What catching `gain` stamina (by an action costing `cost`) is worth to `c`, low on stamina.

    LOW_BREATH, or more when it unlocks their blows: what their next turn's threat gains by it (ready_threat() with
    and without the gain), weighed as a blow a move makes possible next turn (NEXT_TURN), so a fighter too spent to hit
    hard rests rather than walks about.
    """
    unlocked = ready_threat(c, cost - gain) - ready_threat(c, cost)
    return max(LOW_BREATH, NEXT_TURN * unlocked)


def stamina_gain_worth(c: dict, gain: float) -> float:
    """What `gain` stamina back is worth to `c`: catching breath's worth per point of BREATH when low, else its points.

    Low is catching breath's low (LOW_STAMINA or less, or under a third of the maximum).
    """
    s = R.st(c)
    low = s["stamina"] <= LOW_STAMINA or s["stamina"] < s["max_stamina"] / 3
    return LOW_BREATH * gain / BREATH if low else STAMINA_WEIGHT * gain


def stash_worth(c: dict, obj: dict, look: Look) -> float:
    """What stashing `obj` is worth to `c`: STASH_SHARE of it in hand, or of a consumable's worth used now."""
    if obj.get("use"):
        now = sum(p.amount for e in use_facts(obj, c, "self") for p in _worth_self(e, look))
        return STASH_SHARE * max(0.0, now)
    return STASH_SHARE * weapon_worth(c, obj)


def gear_worth(c: dict, piece: dict | None) -> float:
    """What wearing `piece` is worth to `c`, a static estimate.

    Each damage type it halves or stops at a flat value, its roll mods and stat bonuses by the point, an immunity to
    a condition a share of the harm it stops, a resistance check that share times its pass chance.
    """
    w = R.wear_of(piece)
    if not w:
        return 0.0
    mods = w.get("mods") or {}
    v = GEAR_RESISTANT * len(w.get("resistant") or ())
    v += GEAR_MOD * sum(n for side in mods.values() for n in side.values())
    v += GEAR_STAT * sum((w.get("stats") or {}).values())
    for name in w.get("immune") or ():
        v += GEAR_TYPE_IMMUNE if name in R.DAMAGE_TYPES else GEAR_IMMUNE * HARM.get(name, 0.0)
    for r in w.get("resist") or ():
        v += GEAR_IMMUNE * HARM.get(r["cond"], 0.0) * (1.0 - fail_chance(c, r["check"]))
    return v


def wear_choices(c: dict, sides: dict | None) -> list[dict]:
    """The pieces of `c`'s pack the AI may put on: equipment whose slot is free, and only with no foe within reach."""
    if any(not allied(c, o, sides) for o in reach_others(c)):
        return []
    return [o for o in pack_choices(c) if R.wear_of(o) and R.slot_problem(c, o) is None]


def reach_others(c: dict) -> list[dict]:
    """The fighters of `c`'s scene within reach of them (R.reach_of()), as fighters."""
    near = R.reach_of(c)
    return [o for i in near if (o := c.scene.by_id.get(i)) is not None]


def pack_choices(c: dict) -> list[dict]:
    """The items of `c`'s pack a command may name: the first of each kind (name), in pack order."""
    seen, out = set(), []
    for o in R.pack_of(c):
        if (key := obj_key(o)) not in seen:
            seen.add(key)
            out.append(o)
    return out


def stamina_cost(c: dict, cost: int) -> float:
    """What spending `cost` stamina is worth to `c`: nothing for someone held down with stamina to spare."""
    return 0.0 if spare(c, R.st(c)["stamina"] - cost) else STAMINA_WEIGHT * cost


def needs_help(c: dict) -> bool:
    """Whether ally `c` needs help: can't act, pinned or compelled."""
    return not R.can_act(c) or R.has(c, "pinned") or bool(R.compulsion(c))


def ally_readiness(c: dict, scene: Sequence[dict], sides: dict | None) -> float:
    """How much a buff is worth on ally `c`: little if they can't act, more if an enemy is within their reach."""
    if not R.can_act(c):
        return 0.2
    near = any(
        o is not c and not R.dead(o) and not allied(c, o, sides) and R.band_between(c, o) != "apart" for o in scene
    )
    return 1.5 if near else 1.0


def options(
    actor: dict,
    targets: dict | Sequence[dict],
    acts: list,
    env: set,
    scene: list,
    *,
    free: bool = False,
    sides: dict | None = None,
    grid: dict | None = None,
    skip_base: bool = False,
) -> list:
    """Every legal (action, target, object, compel_target) for the actor.

    Every legal (action, target, object, compel_target) for the actor; `targets` is whoever they may aim at
    (one opponent in a duel, everyone else in a fight). A pick-up is offered once per kind of object on the
    ground, a "choose" compulsion once per character of `targets` it may name (the actor first: not one of `scene`
    beyond them, whom a lookahead among them couldn't play). `free` ignores a compulsion
    the actor is under (what they would do without it). `sides` (the fight's) decide zones of control, `grid` is
    the map. Moves are judged from where the actor stands (dash and disengage go to their default destination):
    moves() adds the destinations. `skip_base`: `acts` passed usable() already (what doesn't depend on the cell).
    """
    targets = [targets] if isinstance(targets, dict | R.Fighter) else list(targets)
    out = []
    bands: dict[int, str] = {}  # each target's band, as the legality walk's range check reads it
    for a in acts:
        if Q.area(a):  # an area names nobody: area_moves() aims it
            continue
        if a.get("target", "opponent") == "self":
            out += _self_options(a, actor, env, scene, free=free, sides=sides, grid=grid, skip_base=skip_base)
            continue
        spec = Q.compel(a)
        named = [None]
        if spec and spec["target"] == "choose":  # whom it may name: those it is aimed among (the playouts' members)
            named = [actor] + [c for c in targets if c is not actor and not R.dead(c)]
        objs = pack_choices(actor) if Q.takes_item(a) else [None]
        ranges = a.get("range", R.RANGES)
        for t in targets:
            if t is actor or R.dead(t) or (allied(actor, t, sides) and attacks(a, actor, t, scene, sides)):
                continue  # an attack on an ally is the player's call, never the AI's
            if (band := bands.get(id(t))) is None:
                band = bands[id(t)] = R.band_between(actor, t, grid or R.default_grid())
            if band not in ranges:
                continue  # _range_problem() refuses it whatever the rest says: skip the walk
            for ct in named:
                for obj in objs:
                    if legal(
                        a,
                        actor,
                        t,
                        env,
                        obj,
                        scene=scene,
                        ct=ct,
                        free=free,
                        sides=sides,
                        grid=grid,
                        skip_base=skip_base,
                    ):
                        out.append((a, t, obj, ct))
    return out


def _self_options(
    a: dict, actor: dict, env: set, scene: list, *, free: bool, sides: dict | None, grid: dict | None, skip_base: bool
) -> list:
    """options() of a self action: once, or once per kind of object on the ground (a pick-up) or in the pack."""
    if Q.picks_up(a):
        objs = R.ground_of(actor)
    elif Q.wears(a):
        objs = wear_choices(actor, sides)
    elif Q.takes_item(a):
        objs = list(R.worn_of(actor)) if Q.item_list(a) == "worn" else pack_choices(actor)
    else:
        objs = [None]
    out, seen = [], set()
    for obj in objs:
        key = obj_key(obj)
        if key not in seen and legal(
            a, actor, None, env, obj, scene=scene, ct=None, free=free, sides=sides, grid=grid, skip_base=skip_base
        ):
            out.append((a, None, obj, None))
            if key is not None:
                seen.add(key)  # one of each kind in reach (not the first of the name anywhere)
    return out


def legal(
    a: dict,
    actor: dict,
    t: dict | None,
    env: set[str],
    obj: dict | None,
    *,
    scene: Sequence[dict],
    ct: dict | None,
    free: bool,
    sides: dict | None = None,
    grid: dict | None = None,
    to: Sequence[int] | None = None,
    skip_base: bool = False,
) -> bool:
    """Whether the actor may use `a` on `t` (the engine's checks; `free` ignores a compulsion)."""
    if not free:
        return (
            R.why_not_scene(a, actor, t, env, obj, scene, ct, to=to, sides=sides, grid=grid, skip_base=skip_base)
            is None
        )
    return (
        R.why_not_free(a, actor, t, env, obj, others=scene, grid=grid, skip_base=skip_base) is None
        and R.movement_problem(a, actor, t, to, scene, sides=sides, grid=grid) is None
        and R.compel_target_problem(a, t, ct) is None
    )


# --------------------------------------------------------------------------- where to stand

_ABSENT = object()


at = X.at  # the actor standing on a cell for a while (the rules' own: expect_scene() moves them there too)
placed = X.placed  # only the actor's cell changes, for a moment
engage_cell = X.engage_cell  # the cell the actor makes the roll from


def grips(c: dict) -> tuple:
    """What holds `c` to others, for the repeat fingerprint: who they are clinched with, who pins or holds them."""
    held = R.hold_on(c)
    return (tuple(sorted(R.clinch_partners(c))), R.pinned_by(c), held["holder"] if held else None)


def wants_out(c: dict) -> bool:
    """Someone who wants to yield (the compulsion the engine gives them): the exit is where they should go."""
    comp = R.compulsion(c)
    return bool(comp and comp.get("yield"))


def threat(o: dict) -> float:
    """How much `o` can hurt someone in one blow, roughly.

    How much `o` can hurt someone in one blow, roughly: their hardest hitting action, discounted by a typical
    chance to land it.
    """
    memo = _CACHE.get()
    if memo is None:
        return threat_of(o)
    table = memo.setdefault("threat", {})
    key = sheet_key(o)
    if key not in table:
        table[key] = threat_of(o)
    return table[key]


def blow(o: dict, a: dict) -> float:
    """The mean damage of one ordinary hit of `a` by `o` (what its damage step expects), 0 for none."""
    return sum(dist_mean(e.dist) for e in X.hit_events(o, a) if e.event is EV.Damaged and e.on == "target")


def ready_threat(o: dict, spend: float = 0) -> float:
    """threat() of `o` on their next turn: only the opening actions they can pay for then.

    Their stamina then is what they have now, less `spend` (this turn's cost), plus the turn start's 1 unless winded
    (resolve.start_turn()); an action costing more than that isn't a threat yet. threat() itself when they can pay
    for everything (the common case, cached).
    """
    s = R.st(o)
    by_then = min(s["max_stamina"], s["stamina"] - spend + (0 if R.has(o, "winded") else 1))
    memo = _CACHE.get()
    key = sheet_key(o)
    table = memo.setdefault("dearest", {}) if memo is not None else {}
    if key not in table:
        table[key] = max((a.get("cost", 0) for a in R.all_actions(o)), default=0)
    if by_then >= table[key]:
        return threat(o)
    if memo is None:
        return threat_of(o, by_then)
    ready = memo.setdefault("ready", {})
    if (key, by_then) not in ready:
        ready[key, by_then] = threat_of(o, by_then)
    return ready[key, by_then]


def threat_of(o: dict, budget: float | None = None) -> float:
    """threat() without the cache: the best of their opening actions' damage and control (control_of()).

    `budget`: only the actions costing at most that much stamina (ready_threat()); None: every one.
    """
    best = 0.0
    for a in R.all_actions(o):
        req = a.get("requires", {})
        if budget is not None and a.get("cost", 0) > budget:
            continue
        if (
            a.get("target", "opponent") == "self"
            or Q.has(a, "submission")
            or req.get("target_has")
            or req.get("target_has_any")
            or req.get("target_pinned_by_self")
        ):
            continue  # a finisher that needs the target in a state isn't what they open with
        best = max(best, blow(o, a) or control_of(o, a))
    return best * THREAT_HIT


def control_of(o: dict, a: dict) -> float:
    """What an opponent action without damage holds its target by, in HP: control, a threat without a blow.

    The HARM of the CONTROL conditions one hit of it by `o` gives (prone, pinned, rooted, slowed), plus SNARE_HARM when
    it pulls the target into a clinch (a snare holds them there); 0 for anything else (words, a shove). threat_of()
    counts it like a blow's damage.
    """
    hit = X.hit_events(o, a)
    worth = sum(
        harm_of(e.what) for e in hit if e.event is EV.ConditionApplied and e.on == "target" and e.what in CONTROL
    )
    return worth + (SNARE_HARM if any(e.event == "range" and e.what == "clinch" for e in hit) else 0.0)


def hold_threat(actor: dict, holder: dict) -> float:
    """The control threat `holder` keeps on `actor` while the clinch between them lasts (0 for an ally or none).

    The best control_of() among the holder's opening actions that work in a clinch, by THREAT_HIT: what breaking
    free of them ends.
    """
    if R.band_between(actor, holder) != "clinch":
        return 0.0
    best = 0.0
    for a in R.all_actions(holder):
        req = a.get("requires", {})
        if a.get("target", "opponent") == "self" or blow(holder, a) or "clinch" not in a.get("range", R.RANGES):
            continue
        if any(not R.has(actor, c) for c in req.get("target_has", ())) or any(
            R.has(actor, c) for c in req.get("target_not", ())
        ):
            continue  # not the actor as they are now (bind needs them on the ground, a haul down on their feet)
        best = max(best, control_of(holder, a))
    return best * THREAT_HIT


def enemy_reach(o: dict, scene: Sequence[dict] | None = None) -> int:
    """How far from their cell an enemy can strike next turn on foot.

    How far from their cell an enemy can strike next turn on foot (exposure() and threat_cells() both use it):
    their speed and one (move, then hit), 0 for one who can't move at all (R.move_block(): fixed, clinched, pinned,
    down or prone), who reaches only the cells next to them. `scene`: everyone, so a clinch with someone who can't
    act doesn't hold them (R.move_block()).
    """
    return 0 if R.move_block(o, scene) else R.speed(o) + 1


def threat_cells(actor: dict, chars: Sequence[dict], grid: dict | None = None, sides: dict | None = None) -> dict:
    """{cell: how many enemies} of `actor` who can act could attack that cell next turn.

    {cell: how many enemies} of `actor` who can act could attack that cell next turn (the fight screen's threat
    tint), with the reach exposure() weighs (enemy_reach()): an enemy who can move, every cell they can reach
    (R.reachable(), walls, crowds and zones of control included) and the ring round each; one who can't (fixed,
    clinched, down), the ring round their own cell; and one who shoots (shot_threat(): a ranged weapon in hand, a
    turret), the cells within THROW_RANGE they can see (R.sees(); across levels too, by R.shot_dist(): R.shot_window()).
    Only cells one can stand on; an enemy's own cell isn't theirs.
    """
    grid = grid or R.default_grid()
    cells = grid["cells"]
    out: dict = {}
    for o in chars:
        if o is actor or not R.on_grid(o) or not R.can_act(o) or R.allied(actor, o, sides):
            continue
        here = R.position(o)
        k = R.foot(o)
        starts = set(R.reachable(o, chars, grid, sides)) if enemy_reach(o, chars) else {here}
        if k > 1:  # every cell of a big one's footprint reaches the ring round it
            starts = {x for p in starts for x in R.square(p, k)}
        hit = set()
        for x, y in starts:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (x + dx, y + dy)
                    e = cells.get(n)
                    if e is not None and not e["blocks"]:
                        hit.add(n)
        if shot_threat(o) > 0:
            for n in R.shot_window(here, R.THROW_RANGE, grid):
                if not cells[n]["blocks"] and n not in hit and R.sees(here, n, grid):
                    hit.add(n)
        hit.difference_update(R.cells_of(o))
        for n in hit:
            out[n] = out.get(n, 0) + 1
    return out


def foe_rows(foes: list, threats: dict, engaged: Collection[int] = ()) -> list:
    """exposure()'s picture of the enemies, made once for many cells.

    exposure()'s picture of the enemies, made once for many cells: (x, y, how far they reach in a move, threat,
    already next to the actor, what a shot of theirs is worth) for each who can act. One who can't move reaches
    only the cells next to them (a fixed one never moves: R.move_block()); one who holds a ranged weapon, or a fixed
    one with an action that reaches from afar (shoots()), threatens what they can see.
    """
    rows = []
    for o in foes:
        if R.can_act(o):
            x, y = R.position(o)
            k = R.foot(o) - 1  # a footprint bigger than a cell: its square's far corner is k cells on
            rows.append((x, y, enemy_reach(o), threats[id(o)], id(o) in engaged, shot_threat(o), k))
    return rows


def shot_threat(o: dict) -> float:
    """What a shot from `o` is worth, roughly; 0 without one.

    What a shot from `o` is worth, roughly (their ranged weapon's dice, the typical chance to land); 0 without
    one.
    """
    if R.fixed(o):  # a turret: its own hardest shot from afar
        return fixed_shot(o) * THREAT_HIT
    if not shoots(o):
        return 0.0
    w = R.st(o)["holding"]
    spec = w.get("damage_stat")
    return (dmean(R.held_dice(w)) + ((R.stat(o, spec) - 4) // 2 if spec else 0)) * THREAT_HIT


def fixed_shot(o: dict) -> float:
    """The mean damage of a fixed creature's hardest own action usable from 2+ cells away (0 without one)."""
    return max(
        (
            blow(o, a)
            for a in R.all_actions(o)
            if a.get("target", "opponent") != "self" and "apart" in a.get("range", R.RANGES)
        ),
        default=0.0,
    )


def exposure(
    cell: tuple[int, int],
    foes: list,
    threats: dict,
    engaged: Collection[int] = (),
    rows: list | None = None,
    *,
    grid: dict | None = None,
) -> float:
    """What standing on `cell` costs: the enemies who can reach it, by how hard they hit.

    What standing on `cell` costs: each enemy who can act and who is next to it, or who could step next to it on
    their move (speed + 1 cells away: walls aside), by how hard they hit. One who has to move to get there counts
    REACH_SHARE, unless they are `engaged` (next to the actor already: stepping back doesn't shake them off).
    Beyond that, an enemy with a ranged weapon threatens the cells within THROW_RANGE they can see (R.sees() on
    `grid`): REACH_SHARE of a shot, less COVER_SHARE a point of cover (_shot_share()). A cell out of their sight
    (behind a crowd, round a wall) and one out of their range cost nothing, alike: hiding from a shooter is no safer
    than being beyond their reach, and no cover makes a cell in sight safer than either. On a map with levels the
    shot's reach is R.shot_dist(), and a shooter above the cell is one point the worse (R.high_ground_at()), one below
    it one point the better.
    A fixed enemy (a trap) never moves, so it threatens only the cells next to it, and one whose own action reaches
    from afar (a turret) is a shooter.
    `rows` (foe_rows()) saves looking at the enemies again for every cell.
    """
    if rows is None:
        rows = foe_rows(foes, threats, engaged)
    cx, cy = cell
    total = 0.0
    lv = R.leveled(grid)
    for x, y, reach, t, eng, shot, k in rows:
        d = max(abs(x - cx), abs(y - cy)) if not k else max(x - cx, cx - x - k, y - cy, cy - y - k, 0)
        if d <= 1 or (d <= reach and eng):
            total += t
        elif d <= reach:
            total += REACH_SHARE * t
        elif shot and (R.shot_dist((x, y), cell, grid) if lv else d) <= R.THROW_RANGE and R.sees((x, y), cell, grid):
            total += _shot_share((x, y), cell, grid) * shot  # out of range or out of sight: nothing, alike
    return EXPOSURE_WEIGHT * total


def _shot_share(shooter: tuple[int, int], cell: tuple[int, int], grid: dict | None) -> float:
    """exposure(): the share of a shot a cell in the shooter's sight and range costs, against one out of either.

    REACH_SHARE, less COVER_SHARE a point of cover against the shooter (R.cover_of(): a table, the bar; R.dark_at():
    an unlit cell of a dark map; a shooter above the cell one point the worse, R.high_ground_at()), never below 0:
    no cover makes a cell safer than one the shot can't reach.
    """
    cover = R.cover_of(shooter, cell, grid) + R.dark_at(cell, grid) - R.high_ground_at(shooter, cell, grid)
    return max(0.0, REACH_SHARE - COVER_SHARE * cover)


# --------------------------------------------------------------------------- death actions (ai-death-actions)

SETS_OFF = "sets off"  # a move's part for the death action its kill sets off: f"sets off {name}"
IN_BLAST = "the blast of"  # a cell's part: f"{LATER}out of the blast of {bearer}" (or "into"), the cost it takes off
STEPS_OUT = "steps out of"  # a then-move's part: the actor's own share of a kill's blast, left behind by the walk
BLAST_CELLS = 2  # moves(): reachable cells out of (or less in) the blasts about to go off, tried as places to act from


def blast_labelled(label: str) -> bool:
    """Whether a part is about a death action's blast (explain() always says those)."""
    return SETS_OFF in label or IN_BLAST in label or STEPS_OUT in label


def blast_harm(bearer: dict, a: dict, v: dict, scene: Sequence[dict], *, sides: dict | None, grid: dict) -> float:
    """The trouble the death action `a` of `bearer` is expected to give `v`, caught in it (X.expect_death())."""
    exp = X.expect_death(bearer, a, v, scene, sides=sides, grid=grid)
    return sum(trouble_of(f, v) for f in exp.facts() if f.on == "target")


def kill_chance(exp: X.Expectation, target: dict) -> float:
    """The share of `exp`'s cases that go on to the action whose expected damage takes `target` past the death line.

    By the expected damage of each class (as FINISH_WORTH judges finishing), a later hit's included, on the HP the
    target has now (an earlier shell's damage already off, inside hp_less()). A splitter's line is 0 HP: going down
    splits it, and its death actions fire then.
    """
    s = R.st(target)
    gone = (lambda st: st["hp"] <= 0) if target.get("split") else R.dead_status
    scale = 1 - exp.stopped()
    if scale <= 0:
        return 0.0
    got = 0.0
    for c in exp.cases:
        if c.label == X.STOPPED:
            continue
        dmg = sum(e.p * dist_mean(e.dist) for e in c.events if e.event is EV.Damaged and e.on == "target" and e.dist)
        if gone({**s, "hp": s["hp"] - dmg}):
            got += c.weight
    return got / scale


def blast_parts(
    actor: dict, target: dict, scene: Sequence[dict], p: float, *, sides: dict | None, lethal: dict | None, grid: dict
) -> list[tuple[str, float]]:
    """The parts of the death actions a kill of `target` sets off (at the kill's chance `p`), the actor where they are.

    Each death action of `target` fired from their cells (R.death_area(), the rules' own): the expected harm to each
    one caught (blast_harm()), a cost for the actor and their allies, a gain for a foe the actor isn't done with,
    nothing for a fixture (scenery). One blast deep: a blast that kills another bearer is left to the playouts.
    """
    if p <= EPS:
        return []
    chars = list(scene) if any(c is actor for c in scene) else [actor, *scene]
    level = lethality_of(actor, lethal)
    out = []
    for a in R.death_actions(target):
        total = 0.0
        for v in R.death_area(target, a, chars, grid)[2]:
            if SCENERY and R.fixed(v):
                continue
            if v is actor or allied(actor, v, sides):
                total -= blast_harm(target, a, v, chars, sides=sides, grid=grid)
            elif not done_with(v, level):
                total += blast_harm(target, a, v, chars, sides=sides, grid=grid)
        if abs(total) > EPS:
            out.append((f"{SETS_OFF} {a.get('name') or a['id']}", p * total))
    return out


def own_blast(actor: dict, bearer: dict, scene: Sequence[dict], sides: dict | None, grid: dict) -> float:
    """The harm `bearer`'s death actions would do to `actor` where they stand now (0 when none catches them)."""
    out = 0.0
    for a in R.death_actions(bearer):
        if any(v is actor for v in R.death_area(bearer, a, scene, grid)[2]):
            out += blast_harm(bearer, a, actor, scene, sides=sides, grid=grid)
    return out


def ripe(bearer: dict, stander: dict, scene: Sequence[dict], sides: dict | None) -> float:
    """The chance, roughly, that `bearer` dies before `stander`'s next turn (0 to 1).

    1 for one below 0 HP who loses HP each round (bleeding, burning, poisoned: dot_share()); else 1 less the HP
    between them and the death line over what can take it in a round: those losses and the threat() of their foes
    within a move of them, `stander` left out (whether the stander kills them is the stander's move: blast_parts()).
    """
    s = R.st(bearer)
    dot = sum(len(R.instances(bearer, c)) * dot_share(c, bearer) for c in R.STACKING if c in s["conditions"])
    if s["hp"] < 0 and dot > 0:
        return 1.0
    reach = dot
    for o in scene:
        if o is bearer or o is stander or not R.on_grid(o) or not R.can_act(o) or allied(bearer, o, sides):
            continue
        if mover_gap(o, R.position(o), bearer) <= max(1, enemy_reach(o, scene)):
            reach += threat(o)
    if reach <= 0:
        return 0.0
    return min(1.0, max(0.0, 1 - (s["hp"] + s["max_hp"] / 2) / reach))


class BlastView:
    """What standing on a cell costs `actor` in the blasts of the fighters about to die with a death action.

    Built once per moves() (of() is None in a scene without a living bearer, so nothing changes there). cost(): for
    each bearer whose death action, fired from their cells, would catch the actor on the cell (R.death_area()), the
    harm it would do them times the bearer's ripe(); for the bearer a move strikes (`struck`: the action, the bearer,
    the cell it is used from), only for the share of the time the move doesn't kill them (kill_share()): a kill
    pays for its blast once, in the move's own part (blast_parts()).
    """

    def __init__(self, actor: dict, bearers: list[dict], scene: Sequence[dict], sides: dict | None, grid: dict) -> None:
        """The view of `bearers` (the ripe ones) for `actor` in `scene`."""
        self.actor, self.scene, self.sides, self.grid = actor, scene, sides, grid
        self.bearers = [(b, r) for b in bearers if (r := ripe(b, actor, scene, sides)) > EPS]
        self.cells: dict = {}
        self.kills: dict = {}

    @classmethod
    def of(cls, actor: dict, scene: Sequence[dict], sides: dict | None, grid: dict) -> BlastView | None:
        """The view for `actor`, None when no living fighter of `scene` but them has a death action."""
        bearers = [b for b in scene if b is not actor and R.death_actions(b) and not R.dead(b) and R.on_grid(b)]
        if not bearers:
            return None
        view = cls(actor, bearers, scene, sides, grid)
        return view if view.bearers else None

    def per_bearer(self, cell: tuple[int, int]) -> list[tuple[dict, float]]:
        """(bearer, cost) of every ripe bearer whose blast catches the actor on `cell`."""
        if cell not in self.cells:
            got = []
            size = max(
                ((Q.area(a) or {}).get("size", 0) for b, _ in self.bearers for a in R.death_actions(b)), default=0
            )
            with placed(self.actor, cell):
                for b, r in self.bearers:
                    if mover_gap(self.actor, cell, b) > size:
                        continue
                    harm = own_blast(self.actor, b, self.scene, self.sides, self.grid)
                    if harm > EPS:
                        got.append((b, r * harm))
            self.cells[cell] = got
        return self.cells[cell]

    def escapes(
        self, reach: dict[tuple[int, int], int], start: tuple[int, int], rough: Callable[[tuple[int, int]], float]
    ) -> list[tuple[int, int]]:
        """moves()'s candidate cells out of the blasts ([] when `start` costs nothing).

        BLAST_CELLS reachable cells that cost less than `start`, the cheapest first, then by `rough`, then the fewest
        steps.
        """
        here = self.cost(start)
        if here <= EPS:
            return []
        cells = [d for d in reach if d != start and self.cost(d) < here - EPS]
        cells.sort(key=lambda d: (self.cost(d), -rough(d), reach[d], d[1], d[0]))
        return cells[:BLAST_CELLS]

    def kill_share(self, a: dict, t: dict, cell: tuple[int, int]) -> float:
        """The chance `a` on `t` from `cell` takes them past the death line (kill_chance()), worked out once."""
        key = (id(a), id(t), tuple(cell))
        if key not in self.kills:
            to = None if R.position(self.actor) == tuple(cell) else cell
            exp = X.expect_scene(self.actor, a, t, None, self.scene, sides=self.sides, grid=self.grid, to=to)
            self.kills[key] = kill_chance(exp, t)
        return self.kills[key]

    def cost(self, cell: tuple[int, int], struck: tuple | None = None) -> float:
        """What standing on `cell` costs in the blasts; the bearer `struck` names, for the share they survive it."""
        total = 0.0
        for b, x in self.per_bearer(cell):
            share = 1 - self.kill_share(*struck) if struck is not None and b is struck[1] else 1.0
            total += x * share
        return total

    def part(self, here: tuple[int, int], cell: tuple[int, int], struck: tuple | None = None) -> tuple:
        """The LATER part of a move from `here` to `cell`: the blast cost it takes off (or adds)."""
        delta = self.cost(here, struck) - self.cost(cell, struck)
        if abs(delta) <= EPS:
            return ()
        names = {b["name"] for b, _ in (*self.per_bearer(here), *self.per_bearer(cell))}
        return ((f"{LATER}{'out of' if delta > 0 else 'into'} {IN_BLAST} {', '.join(sorted(names))}", delta),)


def _bearers_in(scene: Sequence[dict]) -> bool:
    """Whether a living fighter of `scene` has a death action.

    evaluate() then caches no potential: a blast reaches, and a bearer's ripeness reads, past any potential_key().
    """
    return any(R.death_actions(c) and not R.dead(c) for c in scene)


def blast_struck(a: dict, t: dict | None, cell: tuple[int, int]) -> tuple | None:
    """What a move strikes for BlastView.cost(): (`a`, `t`, the cell it is used from), None for no one or oneself."""
    return (a, t, tuple(cell)) if t is not None and a.get("target", "opponent") != "self" else None


def place_score(
    a: dict,
    me: dict,
    t: dict | None,
    scene: Sequence[dict],
    sides: dict | None,
    *,
    grid: dict,
    run_from: tuple[int, int] | None,
    foes: list,
    threats: dict,
    engaged: Collection[int] = (),
    rows: list | None = None,
    blasts: BlastView | None = None,
) -> float:
    """How good it is to use `a` on `t` from where `me` stands (cell lookups only, no dice).

    How good it is to use `a` on `t` from where `me` stands (cell lookups only, no dice): a flank, a charge's
    run-up, a wall behind the target of a shove (WALL_WORTH) and the harm of the cells the shove puts them on
    (push_harm()), a shot from a level above the target (HIGH_GROUND_WORTH), less exposure and the risk of being
    shoved into a hazard (shove_exposure()), less the blasts of the fighters about to die with a death action that
    would catch them here (`blasts`, BlastView.cost(): not the one `a` strikes, whose kill prices its own blast).
    """
    cell = R.position(me)
    score = -exposure(cell, foes, threats, engaged, rows, grid=grid) - hazard(me, cell, grid, entering=cell != run_from)
    if blasts is not None:
        score -= blasts.cost(cell, blast_struck(a, t, cell))
    if t is not None and a.get("target", "opponent") != "self" and not Q.auto(a) and R.position(t) is not None:
        end = engage_cell(a, me, t, scene, grid)
        if end is not None:
            with placed(me, end):
                if R.flank_ally(me, t, scene, sides):
                    score += FLANK_WORTH
            if Q.charge(a) and R.charge_run(run_from, end, grid):
                score += CHARGE_WORTH
        if Q.push(a):
            h, slammed, _ = push_harm(cell, t, Q.push(a), scene, grid)
            score += h + (WALL_WORTH if slammed else 0.0)
        if R.high_ground(a, me, t, grid) == "above":
            score += HIGH_GROUND_WORTH
    if R.hazardous(me, grid) and (risk := pushers(foes, scene, grid)):
        score -= shove_exposure(me, cell, risk, scene, grid)[0]
    return score


def cells_harm(c: dict, cells: Sequence[Sequence[int]], when: str, grid: dict | None) -> tuple[float, str | None]:
    """The expected harm to `c` of the known effects of `cells` that apply `when`, and the worst cell's name.

    What the rules expect of them (X.cells_events(): each effect once, at the chance of failing its check, a fall from
    open air included), on the evaluation's scale (trouble_of()), times HAZARD_WEIGHT. (0, None) on a map without
    effects. Only what the fighter can know counts: no unrevealed hidden trap, no spent effect.
    """
    if not grid or not R.hazardous(c, grid) or not HAZARD_WEIGHT:
        return 0.0, None
    by_cell: dict[str, float] = {}
    for e in X.cells_events(c, cells, when, grid):
        by_cell[e.data["terrain"]] = by_cell.get(e.data["terrain"], 0.0) + trouble_of(e, c)
    if not by_cell:
        return 0.0, None
    worst = max(by_cell, key=by_cell.get)
    return HAZARD_WEIGHT * sum(by_cell.values()), worst if by_cell[worst] > 0 else None


def hazard(c: dict, cell: tuple[int, int], grid: dict | None, *, entering: bool = True) -> float:
    """The expected cost of `cell`'s effects for `c` ending a move there.

    Its `stay` effects, and its `enter` effects when `entering` (cells_harm()). 0 on a map without effects. (The cells
    passed on the way are left to the stopped class of the move: X.expect_scene().)
    """
    total = cells_harm(c, [cell], "stay", grid)[0]
    return total + (cells_harm(c, [cell], "enter", grid)[0] if entering else 0.0)


def push_harm(
    pusher_cell: tuple[int, int], target: dict, n: int, scene: Sequence[dict], grid: dict
) -> tuple[float, bool, str | None]:
    """What a push of `n` from `pusher_cell` would do to `target` where they stand, by the cells alone.

    (cells_harm() of the cells R.push_way() puts them on and the blocking cell they end against, whether they end
    against one, the worst cell's name). No dice: the chance to hit is the caller's.
    """
    way = R.push_way(pusher_cell, target, n, scene, grid)
    if not shoved_near(grid, R.position(target), n, spilled=R.spill_hot(target)):
        return 0.0, way.slam is not None, None
    cells = [*way.cells, way.slam] if way.slam is not None else way.cells
    h, name = cells_harm(target, cells, "shoved", grid)
    return h, way.slam is not None, name


def shoved_near(grid: dict | None, cell: Sequence[int] | None, n: int, *, spilled: frozenset = frozenset()) -> bool:
    """A cell with a `shoved` effect, or one of the spill cells `spilled`, within reach of a push of `n` from `cell`.

    Within `n` cells, or `n` + R.SLIDE_MAX on a map with sliding ground (a slide carries them on).
    """
    if not grid or not (grid.get("hazards") or spilled) or cell is None:
        return False
    reach = n + (R.SLIDE_MAX if grid.get("slide_cells") else 0)
    return any(R.cell_dist(cell, s) <= reach for s in (*grid.get("shoved_cells", ()), *spilled))


def pushers(foes: Sequence[dict], scene: Sequence[dict], grid: dict | None) -> list[tuple[dict, list[dict]]]:
    """The enemies who could push someone next turn, with their push actions (usable(): stamina, stances ...).

    Cached per suggestion on each enemy's id, cell, stamina and conditions.
    """
    key = tuple(
        (
            id(o),
            R.fid(o),
            R.position(o),
            R.st(o)["stamina"],
            tuple(sorted(R.st(o)["conditions"])),
            R.has(o, "pinned"),
            R.can_act(o),
        )
        for o in foes
    )
    memo = _CACHE.get()
    if memo is not None and key in (hit := memo.setdefault("pushers", {})):
        return hit[key][0]
    out = []
    for o in foes:
        if not R.can_act(o) or R.position(o) is None:
            continue
        acts = [
            a
            for a in R.all_actions(o)
            if Q.push(a) and a.get("target", "opponent") != "self" and usable(a, o, set(), scene, grid)
        ]
        if acts:
            out.append((o, acts))
    if memo is not None:  # the enemies kept alive with it: their id()s in the key name nobody else meanwhile
        memo["pushers"][key] = (out, list(foes))
    return out


def shove_exposure(
    me: dict, cell: tuple[int, int], rows: Sequence[tuple[dict, list[dict]]], scene: Sequence[dict], grid: dict | None
) -> tuple[float, str | None]:
    """What standing on `cell` risks from the enemies' pushes: the worst enemy's chance to hit times the harm.

    For each enemy of `rows` (pushers()) next to `cell` (pushing from where they stand), or who could step next to it
    on their move (enemy_reach(): from any free cell round it, REACH_SHARE), their best push's chance to hit `me`
    times push_harm() of pushing `me` from there; the worst enemy counts, with the worst cell's name. 0 on a map
    without cell effects.
    """
    if not rows or not shoved_near(
        grid, cell, max(Q.push(a) for _, acts in rows for a in acts), spilled=R.spill_hot(me)
    ):
        return 0.0, None
    key = None
    memo = _CACHE.get()
    if memo is not None:
        key = (
            id(me),
            tuple(cell),
            tuple(sorted(R.st(me)["conditions"])),
            R.has(me, "pinned"),
            tuple((id(c), R.position(c)) for c in scene if c is not me),
            id(rows),
        )
        if key in (hit := memo.setdefault("shove_risk", {})):
            return hit[key][:2]
    best, name = 0.0, None
    chars = list(scene) if any(c is me for c in scene) else [me, *scene]
    with placed(me, cell):
        for o, acts in rows:
            here, share, froms = R.position(o), 1.0, None
            d = R.cell_dist(here, cell)
            if d <= 1:
                froms = [here]
            elif d <= enemy_reach(o, scene):
                share = REACH_SHARE
                froms = [
                    (cell[0] + dx, cell[1] + dy)
                    for dx, dy in R.DIRECTIONS.values()
                    if not R.blocking(grid, (cell[0] + dx, cell[1] + dy))
                    and not R.occupant((cell[0] + dx, cell[1] + dy), chars, o)
                ]
            chances: dict[int, float] = {}  # hit_chance() per push: `o` isn't moved to the cell pushed from
            for f in froms or ():
                for k, a in enumerate(acts):
                    h, _, where = push_harm(f, me, Q.push(a), chars, grid)
                    if h <= 0:  # no harm: worth 0, never more than `best`
                        continue
                    if k not in chances:
                        chances[k] = hit_chance(a, o, me, chars, grid)
                    if (worth := share * chances[k] * h) > best:
                        best, name = worth, where
    if key is not None:  # what the key names by id() kept alive with it, so no other fighter takes the id meanwhile
        memo["shove_risk"][key] = (best, name, me, list(scene), rows)
    return best, name


def drag_worth(
    a: dict,
    actor: dict,
    target: dict,
    scene: Sequence[dict],
    sides: dict | None,
    *,
    lethal: dict | None,
    grid: dict | None,
) -> float:
    """What dragging `target` to where the drag goes by default is worth for the turns after it.

    What dragging `target` to where the drag goes by default is worth for the turns after it: a wall next to
    them that wasn't there, and a slam (or any action that needs the wall) to use it.
    """
    grid = grid or R.default_grid()
    if R.position(actor) is None or R.position(target) is None or R.near(target, "wall", grid):
        return 0.0
    dest = R.default_drag(actor, target, scene, grid, Q.drag(a))
    prev = R.drag_paths(actor, target, scene, grid, Q.drag(a)) if dest is not None else {}
    if dest is None or not R.near_cell(prev.get(dest, dest), "wall", grid):
        return 0.0
    best = 0.0
    for b in R.all_actions(actor):
        if (
            "wall" in b.get("requires", {}).get("target_near", [])
            and "clinch" in b.get("range", R.RANGES)
            and usable(b, actor, set(), scene, grid)
        ):
            best = max(best, value(b, actor, target, None, scene, sides=sides, lethal=lethal, shallow=True, grid=grid))
    return DRAG_DISCOUNT * best


def progress(grid: dict, start: Sequence[int], cell: Sequence[int], goal: Sequence[int]) -> int:
    """Path steps gained towards `goal` by going from `start` to `cell` (round walls, not through them)."""
    field = R.path_steps(grid, goal)
    a, b = field.get(tuple(start), R.UNREACHABLE), field.get(tuple(cell), R.UNREACHABLE)
    return a - b


def nearest_by_path(
    grid: dict, cells: Collection[tuple[int, int]], goal: Sequence[int], steps: dict, *, n: int = 1
) -> tuple[int, int]:
    """The cell of `cells` with the fewest path steps to `goal`.

    The cell of `cells` with the fewest path steps to `goal`: ties on the straight line to it, then the fewest
    steps taken to get there (`steps`, cell -> steps), then row and column. `n`: the walker's footprint.
    """
    field = R.path_steps(grid, goal, n)
    return min(
        cells,
        key=lambda d: (
            field.get(d, R.UNREACHABLE),
            (d[0] - goal[0]) ** 2 + (d[1] - goal[1]) ** 2,
            steps[d],
            d[1],
            d[0],
        ),
    )


def copies_index(copies: list, c: dict) -> int:
    """The index of `c` in `copies` (by identity)."""
    return next(i for i, x in enumerate(copies) if x is c)


def obj_key(obj: dict | None) -> str | None:
    """How an object is told apart from another kind: its name, lower case (None for no object)."""
    return None if obj is None else obj["name"].lower()


# what why_not_free() says of an action that is out of the question for the actor wherever they stand: anything but
# these (no defender given, a feature or an enemy that depends on the cell, an object to pick up)
CELL_BOUND = (
    "needs a defender",
    "not next to",
    "actor is within reach",
    "needs --object",
    "needs --item",
    "needs a cell to aim at",  # an aimed area: area_moves() gives it its aims
    "nobody in the area",
)


def usable(a: dict, actor: dict, env: set, scene: Sequence[dict], grid: dict | None) -> bool:
    """False for an action the actor can't use from any cell.

    False for an action the actor can't use from any cell (no stamina, wrong type or tags, a stance that bars
    it ...): why_not_free() with no target, minus the reasons that depend on where they stand.
    """
    why = R.why_not_free(a, actor, None, env, None, others=scene, grid=grid)
    return why is None or why.startswith(CELL_BOUND)


def moves(
    actor: dict,
    targets: dict | Sequence[dict],
    acts: list,
    env: set,
    scene: list,
    *,
    free: bool = False,
    sides: dict | None = None,
    grid: dict | None = None,
    cells: int = MAX_CELLS,
    intents: bool = True,
    movers: bool = True,
    march: list | None = None,
    lethal: dict | None = None,
    attitudes: dict | None = None,
    goals: dict | None = None,
) -> list[Move]:
    """Every legal Move for the actor (_moves()) that their attitude allows (by_attitude()).

    `attitudes`: the fight's attitude overrides by fighter id (None: the ones in force, attitudes_in()); `goals` the
    fight's goal zones by fighter id (None: the ones in force, goals_in()).
    """
    with attitudes_in(attitudes), goals_in(goals):
        out = _moves(
            actor, targets, acts, env, scene, free=free, sides=sides, grid=grid, cells=cells, intents=intents,
            movers=movers, march=march, lethal=lethal,
        )  # fmt: skip
        if any(Q.spread(a) for a in acts):
            out = with_splits(out, actor, scene, sides=sides, lethal=lethal, grid=grid)
        return by_attitude(out, actor, scene, sides=sides, grid=grid, level=lethality_of(actor, lethal), march=march)


def _moves(  # noqa: PLR0915  one walk through the candidate cells; the footprints added two lines
    actor: dict,
    targets: dict | Sequence[dict],
    acts: list,
    env: set,
    scene: list,
    *,
    free: bool = False,
    sides: dict | None = None,
    grid: dict | None = None,
    cells: int = MAX_CELLS,
    intents: bool = True,
    movers: bool = True,
    march: list | None = None,
    lethal: dict | None = None,
) -> list[Move]:
    """Every legal Move for the actor: options() from where they stand and from the cells they can reach.

    Every legal Move for the actor: options() judged from where they stand, plus the same actions from the
    cells they can reach first (free movement, up to their speed, zone of control and all). For each action and
    target only the DEST_PER_ACTION best cells are kept (place_score(): a flank, a run-up, fewer enemies able to
    reach them), and only ones that beat standing still when that is legal. A dash or a disengage is offered
    with a few destinations of its own (`movers`), and a few pure moves, a `wait` that goes somewhere (`intents`):
    the safest cell, towards the exit (for someone who wants to yield), towards the best object on the ground,
    towards whoever holds an ally. `cells` is how many candidate cells are tried (those within 2 of a target or
    next to an object). `free` ignores any compulsion and doesn't move at all. `march` are the enemies to walk up
    to when they aren't in `scene` (a fighter with nobody near looks at no one, but knows where the enemy is).
    Only live foes (live_foes(), at the actor's lethality: `lethal`) are goals: a dash towards an enemy the actor
    is done with is still listed but gets no closing-in worth, and the advance walks to live foes only.
    """
    targets = [targets] if isinstance(targets, dict | R.Fighter) else list(targets)
    everything, acts = acts, [a for a in acts if usable(a, actor, env, scene, grid)]
    areas = [a for a in acts if Q.area(a)]
    acts = [a for a in acts if not Q.area(a)]
    out = [
        Move(*o) for o in options(actor, targets, acts, env, scene, free=free, sides=sides, grid=grid, skip_base=True)
    ]
    if areas:  # from where they stand, aimed at the foes (area_moves())
        out += area_moves(actor, areas, env, scene, free=free, sides=sides, grid=grid)
    start = R.position(actor)
    if free or start is None or R.move_block(actor, scene):
        return shove_cells_chosen(out, actor, scene, sides, grid)
    grid = grid or R.default_grid()
    scene = list(scene) if any(c is actor for c in scene) else [actor, *scene]
    reach = R.reachable(actor, scene, grid, sides)
    if len(reach) <= 1:  # nowhere to walk (a pillar top): only a leap leaves
        out += _leaps(actor, acts, env, scene, sides=sides, grid=grid, start=start, reach=reach, gv=None)
        return shove_cells_chosen(out, actor, scene, sides, grid)
    foes, level, alive = _moves_foes(actor, scene, grid, sides, lethal=lethal, march=march)
    threats, engaged, rows, e_here = _foe_view(foes, start, grid)
    live, tcells, loose, exits = _moves_goals(actor, targets, grid, scene=[*scene, *(march or ())], sides=sides)
    tfeet = [R.cells_of(t) for t in live]
    na = R.foot(actor)
    shoves = ShoveView(actor, acts, foes, scene, grid)
    gv = goal_view(actor, grid, start)
    ways = WayView(actor, scene, sides, grid)
    blasts = BlastView.of(actor, scene, sides, grid)

    def rough(d: tuple[int, int]) -> float:
        """What a cell is worth whatever the action: a flank, a run-up, a wall behind the target, exposure, the goal."""
        score = (
            -exposure(d, foes, threats, engaged, rows, grid=grid)
            - hazard(actor, d, grid, entering=d != start)
            - ways.harm(d)
            - STEP_TIE * reach.get(d, R.cell_dist(start, d))
        )
        if gv is not None:
            score += gv.worth(d)
        if blasts is not None:
            score -= blasts.cost(d)
        for t, tp, tf in zip(live, tcells, tfeet, strict=True):
            if foot_gap(d, na, tf) == 1:
                with placed(actor, d):
                    if R.flank_ally(actor, t, scene, sides):
                        score += FLANK_WORTH
                if R.charge_run(start, d, grid):
                    score += CHARGE_WORTH / 2
                dx, dy = R.snap(tp[0] - d[0], tp[1] - d[1])
                if R.blocking(grid, (tp[0] + dx, tp[1] + dy)):
                    score += WALL_WORTH / 2
                score += shoves.harm(d, t) / 2
        return score - shoves.risk(d)[0]

    near = _near_cells(reach, start, tfeet, loose, exits, grid=grid, rough=rough, n=na)[:cells]
    near += [d for d in _shooting_cells(actor, reach, start, tcells, grid=grid, rough=rough) if d not in near]
    if gv is not None and not gv.inside:  # on the way to the goal: the cells nearest it are candidates too
        near += [d for d in _goal_cells(gv, reach, start, rough) if d not in near]
    if blasts is not None:  # in a blast about to go off: the cells out of it are candidates too
        near += [d for d in blasts.escapes(reach, start, rough) if d not in near]
    idx = {id(c): i for i, c in enumerate(scene)}
    plain = _plain_acts(acts)

    def exit_part(d: tuple[int, int]) -> tuple:
        if not exits:
            return ()
        gain = max(progress(grid, start, d, e) for e in exits)
        return ((f"{LATER}towards the exit", EXIT_WORTH * gain / max(1, R.speed(actor))),) if gain > 0 else ()

    def exposed(d: tuple[int, int], struck: tuple | None = None) -> tuple:
        delta = e_here - exposure(d, foes, threats, engaged, rows, grid=grid)
        parts = ((f"{LATER}exposure", delta),) if abs(delta) > EPS else ()
        if blasts is not None:
            parts += blasts.part(start, d, struck)
        if h := hazard(actor, d, grid) + ways.harm(d):  # this turn's: the playouts see it happen (no LATER)
            parts += (("terrain", -h),)
        return parts + shoves.risk_part(d, start)

    def onward(d: tuple[int, int]) -> tuple:
        """The parts of where a move ends that the playouts can't see the worth of: the exit, the goal."""
        return exit_part(d) + (gv.parts(d) if gv is not None else ())

    here_score = _here_scores(
        out, actor, scene, sides, grid, start=start, foes=foes, threats=threats, engaged=engaged, rows=rows,
        blasts=blasts,
    )  # fmt: skip
    found = _found_from_cells(
        actor,
        targets,
        near,
        plain,
        env,
        scene=scene,
        idx=idx,
        reach=reach,
        free=free,
        sides=sides,
        grid=grid,
        start=start,
        foes=foes,
        threats=threats,
        engaged=engaged,
        rows=rows,
        goal=gv,
        blasts=blasts,
    )
    _add_kept(out, found, here_score, exposed, onward)
    out = shove_cells_chosen(out, actor, scene, sides, grid)
    if THEN_PER_ACTION:
        out += then_moves(
            actor,
            out,
            scene,
            sides,
            grid,
            start=start,
            reach=reach,
            foes=foes,
            threats=threats,
            engaged=engaged,
            rows=rows,
            e_here=e_here,
            exit_part=onward,
            blasts=blasts,
        )

    if movers:
        _add_movers(
            out,
            actor,
            acts,
            live,
            env,
            scene=scene,
            sides=sides,
            grid=grid,
            free=free,
            start=start,
            level=level,
            threats=threats,
            exits=exits,
            rough=rough,
            exposed=exposed,
            exit_part=onward,
        )
    wait = next((a for a in acts if a["id"] == "wait"), None)
    if intents and wait is not None:
        _add_intents(
            out,
            actor,
            acts,
            wait,
            env,
            everything=everything,
            scene=scene,
            sides=sides,
            grid=grid,
            free=free,
            start=start,
            reach=reach,
            foes=foes,
            threats=threats,
            engaged=engaged,
            rows=rows,
            e_here=e_here,
            exits=exits,
            alive=alive,
            march=march,
            level=level,
            loose=loose,
            exposed=exposed,
            exit_part=exit_part,
            gv=gv,
        )
    if not free:
        out += _leaps(actor, acts, env, scene, sides=sides, grid=grid, start=start, reach=reach, gv=gv)
    return out


def _leaps(
    actor: dict,
    acts: list[dict],
    env: set,
    scene: Sequence[dict],
    *,
    sides: dict | None,
    grid: dict,
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    gv: GoalView | None,
) -> list[Move]:
    """The jump moves and the drop moves of the actor's first jump action (none without one); `gv` None: its own."""
    jumps = [a for a in acts if Q.jumps(a)]
    if not jumps or not R.jump_over(grid):
        return []
    gv = gv if gv is not None else goal_view(actor, grid, start)
    out = jump_moves(actor, jumps[0], env, scene, sides=sides, grid=grid, start=start, reach=reach, gv=gv)
    return out + drop_moves(actor, jumps[0], env, scene, sides=sides, grid=grid, start=start, reach=reach, gv=gv)


JUMP_MOVES = 3  # jump moves listed per turn: the best by their expected landing (jump_moves())
JUMP_TAKEOFFS = 3  # take-off cells tried besides where they stand: the reachable ones next to a gap, best first
JUMP_FALL = "falls"  # a jump's part: the expected cost of coming down in open air
JUMP_LEFT = 2  # jump_moves(): a take-off other than where they stand keeps at least this much speed for the jump


def jump_moves(
    actor: dict,
    a: dict,
    env: set,
    scene: Sequence[dict],
    *,
    sides: dict | None,
    grid: dict,
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    gv: GoalView | None,
) -> list[Move]:
    """The jumps worth listing (obstacle-courses): over a gap, a cell with effects or an obstacle (R.jump_over()).

    From where the actor stands and from the JUMP_TAKEOFFS reachable cells next to such a cell with the most speed
    left; each valued by jump_parts() (its expected landing, with the move after it towards the goal on a clean one),
    the JUMP_MOVES best kept. Nothing on a map with nothing to jump over.
    """
    over = R.jump_over(grid)
    if not over or R.size_rank(actor) > R.SIZES.index("medium"):
        return []
    speed = R.speed(actor)
    nearby = [
        d
        for d in reach
        if d != start
        and speed - reach[d] >= JUMP_LEFT
        and any((d[0] + dx, d[1] + dy) in over for dx, dy in R.DIRECTIONS.values())
    ]
    nearby.sort(key=lambda d: (reach[d], d[1], d[0]))
    found = []
    air = grid.get("open_cells") or ()
    for takeoff in [start, *nearby[:JUMP_TAKEOFFS]]:
        to = None if takeoff == start else takeoff
        for aim in sorted(R.jump_cells(actor, scene, grid, sides, to=to, over=over), key=lambda c: (c[1], c[0])):
            if aim in air:  # a drop: only when the goal's way goes down there (drop_moves())
                continue
            then = _jump_then(a, actor, to, aim, scene, sides=sides, grid=grid, gv=gv)
            parts = jump_parts(actor, takeoff, aim, scene=scene, grid=grid, gv=gv, then=then)
            found.append((sum(x for _, x in parts), -len(found), to, aim, then, parts))
    out = []
    for *_, to, aim, then, parts in sorted(found, reverse=True):
        if len(out) >= JUMP_MOVES:
            break
        if R.why_not_scene(a, actor, None, env, None, scene, None, to=to, then=then, sides=sides, grid=grid, aim=aim):
            continue
        out.append(Move(a, None, None, None, to, extra=parts, then=then, aim=aim))
    return out


DROP_MOVES = 2  # drop moves listed per turn, the best by their worth (drop_moves())


def drop_moves(
    actor: dict,
    a: dict,
    env: set,
    scene: Sequence[dict],
    *,
    sides: dict | None,
    grid: dict,
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    gv: GoalView | None,
) -> list[Move]:
    """The drops worth listing (hard-course): jumps aimed at adjacent open air, only on the goal's way down.

    A drop from a take-off (where the actor stands, or a reachable cell next to open air with speed left for it) is
    listed only when the take-off's path steps to the goal are those of that drop: its cost (R.drop_cost()) plus the
    landing's steps, so the field's best way from there goes down. Valued by jump_parts() (one sure landing: the fall,
    then the goal's parts of the landing cell); the DROP_MOVES best kept. None without a goal.
    """
    air = grid.get("open_cells") or ()
    if gv is None or gv.inside or not air or not R.can_drop(actor):
        return []
    speed = R.speed(actor)

    def edge(d: tuple[int, int]) -> list:
        return [x for dx, dy in R.DIRECTIONS.values() if (x := (d[0] + dx, d[1] + dy)) in air]

    takeoffs = [
        start,
        *sorted(
            (d for d in reach if d != start and speed - reach[d] >= 1 and edge(d)), key=lambda d: (reach[d], d[1], d[0])
        ),
    ]
    found = []
    for takeoff in takeoffs:
        here = gv.steps(takeoff)
        if here >= R.UNREACHABLE:
            continue
        for aim in edge(takeoff):
            dest, cost = R.drop_cost(aim, grid)
            if gv.steps(dest) + cost != here:
                continue
            to = None if takeoff == start else takeoff
            if R.why_not_scene(a, actor, None, env, None, scene, None, to=to, sides=sides, grid=grid, aim=aim):
                continue
            parts = jump_parts(actor, takeoff, aim, scene=scene, grid=grid, gv=gv)
            found.append((sum(x for _, x in parts), -len(found), to, aim, parts))
    return [Move(a, None, None, None, to, extra=parts, aim=aim) for *_, to, aim, parts in sorted(found, reverse=True)][
        :DROP_MOVES
    ]


def _jump_then(
    a: dict,
    actor: dict,
    to: tuple[int, int] | None,
    aim: tuple[int, int],
    scene: Sequence[dict],
    *,
    sides: dict | None,
    grid: dict,
    gv: GoalView | None,
) -> tuple[int, int] | None:
    """The move after a jump to `aim`: the cell nearest the goal the speed left reaches (None: no goal, or no gain)."""
    if gv is None:
        return None
    cells = R.then_reach(a, actor, None, to, [o for o in scene if o is not actor], sides=sides, grid=grid, aim=aim)
    best = min(cells, key=lambda d: (gv.steps(d), R.cell_dist(d, aim), d[1], d[0]), default=None)
    return best if best is not None and gv.steps(best) < gv.steps(aim) else None


def jump_parts(
    actor: dict,
    takeoff: tuple[int, int],
    aim: tuple[int, int],
    *,
    scene: Sequence[dict],
    grid: dict,
    gv: GoalView | None,
    then: tuple[int, int] | None = None,
) -> tuple:
    """A jump's parts: the expectation over its landings (R.jump_landings()) of where it ends.

    Each landing's terrain (hazard()), or for open air the fall (cells_harm() of a shove off the ledge: JUMP_FALL) and
    the cell it lands on below; the goal's parts of where they end (`then` after a clean landing).
    """
    with placed(actor, takeoff):
        landings = R.jump_landings(actor, aim, scene, grid)
    air = grid.get("open_cells") or ()
    acc: dict[str, float] = {}
    for cell, p, short, scattered in landings:
        if cell in air:
            label, harm = JUMP_FALL, cells_harm(actor, [cell], "shoved", grid)[0]
            end = R.fall_landing(cell, actor, scene, grid)[3]
        else:
            label, harm = "terrain", hazard(actor, cell, grid)
            end = then if then is not None and cell == tuple(aim) and not short and not scattered else cell
        acc[label] = acc.get(label, 0.0) - p * harm
        for lab, x in gv.parts(end) if gv is not None else ():
            acc[lab] = acc.get(lab, 0.0) + p * x
    return tuple((k, v) for k, v in acc.items() if abs(v) > EPS)


class WayView:
    """moves()'s view of the pushing cells a move passes on its way (hard-course), each destination worked out once.

    `harm(d)`: cells_harm() of the known `enter` effects with a `push` on R.move_path() to `d`, `d` itself left out
    (hazard() has it): a spring plate passed throws the mover off their way, a fall included. 0 on a map without
    pushing cells, so no other map's scores move.
    """

    def __init__(self, actor: dict, scene: Sequence[dict], sides: dict | None, grid: dict) -> None:
        """The actor's ways on `grid`."""
        self.actor, self.scene, self.sides, self.grid = actor, scene, sides, grid
        self.on = bool(grid.get("push_cells"))
        self.seen: dict = {}

    def harm(self, d: tuple[int, int]) -> float:
        """The expected harm of the pushing cells passed on the way to `d` (see the class)."""
        if not self.on:
            return 0.0
        d = tuple(d)
        if d not in self.seen:
            way = R.move_path(self.actor, d, self.scene, self.grid, self.sides) or []
            passed = [x for x in way[:-1] if x in self.grid["push_cells"]]
            self.seen[d] = cells_harm(self.actor, passed, "enter", self.grid)[0] if passed else 0.0
        return self.seen[d]


class ShoveView:
    """moves()'s view of the shoves on a map with cell effects, each cell worked out once.

    `harm(d, t)`: what the actor's longest push from `d` would put `t` into (push_harm(), no dice); `risk(d)`: the
    enemies' pushes against the actor standing on `d` (shove_exposure()); `risk_part(d, start)`: the SHOVE_RISK part
    of a move to `d`, the risk taken off (or added to) the one where they stand. All 0 on a map without effects.
    """

    def __init__(self, actor: dict, acts: list[dict], foes: list[dict], scene: Sequence[dict], grid: dict) -> None:
        """The actor's pushes and the enemies who push, on `grid`."""
        self.actor, self.scene, self.grid = actor, scene, grid
        on = R.hazardous(actor, grid)
        self.push_n = max((Q.push(a) for a in acts if Q.push(a)), default=0) if on else 0
        self.rows = pushers(foes, scene, grid) if on else []
        self.risks: dict = {}

    def harm(self, d: tuple[int, int], t: dict) -> float:
        """What the actor's longest push from `d` would put `t` into (0 without a push or a map with effects)."""
        return push_harm(d, t, self.push_n, self.scene, self.grid)[0] if self.push_n else 0.0

    def risk(self, d: tuple[int, int]) -> tuple[float, str | None]:
        """shove_exposure() of the actor on `d`, once per cell."""
        if not self.rows:
            return 0.0, None
        if d not in self.risks:
            self.risks[d] = shove_exposure(self.actor, d, self.rows, self.scene, self.grid)
        return self.risks[d]

    def risk_part(self, d: tuple[int, int], start: tuple[int, int]) -> tuple:
        """The SHOVE_RISK part of a move to `d`: the risk where they stand less the risk there (when it changes)."""
        if not self.rows:
            return ()
        (here, here_name), (there, there_name) = self.risk(start), self.risk(d)
        delta = here - there
        return ((f"{SHOVE_RISK} {there_name or here_name}", delta),) if abs(delta) > EPS else ()


def shove_cells_chosen(
    out: list[Move], actor: dict, scene: Sequence[dict], sides: dict | None, grid: dict | None
) -> list[Move]:
    """`out` with each throw's `land` and each drag's `to` chosen by the hazards they put the target in.

    On a map with cell effects or soft ground, a throw's landing cells (R.land_cells()) and a drag's end cells
    (R.drag_paths()) are scored by shoved_harm() of what R.shove_cells() puts the target on less the soft ground they
    end on (R.soft_at(); both a cost for an ally), less, for a drag, the actor's own hazard() on the way they walk;
    when the cells differ, the move takes the best (the engine's default on a tie, else the first), one move per
    action and target; when they don't, it is left to the engine (None).
    """
    if not grid or not (R.hazardous(actor, grid) or grid.get("soft_cells")):
        return out
    chars = list(scene) if any(c is actor for c in scene) else [actor, *scene]
    return [_shove_cell(m, actor, chars, sides, grid) for m in out]


def _shove_cell(m: Move, actor: dict, chars: list[dict], sides: dict | None, grid: dict) -> Move:
    a, t = m.action, m.target
    throw = Q.landing(a)
    if t is None or R.position(t) is None or R.position(actor) is None or not (throw or Q.drag(a)):
        return m
    if (throw and m.land is not None) or (Q.drag(a) and m.to is not None):
        return m
    if throw and m.to is not None and tuple(m.to) != R.position(actor):
        with at(actor, m.to, grid):
            return _best_shove_cell(m, actor, chars, sides, grid)
    return _best_shove_cell(m, actor, chars, sides, grid)


def _best_shove_cell(m: Move, actor: dict, chars: list[dict], sides: dict | None, grid: dict) -> Move:
    a, t = m.action, m.target
    sign = -1.0 if allied(actor, t, sides) else 1.0
    if Q.landing(a):
        field, cands = "land", R.land_cells(actor, t, chars, grid)
        default = cands[0] if cands else None
        ways = {}
    else:
        prev = R.drag_paths(actor, t, chars, grid, Q.drag(a))
        field, cands = "to", list(prev)
        default = R.default_drag(actor, t, chars, grid, Q.drag(a))
        ways = {c: R.path_to(prev, c) for c in cands}
    worth = {}
    for c in cands:
        put = R.shove_cells(actor, t, a, chars, grid, **{field: c})
        cells = [x for x, _ in put]
        end = next((x for x, slammed in reversed(put) if not slammed), R.position(t))
        own = sum(hazard(actor, x, grid) for x in ways.get(c, ()))  # a drag: the actor walks the way first
        worth[c] = round(sign * (cells_harm(t, cells, "shoved", grid)[0] - R.soft_at(end, grid)) - own, 6)
    if len(set(worth.values())) <= 1:
        return m
    top = max(worth.values())
    best = default if worth.get(default) == top else next(c for c in cands if worth[c] == top)
    return m._replace(**{field: best})


def _moves_foes(
    actor: dict, scene: Sequence[dict], grid: dict, sides: dict | None, *, lethal: dict | None, march: list[dict] | None
) -> tuple[list[dict], str, list[dict]]:
    foes = [o for o in scene if o is not actor and R.on_grid(o) and not allied(actor, o, sides)]
    level = lethality_of(actor, lethal)
    alive = harmless_last([o for o in foes if real_foe(actor, o, sides) and not done_with(o, level)])  # live_foes()
    way = in_the_way(
        actor, alive if march is None else [o for o in march if not done_with(o, level)], scene, grid, sides
    )
    if way is not None:  # a trap in the way is the goal: standing next to it is why they go, not a danger of it
        foes = [o for o in foes if o is not way]
    return foes, level, alive


def _foe_view(
    foes: list[dict], start: tuple[int, int], grid: dict
) -> tuple[dict[int, float], set[int], list[tuple], float]:
    threats = {id(o): threat(o) for o in foes}
    engaged = {id(o) for o in foes if R.reach_dist(R.position(o), start, grid) <= 1 or R.dist_to_cell(o, start) <= 1}
    rows = foe_rows(foes, threats, engaged)
    e_here = exposure(start, foes, threats, engaged, rows, grid=grid)
    return threats, engaged, rows, e_here


def _moves_goals(
    actor: dict, targets: list[dict], grid: dict, *, scene: Sequence[dict], sides: dict | None
) -> tuple[list[dict], list[tuple[int, int]], list[tuple[int, int]], list[tuple[int, int]]]:
    live = [t for t in targets if t is not actor and R.on_grid(t) and not R.dead(t)]
    tcells = [R.position(t) for t in live]
    loose = [] if R.st(actor).get("holding") else [tuple(o["at"]) for o in R.ground_of(actor) if o.get("at")]
    out = heads_out(actor, scene, sides)
    exits = [c for c, e in grid["cells"].items() if "exit" in e["tags"]] if out else []
    return live, tcells, loose, exits


def _near_cells(
    reach: dict[tuple[int, int], int],
    start: tuple[int, int],
    tfeet: list[tuple],
    loose: list[tuple[int, int]],
    exits: list[tuple[int, int]],
    *,
    grid: dict,
    rough: Callable[[tuple[int, int]], float],
    n: int = 1,
) -> list[tuple[int, int]]:
    near = [
        d
        for d in reach
        if d != start
        and (
            any(foot_gap(d, n, tf, grid) <= NEAR_TARGET for tf in tfeet)
            or any(R.cell_dist(d, o) <= 1 for o in loose)
            or (exits and R.near_cell(d, "exit", grid))
        )
    ]
    near.sort(key=lambda d: (-rough(d), reach[d], d[1], d[0]))

    def kind_of(d: tuple[int, int]) -> tuple:
        return (
            round(rough(d), 6),
            tuple(min(foot_gap(d, n, tf, grid), 3) for tf in tfeet),
            tuple(R.cell_dist(d, o) <= 1 for o in loose),
            R.near_cell(d, "exit", grid),
        )

    kinds, picked = {kind_of(start)}, []  # cells that stand in the same relation to everyone and everything as
    for d in near:  # another (or as where they stand now) are one choice: only one of them is tried
        if (kind := kind_of(d)) not in kinds:
            kinds.add(kind)
            picked.append(d)
    return picked


def foot_gap(d: tuple[int, int], n: int, cells: Sequence[tuple], grid: dict | None = None) -> int:
    """How far an n x n footprint on top-left `d` is from a footprint `cells` (their nearest cells).

    R.reach_dist() on `grid` (the ends of a stair are next to each other), R.cell_dist() without one; one pair for
    two 1-cell fighters.
    """
    if n == 1 and len(cells) == 1:
        return R.reach_dist(d, cells[0], grid) if grid is not None else R.cell_dist(d, cells[0])
    return R.foot_dist(R.square(tuple(d), n), cells, grid, stairs=grid is not None)


def mover_gap(mover: dict, cell: tuple[int, int], other: dict) -> int:
    """foot_gap() (cell_dist()) from `mover` standing with its top-left on `cell` to where `other` stands."""
    return foot_gap(cell, R.foot(mover), R.cells_of(other))


def _shooting_cells(
    actor: dict,
    reach: dict[tuple[int, int], int],
    start: tuple[int, int],
    tcells: list[tuple[int, int]],
    *,
    grid: dict,
    rough: Callable[[tuple[int, int]], float],
) -> list[tuple[int, int]]:
    """moves()'s cells to throw or shoot from across levels: up to SHOT_CELLS, the best by `rough`.

    On a map with levels, for an actor holding something to throw or shoot: the cells they can reach on another level
    than a target, from which that target is within THROW_RANGE (R.shot_dist()) and in sight. [] otherwise.
    """
    held = R.st(actor).get("holding") or {}
    if not R.leveled(grid) or not {"throwable", "ranged"} & set(held.get("tags", ())):
        return []
    spots = [
        d
        for d in reach
        if d != start
        and any(
            R.across(d, tp, grid) and R.shot_dist(d, tp, grid) <= R.THROW_RANGE and R.sees(d, tp, grid) for tp in tcells
        )
    ]
    spots.sort(key=lambda d: (-rough(d), reach[d], d[1], d[0]))
    return spots[:SHOT_CELLS]


GOAL_CELLS = 2  # moves(): the reachable cells nearest the actor's goal tried as places to act from


def _goal_cells(
    gv: GoalView, reach: dict[tuple[int, int], int], start: tuple[int, int], rough: Callable[[tuple[int, int]], float]
) -> list[tuple[int, int]]:
    """The GOAL_CELLS reachable cells with the fewest path steps to the goal (fewer than from `start`), best first."""
    here = gv.steps(start)
    cells = [d for d in reach if d != start and gv.steps(d) < here]
    cells.sort(key=lambda d: (gv.steps(d), -rough(d), gv.line(d), reach[d], d[1], d[0]))
    return cells[:GOAL_CELLS]


def _plain_acts(acts: list[dict]) -> list[dict]:
    return [
        a for a in acts if not Q.move(a) and not Q.drag(a) and (a.get("target", "opponent") != "self" or Q.picks_up(a))
    ]


def _here_scores(
    out: list[Move],
    actor: dict,
    scene: Sequence[dict],
    sides: dict | None,
    grid: dict,
    *,
    start: tuple[int, int],
    foes: list[dict],
    threats: dict[int, float],
    engaged: Collection[int],
    rows: list[tuple],
    blasts: BlastView | None = None,
) -> dict[tuple, float]:
    here_score = {}
    for m in out:
        a = m.action
        if Q.move(a) or Q.drag(a) or (a.get("target", "opponent") == "self" and not Q.picks_up(a)):
            continue
        here_score[(a["id"], id(m.target), obj_key(m.object), id(m.compel_target))] = place_score(
            a,
            actor,
            m.target,
            scene,
            sides,
            grid=grid,
            run_from=start,
            foes=foes,
            threats=threats,
            engaged=engaged,
            rows=rows,
            blasts=blasts,
        )
    return here_score


def _found_from_cells(
    actor: dict,
    targets: list[dict],
    cells: list[tuple[int, int]],
    plain: list[dict],
    env: set[str],
    *,
    scene: Sequence[dict],
    idx: dict[int, int],
    reach: dict[tuple[int, int], int],
    free: bool,
    sides: dict | None,
    grid: dict,
    start: tuple[int, int],
    foes: list[dict],
    threats: dict[int, float],
    engaged: Collection[int],
    rows: list[tuple],
    goal: GoalView | None = None,
    blasts: BlastView | None = None,
) -> dict[tuple, list[tuple]]:
    found: dict = {}
    for d in cells:
        with at(actor, d, grid):  # the actor on that cell for a moment: what they would see from there
            tgt = [t for t in targets if id(t) in idx]
            bands = {R.band_between(actor, t2) for t2 in tgt if t2 is not actor}  # once per cell, not per action
            fits = [
                a
                for a in plain
                if a.get("target", "opponent") == "self"
                or (bands and (Q.closing(a) or not bands.isdisjoint(a.get("range", R.RANGES))))
            ]
            for a, t, obj, ct in options(
                actor, tgt, fits, env, scene, free=free, sides=sides, grid=grid, skip_base=True
            ):
                key = (a["id"], id(t), obj_key(obj), id(ct))
                score = place_score(
                    a,
                    actor,
                    t,
                    scene,
                    sides,
                    grid=grid,
                    run_from=start,
                    foes=foes,
                    threats=threats,
                    engaged=engaged,
                    rows=rows,
                    blasts=blasts,
                )
                if goal is not None:  # a cell on the way to the goal beats standing still by what it gains
                    score += goal.worth(d)
                found.setdefault(key, []).append((score, reach[d], d, a, t, obj, ct))
    return found


def _add_kept(
    out: list[Move],
    found: dict[tuple, list[tuple]],
    here_score: dict[tuple, float],
    exposed: Callable[..., tuple],
    exit_part: Callable[[tuple[int, int]], tuple],
) -> None:
    for key, cand in found.items():
        cand.sort(key=lambda c: (-c[0], c[1], c[2][1], c[2][0]))
        base = here_score.get(key)
        kept, seen = [], set()
        for score, _, d, a, t, obj, ct in cand:
            if base is not None and score <= base + 1e-9:
                break
            if round(score, 6) in seen:
                continue
            seen.add(round(score, 6))
            kept.append(Move(a, t, obj, ct, d, extra=exposed(d, blast_struck(a, t, d)) + exit_part(d)))
        out += kept[: DEST_PER_ACTION - (base is not None)]


def _add_movers(
    out: list[Move],
    actor: dict,
    acts: list[dict],
    live: list[dict],
    env: set[str],
    *,
    scene: Sequence[dict],
    sides: dict | None,
    grid: dict,
    free: bool,
    start: tuple[int, int],
    level: str,
    threats: dict[int, float],
    exits: list[tuple[int, int]],
    rough: Callable[[tuple[int, int]], float],
    exposed: Callable[[tuple[int, int]], tuple],
    exit_part: Callable[[tuple[int, int]], tuple],
) -> None:
    for a in acts:
        if not Q.move(a) or a.get("target", "opponent") == "self":
            continue
        for t in live:
            if allied(actor, t, sides) and not needs_help(t):
                continue  # a dash towards a friend is only worth it to help them
            tp = R.position(t)
            mc = R.move_cells(a, actor, scene, grid, sides)
            if not (
                R.why_not_free(a, actor, t, env, None, others=scene, grid=grid) is None
                and R.compel_target_problem(a, t, None) is None
                and (free or R.compelled_block(a, actor, t, env, scene, grid=grid) is None)
            ):
                continue
            field = R.path_steps(grid, tp)
            far = field.get(start, R.UNREACHABLE)
            opts = _mover_opts(a, mc, field, far, tp, start=start, rough=rough)
            if exits:
                opts.sort(key=lambda d: -max(progress(grid, start, d, e) for e in exits))  # stable
            kept = _distinct_dests(opts, field, rough)
            for d in kept:
                gain = ()
                if Q.move(a) == "dash" and real_foe(actor, t, sides) and not done_with(t, level):
                    gain = _closing_gain(actor, t, far, field.get(d, R.UNREACHABLE), threats, cost=a.get("cost", 0))
                out.append(Move(a, t, None, None, d, extra=gain + exposed(d) + exit_part(d)))


def _mover_opts(
    a: dict,
    mc: dict[tuple[int, int], int],
    field: dict[tuple[int, int], int],
    far: int,
    tp: tuple[int, int],
    *,
    start: tuple[int, int],
    rough: Callable[[tuple[int, int]], float],
) -> list[tuple[int, int]]:
    if Q.move(a) == "dash":
        opts = [d for d in mc if d != start and field.get(d, R.UNREACHABLE) < far]
        opts.sort(
            key=lambda d: (
                field.get(d, R.UNREACHABLE),
                -rough(d),
                (d[0] - tp[0]) ** 2 + (d[1] - tp[1]) ** 2,
                mc[d],
                d[1],
                d[0],
            )
        )
    else:
        opts = [d for d in mc if d != start and field.get(d, R.UNREACHABLE) > far]
        opts.sort(key=lambda d: (-rough(d), -field.get(d, R.UNREACHABLE), mc[d], d[1], d[0]))
    return opts


def _distinct_dests(
    opts: list[tuple[int, int]], field: dict[tuple[int, int], int], rough: Callable[[tuple[int, int]], float]
) -> list[tuple[int, int]]:
    kept, seen = [], set()
    for d in opts:
        key2 = (round(rough(d), 6), field.get(d, R.UNREACHABLE))
        if key2 in seen:
            continue
        seen.add(key2)
        kept.append(d)  # in move_cells(), so the move itself is fine
        if len(kept) == DEST_PER_ACTION:
            break
    return kept


def _closing_gain(
    actor: dict, t: dict, far: int, after: int, threats: dict[int, float], *, cost: int = 0
) -> tuple[tuple[str, float], ...]:
    """What a dash closing in on `t` makes possible next turn, for the share of the way it covers.

    The actor's blow then (one they can pay for after the dash's `cost`: ready_threat()) beyond `t`'s reply.
    """
    before, in_reach = far, R.speed(actor) + 1
    share = 1.0 if after <= in_reach else (before - after) / max(1, before - in_reach)
    mine, theirs = ready_threat(actor, cost), threats.get(id(t), 0.0)
    worth = NEXT_TURN * max(mine - theirs, CLOSE_FLOOR * mine) * share  # beyond their reply
    return ((f"{LATER}closer for the next turn", worth),)


def _add_intents(
    out: list[Move],
    actor: dict,
    acts: list[dict],
    wait: dict,
    env: set[str],
    *,
    everything: list[dict],
    scene: Sequence[dict],
    sides: dict | None,
    grid: dict,
    free: bool,
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    foes: list[dict],
    threats: dict[int, float],
    engaged: Collection[int],
    rows: list[tuple],
    e_here: float,
    exits: list[tuple[int, int]],
    alive: list[dict],
    march: list[dict] | None,
    level: str,
    loose: list[tuple[int, int]],
    exposed: Callable[[tuple[int, int]], tuple],
    exit_part: Callable[[tuple[int, int]], tuple],
    gv: GoalView | None = None,
) -> None:
    """moves()'s pure moves (a `wait` that goes somewhere), each with the parts of where it ends (and the goal's)."""
    goals: dict = {}

    def goal(d: tuple[int, int], extra: Sequence[tuple[str, float]]) -> None:
        if d != start and d not in goals:
            goals[d] = extra

    _safe_goal(
        goal,
        foes,
        threats,
        start=start,
        reach=reach,
        engaged=engaged,
        rows=rows,
        grid=grid,
        e_here=e_here,
        exposed=exposed,
    )
    if exits:
        e = min(exits, key=lambda e: (R.steps_to(grid, start, e), R.cell_dist(start, e), e[1], e[0]))
        d = nearest_by_path(grid, reach, e, reach)
        goal(d, exposed(d) + exit_part(d))
    _attitude_goals(goal, actor, foes, scene=[*scene, *(march or ())], sides=sides, grid=grid, start=start,
                    reach=reach, exits=exits, exposed=exposed)  # fmt: skip
    marched = alive if march is None else [o for o in march if not done_with(o, level)]
    if attitude_of(actor) == "defensive":  # walks only towards whoever attacked them
        grudge = set(R.provoked_by(actor))
        marched = [o for o in marched if R.fid(o) in grudge]
    walker = advance(actor, marched, threats, reach, start, grid=grid, scene=scene, sides=sides)
    if walker is not None and gv is not None and walker[3]:
        walker = None  # a march with a goal is to the goal (or, in it, no march: they hold it)
    if gv is not None and not gv.inside:
        _goal_walk(goal, gv, foes, threats, start=start, reach=reach, engaged=engaged, grid=grid, exposed=exposed,
                   marching=march is not None or walker is None)  # fmt: skip
    if walker is not None:
        _perch_goal(goal, walker, actor, foes, threats, out=out, scene=scene, start=start, reach=reach,
                    engaged=engaged, grid=grid, exposed=exposed)  # fmt: skip
        _walker_goal(goal, walker, foes, threats, start=start, engaged=engaged, grid=grid, exposed=exposed)
    if loose:
        _object_goal(goal, actor, everything, start=start, reach=reach, grid=grid, exposed=exposed)
    if any(Q.interrupt(a) is not None for a in acts):
        _rescue_goal(goal, actor, scene, sides, start=start, reach=reach, grid=grid, exposed=exposed)
    for d, extra in goals.items():
        if legal(wait, actor, None, env, None, scene=scene, ct=None, free=free, sides=sides, grid=grid, to=d):
            more = gv.parts(d) if gv is not None and not any(lab in GOAL_LABELS for lab, _ in extra) else ()
            out.append(Move(wait, None, None, None, d, extra=(*extra, *more)))


def _goal_walk(
    goal: Callable[[tuple[int, int], tuple], None],
    gv: GoalView,
    foes: list[dict],
    threats: dict[int, float],
    *,
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    engaged: Collection[int],
    grid: dict,
    exposed: Callable[[tuple[int, int]], tuple],
    marching: bool,
) -> None:
    """The walk to the goal (goal-zones): the reachable cell with the fewest path steps to the zone.

    Ties on the straight way in (GoalView.line()), the fewest steps taken, then row and column. Its parts: the
    goal's (GoalView.parts()) and the risk of the cell (exposed()); while `marching` (no blow possible this turn)
    the risk is the change in exposure and the cell's terrain, and the walk nets at least ADVANCE_FLOOR after it, as
    advance()'s march does (_walker_goal()).
    """
    here = gv.steps(start)
    d = min(reach, key=lambda d: (gv.steps(d), gv.line(d), reach[d], d[1], d[0]))
    if gv.steps(d) >= here:
        return
    parts = gv.parts(d)
    if not marching:
        goal(d, (*exposed(d), *parts))
        return
    delta = exposure(start, foes, threats, engaged, foe_rows(foes, threats, engaged), grid=grid) - exposure(
        d, foes, threats, engaged, foe_rows(foes, threats, engaged), grid=grid
    )
    risk = ((f"{LATER}exposure", delta),) if abs(delta) > EPS else ()
    risk += tuple(p for p in exposed(d) if p[0] == "terrain")
    short = ADVANCE_FLOOR - sum(x for _, x in (*risk, *parts))
    floor = ((f"{LATER}marching on the goal", short),) if short > EPS else ()
    goal(d, (*risk, *parts, *floor))


def _attitude_goals(
    goal: Callable[[tuple[int, int], tuple], None],
    actor: dict,
    foes: list[dict],
    *,
    scene: Sequence[dict],
    sides: dict | None,
    grid: dict,
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    exits: list[tuple[int, int]],
    exposed: Callable[[tuple[int, int]], tuple],
) -> None:
    """The intents of an attitude that holds back: away from the enemies, next to the leader.

    Passive: away from the enemies within a move and a step. Avoiding (or a follower with no leader) on a map with no
    exit: away from every enemy (with an exit, the exit's intent does it). Follow: a cell next to the leader, the one
    farthest from the nearest enemy first (behind the leader), else as near the leader as they can get.
    """
    att = attitude_of(actor)
    if att not in HARMLESS:
        return
    lead = leader_of(actor, scene, sides) if att == "follow" else None
    if lead is not None:
        _follow_goal(goal, actor, lead, foes, grid=grid, start=start, reach=reach, exposed=exposed)
        return
    near = foes if att != "passive" else [o for o in foes if R.cell_dist(R.position(o), start) <= R.speed(o) + 1]
    near = [o for o in near if R.can_act(o) and not R.fixed(o)]
    if near and (att == "passive" or not exits):
        _away_goal(goal, near, start=start, reach=reach, exposed=exposed)


def _away_goal(
    goal: Callable[[tuple[int, int], tuple], None],
    near: list[dict],
    *,
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    exposed: Callable[[tuple[int, int]], tuple],
) -> None:
    def room(d: tuple[int, int]) -> int:
        return min(R.dist_to_cell(o, d) for o in near)

    d = max(reach, key=lambda d: (room(d), -reach[d], -d[1], -d[0]))
    if room(d) > room(start):
        goal(d, (*exposed(d), (f"{LATER}keeping away from {_names(near)}", AWAY_WORTH)))


def _names(cs: Sequence[dict]) -> str:
    return " and ".join(c["name"] for c in cs[:2]) + (" ..." if len(cs) > 2 else "")  # noqa: PLR2004  two names


def _follow_goal(
    goal: Callable[[tuple[int, int], tuple], None],
    actor: dict,
    lead: dict,
    foes: list[dict],
    *,
    grid: dict,
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    exposed: Callable[[tuple[int, int]], tuple],
) -> None:
    n, feet = R.foot(actor), R.cells_of(lead)
    if foot_gap(start, n, feet, grid) <= 1:
        return  # already with them
    by = [d for d in reach if foot_gap(d, n, feet, grid) == 1]
    if by:

        def safety(d: tuple[int, int]) -> int:
            return min((R.dist_to_cell(o, d) for o in foes if R.position(o)), default=0)

        d = max(by, key=lambda d: (safety(d), -reach[d], -d[1], -d[0]))
    else:
        d = nearest_by_path(grid, reach, R.position(lead), reach, n=n)
        if d == start:
            return
    goal(d, (*exposed(d), (f"{LATER}staying with {lead['name']}", FOLLOW_WORTH)))


def _safe_goal(
    goal: Callable[[tuple[int, int], tuple], None],
    foes: list[dict],
    threats: dict[int, float],
    *,
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    engaged: Collection[int],
    rows: list[tuple],
    grid: dict,
    e_here: float,
    exposed: Callable[[tuple[int, int]], tuple],
) -> None:
    crowd = [o for o in foes if R.can_act(o) and R.cell_dist(R.position(o), start) <= R.speed(o) + 1]
    if len(crowd) > 1:  # several enemies can get at them: somewhere fewer can (one enemy is a fight, not a crowd)
        safe = min(
            reach,
            key=lambda d: (
                exposure(d, foes, threats, engaged, rows, grid=grid),
                -min(R.cell_dist(d, R.position(o)) for o in foes),
                reach[d],
                d[1],
                d[0],
            ),
        )
        if exposure(safe, foes, threats, rows=foe_rows(foes, threats), grid=grid) < e_here - 1e-9:
            goal(safe, exposed(safe))


def _walker_goal(
    goal: Callable[[tuple[int, int], tuple], None],
    walker: tuple,
    foes: list[dict],
    threats: dict[int, float],
    *,
    start: tuple[int, int],
    engaged: Collection[int],
    grid: dict,
    exposed: Callable[[tuple[int, int]], tuple],
    label: str | None = None,
) -> None:
    """advance()'s walk as a goal: its cell, with its risk parts and its advancing part.

    advance()'s walk as a goal: its cell, with its risk parts and its advancing part. When a blow is possible this
    turn, the risk is the exposure and terrain of the cell (exposed()). A march (no blow possible this turn): the
    risk is the change in exposure to the other enemies (the one walked up to is why they walk, not a danger of it)
    plus the cell's terrain, and the advancing part is raised so that the march nets at least ADVANCE_FLOOR after
    that risk: a free move beats waiting, even towards a pack. The risk parts stay in the explanation. `label` names
    the advancing part (default: "advancing on <name>").
    """
    d, name, worth, marching, e = walker
    risk = exposed(d)
    if marching:  # nobody to fight this turn: the one they walk up to is why they walk, not a danger of it
        rest = foe_rows([o for o in foes if o is not e], threats, engaged)
        delta = exposure(start, foes, threats, engaged, rest, grid=grid) - exposure(
            d, foes, threats, engaged, rest, grid=grid
        )
        risk = ((f"{LATER}exposure", delta),) if abs(delta) > EPS else ()
        risk += tuple(p for p in exposed(d) if p[0] == "terrain")
        worth = max(worth, ADVANCE_FLOOR - sum(x for _, x in risk))  # the floor is net of the march's risk
    goal(d, (*risk, (f"{LATER}{label or f'advancing on {name}'}", worth)))


def perches(grid: dict, cell: Sequence[int]) -> list:
    """The cells to throw at someone on `cell` from above: [] on a map without levels.

    The cells of `grid` one can stand on (not blocking) on a level above `cell`'s, from which `cell` is within
    R.THROW_RANGE (R.shot_dist()) and in sight (R.sees()), in R.shot_window() order. Cached per map and cell.
    """
    if not R.leveled(grid):
        return []
    hit = _PERCHES.get(id(grid))
    if hit is None or hit[0] is not grid:
        if len(_PERCHES) >= PERCH_MAPS:
            _PERCHES.clear()
        hit = _PERCHES[id(grid)] = (grid, {})
    cell = tuple(cell)
    if cell not in hit[1]:
        z = R.level_of(cell, grid)
        hit[1][cell] = [
            p
            for p in R.shot_window(cell, R.THROW_RANGE, grid)
            if R.level_of(p, grid) > z
            and not R.blocking(grid, p)
            and R.shot_dist(p, cell, grid) <= R.THROW_RANGE
            and R.sees(p, cell, grid)
        ]
    return hit[1][cell]


def throws(actor: dict) -> bool:
    """The actor holds something to throw or shoot (a THROWN tag)."""
    return bool(THROWN & set((R.st(actor).get("holding") or {}).get("tags", ())))


def throwable_on_way(actor: dict, grid: dict, start: tuple[int, int], perch: tuple[int, int]) -> tuple[int, int] | None:
    """Where something to throw lies on the way to `perch` (None: nowhere): a detour of PERCH_SLACK steps at most.

    The cell of the throwable (a THROWN tag) on the ground with the shortest way from `start` through it to `perch`,
    then the nearest to `start`, row, column.
    """
    field = R.path_steps(grid, perch)
    direct = field.get(start, R.UNREACHABLE)
    best = None
    for o in R.ground_of(actor):
        at = tuple(o["at"]) if o.get("at") else None
        if at is None or not THROWN & set(o.get("tags", ())) or R.obj_unmet(actor, o):
            continue
        there = R.steps_to(grid, start, at)
        key = (there + field.get(at, R.UNREACHABLE), there, at[1], at[0])
        if key[0] <= direct + PERCH_SLACK and (best is None or key < best[0]):
            best = (key, at)
    return None if best is None else best[1]


def _perch_goal(
    goal: Callable[[tuple[int, int], tuple], None],
    walker: tuple,
    actor: dict,
    foes: list[dict],
    threats: dict[int, float],
    *,
    out: list[Move],
    scene: Sequence[dict],
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    engaged: Collection[int],
    grid: dict,
    exposed: Callable[[tuple[int, int]], tuple],
) -> None:
    """A march to high ground: the perch (perches()) nearest the actor, for an enemy they can't reach this turn.

    Only on a map with levels, for a march (advance(): no blow possible this turn) on a fighter, by an actor who
    holds something to throw or finds it on the way (throwable_on_way()), and when the perch is at most PERCH_SLACK
    path steps farther than the enemy. The goal is the reachable cell nearest the perch (empty-handed: nearest the
    throwable on the way, to pick it up first), worth the march's advancing part plus PERCH_WORTH (_walker_goal(),
    the part "up to <level> to throw at <name>"); the moves of `out` that pick that throwable up get the same part.
    """
    _, name, worth, marching, e = walker
    if not marching or not R.leveled(grid) or R.fixed(e):
        return
    mine, ep = R.path_steps(grid, start), R.position(e)
    taken = {R.position(o) for o in scene if o is not actor and R.on_grid(o)}
    spots = [p for p in perches(grid, ep) if p in mine and p not in taken]
    if not spots:
        return
    p = min(spots, key=lambda p: (mine[p], R.shot_dist(p, ep, grid), p[1], p[0]))
    if mine[p] > mine.get(ep, R.UNREACHABLE) + PERCH_SLACK:
        return
    aim = p if throws(actor) else throwable_on_way(actor, grid, start, p)  # empty-handed: the throwable first
    if aim is None:
        return
    label = f"up to {R.level_name(R.level_of(p, grid), grid)} to throw at {name}"
    if aim != p:  # the pick-up is the first step of the climb
        part = (f"{LATER}{label}", worth + PERCH_WORTH)
        out[:] = [
            m._replace(extra=(*m.extra, part))
            if Q.picks_up(m.action) and m.object is not None and tuple(m.object.get("at") or ()) == aim
            else m
            for m in out
        ]
    to = nearest_by_path(grid, reach, aim, reach)
    if progress(grid, start, to, aim) <= 0:
        return
    walk = (to, name, worth + PERCH_WORTH, True, e)
    _walker_goal(goal, walk, foes, threats, start=start, engaged=engaged, grid=grid, exposed=exposed, label=label)


def _object_goal(
    goal: Callable[[tuple[int, int], tuple], None],
    actor: dict,
    everything: list[dict],
    *,
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    grid: dict,
    exposed: Callable[[tuple[int, int]], tuple],
) -> None:
    best = None
    for o in R.ground_of(actor):
        if o.get("at") and R.cell_dist(start, o["at"]) > 1 and not R.obj_unmet(actor, o):
            w = weapon_worth(actor, o, everything)  # what they could do with it, not just with empty hands
            if w > 0 and (best is None or w > best[0]):
                best = (w, o)
    if best:
        w, o = best
        d = nearest_by_path(grid, reach, tuple(o["at"]), reach)
        gain = progress(grid, start, d, o["at"])
        if gain > 0:
            share = min(1.0, gain / max(1, R.steps_to(grid, start, o["at"]) - 1))
            goal(d, (*exposed(d), (f"{LATER}towards {o['name']}", OBJECT_DISCOUNT * w * share)))


def _rescue_goal(
    goal: Callable[[tuple[int, int], tuple], None],
    actor: dict,
    scene: Sequence[dict],
    sides: dict | None,
    *,
    start: tuple[int, int],
    reach: dict[tuple[int, int], int],
    grid: dict,
    exposed: Callable[[tuple[int, int]], tuple],
) -> None:
    holders = [
        h
        for ally in scene
        if ally is not actor and allied(actor, ally, sides)
        for h in R.held_by(ally, scene)
        if not allied(actor, h, sides)
    ]
    if holders:
        h = min(holders, key=lambda h: (R.dist(actor, h) or 0, h["name"]))
        hp = R.position(h)
        d = nearest_by_path(grid, reach, hp, reach)
        gain = progress(grid, start, d, hp)
        if gain > 0 and R.cell_dist(start, hp) > 1:
            share = min(1.0, gain / max(1, R.steps_to(grid, start, hp) - 1))
            goal(d, (*exposed(d), (f"{LATER}towards {h['name']}, to free an ally", RESCUE_DISCOUNT * RESCUE * share)))


def then_moves(
    actor: dict,
    base: list,
    scene: Sequence[dict],
    sides: dict | None,
    grid: dict,
    *,
    start: tuple[int, int],
    reach: dict,
    foes: list[dict],
    threats: dict[int, float],
    engaged: Collection[int],
    rows: list[tuple],
    e_here: float,
    exit_part: Callable[[tuple[int, int]], tuple],
    blasts: BlastView | None = None,
) -> list:
    """moves()'s moves after the action: where the actor could move to after it.

    moves()'s moves after the action: for each opponent action or pick-up of `base` that splits (Q.splits()), the
    cells the actor could move to after it if it changed nothing (R.then_cells() with the actor on the action cell,
    the speed left, one cell for one caught at the start, who gets none after a first move), each scored by the
    exposure it takes off the action cell's less its own hazard(); only gains count, and the THEN_PER_ACTION best
    (move, cell) pairs per (action, target, object, named), by gain then by the move's order, are added. Their extra:
    the exposure at the final cell (LATER), the terrain of both cells, the exit part to the final cell, and with
    death actions about, the blasts at the final cell (BlastView) and the actor's share of a kill's blast that the walk
    leaves behind (then_blast()).
    """
    caught = bool(R.enemies_adjacent(actor, scene, sides))
    speed = R.speed(actor)
    per_cell: dict = {}  # action cell -> [(gain, final cell)], best first

    def finals(d: tuple[int, int]) -> list[tuple[float, tuple[int, int]]]:
        if d not in per_cell:
            if d != start and caught:
                per_cell[d] = []
            else:
                with at(actor, d, grid):
                    cells = R.then_cells(actor, scene, grid, sides, speed - reach.get(d, 0), one=caught)
                ed = exposure(d, foes, threats, engaged, rows, grid=grid)
                got = [
                    (ed - exposure(f, foes, threats, engaged, rows, grid=grid) - hazard(actor, f, grid), f)
                    for f in cells
                    if f != d
                ]
                per_cell[d] = sorted(((g, f) for g, f in got if g > EPS), key=lambda x: (-x[0], x[1][1], x[1][0]))
        return per_cell[d]

    groups: dict = {}
    for i, m in enumerate(base):
        a = m.action
        if m.then is not None or a.get("id") == "wait" or not Q.splits(a):
            continue
        if a.get("target", "opponent") == "self" and not Q.picks_up(a):
            continue
        d = tuple(m.to) if m.to is not None else start
        for g, f in finals(d)[:THEN_PER_ACTION]:
            groups.setdefault((a["id"], id(m.target), obj_key(m.object), id(m.compel_target)), []).append(
                (g, i, m, d, f)
            )
    out = []
    for cand in groups.values():
        cand.sort(key=lambda c: (-c[0], c[1]))
        for _, _, m, d, f in cand[:THEN_PER_ACTION]:
            delta = e_here - exposure(f, foes, threats, engaged, rows, grid=grid)
            extra = ((f"{LATER}exposure", delta),) if abs(delta) > EPS else ()
            if h := hazard(actor, d, grid, entering=d != start) + hazard(actor, f, grid):
                extra += (("terrain", -h),)
            if blasts is not None:
                extra += blasts.part(start, f, blast_struck(m.action, m.target, d))
            extra += then_blast(m, actor, scene, sides, grid, start=start, d=d, f=f)
            out.append(m._replace(extra=extra + exit_part(f), then=f))
    return out


def then_blast(
    m: Move,
    actor: dict,
    scene: Sequence[dict],
    sides: dict | None,
    grid: dict,
    *,
    start: tuple[int, int],
    d: tuple[int, int],
    f: tuple[int, int],
) -> tuple:
    """A then-move's part for a kill's blast it walks out of (or into): the death action fires at the turn's end.

    The move's own part (blast_parts()) judged the actor on the action cell `d`; they end on `f`. The difference of
    their own harm there, at the kill's chance. () when the target has no death action.
    """
    t = m.target
    if blast_struck(m.action, t, d) is None or not R.death_actions(t):
        return ()
    exp = X.expect_scene(actor, m.action, t, m.object, scene, sides=sides, grid=grid, to=d if d != start else None)
    p = kill_chance(exp, t)
    if p <= EPS:
        return ()
    with placed(actor, d):
        there = own_blast(actor, t, scene, sides, grid)
    with placed(actor, f):
        after = own_blast(actor, t, scene, sides, grid)
    if abs(there - after) <= EPS:
        return ()
    return ((f"{STEPS_OUT} {t['name']}'s blast", p * (there - after)),)


def advance(
    actor: dict,
    foes: list,
    threats: dict,
    reach: dict,
    start: tuple[int, int],
    *,
    grid: dict,
    scene: Sequence[dict] = (),
    sides: dict | None = None,
) -> tuple[tuple[int, int], str, float, bool, dict] | None:
    """Walking up to the nearest enemy (by path steps), for a fighter who has nothing better to do.

    Walking up to the nearest enemy (by path steps), for a fighter who has nothing better to do: (the reachable
    cell with the fewest path steps to them, ties on the straight line then the fewest steps taken; their name; what
    it is worth; whether no blow is possible this turn, the march; the enemy), None when no enemy can be walked to
    or nothing is gained. Worth what a dash's closing in is
    (their threat against the actor's, a share of what is left to cover beyond one move), and at least ADVANCE_FLOOR
    while no blow is possible this turn (nobody within a move and a step): a free move beats waiting. _walker_goal()
    raises a march's worth further so that it nets the floor after its exposure and terrain.
    `foes` are real foes (no fixtures); when a fixture of `scene` blocks every way to them (in_the_way()), the march
    is to that fixture instead (a trap in the way is a goal until it is broken).
    """
    if (fx := in_the_way(actor, foes, scene, grid, sides)) is not None:
        foes = [fx]
    n = R.foot(actor)
    if n > 1:  # a big one: the way its footprint fits, to cover each foe's cell
        seen = [
            (f[start], R.dist_to_cell(o, start), o["name"], o)
            for o in foes
            if R.position(o) is not None and start in (f := R.path_steps(grid, R.position(o), n))
        ]
    else:
        mine = R.path_steps(grid, start)
        seen = [
            (mine[R.position(o)], R.cell_dist(R.position(o), start), o["name"], o)
            for o in foes
            if R.position(o) in mine
        ]
    if not seen:
        return None
    before, _, name, e = min(seen, key=lambda s: s[:3])
    ep = R.position(e)
    d = nearest_by_path(grid, reach, ep, reach, n=n)
    field = R.path_steps(grid, ep, n)
    after = field.get(d, R.UNREACHABLE)
    if after >= before:
        return None
    in_reach = R.speed(actor) + 1
    share = 1.0 if after <= in_reach else (before - after) / max(1, before - in_reach)
    me = ready_threat(actor)
    worth = ADVANCE_WORTH * NEXT_TURN * max(me - threats.get(id(e), 0.0), CLOSE_FLOOR * me) * share
    marching = before > in_reach
    if marching:
        worth = max(worth, ADVANCE_FLOOR)
    return d, name, worth, marching, e


def describe(m: Move, actor: dict, scene: Sequence[dict], sides: dict | None = None) -> str | None:
    """Where the move goes, in words (None: it stays put), and the move after the action.

    Where the move goes, in words: "moves next to Dario, flanking with Lucia" (None: it stays put), and the move
    after the action: ", then moves to X,Y".
    """
    text = where_to(m, actor, scene, sides)
    if getattr(m, "aims", None):  # an area's shells, each at its own cell
        aimed = f"aimed at {'; '.join(R.fmt_cell(c) for c in m.aims)}"
        text = f"{text}, {aimed}" if text else aimed
    elif getattr(m, "aim", None) is not None:  # an area aimed at a cell
        aimed = f"aimed at {R.fmt_cell(m.aim)}"
        text = f"{text}, {aimed}" if text else aimed
    if getattr(m, "targets", None):  # the hits spread over fighters
        spread = f"blows on {', '.join(t['name'] for t in m.targets)}"
        text = f"{text}, {spread}" if text else spread
    if m.then is None:
        return text
    after = f"then moves to {R.fmt_cell(m.then)}"
    return f"{text}, {after}" if text else after


def where_to(m: Move, actor: dict, scene: Sequence[dict], sides: dict | None = None) -> str | None:
    """describe()'s first part: where the move before the action goes."""
    if m.to is None:
        return None
    cell, t = tuple(m.to), m.target
    if Q.drag(m.action) and t is not None:
        return f"drags {t['name']} to {R.fmt_cell(cell)}"
    text = f"moves to {R.fmt_cell(cell)}"
    if t is not None and R.position(t) is not None and mover_gap(actor, cell, t) == 1:
        text = f"moves next to {t['name']}"
        if not Q.move(m.action):
            with placed(actor, cell):
                ally = R.flank_ally(actor, t, scene, sides)
            if ally:
                text += f", flanking with {ally['name']}"
    else:
        why = next(
            (
                lab[len(LATER) :]
                for lab, _ in m.extra
                if lab.startswith(LATER) and "exposure" not in lab and "closer" not in lab
            ),
            None,
        )
        if why:
            text += f", {why}"
        elif any("exposure" in lab for lab, _ in m.extra):
            text += ", out of reach"
    return text


def choose(
    opts: list,
    actor: dict,
    _dice: object,
    scene: Sequence[dict] = (),
    sides: dict | None = None,
    *,
    lethal: dict | None = None,
    grid: dict | None = None,
    style: str | None = None,
    attitudes: dict | None = None,
    goals: dict | None = None,
) -> Move:
    """The duel AI: the best-valued move, ties by the order of `opts`.

    The duel AI: the best-valued move, ties by the order of `opts` (moves() or options() results); the pick is
    a Move. `_dice` is not used (kept for the callers): the pick never depends on it. `attitudes`: the fight's
    attitude overrides (None: the ones in force); the attitude itself filters moves(), not this. `goals`: the
    fight's goal zones (None: the ones in force).
    """
    with attitudes_in(attitudes), goals_in(goals):
        return _choose(opts, actor, scene, sides, lethal=lethal, grid=grid, style=style)


def _choose(
    opts: list,
    actor: dict,
    scene: Sequence[dict],
    sides: dict | None,
    *,
    lethal: dict | None,
    grid: dict | None,
    style: str | None,
) -> Move:
    opts = [o if isinstance(o, Move) else Move(*o) for o in opts]
    memo: dict = {}
    scored = sorted(
        (
            (
                value(
                    m.action,
                    actor,
                    m.target,
                    m.object,
                    scene,
                    sides=sides,
                    lethal=lethal,
                    ct=m.compel_target,
                    to=m.to,
                    extra=m.extra,
                    grid=grid,
                    style=style,
                    memo=memo,
                    land=m.land,
                    aim=m.aim,
                    targets=m.targets,
                    aims=m.aims,
                ),
                i,
                m,
            )
            for i, m in enumerate(opts)
        ),
        key=lambda x: (-x[0], x[1]),
    )
    return scored[0][2]


# --------------------------------------------------------------------------- lookahead


def trouble(c: dict) -> float:
    """How badly off `c` is, in HP terms.

    How badly off `c` is, in HP terms: HP lost, the conditions on them (HARM), a pin or a submission on them;
    stamina and a held weapon count for them.
    """
    s = R.st(c)
    t = s["max_hp"] - s["hp"]
    for cond, timer in s["conditions"].items():
        t += harm_of(cond) * (len(timer) if cond in R.STACKING and isinstance(timer, list) else 1) * dot_share(cond, c)
    if R.pinned_by(c):
        t += harm_of("pinned") + PIN_TROUBLE
    if R.hold_lock(c):
        t += HOLD_TROUBLE
    t += PROGRESS_TROUBLE * R.hold_progress(c)
    # held down, stamina beyond half is spare: all they can do with it is struggle (stamina_cost())
    t -= STAMINA_WEIGHT * (min(s["stamina"], s["max_stamina"] / 2) if held(c) else s["stamina"])
    if s.get("holding"):
        t -= weapon_worth(c, s["holding"]) / 2
    return t


def potential(
    c: dict,
    scene: Sequence[dict],
    env: set[str] | None,
    sides: dict | None = None,
    lethal: dict | None = None,
    *,
    grid: dict | None = None,
) -> float:
    """What `c` could do to an opponent this turn from where they stand, with one free move.

    What `c` could do to an opponent this turn from where they stand, with one free move: the best shallow
    value() of their moves (moves(), with POTENTIAL_CELLS candidate cells) that target someone not allied and
    don't change the range (a dash would inflate it); 0 if they can't act or have none. Fighters who aren't
    on the map act from where they are.
    """
    if not R.can_act(c):
        return 0.0
    foes = [o for o in scene if o is not c and real_foe(c, o, sides)]
    best = 0.0
    # only moves aimed at someone that leave the range alone count, so the others are not even looked at
    acts = [a for a in R.all_actions(c) if a.get("target", "opponent") != "self" and not repositions(a)]
    for m in moves(
        c,
        foes,
        acts,
        env or set(),
        list(scene),
        sides=sides,
        grid=grid,
        cells=POTENTIAL_CELLS,
        intents=False,
        movers=False,
    ):
        if m.target is None or repositions(m.action):
            continue
        best = max(
            best,
            value(
                m.action,
                c,
                m.target,
                m.object,
                scene,
                sides=sides,
                lethal=lethal,
                ct=m.compel_target,
                shallow=True,
                to=m.to,
                grid=grid,
                style=NEUTRAL,
            ),
        )
    return best


POTENTIAL_CACHE_SIZE = 20_000  # PotentialCache: the potentials kept, the least recently used dropped past this
POTENTIAL_MARGIN = 3  # potential_key(): cells added to a fighter's radius beyond its move, its jump and a throw
FLANK_GAP = 2  # potential_key(): an ally this close to an enemy (beyond the footprints) is in the key, wherever
CHECK_ENV = "FIGHTS_AI_CHECK_CACHE"  # set to 1: every potential cache hit is computed again and compared


class Cancelled(Exception):  # noqa: N818  not an error: the caller asked suggest() to stop
    """suggest() stopped because its cancel flag was set (ai-turn-stream): no ranking."""


class StalePotentialError(RuntimeError):
    """A potential cache hit that a fresh potential() contradicts (the check mode, FIGHTS_AI_CHECK_CACHE=1)."""


def check_cache() -> bool:
    """Whether the check mode is on (FIGHTS_AI_CHECK_CACHE set to anything but 0)."""
    return os.environ.get(CHECK_ENV, "") not in {"", "0"}


class PotentialCache:
    """evaluate()'s potentials by potential_key(): bounded, least recently used dropped first, hits charged.

    An entry is the potential and the work units (`_WORK`) computing it cost; a hit adds those units to the count in
    force, so a suggestion's probes measure the same cost with a warm cache as with a cold one and the work limit
    cuts in the same places. The fight screen keeps one for a whole fight (FightLogic.potentials); a suggestion with
    none makes its own. `token` names it to the playout pool's workers, which keep one of their own per token. It
    holds on to the objects whose id() is in its keys (the fight's definitions, the map), so no id is reused while it
    lives. In check mode (check_cache()) every hit is computed again and a difference raises StalePotentialError.
    """

    def __init__(self, size: int = POTENTIAL_CACHE_SIZE) -> None:
        """An empty cache of at most `size` entries."""
        self.size = size
        self.data: OrderedDict = OrderedDict()  # key -> (potential, units, the scene as text: check mode only)
        self.pins: dict[int, object] = {}
        self.token = uuid.uuid4().hex
        self.hits = self.misses = 0

    def __len__(self) -> int:
        """The entries held."""
        return len(self.data)

    def pin(self, obj: object) -> int:
        """id(obj), the object kept alive as long as the cache (so its id names nothing else meanwhile)."""
        i = id(obj)
        if i not in self.pins:
            self.pins[i] = obj
        return i

    def get(self, key: tuple) -> tuple | None:
        """The entry under `key` (now the most recently used), or None."""
        hit = self.data.get(key)
        if hit is None:
            self.misses += 1
            return None
        self.hits += 1
        self.data.move_to_end(key)
        return hit

    def put(self, key: tuple, entry: tuple) -> None:
        """Keep `entry` under `key`, dropping the least recently used past the size."""
        self.data[key] = entry
        self.data.move_to_end(key)
        while len(self.data) > self.size:
            self.data.popitem(last=False)


def _token(obj: object, cache: object) -> int | None:
    """How a key names one of the fight's definitions (the sheets, the library, the map): its id(), pinned by `cache`.

    A pool worker keeps one copy of each for good (playpool), so its ids hold from one task to the next too.
    """
    if obj is None:
        return None
    return cache.pin(obj) if isinstance(cache, PotentialCache) else id(obj)


def _items(d: dict | None) -> tuple | None:
    """A dict of plain values as a key part (None stays None)."""
    return None if d is None else tuple(sorted((k, repr(v)) for k, v in d.items()))


def _traps_part(traps: dict | None) -> tuple | None:
    return None if traps is None else (frozenset(traps["spent"]), frozenset(traps["revealed"]))


class KeyScene:
    """potential_key()'s view of one evaluate() scene: what every fighter's key shares, worked out once.

    The statuses as text (one repr per fighter), the arguments and overrides in force, the scene-wide facts of each
    home scene (the definitions, the map, the ground, the grapples, the traps) and the fighters of the fight outside
    `scene` (R.scene_statuses(): the rules see who stands next to someone through it).
    """

    def __init__(
        self,
        scene: Sequence[dict],
        env: set[str] | None,
        *,
        sides: dict | None,
        lethal: dict | None,
        grid: dict | None,
        cache: object,
    ) -> None:
        """The view of `scene` for these evaluate() arguments; `cache` pins what the keys name by id()."""
        self.scene, self.sides, self.grid, self.cache = scene, sides, grid, cache
        self.env = env or set()
        self.members = tuple(R.fid(o) for o in scene)
        self.args = (
            frozenset(env or ()),
            _items(sides),
            _items(lethal),
            _token(grid, cache),
            _items(_ATTITUDES.get()),
            _ALL_AGGRESSIVE.get(),
            _items(_GOALS.get()),
            _NEUTRAL_STYLES.get(),
            _traps_part(R.trap_state()),
            self.members,
        )
        self.texts: dict[str, str] = {}
        self.homes: dict[int, tuple] = {}
        self.outside: dict[int, list] = {}
        self.whole = R.leveled(grid) or any(R.fixed(o) for o in scene)

    def text(self, o: dict) -> str:
        """The status of `o` as text."""
        i = R.fid(o)
        t = self.texts.get(i)
        if t is None:
            t = self.texts[i] = repr(R.st(o))
        return t

    def home(self, c: dict) -> tuple:
        """The scene-wide facts of the scene `c` plays in."""
        sc = c.scene
        part = self.homes.get(id(sc))
        if part is None:
            state = sc.state
            part = self.homes[id(sc)] = (
                _token(state.defs, self.cache) if state is not None else None,
                _token(sc.library, self.cache),
                _token(sc.grid, self.cache),
                _items(sc.sides),
                frozenset(sc.env),
                sc.hide_unrevealed,
                _traps_part(sc.traps),
                repr(sc.ground),
                repr(sc.grapples),
            )
        return part

    def others(self, c: dict) -> list:
        """The fighters of `c`'s fight outside the scene: (id, cell, status as text) each."""
        sc = c.scene
        out = self.outside.get(id(sc))
        if out is None:
            have = set(self.members)
            out = self.outside[id(sc)] = [
                (i, tuple(s["position"][:2]) if s.get("position") else None, repr(s))
                for i, s in R.scene_statuses(c).items()
                if i not in have
            ]
        return out

    def key(self, c: dict) -> tuple:
        """potential_key() of `c` in this scene."""
        return potential_key(c, self)

    def situation(self) -> dict[str, str]:
        """Every part of the scene as text, by name (the check mode's picture of what a key left out)."""
        out = {f"status of {R.fid(o)} ({o['name']})": self.text(o) for o in self.scene}
        for c in self.scene:
            sc = c.scene
            out.update(ground=repr(sc.ground), grapples=repr(sc.grapples), traps=repr(_traps_part(sc.traps)))
            out.update({f"status of {i} (outside the scene)": t for i, _, t in self.others(c)})
            break
        return out


def _reach_of_areas(c: dict, ks: KeyScene) -> int | None:
    """How far the area actions `c` can use now catch (None with a spread action: its hits go anywhere).

    Of the actions usable() now (as moves() asks): the farthest area's aim range, size and spread off the aim (from
    where they stand: area_moves()), plus the footprint.
    """
    far = 0
    for a in R.all_actions(c):
        if a.get("target", "opponent") == "self" or not (Q.area(a) or Q.spread(a)):
            continue
        if not usable(a, c, ks.env, ks.scene, ks.grid):
            continue
        if Q.spread(a):
            return None
        spec = Q.area(a)
        aim = int(spec.get("aim_range") or 0)
        far = max(far, aim + int(spec.get("size") or 0) + R.precision_spread(aim) + R.foot(c))
    return far


def potential_radius(c: dict) -> int:
    """potential_key()'s radius: a move, a jump and a throw away (and the footprint), plus POTENTIAL_MARGIN."""
    return R.speed(c) + R.jump_reach(c) + R.foot(c) + R.THROW_RANGE + POTENTIAL_MARGIN


def potential_key(c: dict, ks: KeyScene) -> tuple:
    """What `c`'s potential() in the scene of `ks` can read: equal keys, equal potentials.

    The audit behind it is in docs/dev/ai.md ("The potential's key"). The fighter's own status, style and sheet, the
    evaluate() arguments and the overrides in force, the home scene's facts (the definitions, the map, the ground,
    the grapples, the traps) and who is in the scene; every enemy's status (the common pool's words and any gun reach
    whoever is in sight, and sight has no radius); an ally's status when it stands within potential_radius(), within
    FLANK_GAP of an enemy or off the map, else only its cell and whether it is down or can act; every ally's status
    with an area or spread action, a fixed enemy (or any fixture) or a map with levels; the fighters of the fight
    outside the scene within the radius.
    """
    me = R.fid(c)
    sheet = None if c.scene.state is not None else _token(c.sheet, ks.cache)
    pos = R.position(c)
    areas = _reach_of_areas(c, ks)
    whole = ks.whole or pos is None or areas is None
    rad = max(potential_radius(c), (areas or 0) + POTENTIAL_MARGIN)
    foes = [o for o in ks.scene if o is not c and not allied(c, o, ks.sides)]
    spots = [(R.position(f), R.foot(f)) for f in foes if R.position(f) is not None]
    parts = []
    for o in ks.scene:
        if o is c:
            continue
        p = R.position(o)
        if whole or p is None or any(o is f for f in foes):
            parts.append((R.fid(o), ks.text(o)))
            continue
        k = R.foot(o)
        if R.cell_dist(pos, p) <= rad + k or any(R.cell_dist(q, p) <= n + k + FLANK_GAP for q, n in spots):
            parts.append((R.fid(o), ks.text(o)))
        else:
            parts.append((R.fid(o), p, R.dead(o), R.can_act(o)))
    outside = tuple(
        (i, t) for i, q, t in ks.others(c) if whole or q is None or R.cell_dist(pos, q) <= rad + POTENTIAL_MARGIN
    )
    return (me, style_for(c), sheet, ks.text(c), ks.args, ks.home(c), tuple(parts), outside)


def cached_potential(
    c: dict,
    scene: Sequence[dict],
    env: set[str] | None,
    sides: dict | None,
    lethal: dict | None,
    *,
    grid: dict | None,
    cache: dict | PotentialCache,
    ks: KeyScene,
) -> float:
    """potential() through `cache` (a PotentialCache: hits charged, check mode; a plain dict: a memo, as before)."""
    k = ks.key(c)
    if not isinstance(cache, PotentialCache):
        if k not in cache:
            cache[k] = potential(c, scene, env, sides, lethal, grid=grid)
        return cache[k]
    hit = cache.get(k)
    outer = _WORK.get()
    if hit is not None:
        if check_cache():
            _check_hit(c, scene, env, sides, lethal, grid=grid, hit=hit, ks=ks)
        if outer is not None:
            outer[0] += hit[1]
        return hit[0]
    token = _WORK.set([0])  # the units this one costs, kept with it (a hit charges them)
    try:
        p = potential(c, scene, env, sides, lethal, grid=grid)
        units = _WORK.get()[0]
    finally:
        _WORK.reset(token)
    if outer is not None:
        outer[0] += units
    cache.put(k, (p, units, ks.situation() if check_cache() else None))
    return p


def _check_hit(
    c: dict,
    scene: Sequence[dict],
    env: set[str] | None,
    sides: dict | None,
    lethal: dict | None,
    *,
    grid: dict | None,
    hit: tuple,
    ks: KeyScene,
) -> None:
    """The check mode: a fresh potential() of `c` against the cached one; StalePotentialError naming what differs."""
    token = _WORK.set([0])
    try:
        fresh = potential(c, scene, env, sides, lethal, grid=grid)
        units = _WORK.get()[0]
    finally:
        _WORK.reset(token)
    if fresh == hit[0] and units == hit[1]:
        return
    was, now = hit[2] or {}, ks.situation()
    differ = sorted(k for k in was.keys() | now.keys() if was.get(k) != now.get(k))
    msg = (
        f"stale potential for {c['name']} ({R.fid(c)}): cached {hit[0]!r} ({hit[1]} units), fresh {fresh!r} "
        f"({units} units); outside the key, these differ: {', '.join(differ) or 'nothing recorded'}"
    )
    raise StalePotentialError(msg)


HP_SCALE = 20.0  # evaluate()'s "hp" control: a share of HP counts as this many HP (a fighter's worth, about)


def evaluate(
    actor: dict,
    scene: Sequence[dict],
    sides: dict | None = None,
    lethal: dict | None = None,
    env: set[str] | None = None,
    *,
    cache: dict | PotentialCache | None = None,
    grid: dict | None = None,
    weight: float | None = None,
    score: str = "trouble",
) -> float:
    """The scene from `actor`'s side: how badly off the enemies are, minus the actor's side.

    The scene from `actor`'s side: how badly off the enemies are, minus how badly off the actor and their
    allies are. An enemy the actor is done with (lethality) counts as just done, however much more they took;
    one killed when the actor's lethality stops short of that costs DONE_PENALTY. Plus the position term:
    `weight` (None: POSITION_WEIGHT) times the potential() of the actor's side minus the enemies' (with `env`;
    `cache` keeps potentials by potential_key(): a PotentialCache, or a plain dict). `score` "hp" is the control:
    HP_SCALE times the actor's side's HP shares (HP above 0 over the maximum) minus the enemies', nothing else.
    """
    if score == "hp":
        return HP_SCALE * sum(
            (1 if allied(actor, c, sides) else -1) * max(0, R.st(c)["hp"]) / R.st(c)["max_hp"] for c in scene
        )
    weight = POSITION_WEIGHT if weight is None else weight
    level = lethality_of(actor, lethal)
    total = 0.0
    if env is not None and weight:
        if _AREA_SCENE.get() is not None or _MARCH.get() is not None or _bearers_in(scene):
            cache = None  # what an area or a death action catches, or a march walks to, is past any key: every time
        ks = KeyScene(scene, env, sides=sides, lethal=lethal, grid=grid, cache=cache) if cache is not None else None
        pos = 0.0
        for c in scene:
            if ks is None:
                p = potential(c, scene, env, sides, lethal, grid=grid)
            else:
                p = cached_potential(c, scene, env, sides, lethal, grid=grid, cache=cache, ks=ks)
            pos += p if allied(actor, c, sides) else -p
        total += weight * pos
    for c in scene:
        if allied(actor, c, sides):
            total -= trouble(c)
            continue
        if SCENERY and R.fixed(c):
            continue  # a trap's lost HP is no one's trouble: its threat counts through its potential
        if R.dead(c) and level != "dead":
            total -= DONE_PENALTY
        total += R.st(c)["max_hp"] - goal_hp(c, level) + HARM["down"] if done_with(c, level) else trouble(c)
    return total


def play_turn_scene(
    actor: dict,
    scene: list,
    dice: D.Dice,
    sides: dict | None = None,
    lethal: dict | None = None,
    *,
    env: set[str] | None = None,
    grid: dict | None = None,
    acts: list | None = None,
    picker: Callable[..., Move] | None = None,
    targets: dict | Sequence[dict] | None = None,
    attitudes: dict | None = None,
    goals: dict | None = None,
) -> EV.Outcome | None:
    """One fighter's turn by the AI, the step rating duels and rollouts share.

    One fighter's turn by the AI, the step rating duels and rollouts share: a fighter who can't act or is stuck
    by a compulsion (or has no legal move) gets upkeep(), anyone else the move `picker(actor, targets, acts, scene,
    grid, dice)` picks (default: choose() over moves(), aimed at `targets`, default everyone in the scene), resolved;
    then cleanup(). Returns resolve()'s outcome, or None for a skipped turn. `acts`: the actor's actions (default
    R.all_actions()). `attitudes`: the fight's attitude overrides (None: the ones in force, attitudes_in()), `goals`
    its goal zones (None: the ones in force, goals_in()).
    """
    with attitudes_in(attitudes), goals_in(goals):
        return _play_turn_scene(
            actor, scene, dice, sides, lethal, env=env, grid=grid, acts=acts, picker=picker, targets=targets
        )


def _play_turn_scene(
    actor: dict,
    scene: list,
    dice: D.Dice,
    sides: dict | None,
    lethal: dict | None,
    *,
    env: set[str] | None,
    grid: dict | None,
    acts: list | None,
    picker: Callable[..., Move] | None,
    targets: dict | Sequence[dict] | None,
) -> EV.Outcome | None:
    env = set() if env is None else env
    if not R.can_act(actor) or R.compel_stuck(actor, env, scene):
        R.upkeep_scene(actor, dice, grid)
        R.cleanup_scene(scene)
        return None
    acts = R.all_actions(actor) if acts is None else acts
    targets = scene if targets is None else targets
    if picker is not None:
        m = picker(actor, targets, acts, scene, grid, dice)
    else:
        opts = moves(actor, targets, acts, env, scene, sides=sides, grid=grid, lethal=lethal)
        m = choose(opts, actor, dice, scene, sides, lethal=lethal, grid=grid) if opts else None
    if m is None:
        R.upkeep_scene(actor, dice, grid)
        R.cleanup_scene(scene)
        return None
    ev = R.resolve_scene(
        actor,
        m.action,
        m.target,
        m.object,
        dice,
        scene,
        m.compel_target,
        to=m.to,
        away=m.away,
        sides=sides,
        grid=grid,
        land=m.land,
        then=getattr(m, "then", None),
        aim=getattr(m, "aim", None),
        targets=getattr(m, "targets", None),
        aims=getattr(m, "aims", None),
    )
    R.cleanup_scene(scene)
    return ev


def play_turn(
    state: FightState,
    actor_id: str,
    dice: D.Dice,
    lethal: dict | None = None,
    *,
    acts: list | None = None,
    picker: Callable[..., Move] | None = None,
    targets: Sequence[str] | None = None,
    attitudes: dict | None = None,
    goals: dict | None = None,
) -> tuple[FightState, EV.Outcome | None]:
    """One fighter's turn by the AI on `state`: the new state and the outcome (None for a skipped turn).

    The turn play_turn_scene() plays, on a working copy of the state (the sides, the scene tags and the map are the
    state's), aimed at `targets` (ids; default everyone present). The given state is never changed.
    """
    scene = state.thaw()
    actor = scene.by_id[actor_id]
    aim = None if targets is None else [scene.by_id[i] for i in targets]
    with R.seen_traps(scene.traps):
        ev = play_turn_scene(
            actor,
            scene.fighters,
            dice,
            scene.sides,
            lethal,
            env=scene.env,
            grid=scene.grid,
            acts=acts,
            picker=picker,
            targets=aim,
            attitudes=attitudes,
            goals=goals,
        )
    return scene.freeze(), ev


def turn_order(actor: dict, scene: list, order: Sequence[dict | str] | None = None) -> list[int]:
    """The rollout's turns after `actor`'s, as indices into `scene`.

    The rollout's turns after `actor`'s, as indices into `scene`, cyclic from the next fighter and ending with
    the actor: `order` (sheets or ids, the fight's turn order; fighters of the scene it doesn't name follow in
    scene order), else initiative order (the scene's order breaks ties).
    """
    ids = [R.fid(c) for c in scene]
    if order is None:
        seq = sorted(range(len(scene)), key=lambda i: -R.initiative_of(scene[i]))
    else:
        want = [o if isinstance(o, str) else R.fid(o) for o in order]
        seq = [ids.index(n) for n in want if n in ids]
        seq += [i for i in range(len(scene)) if i not in seq]
    me = next(i for i, c in enumerate(scene) if c is actor)
    k = seq.index(me)
    return seq[k + 1 :] + seq[: k + 1]


def decided(me: dict, scene: list, sides: dict | None, gone: set) -> bool:
    """Whether a rollout's fight is over: one side has nobody left able to act.

    A rollout's fight is over: one side (the actor's, or everyone not allied with them) has nobody left able
    to act (`gone`: ids of those who fled).
    """
    mine = theirs = False
    for c in scene:
        if id(c) in gone or not R.can_act(c) or (SCENERY and R.fixed(c) and c is not me):
            continue  # a trap still standing doesn't keep the fight going
        if allied(me, c, sides):
            mine = True
        else:
            theirs = True
    return not (mine and theirs)


def roll_on(
    me: dict,
    copies: list,
    rot: list[int],
    depth: int,
    dice: D.Dice,
    *,
    sides: dict | None,
    lethal: dict | None,
    env: set[str] | None,
    grid: dict | None,
    acts: dict,
) -> bool:
    """Play `depth` turns of the rollout after the actor's move; whether the actor fled.

    Play `depth` turns of the rollout after the actor's move (rot: turn_order()), each through play_turn() with
    choose(); stops early once the fight is decided (decided()). The dead and the fled take no turns. Returns
    whether the actor fled.
    """
    gone: set = set()
    played = k = 0
    while played < depth and not decided(me, copies, sides, gone):
        c = copies[rot[k % len(rot)]]
        k += 1
        if id(c) in gone or R.dead(c):
            continue
        played += 1
        if (w := _WORK.get()) is not None:
            w[0] += 1
        ev = play_turn_scene(c, copies, dice, sides, lethal, env=env, grid=grid, acts=acts.get(R.fid(c)))
        if ev and ev.has(EV.Fled):
            if c is me:
                return True
            gone.add(id(c))
    return False


# --------------------------------------------------------------------------- exact branches


# one way a played-out move can go: its chance, the state, whether the actor fled, who else fled (ids), where the
# turn rotation stands, how many turns were played and whether it goes no further (decided, or the actor fled)
Branch = namedtuple("Branch", "weight state fled gone k played done")


def _bucket(b: Branch) -> tuple:
    """What two branches that can be equal agree on (cheap): the fighters' HP, stamina and cells, the rotation."""
    s = b.state
    return (
        tuple((i, f["hp"], f["stamina"], tuple(f.get("position") or ())) for i, f in s.fighters.items()),
        len(s.grapples),
        b.fled,
        b.gone,
        b.k,
        b.played,
    )


def _merge(branches: list[Branch]) -> list[Branch]:
    """Branches with equal states (and the same course) as one, their chances added."""
    buckets: dict[tuple, list[int]] = {}
    out: list[Branch] = []
    for b in branches:
        for i in buckets.setdefault(_bucket(b), []):
            if out[i].state == b.state and out[i].done == b.done:
                out[i] = out[i]._replace(weight=out[i].weight + b.weight)
                break
        else:
            buckets[_bucket(b)].append(len(out))
            out.append(b)
    return out


def _frame(b: Branch, ids: Sequence[str]) -> tuple:
    """Everything of a branch but HP and stamina, and where each fighter stands in them (down, dead, low).

    Two branches with the same frame differ only in how much HP and stamina they have: a threshold (a condition, a
    check made, a fall, a dead or downed fighter) changes the frame, so coarsening never merges across one.
    """
    s = b.state
    parts = []
    for i in ids:
        f = s.fighters[i]
        light = {k: v for k, v in f.items() if k not in ("hp", "stamina")}
        parts.append((i, repr(light), f["hp"] <= 0, R.dead_status(f), f["hp"] <= 0.3 * f["max_hp"]))
    return (
        tuple(parts),
        repr(s.ground),
        repr(s.grapples),
        repr(sorted(s.traps.spent)),
        b.fled,
        b.gone,
        b.k,
        b.played,
        b.done,
    )


def _advantage(b: Branch, signs: dict[str, int]) -> float:
    """How well a branch stands for the actor's side, by HP and stamina alone (more is better)."""
    return sum(
        sg * (b.state.fighters[i]["hp"] + STAMINA_WEIGHT * b.state.fighters[i]["stamina"]) for i, sg in signs.items()
    )


def _coarsen(branches: list[Branch], signs: dict[str, int], bands: int) -> list[Branch]:
    """Alike branches beyond `bands` of them cut into that many weight bands, each kept as its nearest to the mean."""
    groups: dict[tuple, list[Branch]] = {}
    for b in branches:
        groups.setdefault(_frame(b, list(signs)), []).append(b)
    out: list[Branch] = []
    for group in groups.values():
        if len(group) <= bands:
            out += group
            continue
        group.sort(key=lambda b: _advantage(b, signs))
        total = sum(b.weight for b in group)
        cuts: list[list[Branch]] = [[] for _ in range(bands)]
        run = 0.0
        for b in group:
            mid = (run + b.weight / 2) / total  # the middle of its weight decides its band
            cuts[min(bands - 1, int(mid * bands))].append(b)
            run += b.weight
        for band in cuts:
            if band:
                w = sum(b.weight for b in band)
                mean = sum(b.weight * _advantage(b, signs) for b in band) / w
                rep = min(band, key=lambda b: abs(_advantage(b, signs) - mean))
                out.append(rep._replace(weight=w))
    return out


def _shrink(branches: list[Branch], signs: dict[str, int], bands: int, cap: int, info: dict) -> list[Branch]:
    """Merge equal branches, coarsen the alike ones, drop the lightest beyond `cap` (and renormalise)."""
    out = _coarsen(_merge(branches), signs, bands)
    if len(out) > cap:
        out.sort(key=lambda b: -b.weight)
        kept = out[:cap]
        total = sum(b.weight for b in out)
        share = sum(b.weight for b in kept) / total
        info["pruned"] += 1 - share
        out = [b._replace(weight=b.weight / share) for b in kept]
    info["branches"] = max(info["branches"], len(out))
    return out


def _spec(m: Move | None, work: Any) -> tuple | None:  # noqa: ANN401  a Scene
    """A Move as ids and cells, so it can be made again on another working copy of the scene."""
    if m is None:
        return None
    slot = None
    if m.object is not None:
        slot = next((k for k, o in enumerate(work.ground) if o is m.object), None)
    ref = None if m.object is None else ("slot", slot) if slot is not None else ("new", m.object)
    tid = None if m.target is None else R.fid(m.target)
    cid = None if m.compel_target is None else R.fid(m.compel_target)
    tids = None if m.targets is None else tuple(R.fid(t) for t in m.targets)
    return (m.action, tid, ref, cid, m.to, m.away, m.land, m.then, m.aim, tids, m.aims)


def _rebuild(spec: tuple | None, work: Any) -> Move | None:  # noqa: ANN401  a Scene
    """The Move `_spec()` described, on the fighters of `work`."""
    if spec is None:
        return None
    action, tid, ref, cid, to, away, land, then, aim, tids, aims = spec
    obj = None if ref is None else work.ground[ref[1]] if ref[0] == "slot" else ref[1]
    targets = None if tids is None else tuple(work.by_id[t] for t in tids)
    return Move(
        action, work.by_id.get(tid), obj, work.by_id.get(cid), to, away, land, (), None, then, aim, targets, aims
    )


def _move_of(state: Any, ids: Sequence[str], who: str, ctx: dict) -> tuple | None:  # noqa: ANN401  a FightState
    """What `choose()` picks for fighter `who` in `state` (the neighbourhood `ids`), as a spec; cached per state."""
    hit = ctx["picks"].get(id(state))
    if hit is not None and hit[0] is state:
        return hit[1]
    work = state.thaw(ids)
    c = work.by_id[who]
    spec = None
    if R.can_act(c) and not R.compel_stuck(c, ctx["env"], work.fighters):
        acts = ctx["acts"].get(who) or R.all_actions(c)
        with R.seen_traps(work.traps):
            opts = moves(
                c, work.fighters, acts, ctx["env"] or set(), work.fighters,
                sides=ctx["sides"], grid=ctx["grid"], lethal=ctx["lethal"],
            )  # fmt: skip
            m = (
                choose(opts, c, None, work.fighters, ctx["sides"], lethal=ctx["lethal"], grid=ctx["grid"])
                if opts
                else None
            )
        spec = _spec(m, work)
    ctx["picks"][id(state)] = (state, spec)
    return spec


def _play(state: Any, ids: Sequence[str], who: str, dice: D.Dice, ctx: dict) -> tuple:  # noqa: ANN401  a FightState
    """One turn of fighter `who` on a working copy of `state` with `dice`: (the state after, whether they fled)."""
    spec = _move_of(state, ids, who, ctx)
    work = state.thaw(ids)
    c = work.by_id[who]
    with R.seen_traps(work.traps):
        ev = play_turn_scene(
            c, work.fighters, dice, ctx["sides"], ctx["lethal"], env=ctx["env"], grid=ctx["grid"],
            acts=ctx["acts"].get(who), picker=lambda *_: _rebuild(spec, work),
        )  # fmt: skip
    ctx["work"][0] += 1
    return work.freeze(), bool(ev and ev.has(EV.Fled))


def _upcoming(
    b: Branch, ids: Sequence[str], me_id: str, seq: Sequence[str], sides: dict | None
) -> tuple[str | None, int]:
    """Who plays next in a branch (and the rotation's place after them): None when the fight is decided there."""
    scene = b.state.view(ids)
    by = scene.by_id
    if decided(by[me_id], scene.fighters, sides, {id(by[i]) for i in b.gone}):
        return None, b.k
    k = b.k
    for _ in range(len(seq)):
        who = seq[k % len(seq)]
        k += 1
        if who not in b.gone and not R.dead(by[who]):
            return who, k
    return None, k


def lookahead(
    r: dict,
    actor: dict,
    scene: list,
    sides: dict | None = None,
    lethal: dict | None = None,
    *,
    runs: int = SIM_RUNS,
    seed: int = SIM_SEED,
    env: set[str] | None = None,
    cache: dict | None = None,
    grid: dict | None = None,
    first: int = 0,
    before: float | None = None,
    depth: int = 0,
    order: Sequence[dict | str] | None = None,
    acts: list | None = None,
    weight: float | None = None,
    score: str = "trouble",
) -> list[float]:
    """Play suggestion `r` through resolve() on copies of the scene: the change of evaluate() per run.

    Play suggestion `r` through resolve() on working copies of the scene, the move to its destination
    first, once for each run in range(first, runs), and return the change of evaluate() in each. Run i uses seed + i
    for every move, so moves are compared on the same dice (movement draws none, so two moves that differ only by
    where they stand see the same rolls). With `depth` the run goes on for that many turns (roll_on(): the fighters
    of `scene` in `order`, see turn_order(), each playing choose(); the actor with `acts`) on the same dice, until
    the fight is decided. `before` is evaluate() of the scene as it is, when the caller has it; `weight` and `score`
    are evaluate()'s switches. The runs see the room as the fighter does
    (an AI view of the state: unrevealed hidden traps don't fire); each run plays on a working copy of the state the
    actor's scene belongs to, so there is nothing to put back.
    """
    where = {id(c): i for i, c in enumerate(scene)}
    pick = lambda copies, c: None if c is None else copies[where[id(c)]]  # noqa: E731
    if before is None:
        before = evaluate(actor, scene, sides, lethal, env, cache=cache, grid=grid, weight=weight, score=score)
    rot = turn_order(actor, scene, order) if depth else []
    own = {R.fid(actor): acts} if acts is not None else {}
    origin = actor.scene.state
    if origin is None:
        msg = "lookahead needs fighters of a state"
        raise ValueError(msg)
    source = origin.ai_view()  # the runs see the room as the fighter does
    ids = [R.fid(c) for c in scene]
    ground = R.ground_of(actor)
    slot = next((k for k, o in enumerate(ground) if o is r["object"]), None) if r["object"] is not None else None
    out = []
    leaving = heads_out(actor, scene, sides)  # fleeing is what they want
    for i in range(first, runs):
        if (w := _WORK.get()) is not None:
            w[0] += 1
        work = source.thaw(ids)  # a working copy per run: nothing to put back
        copies = work.fighters
        me = copies[where[id(actor)]]
        dice = D.Dice(seed + i)
        with R.seen_traps(work.traps):
            ev = R.resolve_scene(
                me,
                r["action"],
                pick(copies, r["target"]),
                r["object"] if slot is None else work.ground[slot],
                dice,
                copies,
                pick(copies, r["compel_target"]),
                to=r.get("to"),
                away=r.get("away"),
                sides=sides,
                grid=grid,
                land=r.get("land"),
                then=r.get("then"),
                aim=r.get("aim"),
                targets=[pick(copies, t) for t in r["targets"]] if r.get("targets") else None,
                aims=r.get("aims"),
            )
            R.cleanup_scene(copies)
            fled = ev.has(EV.Fled)
            if not fled and depth:
                fled = roll_on(me, copies, rot, depth, dice, sides=sides, lethal=lethal, env=env, grid=grid, acts=own)
            if fled:
                out.append(YIELD_FLEE if leaving else -20.0 - before)
            else:
                out.append(
                    evaluate(me, copies, sides, lethal, env, cache=cache, grid=grid, weight=weight, score=score)
                    - before
                )
        if not dice.draws:  # nothing was rolled, so every run ends the same
            out += out[-1:] * (runs - first - 1)
            break
    return out


def apart(a: list[float], b: list[float]) -> bool:
    """Whether two moves' playouts differ by more than their noise.

    Whether two moves' playouts (run by run, on the same seeds) differ by more than their noise: the mean
    difference beyond NOISE standard errors of it. Moves that draw a different number of dice don't see the same
    rolls (an escape attempt rolls before the hold's damage), so close results can be luck. Runs are compared as far
    as both have them.
    """
    n = min(len(a), len(b))
    d = [x - y for x, y in zip(a[:n], b[:n], strict=True)]
    mean = sum(d) / len(d)
    var = sum((x - mean) ** 2 for x in d) / max(1, len(d) - 1)
    return abs(mean) > NOISE * (var / len(d)) ** 0.5


def lookahead_exact(
    r: dict,
    actor: dict,
    scene: list,
    sides: dict | None = None,
    lethal: dict | None = None,
    *,
    env: set[str] | None = None,
    cache: dict | None = None,
    grid: dict | None = None,
    before: float | None = None,
    depth: int = 0,
    order: Sequence[dict | str] | None = None,
    acts: list | None = None,
    weight: float | None = None,
    score: str = "trouble",
    branches: int | None = None,
    bands: int | None = None,
) -> tuple[float, dict]:
    """Play suggestion `r` out through resolve() over every way its dice can fall: the mean change of evaluate().

    The move resolves on a working copy of the state the actor's scene belongs to, once for each way its rolls can
    go (D.explore(): the attack and defense pair as margin classes, damage as its exact distribution, other checks by
    their values); branches whose states are equal merge, branches alike but for HP and stamina are cut into at most
    `bands` (DAMAGE_BANDS) weight bands, and beyond `branches` (MAX_BRANCHES) the lightest are dropped. With `depth`
    each branch goes on for that many turns (the fighters of `scene` in `order`, see turn_order(), each playing
    choose(); the actor with `acts`), every turn branching on its dice the same way, until the fight is decided. A
    branch where the actor fled scores YIELD_FLEE when they want out, else -20, as one run of lookahead() does.
    Returns (the mean, {"branches": the most kept at once, "pruned": the share of weight dropped, "resolves": the
    resolutions made}). `before`, `weight` and `score` are as in lookahead(). No dice are drawn.
    """
    branches = MAX_BRANCHES if branches is None else branches
    bands = DAMAGE_BANDS if bands is None else bands
    where = {id(c): i for i, c in enumerate(scene)}
    pick = lambda copies, c: None if c is None else copies[where[id(c)]]  # noqa: E731
    if before is None:
        before = evaluate(actor, scene, sides, lethal, env, cache=cache, grid=grid, weight=weight, score=score)
    origin = actor.scene.state
    if origin is None:
        msg = "lookahead needs fighters of a state"
        raise ValueError(msg)
    source = origin.ai_view()  # the playout sees the room as the fighter does
    ids = [R.fid(c) for c in scene]
    me_id = R.fid(actor)
    ground = R.ground_of(actor)
    slot = next((k for k, o in enumerate(ground) if o is r["object"]), None) if r["object"] is not None else None
    signs = {R.fid(c): (1 if allied(actor, c, sides) else -1) for c in scene}
    info = {"branches": 0, "pruned": 0.0, "resolves": 0}
    ctx = {"picks": {}, "env": env, "sides": sides, "lethal": lethal, "grid": grid, "work": [0],
           "acts": {me_id: acts} if acts is not None else {}}  # fmt: skip

    def move(dice: D.Dice) -> tuple:
        work = source.thaw(ids)
        copies = work.fighters
        me = copies[where[id(actor)]]
        with R.seen_traps(work.traps):
            ev = R.resolve_scene(
                me, r["action"], pick(copies, r["target"]), r["object"] if slot is None else work.ground[slot],
                dice, copies, pick(copies, r["compel_target"]),
                to=r.get("to"), away=r.get("away"), sides=sides, grid=grid, land=r.get("land"), then=r.get("then"),
                aim=r.get("aim"), aims=r.get("aims"),
                targets=[pick(copies, t) for t in r["targets"]] if r.get("targets") else None,
            )  # fmt: skip
            R.cleanup_scene(copies)
        ctx["work"][0] += 1
        return work.freeze(), ev.has(EV.Fled)

    leaves = D.explore(move)
    now = [Branch(w, st, fled, frozenset(), 0, 0, fled) for w, (st, fled) in leaves]
    now = _shrink(now, signs, bands, branches, info)
    seq = [ids[i] for i in turn_order(actor, scene, order)] if depth else []
    now = _roll_on(now, depth, ids=ids, me_id=me_id, seq=seq, limits=(signs, bands, branches), info=info, ctx=ctx)
    leaving = heads_out(actor, scene, sides)  # fleeing is what they want
    total = 0.0
    for b in now:
        if b.fled:
            total += b.weight * (YIELD_FLEE if leaving else -20.0 - before)
            continue
        work = b.state.thaw(ids)
        me = work.by_id[me_id]
        with R.seen_traps(work.traps):
            after = evaluate(me, work.fighters, sides, lethal, env, cache=cache, grid=grid, weight=weight, score=score)
        total += b.weight * (after - before)
    info["resolves"] = ctx["work"][0]
    if (w := _WORK.get()) is not None:
        w[0] += ctx["work"][0]
    return total, info


def _roll_on(
    now: list[Branch],
    depth: int,
    *,
    ids: Sequence[str],
    me_id: str,
    seq: Sequence[str],
    limits: tuple,
    info: dict,
    ctx: dict,
) -> list[Branch]:
    """The branches after up to `depth` more turns of the rotation `seq`, each turn branching on its dice.

    `limits` is (signs, bands, cap) for _shrink(). A branch where the fight is decided, or the actor fled, goes no
    further; one where someone else fled loses their turns.
    """
    signs, bands, cap = limits
    for _ in range(depth):
        nxt: list[Branch] = []
        for b in now:
            who, k = (None, b.k) if b.done else _upcoming(b, ids, me_id, seq, ctx["sides"])
            if who is None:
                nxt.append(b._replace(done=True, k=k))
                continue
            for w, (st, fled) in D.explore(lambda dice, b=b, who=who: _play(b.state, ids, who, dice, ctx)):
                mine = fled and who == me_id
                gone = b.gone | {who} if fled and not mine else b.gone
                nxt.append(Branch(b.weight * w, st, mine, gone, k, b.played + 1, mine))
        now = _shrink(nxt, signs, bands, cap, info)
    return now


# --------------------------------------------------------------------------- the neighbourhood


def horizon(actor: dict, budget: Budget) -> int:
    """How far the FIGHT profile looks: two moves and a step each (their move, the reply) and a throw's reach."""
    return 2 * (R.speed(actor) + 1) + budget.pad


def hp_share(c: dict) -> float:
    """`c`'s HP as a share of the maximum."""
    s = R.st(c)
    return s["hp"] / s["max_hp"]


def holder_id(c: dict) -> str | None:
    """Who holds `c` down (a pin or a submission hold), by fighter id."""
    hold = R.hold_on(c)
    return R.pinned_by(c) or (hold["holder"] if hold and hold["lock"] else None)


def neighbourhood(
    actor: dict,
    scene: list,
    sides: dict | None = None,
    grid: dict | None = None,
    budget: Budget = FIGHT,
    *,
    ke: int | None = None,
    ka: int | None = None,
) -> tuple[list, list, bool, list, list]:
    """Who one suggestion looks at: (members, local, pruned, enemies beyond, wide).

    Who one suggestion looks at: (members, local, pruned, enemies beyond, wide). DUEL: everyone. FIGHT: the fighters
    within the horizon, and when more than `small` of them are there (the actor included) the `ke` nearest enemies
    (path steps, then straight distance, then who hits harder), the `ka` nearest allies, whoever holds or is held
    by any of them or is clinched with them, the nearest allies who need help, the most hurt allies, the weakest
    enemies, whoever holds an ally down and whoever the actor is compelled to go after:
    the `members`, the ones the moves are aimed at and the playouts are played with. `local` adds everyone within a
    dash and a step of the actor: where they can walk to depends on their cells and zones of control, so a move is
    only legal if it is legal with them there. `wide` is everyone within the horizon: a move is played out among
    the members and whoever of them could reach where it ends. All keep the scene's order and the actor in it;
    `beyond` are the enemies outside the horizon (what a fighter with nobody near walks towards).
    """
    if budget.k_enemies is None:
        return list(scene), list(scene), False, [], list(scene)
    start = R.position(actor)
    if start is None:
        return list(scene), list(scene), False, [], list(scene)
    ke = budget.k_enemies if ke is None else ke
    ka = budget.k_allies if ka is None else ka
    # a fixture never moves, so it never marches: anyone it can shoot from its cell is near, however far
    h = R.UNREACHABLE if R.fixed(actor) else horizon(actor, budget)
    # a shooter's enemies in sight and range are near too: shot at from here, not marched on
    far = 0 if R.fixed(actor) else far_reach(actor, scene, grid)
    near, beyond, loose = _split_by_horizon(actor, scene, start, h, sides, grid=grid, far=far)
    must = _must_targets(actor, scene)
    if len(near) + 1 <= budget.small:
        keep = {id(c) for c in near} | {id(c) for c in loose} | {id(actor)} | must
        members = [c for c in scene if id(c) in keep]
        return members, members, False, beyond, members
    chosen = _choose_members(actor, near, start, sides, grid, ke=ke, ka=ka)
    keep = set(chosen) | {id(c) for c in loose} | must
    core = 2 * R.speed(actor) + 1
    around = keep | {id(c) for c in near if R.cell_dist(R.position(c), start) <= core}
    wide = keep | {id(c) for c in near}
    return (
        [c for c in scene if id(c) in keep],
        [c for c in scene if id(c) in around],
        True,
        beyond,
        [c for c in scene if id(c) in wide],
    )


def _split_by_horizon(
    actor: dict,
    scene: Sequence[dict],
    start: tuple[int, int],
    h: int,
    sides: dict | None,
    *,
    grid: dict | None,
    far: int = 0,
) -> tuple[list[dict], list[dict], list[dict]]:
    """(near, beyond, loose): within the horizon `h`; enemies outside it; alive but off the map.

    An enemy past `h` but within `far` (far_reach()) and in the actor's sight is near too: they can be hit from here.
    """
    near, beyond, loose = [], [], []
    for c in scene:
        if c is actor or R.dead(c):
            continue
        if not R.on_grid(c):
            loose.append(c)  # alive but not on the map: acts from wherever its sheet says
            continue
        d = R.shot_dist(R.position(c), start, grid)  # across levels: horizontal, plus 1 per level
        foe = not allied(actor, c, sides)
        # in sight as the rules judge a shot: the nearest pair of the two footprints' cells that see each other
        if d <= h or (foe and d <= far and R.sees(*R.sight_pair(actor, c, grid), grid)):
            near.append(c)
        elif foe:
            beyond.append(c)
    return near, beyond, loose


def only_far(
    actor: dict, view: Sequence[dict], sides: dict | None, *, lethal: dict | None, grid: dict | None, budget: Budget
) -> bool:
    """Whether every live enemy of `view` is past the walking horizon (there only by far_reach()); never a fixture's."""
    if R.fixed(actor) or (start := R.position(actor)) is None:
        return False
    h = horizon(actor, budget)
    foes = live_foes(actor, view, sides, lethal)
    return bool(foes) and all(R.shot_dist(R.position(c), start, grid) > h for c in foes)


def far_reach(actor: dict, scene: Sequence[dict], grid: dict | None) -> int:
    """How far `actor` can hurt someone from where they stand, in cells (0: no farther than the horizon says).

    A ranged weapon in hand (shoots()) or a usable own action that does damage from apart (not a closing move, a
    throw or a move: those the horizon covers) reaches anyone in sight, R.UNREACHABLE; an area's reach is its aim
    range (the actor's cell when none) plus its size.
    """
    if shoots(actor):
        return R.UNREACHABLE
    best = 0
    for a in R.all_actions(actor):
        if a.get("target", "opponent") == "self" or Q.closing(a) or Q.thrown(a) or Q.move(a):
            continue
        if not blow(actor, a) or not usable(a, actor, set(), scene, grid):
            continue
        if Q.area(a):
            area = a.get("area") or {}
            best = max(best, int(area.get("aim_range") or 0) + int(area.get("size") or 0))
        elif "apart" in a.get("range", R.RANGES):
            return R.UNREACHABLE
    return best


def _must_targets(actor: dict, scene: Sequence[dict]) -> set[int]:
    forced = (R.compulsion(actor) or {}).get("target")  # who they are compelled to go after must be a target
    return {id(c) for c in scene if R.fid(c) == forced and not R.dead(c)} if forced else set()


def _choose_members(
    actor: dict, near: list[dict], start: tuple[int, int], sides: dict | None, grid: dict | None, *, ke: int, ka: int
) -> dict[int, dict]:
    grid = grid or R.default_grid()
    field = R.path_steps(grid, start)
    enemies = [c for c in near if not allied(actor, c, sides)]
    friends = [c for c in near if allied(actor, c, sides)]

    def order(c: dict) -> tuple:
        return (field.get(R.position(c), R.UNREACHABLE), R.cell_dist(R.position(c), start), -threat(c), c["name"])

    enemies.sort(key=order)
    friends.sort(key=order)
    chosen = {id(c): c for c in [*enemies[:ke], *friends[:ka]]}
    victims: dict = {}  # id of a holder -> the fighters they hold
    for c in near:
        if by := holder_id(c):
            victims.setdefault(by, []).append(c)
    _choose_needed(actor, chosen, friends, enemies, victims, order=order, sides=sides)
    _choose_bound(chosen, near, victims)
    chosen[id(actor)] = actor
    return chosen


def _choose_needed(
    actor: dict,
    chosen: dict[int, dict],
    friends: list[dict],
    enemies: list[dict],
    victims: dict[str, list[dict]],
    *,
    order: Callable[[dict], tuple],
    sides: dict | None,
) -> None:
    for c in [c for c in friends if needs_help(c)][:K_HELP]:  # an ally who is down, held or compelled
        chosen[id(c)] = c
    for c in sorted((c for c in friends if hp_share(c) < 1), key=lambda c: (hp_share(c), order(c)))[:K_HURT]:
        chosen[id(c)] = c  # the most hurt allies (something to mend)
    for c in enemies:  # whoever holds an ally down
        if any(allied(actor, v, sides) for v in victims.get(R.fid(c), ())):
            chosen[id(c)] = c
    for c in sorted(enemies, key=lambda c: (hp_share(c), order(c)))[:K_WEAK]:  # the weakest enemies (one blow from
        chosen[id(c)] = c  # down: a shot from afar, a verbal jab, a finishing move)


def _choose_bound(chosen: dict[int, dict], near: list[dict], victims: dict[str, list[dict]]) -> None:
    by_id = {R.fid(c): c for c in near}
    for c in list(chosen.values()):
        for v in victims.get(R.fid(c), ()):  # who they hold
            chosen[id(v)] = v
        if (by := holder_id(c)) in by_id:  # who holds them
            chosen[id(by_id[by])] = by_id[by]
        for o in near:
            if o is not c and R.band_between(c, o) == "clinch":
                chosen[id(o)] = o


def rank_moves(
    actor: dict,
    view: list,
    acts: list,
    env: set,
    sides: dict | None,
    *,
    lethal: dict | None,
    grid: dict | None,
    march: list[dict] | None = None,
    targets: Sequence[dict] | None = None,
    pressure: float = 0.0,
) -> list:
    """Every legal move of `actor` in `view`, scored by value(), best first.

    Every legal move of `actor` in `view` (aimed at `targets`, default everyone in it), scored by value() (the
    parts kept), best first. `pressure` (stall_pressure()) is taken off every idle() move's score, as a STALLING
    part, before the sort: the moves played out are the best ones with the pressure counted (a way out of a
    stalled clinch gets looked at instead of a third cover up), and play_out() adds the part on to each of their
    runs.
    """
    token = _MARCH.set((actor, march)) if march is not None else None
    try:
        return _rank_moves(
            actor, view, acts, env, sides, lethal=lethal, grid=grid, march=march, targets=targets, pressure=pressure
        )
    finally:
        if token is not None:
            _MARCH.reset(token)


def _rank_moves(
    actor: dict,
    view: list[dict],
    acts: list[dict],
    env: set[str],
    sides: dict | None,
    *,
    lethal: dict | None,
    grid: dict | None,
    march: list[dict] | None,
    targets: Sequence[dict] | None,
    pressure: float,
) -> list:
    ranked = []
    style = style_for(actor)
    memo: dict = {}
    for i, m in enumerate(
        moves(
            actor,
            view if targets is None else targets,
            acts,
            env,
            view,
            sides=sides,
            grid=grid,
            march=march,
            lethal=lethal,
        )
    ):
        parts: list = []
        score = value(
            m.action,
            actor,
            m.target,
            m.object,
            view,
            sides=sides,
            lethal=lethal,
            why=parts,
            ct=m.compel_target,
            to=m.to,
            extra=m.extra,
            grid=grid,
            memo=memo,
            land=m.land,
            aim=m.aim,
            targets=m.targets,
            aims=m.aims,
        )
        ranked.append(
            {
                "action": m.action,
                "target": m.target,
                "object": m.object,
                "compel_target": m.compel_target,
                "to": m.to,
                "away": m.away,
                "land": m.land,
                "then": m.then,
                "aim": m.aim,
                "targets": m.targets,
                "aims": m.aims,
                "note": describe(m, actor, view, sides),
                "score": score,
                "parts": parts,
                "_i": i,
                "_move": m,
                "style": None if style == NEUTRAL else style,
            }
        )
        if pressure and idle(m, actor, view, sides, lethal, grid=grid):
            ranked[-1]["score"] -= pressure
            parts.append((STALLING, -pressure))
            ranked[-1]["stalling"] = pressure
    ranked.sort(key=lambda r: (-r["score"], r["_i"]))
    return ranked


def shoots(c: dict) -> bool:
    """Whether `c` holds a ranged weapon (or is a fixed creature that shoots).

    `c` holds a ranged weapon: they can hurt someone from anywhere, so what happens to their targets changes
    what they could do, near or far (words from afar are worth little, a gun is not). A fixed creature (a turret)
    with an own action that reaches from afar shoots too.
    """
    if R.fixed(c):
        return fixed_shot(c) > 0
    return "ranged" in (R.st(c).get("holding") or {}).get("tags", ())


def play_view(actor: dict, r: dict, view: list, wide: list | None) -> list:
    """The scene move `r` is played out in: the members and whoever could reach where it ends.

    The scene move `r` is played out in: the members, and whoever of the others within the horizon could reach
    the cell it ends on (within their speed and two), holds a ranged weapon (shoots()) or is named by it: standing
    next to a fighter the playout left out would look safe, and a blow that weakens a target takes away what a
    far-off shooter could do.
    """
    if not WIDE or wide is None or len(wide) == len(view):
        return view
    end = tuple(r["to"]) if r.get("to") else R.position(actor)
    spots = [end] if end is not None else []
    have = {id(c) for c in view}
    named = id(r["compel_target"]) if r.get("compel_target") is not None else None
    extra = {
        id(c)
        for c in wide
        if id(c) not in have
        and (
            id(c) == named
            or (
                R.on_grid(c)
                and (shoots(c) or (WIDE > 1 and any(R.cell_dist(R.position(c), p) <= R.speed(c) + 2 for p in spots)))
            )
        )
    }
    return [c for c in wide if id(c) in have or id(c) in extra] if extra else view


def play_out_exact(
    ranked: list,
    actor: dict,
    view: list,
    env: set[str] | None,
    sides: dict | None,
    *,
    lethal: dict | None,
    grid: dict | None,
    top_n: int,
    wide: list | None = None,
    budget: Budget = DUEL,
    depth: int | None = None,
    order: Sequence[dict | str] | None = None,
    acts: list | None = None,
    repeats: Callable[[dict], float] | None = None,
) -> None:
    """Play the best `top_n` of `ranked` out (lookahead()) and put them first, in place: see suggest().

    Each move scores the weighted mean change of evaluate() over its exact branches, plus its LATER parts and its
    style's taste, and only moves whose score is the best one's (within EPS) are tied: the heuristic orders those.
    `wide` (everyone within the horizon) lets a move be played out among the fighters near where it ends
    (play_view()). `budget` gives the evaluation switches, the rollout depth (`depth` overrides it: a cut one) and the
    branch limits, `order` the turn order the rollouts follow, `acts` the actor's actions in them. `repeats` (the
    fight's repeat penalty of an entry): when it sinks every played-out move, the move promoted() names is played out
    too, right after them.
    """
    depth = budget.depth if depth is None else depth
    keep_later = budget.score != "hp" and (budget.later or depth < LATER_DEPTH)
    top = ranked[:top_n]
    cache: dict = {}
    scenes: dict = {}
    for r in top:
        r["heuristic"], r["simulated"] = r["score"], True
        _style_delta(r, actor, view, sides, lethal, grid=grid)
        later = sum(x for label, x in r["parts"] if label.startswith(LATER)) if keep_later else 0.0
        later -= r.get("stalling", 0.0)  # the stall pressure, after the playout
        later += goal_sum(r["parts"])  # the goal: evaluate() doesn't see where it is
        sc = play_view(actor, r, view, wide)
        key = tuple(id(c) for c in sc)
        if key not in scenes:
            scenes[key] = evaluate(
                actor, sc, sides, lethal, env, cache=cache, grid=grid, weight=budget.weight, score=budget.score
            )
        mean, info = lookahead_exact(
            r, actor, sc, sides, lethal, env=env, cache=cache, grid=grid, before=scenes[key], depth=depth,
            order=order, acts=acts, weight=budget.weight, score=budget.score,
            branches=budget.branches, bands=budget.bands,
        )  # fmt: skip
        r["_mean"], r["branches"], r["pruned"] = mean + later, info["branches"], info["pruned"]
    for r in top:
        r["score"] = r.pop("_mean") + r.get("style_delta", 0.0)
    top.sort(key=lambda r: (-r["score"], r["_i"]))
    tied = _mark_exact_ties(top)
    ranked[:top_n] = tied + [r for r in top if r not in tied]
    if repeats is not None and (extra := promoted(ranked, repeats)) is not None:
        ranked.remove(extra)  # a sunk repeat: the best move left behind is played out too, after the others
        ranked.insert(len(top), extra)
        play_out_exact(
            [extra], actor, view, env, sides, lethal=lethal, grid=grid, top_n=1, wide=wide, budget=budget,
            depth=depth, order=order, acts=acts, repeats=None,
        )  # fmt: skip


def _mark_exact_ties(top: list[dict]) -> list[dict]:
    """The moves whose exact score is the best one's (within EPS): the heuristic orders them ahead of the rest."""
    tied = [r for r in top if abs(r["score"] - top[0]["score"]) <= EPS]
    tied.sort(key=lambda r: (-r["heuristic"], r["_i"]))
    for r in tied[1:]:
        r["tied"] = True
    if len(tied) > 1:  # the whole group, its head too (pick_varied() treats them alike)
        for r in tied:
            r["tie_group"] = True
    return tied


def play_out(
    ranked: list,
    actor: dict,
    view: list,
    env: set[str] | None,
    sides: dict | None,
    *,
    lethal: dict | None,
    grid: dict | None,
    top_n: int,
    runs_n: int,
    race: bool,
    wide: list | None = None,
    budget: Budget = DUEL,
    depth: int | None = None,
    order: Sequence[dict | str] | None = None,
    acts: list | None = None,
    repeats: Callable[[dict], float] | None = None,
    cache: dict | PotentialCache | None = None,
    pool: PlayoutPool | None = None,
) -> None:
    """Play the best `top_n` of `ranked` out (lookahead()) and put them first, in place.

    Play the best `top_n` of `ranked` out (lookahead()) and put them first, in place: see suggest(). With `race`
    every move gets RACE_RUNS runs and only the ones not yet apart() from the best get the rest. `wide` (everyone
    within the horizon) lets a move be played out among the fighters near where it ends (play_view()). `budget`
    gives the evaluation switches and the rollout depth (`depth` overrides it: a cut one), `order` the turn order
    the rollouts follow, `acts` the actor's actions in them. `repeats` (the fight's repeat penalty of an entry):
    when it sinks every played-out move, the move promoted() names is played out too, right after them. `cache`:
    evaluate()'s potentials, when the caller has some already (None: a new one). `pool` (playpool.PlayoutPool):
    each stage's moves are played out on its workers, one task a move, the values back in the same order (None,
    or a pool that fails: in this process); the scores are the same either way.
    """
    depth = budget.depth if depth is None else depth
    if budget.exact:
        play_out_exact(
            ranked, actor, view, env, sides, lethal=lethal, grid=grid, top_n=top_n, wide=wide, budget=budget,
            depth=depth, order=order, acts=acts, repeats=repeats,
        )  # fmt: skip
        return
    kw = {"depth": depth, "order": order, "acts": acts, "weight": budget.weight, "score": budget.score}
    keep_later = budget.score != "hp" and (budget.later or depth < LATER_DEPTH)
    top = ranked[:top_n]
    runs: dict = {}
    cache = {} if cache is None else cache
    scenes: dict = {}  # the scene each move is played in, and evaluate() of it as it is
    stage = min(RACE_RUNS, runs_n) if race else runs_n
    later = {}
    for r in top:
        r["heuristic"], r["simulated"] = r["score"], True
        _style_delta(r, actor, view, sides, lethal, grid=grid)
        # the playout sees this turn; what value() says about the turns after it is added on
        later[r["_i"]] = sum(x for label, x in r["parts"] if label.startswith(LATER)) if keep_later else 0.0
        later[r["_i"]] -= r.get("stalling", 0.0)  # the stall pressure, after the playout: on every run alike
        later[r["_i"]] += goal_sum(r["parts"])  # the goal's parts, on every run alike: evaluate() doesn't see goals
        sc = play_view(actor, r, view, wide)
        key = tuple(id(c) for c in sc)
        if key not in scenes:
            scenes[key] = evaluate(
                actor, sc, sides, lethal, env, cache=cache, grid=grid, weight=budget.weight, score=budget.score
            )
        r["_scene"] = (sc, scenes[key])
    common = {"sides": sides, "lethal": lethal, "env": env, "grid": grid, **kw}
    got = _lookaheads(actor, [(r, 0, stage) for r in top], common, cache=cache, pool=pool)
    for r, values in zip(top, got, strict=True):
        runs[r["_i"]] = [x + later[r["_i"]] for x in values]
    if stage < runs_n:
        lead = max(top, key=lambda r: (sum(runs[r["_i"]]) / len(runs[r["_i"]]), -r["_i"]))
        rest = [r for r in top if r is lead or not apart(runs[r["_i"]], runs[lead["_i"]])]
        got = _lookaheads(actor, [(r, stage, runs_n) for r in rest], common, cache=cache, pool=pool)
        for r, values in zip(rest, got, strict=True):
            runs[r["_i"]] += [x + later[r["_i"]] for x in values]
    for r in top:
        r["score"] = sum(runs[r["_i"]]) / len(runs[r["_i"]]) + r.get("style_delta", 0.0)
        del r["_scene"]
    top.sort(key=lambda r: (-r["score"], r["_i"]))
    tied = _mark_ties(top, runs)
    ranked[:top_n] = tied + [r for r in top if r not in tied]
    if repeats is not None and (extra := promoted(ranked, repeats)) is not None:
        ranked.remove(extra)  # a sunk repeat: the best move left behind is played out too, after the others
        ranked.insert(len(top), extra)
        play_out(
            [extra],
            actor,
            view,
            env,
            sides,
            lethal=lethal,
            grid=grid,
            top_n=1,
            runs_n=runs_n,
            race=False,
            wide=wide,
            budget=budget,
            depth=depth,
            order=order,
            acts=acts,
            cache=cache,
            pool=pool,
        )


def _lookaheads(
    actor: dict,
    jobs: list[tuple[dict, int, int]],
    common: dict,
    *,
    cache: dict | PotentialCache,
    pool: PlayoutPool | None,
) -> list[list[float]]:
    """lookahead() of each (move, first run, runs) of `jobs`, in order: on `pool`'s workers, else here.

    Each move plays in its scene (`r["_scene"]`: the scene and evaluate() of it before), with `common` (sides,
    lethal, env, grid and the rest of lookahead()'s arguments). A pool that fails (None back) leaves it to this
    process: the values are the same.
    """
    if pool is not None and jobs:
        tasks = [
            (r, sc, {**common, "first": first, "runs": n, "before": before})
            for r, first, n in jobs
            for sc, before in (r["_scene"],)
        ]
        got = pool.lookaheads(actor, tasks, playout_context(actor, cache))
        if got is not None:
            return got
    out = []
    for r, first, n in jobs:
        if (cancel := _CANCEL.get()) is not None and cancel.is_set():
            raise Cancelled
        sc, before = r["_scene"]
        out.append(lookahead(r, actor, sc, cache=cache, first=first, runs=n, before=before, **common))
    return out


LOOKAHEAD_KEYS = ("action", "target", "object", "compel_target", "to", "away", "land", "then", "aim", "targets", "aims")


def playout_context(actor: dict, cache: dict | PotentialCache) -> dict:
    """What a pool worker must set again to play `actor`'s moves out as this process would (playpool.run_task()).

    The overrides in force (attitudes, goals, the area scene, all-aggressive, neutral styles, the actor's style)
    and the token of `cache` (the worker keeps a lasting PotentialCache of its own for each; None: a new one).
    """
    return {
        "attitudes": _ATTITUDES.get(),
        "all_aggressive": _ALL_AGGRESSIVE.get(),
        "goals": _GOALS.get(),
        "area_scene": _AREA_SCENE.get(),
        "neutral": _NEUTRAL_STYLES.get(),
        "style": _PLAYING_AS.get(id(actor)),
        "cache": cache.token if isinstance(cache, PotentialCache) else None,
    }


@contextmanager
def played_as_context(actor: dict, ctx: dict) -> Iterator[None]:
    """Inside a pool worker: the context playout_context() described, set again around `actor`'s playouts."""
    tok = (_ALL_AGGRESSIVE.set(ctx["all_aggressive"]), _NEUTRAL_STYLES.set(ctx["neutral"]))
    try:
        with (
            situation(),
            R.ai_view(actor),
            playing_as(actor, ctx["style"]),
            attitudes_in(ctx["attitudes"]),
            goals_in(ctx["goals"]),
            area_scene_in(ctx["area_scene"]),
        ):
            yield
    finally:
        _NEUTRAL_STYLES.reset(tok[1])
        _ALL_AGGRESSIVE.reset(tok[0])


def _mark_ties(top: list[dict], runs: dict[int, list[float]]) -> list[dict]:
    # the moves the playout can't tell from the best one (exact ties, e.g. who a compulsion names, or within
    # the noise): the heuristic orders them, ahead of the rest
    tied = [
        r
        for r in top
        if not apart(
            [x + r.get("style_delta", 0.0) for x in runs[r["_i"]]],
            [x + top[0].get("style_delta", 0.0) for x in runs[top[0]["_i"]]],
        )
    ]
    tied.sort(key=lambda r: (-r["heuristic"], r["_i"]))
    for r in tied[1:]:
        r["tied"] = True
    if len(tied) > 1:  # the whole group, its head too (pick_varied() treats them alike; nothing here reads it)
        for r in tied:
            r["tie_group"] = True
    return tied


def playouts(budget: Budget) -> tuple[int, int]:
    """(moves played out, runs each) of a profile."""
    return (SIM_TOP if budget.top is None else budget.top), (SIM_RUNS if budget.runs is None else budget.runs)


def promoted(ranked: list[dict], penalty: Callable[[dict], float]) -> dict | None:
    """The move a sunk repeat promotes: the best one not played out, when the repeats sink all that were.

    When every played-out move of `ranked` has a repeat penalty (`penalty(entry)`, Repeats.penalty()) and, less it,
    scores below the best move that wasn't played out and has none (by its heuristic score; one tied with the best
    counts as the best's score, as in Repeats.rank()), that move; else None. play_out() plays it out too.
    """
    sims = [r for r in ranked if r.get("simulated")]
    if not sims:
        return None
    top = max(r["score"] for r in sims)
    sunk = []
    for r in sims:
        if not (pen := penalty(r)):
            return None  # a played-out move that wasn't played before: no loop to break
        sunk.append((top if r.get("tied") else r["score"]) - pen)
    rest = [r for r in ranked if not r.get("simulated") and not penalty(r)]
    best = max(rest, key=lambda r: r["score"], default=None)
    return best if best is not None and max(sunk) < best["score"] else None


def _style_delta(
    r: dict, actor: dict, view: list[dict], sides: dict | None, lethal: dict | None, *, grid: dict | None
) -> None:
    if r.get("style") and r.get("_move") is not None:  # the playout judges neutrally: the style's taste on top
        m = r["_move"]
        r["style_delta"] = r["score"] - value(
            m.action,
            actor,
            m.target,
            m.object,
            view,
            sides=sides,
            lethal=lethal,
            ct=m.compel_target,
            to=m.to,
            extra=m.extra,
            grid=grid,
            style=NEUTRAL,
            land=m.land,
            aim=m.aim,
            targets=m.targets,
            aims=m.aims,
        )


def suggest(
    actor: dict,
    scene: list,
    env: set,
    sides: dict | None = None,
    lethal: dict | None = None,
    *,
    acts: list[dict] | None = None,
    deep: bool = True,
    grid: dict | None = None,
    budget: Budget = DUEL,
    order: Sequence[dict | str] | None = None,
    stall: int = 0,
    style: str | None = None,
    repeats: Callable[[dict], float] | None = None,
    attitudes: dict | None = None,
    goals: dict | None = None,
    cache: PotentialCache | None = None,
    pool: PlayoutPool | None = None,
    cancel: threading.Event | None = None,
) -> list[dict]:
    """Every legal move for `actor`, best first, the best ones played out.

    Every legal move for `actor`, best first: {action, target, object, compel_target, to, away, land, note,
    score, parts} (`to` is where the actor moves first, None to stay; moves(): a few destinations per action
    and target, and the pure moves). `parts`
    are the (label, amount) pieces of the heuristic score, to explain the pick. With `deep`, the SEARCH_TOP best
    are played out (lookahead()): they come first, ranked by that (`simulated` true, `heuristic` the quick score),
    except that the ones within the noise of the best (apart()) are ordered by the heuristic (`tied` true).
    `budget` (DUEL: everything; FIGHT: the actor's neighbourhood, racing, the work limit) says how much of the scene
    is looked at and how hard it is played; a fighter with no enemy within the FIGHT horizon takes the advance
    move and no lookahead. A suggestion that would cost more than the budget's work limit looks at fewer fighters
    first, then rolls out fewer turns, and plays fewer runs last, and says `budget cut` (`cut` true on every move).
    The playouts go on for `budget.depth` turns after the move, in `order` (the fight's turn order: sheets or names;
    None: initiative order), see lookahead().

    `stall` is the fight's stall clock (Stall.quiet, quiet rounds in a row; the fight screen and the benches pass
    it, duels and ratings don't): from QUIET_ROUNDS on every idle() move loses stall_pressure(stall), a "stalling"
    part (`stalling` the amount): in the heuristic ranking that picks what is played out (rank_moves()) and on
    each playout run (play_out(), so ties work as they do), and before the fight screen's Repeats.rank(). The
    order is: the heuristic with the pressure, the playouts (pressure added on), then the repeat penalty (a later
    re-ranking hook goes after the playouts and before Repeats).

    `repeats` is the fight's repeat penalty of an entry (Repeats.penalty(); the fight screen and the benches pass
    it): when it would sink every played-out move below the best move left behind, that one is played out too
    (promoted(), play_out()), so the fight screen's Repeats.rank() can choose it.

    `attitudes` are the fight's attitude overrides by fighter id (None: the ones in force, attitudes_in()): every
    fighter, the actor and everyone in the playouts, plays at their own attitude. `goals` are the fight's goal zones
    by fighter id (None: the ones in force, goals_in()), read the same way (goal-zones).

    `cache` is the potentials evaluate() keeps (a PotentialCache: the fight screen keeps one for the whole fight;
    None: a new one per suggestion); `pool` the workers a pruned FIGHT suggestion plays its playouts on
    (playpool.shared(); None: in this process). Neither changes the ranking: the same moves, scores and cut marks.

    `cancel` (a threading.Event, the fight screen's AI turn stream) stops the suggestion once it is set: Cancelled is
    raised where the work is counted (value()) and between the playout jobs run here, never a ranking. A flag never
    set changes nothing.
    """
    if cancel is not None and cancel.is_set():
        raise Cancelled
    token = _CANCEL.set(cancel) if cancel is not None else None  # None keeps a caller's flag in force
    try:
        return _suggest(
            actor,
            scene,
            env,
            sides,
            lethal,
            acts=acts,
            deep=deep,
            grid=grid,
            budget=budget,
            order=order,
            stall=stall,
            style=style,
            repeats=repeats,
            attitudes=attitudes,
            goals=goals,
            cache=cache,
            pool=pool,
        )
    finally:
        if token is not None:
            _CANCEL.reset(token)


def _suggest(
    actor: dict,
    scene: list,
    env: set,
    sides: dict | None,
    lethal: dict | None,
    *,
    acts: list[dict] | None,
    deep: bool,
    grid: dict | None,
    budget: Budget,
    order: Sequence[dict | str] | None,
    stall: int,
    style: str | None,
    repeats: Callable[[dict], float] | None,
    attitudes: dict | None,
    goals: dict | None,
    cache: PotentialCache | None,
    pool: PlayoutPool | None,
) -> list[dict]:
    """suggest()'s body (see there), with the cancel flag in force."""
    pressure = stall_pressure(stall)
    with situation(), R.ai_view(actor), playing_as(actor, style), attitudes_in(attitudes), goals_in(goals):
        acts = R.all_actions(actor) if acts is None else acts
        scene = list(scene) if any(c is actor for c in scene) else [actor, *scene]
        if budget.k_enemies is None:
            ranked = rank_moves(actor, scene, acts, env, sides, lethal=lethal, grid=grid, pressure=pressure)
            if deep:
                top_n, runs_n = playouts(budget)
                play_out(
                    ranked,
                    actor,
                    scene,
                    env,
                    sides,
                    lethal=lethal,
                    grid=grid,
                    top_n=top_n,
                    runs_n=runs_n,
                    race=budget.race_small,
                    budget=budget,
                    order=order,
                    acts=acts,
                    repeats=repeats,
                    cache=cache,
                )
            return no_friendly_fire(actor, ranked, sides)
        token = _WORK.set([0])
        try:
            ranked = suggest_near(
                actor,
                scene,
                env,
                sides,
                lethal,
                acts=acts,
                deep=deep,
                grid=grid,
                budget=budget,
                order=order,
                pressure=pressure,
                repeats=repeats,
                cache=cache,
                pool=pool,
            )
        finally:
            _WORK.reset(token)
        # a fixture's shots at its own side count as none before the check
        ranked = no_friendly_fire(actor, ranked, sides)
        if not ranked:  # nothing legal among the few: look at everyone (a compulsion, a rule the view cut off)
            ranked = rank_moves(actor, scene, acts, env, sides, lethal=lethal, grid=grid, pressure=pressure)
        return no_friendly_fire(actor, ranked, sides)


def no_friendly_fire(actor: dict, ranked: list[dict], sides: dict | None) -> list[dict]:
    """A fixture's moves without the ones on its own side: a trap never turns on its own side.

    A fighter may still hit an ally when nothing better is left (it can wait instead, and its value says so); a
    fixture has no `wait`, so the least bad shot at an ally would be its pick (R.fixed_idle() skips its turn instead).
    """
    if not R.fixed(actor):
        return ranked
    return [r for r in ranked if r["target"] is None or r["target"] is actor or not allied(actor, r["target"], sides)]


def _near_exact(
    ranked: list,
    actor: dict,
    view: list,
    *,
    env: set[str],
    sides: dict | None,
    lethal: dict | None,
    grid: dict | None,
    budget: Budget,
    wide: list | None,
    order: Sequence[dict | str] | None,
    acts: list[dict],
    repeats: Callable[[dict], float] | None,
    pruned: bool,
    last: bool,
) -> tuple[bool, bool]:
    """The exact playouts of suggest_near(): the best moves out over their branches, within the work limit.

    Returns (whether the moves were played out, whether the work limit cut them): False, True means "look at fewer
    fighters" (a cut that isn't the last level's).
    """
    cut = False
    top_n = SEARCH_TOP if budget.top is None else budget.top
    depth, branches = budget.depth, budget.branches or MAX_BRANCHES
    work = _WORK.get()
    spent = work[0]
    lookahead_exact(ranked[0], actor, view, sides, lethal, env=env, grid=grid, depth=0)  # one playout, flat
    per0 = max(1, work[0] - spent)
    # the work limit binds where the scene is pruned (more than SMALL near): small scenes play as DUEL does
    limit = budget.max_units if pruned else None
    if limit is not None and spent + per0 * depth_cost(depth) * top_n > limit:
        cut = True
        if not last:
            return False, True  # look at fewer fighters
        top_n, depth, branches = _cut_exact(per0, spent, top_n, depth=depth, branches=branches, max_units=limit)
    play_out_exact(
        ranked,
        actor,
        view,
        env,
        sides,
        lethal=lethal,
        grid=grid,
        top_n=top_n,
        wide=wide,
        budget=budget._replace(branches=branches),
        depth=depth,
        order=order,
        acts=acts,
        repeats=repeats,
    )
    return True, cut


def _near_sampled(
    ranked: list,
    actor: dict,
    view: list,
    *,
    env: set[str],
    sides: dict | None,
    lethal: dict | None,
    grid: dict | None,
    budget: Budget,
    wide: list | None,
    order: Sequence[dict | str] | None,
    acts: list[dict],
    repeats: Callable[[dict], float] | None,
    pruned: bool,
    last: bool,
    cache: PotentialCache | None = None,
    pool: PlayoutPool | None = None,
) -> tuple[bool, bool]:
    """The sampled playouts of suggest_near(): the best moves out run by run, racing, within the work limit.

    Returns (whether the moves were played out, whether the work limit cut them): False, True means "look at fewer
    fighters" (a cut that isn't the last level's). `cache`: the potentials (None: a new PotentialCache), shared by
    the probes and the playouts (hits charged: the probes count alike); `pool`: the playouts' workers (play_out()).
    """
    cut = False
    top_n, runs_n = playouts(budget)
    work = _WORK.get()
    spent = work[0]
    cache = PotentialCache() if cache is None else cache
    lookahead(ranked[0], actor, view, sides, lethal, runs=1, env=env, grid=grid, cache=cache)  # one playout's cost
    per0 = per_run = max(1, work[0] - spent)
    depth = budget.depth
    if depth:  # ... and one rolled out: a shallower rollout costs in proportion, roughly
        mark = work[0]
        lookahead(
            ranked[0], actor, view, sides, lethal, runs=1, env=env, grid=grid, depth=depth, order=order, acts=acts,
            cache=cache,
        )  # fmt: skip
        per_run = max(per0, work[0] - mark)
        spent += per_run
    full = per_run
    limit = budget.max_units if pruned else None  # the work limit binds where the scene is pruned

    race = (budget.race and pruned) or budget.race_small  # below SMALL FIGHT plays everything, as DUEL does

    def cost(
        top_n: int,
        runs_n: int,
        depth: int,
        *,
        race: bool = race,
        per0: int = per0,
        full: int = full,
        per_run: int = per_run,
        spent: int = spent,
    ) -> float:
        stage = min(RACE_RUNS, runs_n) if race else runs_n
        each = per0 + (full - per0) * depth / budget.depth if budget.depth else per_run
        return spent + each * (top_n * stage + (2 * (runs_n - stage) if race else 0))

    if limit is not None and cost(top_n, runs_n, depth) > limit:
        cut = True
        if not last:
            return False, True  # look at fewer fighters
        top_n, runs_n, depth = _cut_to_budget(cost, top_n, runs_n, depth, limit)
    play_out(
        ranked,
        actor,
        view,
        env,
        sides,
        lethal=lethal,
        grid=grid,
        top_n=top_n,
        runs_n=runs_n,
        race=race,
        wide=wide,
        budget=budget,
        depth=depth,
        order=order,
        acts=acts,
        repeats=repeats,
        cache=cache,
        pool=pool,
    )
    return True, cut


def suggest_near(
    actor: dict,
    scene: Sequence[dict],
    env: set[str],
    sides: dict | None,
    lethal: dict | None,
    *,
    acts: list[dict],
    deep: bool,
    grid: dict | None,
    budget: Budget,
    order: Sequence[dict | str] | None = None,
    pressure: float = 0.0,
    repeats: Callable[[dict], float] | None = None,
    cache: PotentialCache | None = None,
    pool: PlayoutPool | None = None,
) -> list[dict]:
    """suggest() with a FIGHT-like budget: the neighbourhood, the march, racing and the work limit.

    `cache` and `pool` go to the sampled playouts (_near_sampled()); the pool only where the scene is pruned.
    """
    levels = [(budget.k_enemies, budget.k_allies)]
    levels += [x for x in ((max(1, budget.k_enemies - 2), max(1, budget.k_allies - 1)), (2, 1)) if x != levels[0]]
    cut = False
    gv = goal_view(actor, grid or R.default_grid(), R.position(actor))
    to_goal = gv is not None and not gv.inside  # a goal to walk to: a march even with no enemy anywhere
    for li, (ke, ka) in enumerate(levels):
        last = li + 1 == len(levels)
        _WORK.get()[0] = 0
        view, local, pruned, beyond, wide = neighbourhood(actor, scene, sides, grid, budget, ke=ke, ka=ka)
        level = lethality_of(actor, lethal)
        enemies_near = bool(live_foes(actor, view, sides, lethal))  # a body nearby doesn't count
        beyond = [c for c in beyond if real_foe(actor, c, sides) and not done_with(c, level)]
        walks = R.position(actor) is not None and not R.move_block(actor, scene)
        if not enemies_near and (beyond or to_goal) and walks:
            # nobody near: march, don't think (one who can't walk, clinched with someone who can, thinks: breaking
            # free; a clinch with a body holds nobody);
            # a trap in the way is the one target
            fx = in_the_way(actor, beyond, local, grid, sides)
            return rank_moves(
                actor,
                local,
                acts,
                env,
                sides,
                lethal=lethal,
                grid=grid,
                march=beyond,
                targets=[fx] if fx is not None else [],
                pressure=pressure,
            )
        with area_scene_in(scene):  # an area counts everyone it would catch, not only the neighbourhood
            ranked = rank_moves(
                actor, local, acts, env, sides, lethal=lethal, grid=grid, targets=view, pressure=pressure
            )
        if not deep or not ranked or only_far(actor, view, sides, lethal=lethal, grid=grid, budget=budget):
            break  # a shot from afar at enemies none of whom is within a walk: no lookahead, as a march has none
        play = _near_exact if budget.exact else _near_sampled
        more = {} if budget.exact else {"cache": cache, "pool": pool if pruned else None}
        played, was_cut = play(
            ranked, actor, view, env=env, sides=sides, lethal=lethal, grid=grid, budget=budget, wide=wide,
            order=order, acts=acts, repeats=repeats, pruned=pruned, last=last, **more,
        )  # fmt: skip
        cut = cut or was_cut
        if not played:
            continue
        break
    if cut:
        for r in ranked:
            r["cut"] = True
    return ranked


def _cut_to_budget(
    cost: Callable[[int, int, int], float], top_n: int, runs_n: int, depth: int, max_units: int
) -> tuple[int, int, int]:
    while cost(top_n, runs_n, depth) > max_units:  # then roll out fewer turns, then play fewer runs
        if depth:
            depth //= 2
        elif runs_n > RACE_RUNS * 2:
            runs_n //= 2
        elif top_n > CUT_TOP:
            top_n = CUT_TOP
        elif runs_n > RACE_RUNS:
            runs_n = RACE_RUNS
        else:
            break
    return top_n, runs_n, depth


DEPTH_COST = (
    1.0,
    4.0,
    10.0,
)  # what a playout costs rolled on 0, 1 and 2 turns, in playouts of the move alone (measured)


def depth_cost(depth: int) -> float:
    """The cost of a playout rolled on `depth` turns, in playouts of the move alone (see DEPTH_COST)."""
    return DEPTH_COST[depth] if depth < len(DEPTH_COST) else DEPTH_COST[-1] * 2.5 ** (depth - len(DEPTH_COST) + 1)


def _cut_exact(per0: int, spent: int, top_n: int, *, depth: int, branches: int, max_units: int) -> tuple[int, int, int]:
    """The playouts a suggestion over its work limit still makes: shallower first, then fewer branches.

    A move costs `per0` units played flat, more rolled on (depth_cost()), in proportion to the branches kept; the
    moves played out (`top_n`) stay.
    """
    kept = branches

    def cost(d: int, b: int) -> float:
        return spent + per0 * depth_cost(d) * top_n * b / kept

    while cost(depth, branches) > max_units:
        if depth:
            depth -= 1
        elif branches > CUT_BRANCHES:
            branches = max(CUT_BRANCHES, branches // 2)
        else:
            break
    return top_n, depth, branches


def explain(r: dict, top: int = 4) -> str:
    """One line: the move, its score and the biggest parts of it."""
    who = f" on {r['target']['name']}" if r["target"] is not None else ""
    if r.get("style"):
        who += f" as a {r['style']}"
    if r.get("compel_target") is not None:
        who += f" (after {r['compel_target']['name']})"
    if r.get("note"):
        who += f" [{r['note']}]"
    shown = [p for p in r["parts"] if p[0] != STALLING and p[0] not in RECENT_LABELS]
    best = sorted(shown, key=lambda p: -abs(p[1]))[:top]
    best += [p for p in shown if blast_labelled(p[0]) and p not in best]  # a blast is always said (ai-death-actions)
    bits = ", ".join(f"{lab} {x:+.1f}" for lab, x in best)
    for lab, x in r["parts"]:  # recency (the fight screen's): always said
        if lab in RECENT_LABELS:
            bits += f"{', ' if bits else ''}{lab} {x:+.2f}"
    if r.get("stalling"):  # always said, whatever the other parts
        bits += f"{', ' if bits else ''}{STALLING} {-r['stalling']:+.1f}"
    cut = ", budget cut" if r.get("cut") else ""
    if r.get("pruned"):
        cut += f", pruned {r['pruned']:.0%}"
    if r.get("simulated"):
        close = ", too close to call" if r.get("tied") else ""
        return (
            f"{r['action']['name']}{who}: {r['score']:+.1f} played out{close}{cut} "
            f"(heuristic {r['heuristic']:.1f}: {bits})"
        )
    return f"{r['action']['name']}{who}: {r['score']:.1f}{cut} ({bits})"


# --------------------------------------------------------------------------- repeat avoidance

REPEAT_STEP = 0.5  # score lost by a move already played n times in this situation: STEP * n(n+1)/2


class Repeats:
    """The anti-loop memory of one fight: how often each (fighter, action id, situation) was played.

    The anti-loop memory of one fight (the fight screen; rating duels use none: it cost them strength): how often
    each (fighter, action id, situation) was played. `rank()` takes a suggest() ranking and lowers the moves played
    before in the same situation, so a fighter stuck in a loop tries the next best thing.
    """

    def __init__(self) -> None:
        """Set up an empty memory."""
        self.history: dict[tuple, int] = {}

    @classmethod
    def counted(cls, actor: str, fingerprint: tuple, played: Iterable[tuple[str, int]]) -> Callable[[dict], float]:
        """The repeat penalty of `actor` in the situation `fingerprint` from its counts `played` ((action id, n))."""
        memory = cls()
        memory.history = {(actor, aid, fingerprint): n for aid, n in played}
        return memory.penalty(actor, fingerprint)

    @staticmethod
    def fingerprint(actor: dict | None, scene: list, sides: dict | None = None, grid: dict | None = None) -> tuple:
        """The situation: the actor's neighbourhood, without timers or stances.

        The situation: the actor's neighbourhood (everyone, unless more than a few fighters are within their
        horizon): id, HP, cell, range map and condition names (no timers, no stances: cover up makes and clears
        one every turn, which is not progress). A distant fight doesn't change it.
        """
        members = scene
        if actor is not None and scene and actor in scene:
            view, _, pruned, _, _ = neighbourhood(actor, scene, sides, grid, FIGHT)
            if pruned:
                members = view
        return tuple(
            (
                R.fid(c),
                R.st(c)["hp"],
                R.position(c),
                grips(c),
                tuple(sorted(k for k in R.st(c)["conditions"] if k not in R.STANCES)),
            )
            for c in members
        )

    def count(self, who: str, action_id: str, fp: tuple) -> int:
        """How often fighter `who` (an id) played `action_id` in situation `fp`."""
        return self.history.get((who, action_id, fp), 0)

    def record(self, who: str, action_id: str, fp: tuple) -> None:
        """Count one more play of `action_id` by fighter `who` (an id) in situation `fp`."""
        key = (who, action_id, fp)
        self.history[key] = self.history.get(key, 0) + 1

    def penalty(self, name: str, fp: tuple) -> Callable[[dict], float]:
        """The repeat penalty of a suggest() entry for fighter `name` in situation `fp`: REPEAT_STEP * n(n+1)/2.

        What rank() takes off; suggest(..., repeats=) uses it to promote a move when it sinks the played-out ones
        (promoted()).
        """

        def of(r: dict) -> float:
            n = self.count(name, r["action"]["id"], fp)
            return REPEAT_STEP * n * (n + 1) / 2

        return of

    def rank(self, ranked: list[dict], name: str, fp: tuple) -> list[dict]:
        """suggest()'s ranking with the anti-loop penalty.

        suggest()'s ranking with the anti-loop penalty: each played-out move that fighter `name` already played
        n times in situation `fp` loses REPEAT_STEP * n(n+1)/2, and the played-out block is re-ranked on that
        (moves tied with the best count as its score; equal scores keep suggest()'s order). The moves that weren't
        played out stay behind. A penalized entry gets `repeat` (the penalty) and `played` (n).
        """
        sims = [r for r in ranked if r.get("simulated")]
        if not sims:
            return ranked
        top = max(r["score"] for r in sims)
        eff = {}
        penalty = self.penalty(name, fp)
        for r in sims:
            if pen := penalty(r):
                r["repeat"], r["played"] = pen, self.count(name, r["action"]["id"], fp)
            eff[id(r)] = (top if r.get("tied") else r["score"]) - pen
        sims.sort(key=lambda r: -eff[id(r)])  # stable
        return sims + [r for r in ranked if not r.get("simulated")]


# --------------------------------------------------------------------------- variety (the fight screen only)

CLOSE_MARGIN = 0.5  # played-out moves within this of the best's score are close calls, drawn among (pick_varied())
CLOSE_TEMP = 0.5  # ... each weighted by exp((score - best) / CLOSE_TEMP)
RECENT_STEP = 0.75  # score lost by a move whose action the fighter used last turn (half of it: the turn before)
RECENT_LAST = "used last turn"  # the parts recency adds (always said by explain())
RECENT_BEFORE = "used the turn before"
RECENT_LABELS = (RECENT_LAST, RECENT_BEFORE)


class Recent(dict):
    """Each fighter's last two action ids, {fighter id: (last, before_that)}.

    Each fighter's last two action ids, {fighter id: (last, before_that)}: noted after every real turn of theirs
    (the fight screen; not saved, skipped turns don't count). pick_varied() makes those actions weigh a little
    less, in any situation.
    """

    def note(self, who: str, action_id: str) -> None:
        """Note that fighter `who` (an id) used `action_id` this turn."""
        self[who] = (action_id, self.get(who, (None, None))[0])


def rank_recent(ranked: list[dict], recent: dict | None, name: str) -> list[dict]:
    """The ranking (after Repeats.rank()) with recency.

    The ranking (after Repeats.rank()) with recency: a played-out move whose action `name` used last turn
    loses RECENT_STEP, the turn before RECENT_STEP / 2, as a RECENT_LAST / RECENT_BEFORE part (`recent` on the
    entry: the amount). Each played-out entry gets `varied`, its adjusted score: its own score (the best's for
    one tied with it) minus its repeat penalty and recency; the played-out block is re-ranked on that (stable).
    Unplayed moves stay behind. Applying it twice is the same as once.
    """
    sims = [r for r in ranked if r.get("simulated")]
    if not sims:
        return ranked
    top = max(r["score"] for r in sims)
    last, before = (recent or {}).get(name, (None, None))
    for r in sims:
        r["parts"] = [p for p in r["parts"] if p[0] not in RECENT_LABELS]
        r.pop("recent", None)
        aid = r["action"]["id"]
        pen = RECENT_STEP if aid == last else RECENT_STEP / 2 if aid == before else 0.0
        if pen:
            r["recent"] = pen
            r["parts"].append((RECENT_LAST if aid == last else RECENT_BEFORE, -pen))
        base = top if r.get("tied") or r.get("tie_group") else r["score"]
        r["varied"] = base - r.get("repeat", 0.0) - pen
    sims.sort(key=lambda r: -r["varied"])  # stable
    return sims + [r for r in ranked if not r.get("simulated")]


def pick_varied(
    ranked: list[dict], rng: random.Random, recent: dict | None, name: str, *, forced: bool = False
) -> tuple[dict | None, int]:
    """The fight screen's pick from a ranking: a draw among the close calls.

    The fight screen's pick from a ranking (after the playouts, the stall pressure and Repeats.rank()):
    rank_recent(), then a draw among the close calls, the played-out moves tied with the best or whose adjusted
    score is within CLOSE_MARGIN of the best's, each weighted by exp((score - best) / CLOSE_TEMP), with `rng`.
    Returns (entry, candidates); a single candidate, a `forced` pick (a compulsion's forced target) or a ranking
    with nothing played out takes the first entry. (None, 0) for an empty ranking. suggest() never calls it.
    """
    if not ranked:
        return None, 0
    if forced:
        return ranked[0], 1
    ranked = rank_recent(ranked, recent, name)
    sims = [r for r in ranked if r.get("simulated")]
    if not sims:
        return ranked[0], 1
    best = sims[0]
    cands = [
        r
        for r in sims
        if r is best or r.get("tied") or r.get("tie_group") or r["varied"] >= best["varied"] - CLOSE_MARGIN
    ]
    if len(cands) == 1:
        return best, 1
    weights = [math.exp((r["varied"] - best["varied"]) / CLOSE_TEMP) for r in cands]
    return rng.choices(cands, weights=weights)[0], len(cands)


# --------------------------------------------------------------------------- the stall clock


def stall_pressure(quiet: int) -> float:
    """What an idle move loses after `quiet` quiet rounds in a row.

    What an idle move loses after `quiet` quiet rounds in a row: nothing before QUIET_ROUNDS, then STALL_STEP
    per round from there (1, 2, 3 ... at the defaults).
    """
    return STALL_STEP * (quiet - QUIET_ROUNDS + 1) if quiet >= QUIET_ROUNDS else 0.0


def gap(
    chars: Sequence[dict],
    grid: dict | None = None,
    sides: dict | None = None,
    lethal: dict | None = None,
    nearest: int = 3,
) -> int | None:
    """The smallest path distance between a fighter who can act and a live foe of theirs.

    The smallest path distance between a fighter who can act and a live foe of theirs (live_foes()), over every
    such pair; each fighter looks at their `nearest` live foes by straight distance only (the path fields are
    cached per map). None: no such pair.
    """
    grid = grid or R.default_grid()
    best = None
    for a in chars:
        if not R.can_act(a) or not R.on_grid(a) or (SCENERY and R.fixed(a)):
            continue  # walking up to a trap is no progress
        pa = R.position(a)
        foes = sorted(live_foes(a, chars, sides, lethal), key=lambda o: (R.cell_dist(pa, R.position(o)), o["name"]))
        for o in foes[:nearest]:
            d = R.path_steps(grid, R.position(o)).get(pa)
            if d is not None and (best is None or d < best):
                best = d
    return best


def harmed(was: tuple | None, now: tuple) -> bool:
    """Stall.note(): a fighter's view() entry shows harm since `was`: HP lost, out of the fight, pinned or held.

    `was` None: a joiner, nothing to compare.
    """
    if was is None:
        return False
    hp, able, pinned, held_ = now
    return hp < was[0] or (was[1] and not able) or (pinned and not was[2]) or (held_ and not was[3])


class Stall:
    """The stall clock of one fight: how many full rounds in a row nothing happened.

    The stall clock of one fight (the fight screen, the quality benches; duels and ratings use none): how many
    full rounds in a row nothing happened. note() is called after every turn (played or skipped) with a view() of
    the scene before and after it. Only harm counts: a turn is active when a living fighter lost HP, went down or
    out cold, or became pinned or held, or when gap() reached a new low for the fight (a ratchet: walking back and
    forth is no progress). Words don't: a taunt's `rattled` or a "call them out" compulsion leave the clock running;
    nor does harm done by a fixture on its own turn, or done to one (view(..., actor=)). An
    active turn resets `quiet`; every `order_len` quiet turns in a row add one to it.
    suggest(..., stall=quiet) turns it into pressure on idle moves (stall_pressure()).
    """

    def __init__(self) -> None:
        """Set up the clock at zero, no gap seen yet."""
        self.quiet = 0  # quiet rounds in a row
        self.turns = 0  # quiet turns since the last round was counted
        self.run = 0  # quiet turns in a row
        self.best_gap: int | None = None  # the smallest gap() seen this fight

    @staticmethod
    def view(
        chars: Sequence[dict],
        grid: dict | None = None,
        sides: dict | None = None,
        lethal: dict | None = None,
        *,
        actor: dict | None = None,
    ) -> dict:
        """What note() compares: each living fighter's state, and the scene's gap().

        What note() compares: each living fighter's HP, whether they can act, pinned / held, and the scene's
        gap(). Fixtures (R.fixed()) are left out: harm done to one is no progress. `actor`, whose turn it is: a
        fixture's turn (`by_fixture`) makes no turn active by the harm it does.
        """
        fighters = {}
        for c in chars:
            if R.dead(c) or (SCENERY and R.fixed(c)):
                continue
            s = R.st(c)
            fighters[R.fid(c)] = (s["hp"], R.can_act(c), R.has(c, "pinned"), bool(R.hold_lock(c)))
        by_fixture = bool(SCENERY and actor is not None and R.fixed(actor))
        return {"fighters": fighters, "gap": gap(chars, grid, sides, lethal), "by_fixture": by_fixture}

    def note(self, before: dict, after: dict, order_len: int) -> bool:
        """Count one turn; True when it was active (the clock is back at zero).

        A fixture's turn (`before`'s `by_fixture`) is quiet whatever it did: the harm is the fixture's alone, and a
        gap it closed (a snare reels someone in) only moves the low.
        """
        fixture_turn = before.get("by_fixture", False)
        active = not fixture_turn and any(
            harmed(before["fighters"].get(name), now) for name, now in after["fighters"].items()
        )
        if self.best_gap is None:
            self.best_gap = before["gap"]
        if after["gap"] is not None and (self.best_gap is None or after["gap"] < self.best_gap):
            self.best_gap = after["gap"]
            active = active or not fixture_turn
        if active:
            self.quiet = self.turns = self.run = 0
            return True
        self.run += 1
        self.turns += 1
        if self.turns >= max(1, order_len):
            self.quiet += 1
            self.turns = 0
        return False
