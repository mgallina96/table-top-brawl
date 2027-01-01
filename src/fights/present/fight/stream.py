"""The AI turn stream (ai-turn-stream): the AI's picks for the turns ahead, computed while turns animate and wait.

While auto-play runs in a presenter host (`FightLogic.streams`), one worker plays the fight ahead on a private copy
(`Ahead`: an in-memory session on the fight's state, copies of the dice's and the AI's generators, the repeat memory,
the recency, the stall clock and the draw), turn after turn as the screen plays them, and posts for each AI-played
turn the ranking suggest() gave and the inputs it was given (`Pick`). The screen takes a ranking only when its own
inputs for that turn are equal (`AutoPlay.stream_think()`), then resolves, saves and animates the turn as ever: a
wrong guess costs time, never a different fight. Nothing is saved or logged ahead.

`Stream` is the screen's side: the picks posted, the generation (a dropped stream's posts are ignored), the cancel
flag (`ai.suggest(cancel=)`), the tail a stream stopped at `STREAM_AHEAD` picks beyond the screen's turn (where the
next one goes on)
and the lock that keeps one stream at a time on the fight's `PotentialCache`. Free of `fights.web`
(`tests/test_layout.py`).
"""

from __future__ import annotations

import copy
import random
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fights.engine import ai as AI
from fights.engine import dice as D
from fights.engine import events as EV
from fights.engine import objectives as OB
from fights.engine import pickproc, playpool
from fights.engine import resolve as R
from fights.engine.session import Session
from fights.engine.steps import query as Q
from fights.present.fight.auto import RESTART, TAKE, WAIT, Inputs, pick_order, stop_reason
from fights.present.fight.text import is_self
from fights.present.map.draw import standing

if TYPE_CHECKING:
    from collections.abc import Callable

STREAM_AHEAD = 8  # picks the stream holds beyond the screen's turn, at most (a 4-on-4 round)
STREAM_WORKER = "stream"  # the stream's worker, as the context names it


@dataclass(frozen=True, eq=False)
class Computing:
    """The stream started on the pick of turn `turn` (fighter `actor`, `inputs`): a turn waiting for it may wait."""

    gen: int
    turn: int
    actor: str
    inputs: Inputs


@dataclass(frozen=True, eq=False)
class Pick:
    """One AI-played turn's entry: suggest()'s ranking (or its error) and the inputs it was computed from.

    `ground` is the stream's ground then: a ranking's object is found there by identity and taken from the screen's
    ground at the same index (Stream.relink()).
    """

    gen: int
    turn: int
    actor: str
    inputs: Inputs
    ranked: list[dict] | Exception
    ground: tuple


@dataclass(frozen=True, eq=False)
class Tail:
    """A stream's end: where it stopped, when it can go on from there (`ahead`; None: a real stop), and why."""

    gen: int
    ahead: Ahead | None
    error: Exception | None = None


def copied_dice(dice: object) -> D.Dice | None:
    """Dice drawing what `dice` will draw (a copy of its generator's state), None when they aren't plain dice."""
    if type(dice) is not D.Dice or not isinstance(dice.source, random.Random):
        return None
    rng = random.Random()
    rng.setstate(dice.source.getstate())
    return D.Dice(rng)


