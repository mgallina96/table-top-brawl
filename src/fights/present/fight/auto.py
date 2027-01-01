"""The fight screen's auto-play: the AI's pick for a fighter it plays, and the turns it plays itself.

AutoPlay picks an AI-played fighter's move in a worker thread (think(), thought()), or takes it from the AI turn
stream (stream_think(), `fights.present.fight.stream`) in a presenter host, shows it, plays it after the delay
(auto_fire(), play_auto()) and pauses when it should (auto_stop_reason(), pause_auto()); it puts a suggest() ranking
through this fight's anti-loop penalty, recency and varied draw (pick_order(), which the stream shares) and keeps the
stall clock. A plain controller, not a widget: its state (the timer, the pick, the streak) is the fight's, its worker
and timer the fight's (`in_worker()`, `in_stream()`, `later()`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.engine import ai as AI
from fights.engine import pickproc, playpool
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.present.fight.text import SELF
from fights.present.map.draw import standing

if TYPE_CHECKING:
    import random
    import threading
    from collections.abc import Callable

    from fights.engine.pickproc import PickProcess
    from fights.engine.playpool import PlayoutPool
    from fights.engine.state import FightState
    from fights.present.fight.owner import Fight


DELAYS = (0, 0.2, 0.4, 0.8, 1.5, 3, 6)  # the ladder + and - step through

MIN_DELAY = 0.01  # a delay of 0 is scheduled with this (the TUI's timers divided by the interval)

REPEAT_STEP = AI.REPEAT_STEP  # AI suggestion: score lost by a move already played n times in this situation

AI_WORKER, AUTO_TIMER = "ai", "auto"  # the AI pick's worker and the delay's timer, as the context names them

AUTO_ROUNDS = (
    30  # rounds (a pass through the turn order) of auto turns with no user turn in between before auto-play pauses
)

# what the stream offers a turn waiting for its pick (Stream.verdict()): it has it, it is on its way, start again
TAKE, WAIT, RESTART = "take", "wait", "restart"


def same_scene(a: FightState, b: FightState) -> bool:
    """Two states give suggest() the same scene: fighters (in join order), ground, grapples, traps, sides, tags, marks.

    The turn bookkeeping (`turns`) and the scenario's progress are left out: the AI reads neither.
    """
    return a is b or (
        a.defs is b.defs
        and tuple(a.fighters) == tuple(b.fighters)
        and a.fighters == b.fighters
        and a.present == b.present
        and a.ground == b.ground
        and a.grapples == b.grapples
        and a.traps == b.traps
        and a.sides == b.sides
        and a.env == b.env
        and a.hide_unrevealed == b.hide_unrevealed
        and a.marks == b.marks
    )


class Inputs:
    """Everything suggest() is given for one turn, as values: two are equal when the ranking would be (ai-turn-stream).

    The scene is the fight's state (same_scene()); the repeat penalty is the actor's counts in the situation
    (`fingerprint`, `played`); `grid` is compared by identity, the rest by value. `of()` builds them from a fight
    (the screen's FightLogic, or the stream's copy of it), `suggest()` runs suggest() on them.
    """

    __slots__ = (
        "actor",
        "attitudes",
        "env",
        "fingerprint",
        "goals",
        "grid",
        "lethal",
        "order",
        "played",
        "sides",
        "stall",
        "state",
    )

    def __init__(self, owner: object) -> None:
        """The inputs of the turn of `owner` (a fight: its session, actor, chars, settings, memory and stall clock)."""
        f = owner
        actor = f.actor if f.order and f.chars and f.actor in f.chars else None
        self.actor = R.fid(f.actor)
        self.state = f.session.state
        self.env = frozenset(f.env)
        self.sides = dict(f.sides)
        self.lethal = dict(f.lethal)
        self.grid = f.grid
        self.order = tuple(f.order)
        self.stall = f.stall.quiet
        self.fingerprint = f.memory.fingerprint(actor, f.chars, f.sides, f.grid)
        self.played = tuple(
            sorted((k[1], n) for k, n in f.memory.history.items() if k[0] == self.actor and k[2] == self.fingerprint)
        )
        self.attitudes = dict(f.attitudes)
        self.goals = {i: list(z) for i, z in f.goals.items()}

    def __eq__(self, other: object) -> bool:
        """The same inputs: suggest() would give the same ranking."""
        if not isinstance(other, Inputs):
            return NotImplemented
        return (
            self.actor == other.actor
            and self.grid is other.grid
            and self.stall == other.stall
            and self.order == other.order
            and self.env == other.env
            and self.sides == other.sides
            and self.lethal == other.lethal
            and self.attitudes == other.attitudes
            and self.goals == other.goals
            and self.played == other.played
            and self.fingerprint == other.fingerprint
            and same_scene(self.state, other.state)
        )

    __hash__ = None  # type: ignore[assignment]  compared, never a key

    def repeats(self) -> Callable[[dict], float]:
        """The repeat penalty of these inputs (ai.Repeats.penalty() on the counts they hold)."""
        return AI.Repeats.counted(self.actor, self.fingerprint, self.played)

    def arguments(self) -> dict:
        """suggest()'s arguments from these inputs, as values (all but the actor, the scene and the repeat penalty)."""
        return {
            "env": set(self.env),
            "sides": dict(self.sides),
            "lethal": dict(self.lethal),
            "grid": self.grid,
            "budget": AI.FIGHT,
            "order": list(self.order),
            "stall": self.stall,
            "attitudes": dict(self.attitudes),
            "goals": dict(self.goals),
        }

    def suggest(
        self,
        scene: list[dict],
        *,
        cache: AI.PotentialCache | None,
        picker: PickProcess | None = None,
        pool: Callable[[], PlayoutPool | None] | None = None,
        cancel: threading.Event | None = None,
    ) -> list[dict]:
        """The AI's ranking for these inputs on `scene` (copies of the fighters: R.copy_fighters(private=False)).

        With `picker` (the pick process: pickproc.shared() or ready()) it is computed there and this thread only
        waits; without one, or when it can't, here, with the playout pool `pool()` gives (playpool.shared() or
        ready(); asked only then, so the screen's process starts no pool while the pick process works).
        """
        args = self.arguments()
        if picker is not None:
            ranked = picker.suggest(
                self.actor, scene, args, (self.played, self.fingerprint), cache=cache, cancel=cancel
            )
            if ranked is not None:
                return ranked
        actor = next(c for c in scene if R.fid(c) == self.actor)
        return AI.suggest(
            actor,
            scene,
            **args,
            repeats=self.repeats(),
            cache=cache,
            pool=pool() if pool is not None else None,
            cancel=cancel,
        )


