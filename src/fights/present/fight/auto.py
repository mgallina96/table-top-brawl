"""The fight screen's auto-play, free of Textual: the AI's pick for a fighter it plays, and the turns it plays itself.

AutoPlay picks an AI-played fighter's move in a worker thread (think(), thought()), shows it, plays it after the
delay (auto_fire(), play_auto()) and pauses when it should (auto_stop_reason(), pause_auto()); it also puts a
suggest() ranking through this fight's anti-loop penalty and recency (rank_with_repeats(), vary_pick()) and keeps
the stall clock. A plain controller, not a widget: its state (the timer, the pick, the streak) is the fight's,
its worker and timer the fight's (`in_worker()`, `later()`). Moved from `fights.ui.fight.auto` (web-fight).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fights.engine import ai as AI
from fights.engine import playpool
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from fights.present.fight.text import SELF
from fights.present.map.draw import standing

if TYPE_CHECKING:
    from collections.abc import Callable

    from fights.present.fight.owner import Fight


DELAYS = (0, 0.2, 0.4, 0.8, 1.5, 3, 6)  # the ladder + and - step through

MIN_DELAY = 0.01  # Textual timers divide by the interval, so a delay of 0 is scheduled with this

REPEAT_STEP = AI.REPEAT_STEP  # AI suggestion: score lost by a move already played n times in this situation

AI_WORKER, AUTO_TIMER = "ai", "auto"  # the AI pick's worker and the delay's timer, as the context names them

AUTO_ROUNDS = (
    30  # rounds (a pass through the turn order) of auto turns with no user turn in between before auto-play pauses
)


class AutoPlay:
    """Auto-play: the AI's pick in a worker, shown, then played after the delay; the pick's penalties and draw."""

    def __init__(self, fight: Fight) -> None:
        """Set up auto-play for `fight` (the app holds the AI-played fighters, the delay and the pending turn)."""
        self.fight = fight

    def take_pick(self, ranked: list[dict], *, quiet: bool = False) -> dict | None:
        """Put a suggest() ranking through the anti-loop penalty and select its best move in the panes.

        Put a suggest() ranking through the anti-loop penalty and select its best move in the panes (None: no
        legal move).
        """
        actor = self.fight.actor
        ranked = self.rank_with_repeats(ranked)
        if not ranked:
            if not quiet:
                self.fight.notify("The AI sees no legal move", severity="warning")
            return None
        ranked = self.vary_pick(ranked)
        best = ranked[0]
        self.fight.ai_note = {
            "turn": self.fight.turn_no,
            "actor": R.fid(actor),
            "lines": [self.explain_pick(r) for r in ranked[:4]],
        }
        self.select_pick(best)
        if (act := self.fight.part("act")) is not None:
            act.focus()
        if not quiet:
            self.fight.notify(f"AI: {self.explain_pick(best, top=2)}", timeout=6)
        return best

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
        time it grows by a step, say so in the log.
        """
        was = self.fight.stall.quiet
        self.fight.stall.note(before, self.stall_view(), len(self.fight.order))
        if self.fight.stall.quiet > was and self.fight.stall.quiet >= AI.QUIET_ROUNDS:
            self.fight.log_line(
                f"The fight has stalled ({self.fight.stall.quiet} rounds): idle moves cost more", "magenta"
            )
            if was < AI.QUIET_ROUNDS:  # a toast when it starts; the log says every further quiet round
                self.fight.notify(
                    f"The fight has stalled ({self.fight.stall.quiet} rounds): idle moves cost more", severity="warning"
                )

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

    @staticmethod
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

    def vary_pick(self, ranked: list[dict]) -> list[dict]:
        """The ranking with recency and the varied pick first.

        The ranking (after the playouts, the stall pressure and the repeat penalty) with recency
        (ai.rank_recent()) and the varied pick first (ai.pick_varied(), drawn from `ai_rng`). The draw is made once
        per turn: asking again in the same turn (`i` twice, `i` then the auto turn) gives the same move.
        """
        if not self.fight.variety:
            return ranked
        name = R.fid(self.fight.actor)
        forced = bool((R.compulsion(self.fight.actor) or {}).get("target"))
        if not forced:
            ranked = AI.rank_recent(ranked, self.fight.recent, name)
        for r in ranked:
            r.pop("close_calls", None)
        # the same turn and the same ranking (suggest() is deterministic): the same draw; a changed scene draws anew
        turn = (
            self.fight.turn_no,
            name,
            tuple((self.move_key(r), round(r.get("varied", r["score"]), 6)) for r in ranked),
        )
        pick, n = None, 1
        if self.fight.varied and self.fight.varied[0] == turn:
            pick = next((r for r in ranked if self.move_key(r) == self.fight.varied[1]), None)
            n = self.fight.varied[2]
        if pick is None:
            pick, n = AI.pick_varied(ranked, self.fight.ai_rng, self.fight.recent, name, forced=forced)
            self.fight.varied = (turn, self.move_key(pick), n)
        pick["close_calls"] = n
        return [pick] + [r for r in ranked if r is not pick]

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
        able = [c for c in self.fight.chars if standing(c)]
        if all(R.fid(c) in self.fight.auto for c in able) and all(
            AI.allied(a, b, self.fight.sides) for a in able for b in able
        ):
            return "nobody left to fight (only AI-played allies can act)"
        if self.fight.auto_streak >= AUTO_ROUNDS * max(1, len(self.fight.order)):
            return f"{AUTO_ROUNDS} rounds of AI turns in a row (p resumes, . plays one more)"
        return None

    def pause_auto(self, why: str) -> None:
        """Pause auto-play, saying `why` in the log and a toast."""
        self.fight.auto_paused = True
        self.cancel_auto()
        if self.fight.panes_up() and not self.fight.thinking:
            self.fight.actions.rebuild_actions()  # an AI turn that won't play: its selection shown again
        self.fight.log_line(f"Auto-play paused: {why}", "bold magenta")
        self.fight.notify(f"Auto-play paused: {why}", severity="warning")

    def cancel_auto(self) -> None:
        """Stop the timer of a scheduled auto turn."""
        if self.fight.auto_timer:
            self.fight.auto_timer[0].stop()
            self.fight.auto_timer = None

    def think(self, then: str = "schedule") -> None:
        """Compute the AI's pick for the auto actor in a worker thread.

        Compute the AI's pick for the auto actor in a worker thread, so the screen stays alive (a big fight's
        suggestion takes a while). `then`: what to do when it lands, "schedule" (play after the delay) or "play"
        (now). Act and Dry run stay off meanwhile: the sheets and the ground are read by the thread.
        """
        if self.fight.thinking:
            self.fight.think_again, self.fight.think_then = True, then
            return
        self.fight.thinking, self.fight.think_then = True, then
        self.fight.actions.set_acting(on=False)
        if self.fight.ai_choosing():  # the panes show no selection until the pick lands
            self.fight.actions.show_ai_choosing()
        turn = self.fight.turn_no
        # the thread works on copies: the AI stands the actor on cells for a moment, and the map must not see it
        scene = R.copy_fighters(self.fight.chars, private=False)
        actor = next(c for c in scene if R.fid(c) == R.fid(self.fight.actor))
        env, sides, lethal = (set(self.fight.env), dict(self.fight.sides), dict(self.fight.lethal))
        attitudes, goals = dict(self.fight.attitudes), dict(self.fight.goals)
        grid, order, stall = self.fight.grid, list(self.fight.order), self.fight.stall.quiet
        repeats = self.repeat_penalty()
        potentials = self.fight.potentials  # read and added to by one suggestion at a time (`thinking`)

        def job() -> list[dict] | Exception:
            try:
                return AI.suggest(
                    actor,
                    scene,
                    env,
                    sides,
                    lethal,
                    grid=grid,
                    budget=AI.FIGHT,
                    order=order,
                    stall=stall,
                    repeats=repeats,
                    attitudes=attitudes,
                    goals=goals,
                    cache=potentials,
                    pool=playpool.shared(),  # the worker thread may wait for the workers to start
                )
            except Exception as e:  # noqa: BLE001  a worker's safety net: reported on the main thread
                return e

        fid = R.fid(actor)
        self.fight.in_worker(AI_WORKER, job, lambda got: self.thought(fid, turn, got))  # type: ignore[arg-type]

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
        current = (
            not self.fight.over
            and (then == "play" or not self.fight.auto_paused)
            and turn == self.fight.turn_no
            and R.fid(self.fight.actor) == fid
            and fid in self.fight.auto
        )
        if not current:
            self.fight.actions.rebuild_actions()  # no pick to show: the panes' own selection again
            if again:
                self.start_auto()
            return None
        return self._apply_thought(self.fight.actor["name"], turn, got, then)

    def _apply_thought(self, name: str, turn: int, got: list[dict] | Exception, then: str) -> None:
        """thought(): this turn's pick taken, checked, and played now (`then` "play") or after the delay."""
        if isinstance(got, Exception):
            # the error's kind too: a bare KeyError says only its key ("4513792576", an id)
            return self.pause_auto(f"the AI failed for {name}: {type(got).__name__}: {got}")
        best = self.take_pick(got, quiet=True)
        if best is None and R.fixed(self.fight.actor):  # a fixture has no wait: its turn passes
            return self.fight.pass_turn()
        if best is None:
            return self.pause_auto(f"the AI sees no legal move for {name}")
        self.fight.log_line(f"   AI ({name}): {self.explain_pick(best)}", "dim")
        if reason := self.fight.actions.check(best["action"], real=True):
            return self.pause_auto(f"{name}'s pick is blocked ({best['action']['name']}: {reason})")
        self.fight.auto_best = (best, self.fight.turn_no)
        if then == "play":
            self.cancel_auto()
            return self.play_auto(auto=False)
        self.fight.auto_timer = (
            self.fight.later(max(self.fight.delay, MIN_DELAY), AUTO_TIMER, lambda: self.auto_fire(turn)),
            turn,
        )
        return None

    def start_auto(self) -> None:
        """At the start of a turn: an AI-played actor's move picked now and played after the delay.

        At the start of a turn: if the actor is AI-played and auto-play runs, pick their move now and play it
        after the delay (the pick shows in the meantime).
        """
        if self.fight.over or self.fight.auto_paused or R.fid(self.fight.actor) not in self.fight.auto:
            return None
        if self.fight.auto_timer and self.fight.auto_timer[1] == self.fight.turn_no:
            return None  # already scheduled for this turn
        if why := self.auto_stop_reason():
            return self.pause_auto(why)
        self.think()
        return None

    def auto_fire(self, turn: int) -> None:
        """The delayed half of an auto turn; does nothing if things moved on in the meantime."""
        if self.fight.auto_timer and self.fight.auto_timer[1] == turn:
            self.fight.auto_timer = None
        if (
            not self.fight.panes_up()
            or self.fight.over
            or self.fight.auto_paused
            or turn != self.fight.turn_no
            or R.fid(self.fight.actor) not in self.fight.auto
        ):
            return
        if self.fight.placing:  # someone is being placed: try again after the delay
            self.fight.auto_timer = (
                self.fight.later(max(self.fight.delay, MIN_DELAY), AUTO_TIMER, lambda: self.auto_fire(turn)),
                turn,
            )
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