class Ahead:
    """The fight as the stream plays it ahead: the screen's turn flow (FightLogic) on private copies, no drawing.

    It has what Inputs reads (`session`, `actor`, `chars`, `order`, `env`, `sides`, `lethal`, `grid`, `stall`,
    `memory`, `attitudes`, `goals`). `begin()` is begin_turn() up to the AI's pick, `play()` an AI turn from
    do_action() to after_turn(); both say False where the screen must act itself (the stops of the stream).
    """

    session: Session

    @classmethod
    def of(cls, f: object) -> Ahead:
        """A copy of fight `f` (FightLogic) at the start of the turn now, taken on the screen's thread."""
        a = cls()
        a.session = Session(f.session.state, None)
        a.dice = copied_dice(f.dice)
        a.ai_rng = random.Random()
        a.ai_rng.setstate(f.ai_rng.getstate())
        a.memory = AI.Repeats()
        a.memory.history = dict(f.memory.history)
        a.recent = AI.Recent(f.recent)
        a.stall = copy.copy(f.stall)
        a.varied = f.varied
        a.turn, a.turn_no, a.round_due, a.order = f.turn, f.turn_no, f.round_due, list(f.order)
        a.init_keys = dict(f.init_keys)
        a.sc = copy.deepcopy(f.sc)
        a.objectives = copy.deepcopy(f.objectives)
        a.waves = copy.deepcopy(f.waves)
        a.auto, a.auto_streak, a.lone_run = set(f.auto), f.auto_streak, f.lone_run
        a.env, a.lethal, a.attitudes = set(f.env), dict(f.lethal), dict(f.attitudes)
        a.goals = {i: list(z) for i, z in f.goals.items()}
        a.variety, a.grid = f.variety, f.grid
        return a

    @classmethod
    def going_on(cls, prev: Ahead) -> Ahead:
        """Where `prev` (an ended stream's) stopped, on a fresh in-memory session (its log of entries left behind)."""
        a = copy.copy(prev)
        a.session = Session(prev.session.state, None)
        return a

    # ------------------------------------------------------------------ what the screen's helpers read
    @property
    def chars(self) -> list:
        """The fighters present, as live views of the stream's session."""
        return self.session.chars

    @property
    def sides(self) -> dict:
        """The fight's side overrides (the state's)."""
        return self.session.state.sides

    def by_id(self, fid: str) -> dict:
        """The fighter with id `fid`."""
        return next(c for c in self.chars if R.fid(c) == fid)

    @property
    def actor(self) -> dict:
        """The fighter whose turn it is."""
        return self.by_id(self.order[self.turn])

    def alive_chars(self) -> list[dict]:
        """Everyone not dead and not fixed (FightLogic.alive_chars())."""
        return [c for c in self.chars if not R.dead(c) and not R.fixed(c)]

    def too_few(self) -> bool:
        """Too few left for the fight to go on (FightLogic.too_few())."""
        n = len(self.alive_chars())
        course = any(o.get("type") == "finish" for o in self.objectives or ())
        return n == 0 or (n == 1 and not course)

    def nobody_left_to_act(self) -> bool:
        """Nobody can act now and nobody will wake up (FightLogic.nobody_left_to_act())."""
        return not any(R.st(c)["hp"] > 0 for c in self.chars if not R.fixed(c))

    def advance_turn(self) -> None:
        """The next fighter in the order; a wrap starts a new round at the next begin() (FightLogic.advance_turn())."""
        self.turn = (self.turn + 1) % len(self.order)
        if self.turn == 0:
            self.round_due = True

    def stall_view(self, actor: dict | None = None) -> dict:
        """The scene as the stall clock compares it (AutoPlay.stall_view())."""
        with AI.attitudes_in(self.attitudes):
            return AI.Stall.view(self.chars, self.grid, self.sides, self.lethal, actor=actor)

    def scenario_due(self, ended_turn: dict | None = None, *, round_started: bool = False) -> bool:
        """The screen's scenario_tick() would do something here: a wave come in, or an objective met."""
        if self.objectives is None:
            return False
        waves = OB.due_waves(
            self.waves,
            self.chars,
            self.sides,
            self.sc,
            ended_turn=ended_turn,
            round_started=round_started,
            grid=self.grid,
        )
        if waves:
            return True
        if self.sc.done:
            return False
        return (
            OB.check_outcome(
                self.objectives, self.chars, self.grid, self.sides, self.sc, ended_turn=ended_turn, turn=self.turn_no
            )
            is not None
        )

    def start_round(self) -> bool:
        """A new round (FightLogic.start_round()); True when the screen must take over (a wave, an objective)."""
        self.round_due = False
        self.sc.round += 1
        if self.scenario_due(round_started=True):
            return True
        self.sync()  # its save_settings()
        return False

    def sync(self, *, begin: bool = False) -> None:
        """The turn bookkeeping into the state, as Undo.sync_turns() writes it (a mark is stamped with its turn)."""
        self.session.turn(
            order=self.order,
            keys={i: self.init_keys[i] for i in self.order if i in self.init_keys},
            at=self.turn,
            no=self.turn_no,
            due=self.round_due,
            scenario=self.sc.to_json(),
            begin=begin,
        )

    # ------------------------------------------------------------------ the turn flow
    def begin(self) -> bool:
        """The next turn begun as begin_turn() begins it (the skipped turns played); False: the screen's to do."""
        if self.objectives is not None and self.sc.outcome and not self.sc.done:
            return False
        if self.round_due and self.start_round():
            return False
        if self.too_few() or self.nobody_left_to_act():
            return False
        while (
            not standing(self.actor)
            or R.compel_stuck(self.actor, self.env, self.chars)
            or R.fixed_idle(self.actor, self.env, self.chars, self.grid, self.sides)
        ):
            c = self.actor
            if not R.dead(c):  # FightLogic._skip_turn()
                before = self.stall_view(c)
                self.session.upkeep(c, self.dice)
                self.session.cleanup()
                self.turn_no += 1
                self.stall.note(before, self.stall_view(), len(self.order))
                if self.scenario_due(ended_turn=c) or self.too_few():
                    return False
            self.advance_turn()
            if self.round_due and self.start_round():
                return False
        self.turn_no += 1
        self.sync(begin=True)
        return True

    def can_auto(self) -> bool:
        """The turn is the AI's and auto-play would go on (AutoPlay.start_auto()'s checks)."""
        if R.fid(self.actor) not in self.auto:
            return False
        if self.lone_run or self.sc.aftermath is not None:
            return True
        return stop_reason(self.chars, self.auto, self.sides, self.auto_streak, len(self.order)) is None

    def play(self, ranked: list[dict]) -> bool:
        """The AI turn of `ranked` played as the screen plays it (the pick, the act, after_turn()); False: stop."""
        actor = self.actor
        fid = R.fid(actor)
        fp = self.memory.fingerprint(actor, self.chars, self.sides, self.grid)
        ranked, self.varied = pick_order(
            ranked,
            actor=actor,
            fingerprint=fp,
            memory=self.memory,
            recent=self.recent,
            varied=self.varied,
            rng=self.ai_rng,
            variety=self.variety,
            turn_no=self.turn_no,
        )
        if not ranked:
            return False  # no legal move (auto-play pauses), or a fixture's turn passing
        best = ranked[0]
        command = self.command_of(best, actor)
        if command is None or R.why_not(self.session.state, command) is not None:
            return False
        before = self.stall_view(actor)
        ev = self.session.act(command, self.dice)
        self.memory.record(fid, best["action"]["id"], fp)
        self.auto_streak += 1
        self.stall.note(before, self.stall_view(), len(self.order))
        if ev.action:
            self.recent.note(fid, ev.action)
        if ev.has(EV.Fled):
            return False
        if self.objectives is not None and OB.finishing(self.objectives, actor, self.sides, self.sc, self.grid):
            return False
        if self.scenario_due(ended_turn=actor) or self.too_few():
            return False
        self.advance_turn()
        return True

    def command_of(self, best: dict, actor: dict) -> R.Command | None:
        """The command the screen plays for pick `best` (AutoPlay.select_pick() then do_action()), None: unsure.

        What the screen takes from its panes' own choices (a loot's content, a container, an item or a compel
        target the pick doesn't name) is not guessed: the stream stops there.
        """
        a = next((x for x in R.all_actions(actor) if x["id"] == best["action"]["id"]), None)
        if a is None or Q.takes_content(a) or Q.on_container(a):
            return None
        target = None
        if not is_self(a) and not Q.area(a) and best["target"] is not None:
            target = self.by_id(R.fid(best["target"]))
        obj = item = None
        if Q.takes_item(a):
            if best["object"] is not None:
                item = R.item_slot(actor, best["action"], best["object"])
            if item is None and R.item_entries(actor, a):
                return None
        elif Q.picks_up(a):
            obj = next((o for o in self.session.state.ground if o is best["object"]), None)
            if obj is None:
                return None
        ct = None
        spec = Q.compel(a)
        if spec and spec["target"] == "choose":
            if best["compel_target"] is None:
                return None
            ct = next(
                (
                    c
                    for c in self.chars
                    if R.fid(c) == R.fid(best["compel_target"]) and c is not target and not R.dead(c)
                ),
                None,
            )
            if ct is None:
                return None
        dest = tuple(best["to"]) if best.get("to") else None
        to = None if dest is None or dest == R.position(actor) else dest
        then = tuple(best["then"]) if best.get("then") and Q.splits(a) else None
        cell = best.get("away") or best.get("land")
        cell = tuple(cell) if cell else None
        aim = tuple(best["aim"]) if best.get("aim") else None
        aims = None
        if Q.spread(a) and Q.aims(a) and aim is not None:
            aims = (aim, *[tuple(c) for c in (best.get("aims") or ())[1:]][: Q.hits(a) - 1])
        return R.Command(
            actor=actor,
            action=a,
            target=target,
            object=obj,
            compel_target=ct,
            to=to,
            then=then,
            away=cell if Q.slipping(a) else None,
            land=cell if Q.landing(a) else None,
            item=item,
            aim=aim if Q.aims(a) else None,
            content=None,
            targets=self.targets_of(best, actor, a, target, to),
            aims=aims,
        )

    def targets_of(self, best: dict, actor: dict, a: dict, target: dict | None, to: tuple | None) -> tuple | None:
        """Each blow's target of a `spread` action (TurnPanel.chosen_targets()), None for any other action."""
        n = 0 if not Q.spread(a) or Q.area(a) or is_self(a) else Q.hits(a) - 1
        if not n or target is None:
            return None
        hits = {k: R.fid(t) for k, t in enumerate((best.get("targets") or ())[1:], 2)}
        state = self.session.state
        ids = {R.fid(target)} | {
            R.fid(c)
            for c in self.chars
            if c is not actor
            and c is not target
            and not R.dead(c)
            and R.why_not(state, R.Command(actor=actor, action=a, target=c, to=to)) is None
        }
        rows = [hits.get(k) for k in range(2, n + 2)]
        return (R.fid(target), *(r if r in ids else R.fid(target) for r in rows))