def stop_reason(chars: list[dict], auto: set[str], sides: dict, streak: int, order_len: int) -> str | None:
    """Why auto-play pauses before an auto turn (None: it goes on): AutoPlay.auto_stop_reason(), the stream's too."""
    able = [c for c in chars if standing(c)]
    if all(R.fid(c) in auto for c in able) and all(AI.allied(a, b, sides) for a in able for b in able):
        return "nobody left to fight (only AI-played allies can act)"
    if streak >= AUTO_ROUNDS * max(1, order_len):
        return f"{AUTO_ROUNDS} rounds of AI turns in a row (p resumes, . plays one more)"
    return None


def move_key(r: dict) -> tuple:
    """What identifies a suggested move across two suggest() calls of the same turn."""

    def ref(c: dict | None) -> str | None:
        return R.fid(c) if c is not None else None

    obj = r.get("object")
    return (
        r["action"]["id"],
        ref(r.get("target")),
        ref(r.get("compel_target")),
        obj.get("name") if obj is not None else None,
        *(tuple(r[k]) if r.get(k) else None for k in ("to", "away", "land", "then", "aim")),
        tuple(R.fid(t) for t in r["targets"]) if r.get("targets") else None,
        tuple(map(tuple, r["aims"])) if r.get("aims") else None,
    )


def pick_order(
    ranked: list[dict],
    *,
    actor: dict,
    fingerprint: tuple,
    memory: AI.Repeats,
    recent: AI.Recent,
    varied: tuple | None,
    rng: random.Random,
    variety: bool,
    turn_no: int,
) -> tuple[list[dict], tuple | None]:
    """A suggest() ranking through the pick: the repeat penalty, then recency and the varied pick first.

    (the ranking with the pick first, [] when there is no legal move; the turn's draw, `varied` as it is now).
    The screen (AutoPlay.take_pick()) and the AI turn stream both pick through this, each with its own state.
    The draw is made once per turn: asking again in the same turn with the same ranking gives the same move.
    """
    if any(r.get("simulated") for r in ranked):
        ranked = memory.rank(ranked, R.fid(actor), fingerprint)
    if not ranked:
        return ranked, varied
    return varied_order(ranked, actor=actor, recent=recent, varied=varied, rng=rng, variety=variety, turn_no=turn_no)