def play_ahead(  # noqa: PLR0911  one return per stop of the stream
    ahead: Ahead,
    *,
    gen: int,
    fresh: bool,
    limit: int,
    now: Callable[[], int],
    held: list[int],
    inputs: Inputs | None,
    cache: AI.PotentialCache,
    cancel: threading.Event,
    lock: threading.RLock,
    post: Callable[[object], None],
    stopped: Callable[[], bool],
) -> Tail:
    """The stream's worker: the turns ahead played on `ahead`, a Pick posted for each AI-played turn.

    `fresh`: `ahead` is at the start of the turn now, whose pick (for `inputs`, the screen's) comes first. It stops
    when it holds `limit` picks beyond the screen's turn (`now()`, read as it goes: a screen close behind never stops
    it); `held` are the turns of the picks held already (a stream going on from a tail). A stream that went on from a
    tail (not `fresh`) begins the next turn first. Returns the Tail: `ahead` when it stopped at the limit (it can go
    on), None at any other stop.
    """
    with lock:  # one stream at a time on the fight's PotentialCache: a dropped one ends first
        posted = list(held)
        first = fresh
        try:
            while True:
                if cancel.is_set() or stopped():
                    return Tail(gen, None)
                if not first:
                    screen = now()
                    if sum(1 for t in posted if t > screen) >= limit:
                        return Tail(gen, ahead)
                    if not ahead.begin() or not ahead.can_auto():
                        return Tail(gen, None)
                    inputs = Inputs(ahead)
                first = False
                turn, fid, ground = ahead.turn_no, inputs.actor, tuple(ahead.session.state.ground)
                post(Computing(gen, turn, fid, inputs))
                try:
                    scene = R.copy_fighters(ahead.chars, private=False)
                    ranked = inputs.suggest(
                        scene, cache=cache, picker=pickproc.shared(), pool=playpool.shared, cancel=cancel
                    )
                except AI.Cancelled:
                    return Tail(gen, None)
                except Exception as e:  # noqa: BLE001  the AI's failure is the turn's, as a worker's would be
                    post(Pick(gen, turn, fid, inputs, e, ground))
                    return Tail(gen, None)
                post(Pick(gen, turn, fid, inputs, [dict(r) for r in ranked], ground))
                posted.append(turn)
                if not ahead.play(ranked):
                    return Tail(gen, None)
        except AI.Cancelled:
            return Tail(gen, None)
        except Exception as e:  # noqa: BLE001  a turn played ahead that broke: the stream stops, the screen plays on
            return Tail(gen, None, e)