def varied_order(
    ranked: list[dict],
    *,
    actor: dict,
    recent: AI.Recent,
    varied: tuple | None,
    rng: random.Random,
    variety: bool,
    turn_no: int,
) -> tuple[list[dict], tuple | None]:
    """pick_order()'s second half: the ranking (after the repeat penalty) with recency and the varied pick first.

    Recency is ai.rank_recent(), the pick ai.pick_varied() drawn from `rng`; (the ranking, the turn's draw).
    Without `variety` the ranking is left as it is.
    """
    if not variety:
        return ranked, varied
    name = R.fid(actor)
    forced = bool((R.compulsion(actor) or {}).get("target"))
    if not forced:
        ranked = AI.rank_recent(ranked, recent, name)
    for r in ranked:
        r.pop("close_calls", None)
    # the same turn and the same ranking (suggest() is deterministic): the same draw; a changed scene draws anew
    turn = (turn_no, name, tuple((move_key(r), round(r.get("varied", r["score"]), 6)) for r in ranked))
    pick, n = None, 1
    if varied and varied[0] == turn:
        pick = next((r for r in ranked if move_key(r) == varied[1]), None)
        n = varied[2]
    if pick is None:
        pick, n = AI.pick_varied(ranked, rng, recent, name, forced=forced)
        varied = (turn, move_key(pick), n)
    pick["close_calls"] = n
    return [pick] + [r for r in ranked if r is not pick], varied