class Stream:
    """The screen's side of the AI turn stream: the picks posted, the worker's generation, its flag and its tail.

    `wait` is the turn waiting for the stream's pick ((turn, actor, Inputs); None: none). `version` is the fight's
    `ai_version` the stream started from (a change of an AI setting drops it).
    """

    def __init__(self) -> None:
        """No stream yet."""
        self.gen = 0
        self.cancel: threading.Event | None = None
        self.picks: dict[int, Pick] = {}
        self.computing: Computing | None = None
        self.last = -1  # the latest turn the running stream posted about (or the one before it started)
        self.running = False
        self.origin: int | None = None  # the turn the running stream started from (None: it went on from a tail)
        self.error: Exception | None = None  # what broke the last stream that ended (its Tail's error)
        self.tail: Ahead | None = None
        self.version = 0
        self.wait: tuple | None = None
        self.lock = threading.RLock()

    @staticmethod
    def can_start(f: object) -> bool:
        """A stream can play fight `f` ahead: its dice are plain dice on a generator (a test's scripted ones aren't)."""
        return type(f.dice) is D.Dice and isinstance(f.dice.source, random.Random)

    def drop(self) -> None:
        """Forget everything: the worker cancelled (its posts and result ignored from now), the picks, the tail."""
        if self.cancel is not None:
            self.cancel.set()
        self.gen += 1
        self.picks.clear()
        self.computing, self.tail, self.wait = None, None, None
        self.running, self.origin, self.error = False, None, None

    def start(self, f: object, inputs: Inputs, *, post: Callable, done: Callable) -> None:
        """Drop the stream and start it again from the turn now of fight `f` (`inputs`: the turn's)."""
        self.drop()
        self.version = f.ai_version
        self._run(f, Ahead.of(f), fresh=True, held=[], inputs=inputs, last=f.turn_no - 1, post=post, done=done)

    def top_up(self, f: object, *, post: Callable, done: Callable) -> None:
        """Go on from the tail (where the last stream stopped at its limit), back to STREAM_AHEAD picks beyond now."""
        if self.running or self.tail is None or self.version != f.ai_version:
            return
        held = sorted(t for t in self.picks if t > f.turn_no)
        if len(held) >= STREAM_AHEAD:
            return
        tail, self.tail = self.tail, None
        self._run(f, Ahead.going_on(tail), fresh=False, held=held, inputs=None, last=tail.turn_no, post=post, done=done)

    def _run(
        self,
        f: object,
        ahead: Ahead,
        *,
        fresh: bool,
        held: list[int],
        inputs: Inputs | None,
        last: int,
        post: Callable,
        done: Callable,
    ) -> None:
        """A worker on `ahead` (play_ahead()), its posts to `post` and its tail to `done` on the screen's thread."""
        if self.cancel is not None:
            self.cancel.set()
        self.gen += 1
        gen, cancel = self.gen, threading.Event()
        self.cancel = cancel
        self.running, self.computing, self.last, self.error = True, None, last, None
        self.origin = last + 1 if fresh else None
        cache, lock = f.potentials, self.lock

        def now() -> int:  # the screen's turn, read from the worker's thread (an int: no lock needed)
            return f.turn_no

        def job(send: Callable[[object], None], stopped: Callable[[], bool]) -> Tail:
            return play_ahead(
                ahead,
                gen=gen,
                fresh=fresh,
                limit=STREAM_AHEAD,
                now=now,
                held=held,
                inputs=inputs,
                cache=cache,
                cancel=cancel,
                lock=lock,
                post=send,
                stopped=stopped,
            )

        f.in_stream(job, post, done)

    def posted(self, value: object) -> bool:
        """A post of the worker recorded; False for a dropped stream's (ignored)."""
        if getattr(value, "gen", None) != self.gen:
            return False
        if isinstance(value, Computing):
            self.computing = value
        elif isinstance(value, Pick):
            self.picks[value.turn] = value
            self.computing = None
        self.last = max(self.last, value.turn)
        return True

    def ended(self, result: object) -> bool:
        """The worker's end recorded (its tail kept when it can go on); False for a dropped stream's."""
        if not isinstance(result, Tail) or result.gen != self.gen:
            return False
        self.running = False
        self.computing = None
        self.tail, self.error = result.ahead, result.error
        return True

    def verdict(self, turn: int, fid: str, inputs: Inputs) -> str:
        """For turn `turn` of fighter `fid` with `inputs`: TAKE its pick, WAIT for it, or RESTART the stream."""
        p = self.picks.get(turn)
        if p is not None:
            return TAKE if p.actor == fid and p.inputs == inputs else RESTART
        if not self.running:
            return RESTART
        c = self.computing
        if c is not None and c.turn == turn:
            return WAIT if c.actor == fid and c.inputs == inputs else RESTART
        return RESTART if self.last >= turn else WAIT

    def pick_for(self, turn: int) -> Pick:
        """The pick of turn `turn` (verdict() said TAKE); the picks of earlier turns are forgotten."""
        for t in [t for t in self.picks if t < turn]:
            del self.picks[t]
        return self.picks[turn]

    def beyond(self, turn: int) -> int:
        """How many picks the stream holds for turns after `turn`."""
        return sum(1 for t in self.picks if t > turn)

    @staticmethod
    def relink(pick: Pick, ground: tuple) -> list[dict] | Exception:
        """The pick's ranking for the screen: each entry copied, an object of the stream's ground the screen's own.

        The scenes are equal (the inputs are), so the object at the same index of `ground` is the same object.
        """
        if isinstance(pick.ranked, Exception):
            return pick.ranked
        out = []
        for r in pick.ranked:
            e = dict(r)
            o = e.get("object")
            if o is not None:
                i = next((k for k, g in enumerate(pick.ground) if g is o), None)
                if i is not None and i < len(ground):
                    e["object"] = ground[i]
            out.append(e)
        return out