class AutoPlay:
    """Auto-play: the AI's pick (a worker's, or the AI turn stream's), shown, then played after the delay."""

    def __init__(self, fight: Fight) -> None:
        """Set up auto-play for `fight` (the app holds the AI-played fighters, the delay and the pending turn)."""
        self.fight = fight

    def take_pick(self, ranked: list[dict], *, quiet: bool = False) -> dict | None:
        """Put a suggest() ranking through the pick (pick_order()) and select its best move in the panes.

        None: no legal move.
        """
        f = self.fight
        ranked, f.varied = pick_order(
            ranked,
            actor=f.actor,
            fingerprint=self.fingerprint(),
            memory=f.memory,
            recent=f.recent,
            varied=f.varied,
            rng=f.ai_rng,
            variety=f.variety,
            turn_no=f.turn_no,
        )
        if not ranked:
            if not quiet:
                f.notify("The AI sees no legal move", severity="warning")
            return None
        best = ranked[0]
        f.ai_note = {"turn": f.turn_no, "actor": R.fid(f.actor), "lines": [self.explain_pick(r) for r in ranked[:4]]}
        self.select_pick(best)
        if (act := f.part("act")) is not None:
            act.focus()
        if not quiet:
            f.notify(f"AI: {self.explain_pick(best, top=2)}", timeout=6)
        return best

    def inputs(self) -> Inputs:
        """What suggest() is given for the turn now (Inputs: compared with the stream's)."""
        return Inputs(self.fight)

    def fingerprint(self) -> tuple:
        """The situation, for the AI's loop check (ai.Repeats.fingerprint): the actor's neighbourhood."""
        actor = (
            self.fight.actor if self.fight.order and self.fight.chars and self.fight.actor in self.fight.chars else None
        )
        return self.fight.memory.fingerprint(actor, self.fight.chars, self.fight.sides, self.fight.grid)

    def stall_view(self, actor: dict | None = None) -> dict:
        """The scene as the stall clock compares it (ai.Stall.view()), before or after `actor`'s turn."""
        with AI.attitudes_in(self.fight.attitudes):
            return AI.Stall.view(self.fight.chars, self.fight.grid, self.fight.sides, self.fight.lethal, actor=actor)

    def repeat_penalty(self) -> Callable[[dict], float]:
        """This fight's repeat penalty of a suggest() entry for the actor now (ai.Repeats.penalty())."""
        return self.fight.memory.penalty(R.fid(self.fight.actor), self.fingerprint())

    def note_stall(self, before: dict) -> None:
        """Count the turn just over on the stall clock (played or skipped).

        Count the turn just over on the stall clock (played or skipped); once the pressure starts, and every
        time it grows by a step, say so in the log, unless there is nobody to fight (a runner alone on a course).
        """
        was = self.fight.stall.quiet
        self.fight.stall.note(before, self.stall_view(), len(self.fight.order))
        if self.fight.stall.quiet > was and self.fight.stall.quiet >= AI.QUIET_ROUNDS and self.foes_left():
            self.fight.log_line(
                f"The fight has stalled ({self.fight.stall.quiet} rounds): idle moves cost more", "magenta"
            )
            if was < AI.QUIET_ROUNDS:  # a toast when it starts; the log says every further quiet round
                self.fight.notify(
                    f"The fight has stalled ({self.fight.stall.quiet} rounds): idle moves cost more", severity="warning"
                )

    def foes_left(self) -> bool:
        """Someone in the fight, a fixture aside, still has a live foe who isn't a fixture."""
        f = self.fight
        people = [c for c in f.chars if not R.fixed(c)]
        with AI.attitudes_in(f.attitudes):
            return any(AI.live_foes(c, people, f.sides, f.lethal) for c in people)

    def repeats(self, fid: str, action_id: str, fp: tuple) -> int:
        """How many times fighter `fid` played `action_id` in the situation `fp`."""
        return self.fight.memory.count(fid, action_id, fp)

    def rank_with_repeats(self, ranked: list[dict]) -> list[dict]:
        """suggest()'s ranking with the anti-loop penalty of this fight (ai.Repeats.rank)."""
        if not any(r.get("simulated") for r in ranked):
            return ranked
        return self.fight.memory.rank(ranked, R.fid(self.fight.actor), self.fingerprint())

    def explain_pick(self, r: dict, top: int = 4) -> str:
        """An AI pick in words for the log, with its repeat penalty and close calls."""
        line = AI.explain(r, top=top)
        if r.get("repeat"):
            line += f" [repeat -{r['repeat']:.1f}: played {r['played']}x in this situation]"
        if (r.get("close_calls") or 0) > 1:
            line += f" [picked among {r['close_calls']} close calls]"
        return line

    move_key = staticmethod(move_key)

    def vary_pick(self, ranked: list[dict]) -> list[dict]:
        """The ranking (after the repeat penalty) with recency and the varied pick first (varied_order()).

        The draw is made once per turn: asking again in the same turn (`i` twice, `i` then the auto turn) gives the
        same move.
        """
        f = self.fight
        ranked, f.varied = varied_order(
            ranked, actor=f.actor, recent=f.recent, varied=f.varied, rng=f.ai_rng, variety=f.variety, turn_no=f.turn_no
        )
        return ranked

    def select_pick(self, best: dict) -> None:
        """Select a suggest() pick in the panes.

        Destination, target, action, the object to pick up, the compel target.
        """
        self.fight.target_id = R.fid(best["target"]) if best["target"] is not None else SELF
        self.fight.action_id = best["action"]["id"]
        self.fight.dest = tuple(best["to"]) if best.get("to") else None
        cell = best.get("away") or best.get("land")
        self.fight.away = tuple(cell) if cell else None
        self.fight.away_mode = False
        self.fight.then = tuple(best["then"]) if best.get("then") else None
        self.fight.then_mode = False
        self.fight.aim = tuple(best["aim"]) if best.get("aim") else None
        self.fight.shells = [tuple(c) for c in (best.get("aims") or ())[1:]]  # a spread area's later shells
        self.fight.hit_ids = {k: R.fid(t) for k, t in enumerate((best.get("targets") or ())[1:], 2)}
        self.fight.spot = None  # the AI never says where: the narrator chooses
        self.fight.last_action[R.fid(self.fight.actor)] = self.fight.action_id
        if best["compel_target"] is not None:
            self.fight.compel_id = R.fid(best["compel_target"])
        self.fight.actions.rebuild_targets()
        self.fight.actions.rebuild_actions()
        if best["object"] is not None and Q.takes_item(best["action"]):  # a draw, a use from the pack: that item
            idx = R.item_slot(self.fight.actor, best["action"], best["object"])
            if idx is not None:
                sel = self.fight.part("pool")
                sel.set_items(sel.items, f"i{idx}")
        elif best["object"] is not None:  # pick-ups: the object it had in mind
            idx = next((i for i, o in enumerate(self.fight.session.state.ground) if o is best["object"]), None)
            if idx is not None:
                sel = self.fight.part("pool")
                sel.set_items(sel.items, f"p{idx}")

    def auto_stop_reason(self) -> str | None:
        """Why auto-play should pause before this auto turn (None = go on)."""
        f = self.fight
        if f.lone_run or f.sc.aftermath is not None:  # nobody to fight, and it ends by itself all the same
            return None
        return stop_reason(f.chars, f.auto, f.sides, f.auto_streak, len(f.order))

    def pause_auto(self, why: str) -> None:
        """Pause auto-play, saying `why` in the log and a toast (the AI turn stream is dropped)."""
        self.fight.auto_paused = True
        self.cancel_auto()
        self.drop_stream()
        if self.fight.panes_up() and not self.fight.thinking:
            self.fight.actions.rebuild_actions()  # an AI turn that won't play: its selection shown again
        self.fight.log_line(f"Auto-play paused: {why}", "bold magenta")
        self.fight.notify(f"Auto-play paused: {why}", severity="warning")

    def cancel_auto(self) -> None:
        """Stop the timer of a scheduled auto turn."""
        if self.fight.auto_timer:
            self.fight.auto_timer[0].stop()
            self.fight.auto_timer = None

    def hold(self) -> None:
        """The current turn's pick is missing: Act and Dry run off, the panes say the AI is choosing (`thinking`)."""
        self.fight.thinking = True
        self.fight.actions.set_acting(on=False)
        if self.fight.ai_choosing():  # the panes show no selection until the pick lands
            self.fight.actions.show_ai_choosing()

    def think(self, then: str = "schedule") -> None:
        """Compute the AI's pick for the auto actor off the screen's thread.

        Compute the AI's pick for the auto actor in a worker thread, so the screen stays alive (a big fight's
        suggestion takes a while). `then`: what to do when it lands, "schedule" (play after the delay) or "play"
        (now). Act and Dry run stay off meanwhile: the sheets and the ground are read by the thread. With the AI
        turn stream on (`streams`, a presenter host) the pick comes from the stream (stream_think()).
        """
        if self.fight.streams and self.fight.stream.can_start(self.fight):
            return self.stream_think(then)
        if self.fight.thinking:
            self.fight.think_again, self.fight.think_then = True, then
            return None
        self.fight.think_then = then
        self.hold()
        turn = self.fight.turn_no
        inputs = self.inputs()
        # the thread works on copies: the AI stands the actor on cells for a moment, and the map must not see it
        scene = R.copy_fighters(self.fight.chars, private=False)
        potentials = self.fight.potentials  # read and added to by one suggestion at a time (`thinking`)

        def job() -> list[dict] | Exception:
            try:
                # the worker thread may wait for the pick process (or, in-process, the playout pool) to start
                return inputs.suggest(scene, cache=potentials, picker=pickproc.shared(), pool=playpool.shared)
            except Exception as e:  # noqa: BLE001  a worker's safety net: reported on the main thread
                return e

        fid = inputs.actor
        self.fight.in_worker(AI_WORKER, job, lambda got: self.thought(fid, turn, got))  # type: ignore[arg-type]
        return None

    def thought(self, fid: str, turn: int, got: list[dict] | Exception) -> None:
        """The worker's result (for fighter `fid`), on the main thread.

        The worker's result, on the main thread: applied if it is still this turn's auto fighter's and auto-play
        isn't paused, dropped otherwise.
        """
        self.fight.thinking = False
        if not self.fight.panes_up():
            return None
        self.fight.actions.set_acting(on=not self.fight.over)
        then, again = self.fight.think_then, self.fight.think_again
        self.fight.think_again, self.fight.think_then = False, "schedule"
        if not self.current(fid, turn, then):
            self.fight.actions.rebuild_actions()  # no pick to show: the panes' own selection again
            if again:
                self.start_auto()
            return None
        return self._apply_thought(self.fight.actor["name"], turn, got, then)

    def current(self, fid: str, turn: int, then: str) -> bool:
        """A pick for `fid` in turn `turn` is still wanted: the fight goes on, that turn is up, the AI plays it."""
        f = self.fight
        return (
            not f.over
            and (then == "play" or not f.auto_paused)
            and turn == f.turn_no
            and R.fid(f.actor) == fid
            and fid in f.auto
        )

    def _apply_thought(self, name: str, turn: int, got: list[dict] | Exception, then: str) -> None:  # noqa: PLR0911  one return per fate of the pick
        """thought(): this turn's pick taken, checked, and played now (`then` "play") or after the delay."""
        f = self.fight
        if isinstance(got, Exception):
            # the error's kind too: a bare KeyError says only its key ("4513792576", an id)
            return self.pause_auto(f"the AI failed for {name}: {type(got).__name__}: {got}")
        best = self.take_pick(got, quiet=True)
        if best is None and R.fixed(f.actor):  # a fixture has no wait: its turn passes
            return f.pass_turn()
        if best is None:
            return self.pause_auto(f"the AI sees no legal move for {name}")
        f.log_line(f"   AI ({name}): {self.explain_pick(best)}", "dim")
        if reason := f.actions.check(best["action"], real=True):
            return self.pause_auto(f"{name}'s pick is blocked ({best['action']['name']}: {reason})")
        f.auto_best = (best, f.turn_no)
        if then == "play":
            self.cancel_auto()
            return self.play_auto(auto=False)
        delay = max(f.delay, MIN_DELAY)
        if f.streams:  # the delay counts from the turn's start (its timer, start_auto())
            if f.auto_timer and f.auto_timer[1] == turn:
                return None  # still running: it plays the turn when it ends
            if f.delay_over == turn:
                delay = MIN_DELAY  # over already: the turn plays as soon as the screen can
        f.auto_timer = (f.later(delay, AUTO_TIMER, lambda: self.auto_fire(turn)), turn)
        return None

    # ------------------------------------------------------------------ the AI turn stream (ai-turn-stream)
    def stream_think(self, then: str) -> None:
        """think() with the AI turn stream: its pick for this turn when it has one, else wait for it, else start it.

        The stream's pick is taken only when its inputs equal the turn's (Inputs); one being computed with equal
        inputs is waited for; anything else drops the stream and starts it again from this turn.
        """
        f, s = self.fight, self.fight.stream
        f.think_then = then
        inputs = self.inputs()
        turn, fid = f.turn_no, inputs.actor
        verdict = s.verdict(turn, fid, inputs) if s.version == f.ai_version else RESTART
        if verdict == TAKE:
            return self.stream_landed(s.pick_for(turn))
        if verdict == RESTART:
            s.start(f, inputs, post=self.stream_post, done=self.stream_done)
        s.wait = (turn, fid, inputs)
        self.hold()
        return None

    def stream_landed(self, pick: object) -> None:
        """The stream's pick for the turn now, on the main thread: the turn takes it as a worker's result."""
        f, s = self.fight, self.fight.stream
        f.thinking = False
        s.wait = None
        then = f.think_then
        f.think_then = "schedule"
        if not f.panes_up():
            return
        f.actions.set_acting(on=not f.over)
        got = s.relink(pick, f.session.state.ground)
        self._apply_thought(f.actor["name"], f.turn_no, got, then)
        self.top_up()

    def stream_post(self, value: object) -> None:
        """What the stream posted (a pick, or the turn it computes now), on the main thread."""
        if self.fight.stream.posted(value):
            self.stream_check()

    def stream_done(self, result: object) -> None:
        """The stream's worker ended (its tail, or an error), on the main thread."""
        f, s = self.fight, self.fight.stream
        if not s.ended(result):
            return
        if s.wait is not None:
            self.stream_check(ended=True)
        elif f.streams:
            self.top_up()

    def stream_check(self, *, ended: bool = False) -> None:
        """The turn waiting for the stream: its pick taken, still waited for, or the stream started again."""
        f, s = self.fight, self.fight.stream
        if s.wait is None or not f.thinking:
            return None
        turn, fid, inputs = s.wait
        if not self.current(fid, turn, f.think_then):
            return self.release()
        verdict = s.verdict(turn, fid, inputs)
        if verdict == TAKE:
            return self.stream_landed(s.pick_for(turn))
        if verdict == RESTART:
            if ended and s.origin == turn:  # a stream started from this very turn ended without its pick: it broke
                why = f": {type(s.error).__name__}: {s.error}" if s.error is not None else ""
                return self.pause_auto(f"the AI's stream stopped before {f.actor['name']}'s pick{why}")
            # else it stopped before this turn where the screen acts itself (a loot, a wave...): again from here
            s.start(f, inputs, post=self.stream_post, done=self.stream_done)
            s.wait = (turn, fid, inputs)
        return None

    def release(self) -> None:
        """The turn no longer waits for the stream: the panes get their own selection back."""
        f = self.fight
        f.thinking = False
        f.stream.wait = None
        f.think_then = "schedule"
        if f.panes_up():
            f.actions.set_acting(on=not f.over)
            f.actions.rebuild_actions()

    def top_up(self) -> None:
        """The stream goes on from where it stopped, back to STREAM_AHEAD picks beyond the turn now (if it can)."""
        f = self.fight
        if f.over or f.auto_paused:
            return
        f.stream.top_up(f, post=self.stream_post, done=self.stream_done)

    def drop_stream(self) -> None:
        """The AI turn stream dropped (cancelled, its picks forgotten); a turn waiting for it waits no more."""
        f = self.fight
        if not f.streams:
            return
        waiting = f.stream.wait is not None
        f.stream.drop()
        if waiting and f.thinking:
            self.release()

    def start_auto(self) -> None:
        """At the start of a turn: an AI-played actor's move picked now and played after the delay.

        At the start of a turn: if the actor is AI-played and auto-play runs, pick their move now and play it
        after the delay (the pick shows in the meantime). With the stream on (`streams`) the delay's timer starts
        now: the pick's computation counts toward it.
        """
        f = self.fight
        if f.over or f.auto_paused or R.fid(f.actor) not in f.auto:
            return None
        turn = f.turn_no
        scheduled = bool(f.auto_timer and f.auto_timer[1] == turn)
        picked = bool(f.auto_best and f.auto_best[1] == turn)
        if scheduled and (not f.streams or f.thinking or picked):
            return None  # already scheduled for this turn
        if why := self.auto_stop_reason():
            return self.pause_auto(why)
        if f.streams and not scheduled and not picked:
            f.delay_over = None
            f.auto_timer = (f.later(max(f.delay, MIN_DELAY), AUTO_TIMER, lambda: self.auto_fire(turn)), turn)
        self.think()
        return None

    def auto_fire(self, turn: int) -> None:
        """The delayed half of an auto turn; does nothing if things moved on in the meantime.

        A pick not in yet (the stream's delay ran out first): the turn plays as soon as it lands (`delay_over`).
        """
        f = self.fight
        if f.auto_timer and f.auto_timer[1] == turn:
            f.auto_timer = None
        if not f.panes_up() or f.over or f.auto_paused or turn != f.turn_no or R.fid(f.actor) not in f.auto:
            return
        if f.placing:  # someone is being placed: try again after the delay
            f.auto_timer = (f.later(max(f.delay, MIN_DELAY), AUTO_TIMER, lambda: self.auto_fire(turn)), turn)
            return
        if not (f.auto_best and f.auto_best[1] == turn):
            f.delay_over = turn
            return
        self.play_auto(auto=True)

    def play_auto(self, *, auto: bool) -> None:
        """Act this turn's AI pick as a real turn.

        `auto`: counts towards AUTO_ROUNDS (a step doesn't). The pick is selected again first: highlight events queued
        by the panes' rebuilds may have moved the selection.
        """
        best, turn = self.fight.auto_best or (None, None)
        if best is None or turn != self.fight.turn_no:
            return None
        self.select_pick(best)
        a = best["action"]
        if reason := self.fight.actions.check(a, real=True):
            return self.pause_auto(f"{self.fight.actor['name']}'s pick is blocked ({a['name']}: {reason})")
        self.fight.auto_best = None
        self.fight.auto_acting = auto
        try:
            self.fight.do_action(dry=False)
        finally:
            self.fight.auto_acting = False

    def step_delay(self, *, faster: bool) -> None:
        """Move the auto-play delay one rung along DELAYS (the nearest rung in that direction from an off-ladder value).

        Applies from the next auto turn scheduled.
        """
        if faster:
            options = [d for d in DELAYS if d < self.fight.delay]
            new = max(options) if options else None
        else:
            options = [d for d in DELAYS if d > self.fight.delay]
            new = min(options) if options else None
        if new is None:
            return self.fight.notify(
                f"Auto-play is already as {'fast' if faster else 'slow'} as it goes ({self.fight.delay:g} s)",
                severity="warning",
            )
        self.fight.delay = new
        self.fight.log_line(f"Auto-play delay: {new:g} s", "magenta")
        self.fight.notify(f"AI delay {new:g} s")
        self.fight.update_subtitle()
        self.fight.save_settings()
        return None
