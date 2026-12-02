"""The AI turn stream (ai-turn-stream): the AI's picks computed ahead, taken on an exact match, dropped otherwise.

The fights run on the presenter harness (`fight_harness`), where a worker runs only when the test runs the workers and
a timer falls due only when it moves the clock: the stream is one worker, played to its end (or its limit) in one
`run_workers()`. Plain seeded dice (a scripted Dice can't be copied, so it keeps the stream off); the initiative
bonuses are far apart so the order is the one named. Most tests count the suggestions made through a spy; `quick`
makes them cheap (the heuristic ranking, no playouts), which the stream's mechanics don't care about.
"""

from __future__ import annotations

import threading

import pytest

from fights.engine import ai as AI
from fights.engine import resolve as R
from fights.present import events as PEV
from fights.present.fight import auto as AP
from fights.present.fight import stream as ST
from fights.present.fight.logic import FightLogic
from fight_harness import RecordingFight, harness_for

DELAY = 0.8


@pytest.fixture(autouse=True)
def _full_stream(monkeypatch):
    """The stream as it ships (conftest shortens it for the other tests)."""
    monkeypatch.setattr(ST, "STREAM_AHEAD", 8)


class Spy:
    """AI.suggest() wrapped: each call's actor, lethality and cancel flag kept (`calls`), `during(n)` run in call n."""

    def __init__(self, monkeypatch, *, deep: bool = False) -> None:
        self.real = AI.suggest
        self.deep = deep
        self.calls: list[dict] = []
        self.hooks: dict[int, object] = {}
        monkeypatch.setattr(AI, "suggest", self)

    def __call__(self, actor, scene, env, sides=None, lethal=None, **kw):
        n = len(self.calls) + 1
        self.calls.append({"actor": R.fid(actor), "lethal": dict(lethal or {}), "cancel": kw.get("cancel"), "hp": {
            R.fid(c): R.st(c)["hp"] for c in scene}})  # fmt: skip
        if (hook := self.hooks.get(n)) is not None:
            hook()
        if not self.deep:
            kw["deep"] = False
        return self.real(actor, scene, env, sides, lethal, **kw)

    def of(self, fid: str) -> list[dict]:
        """The calls for fighter `fid`."""
        return [c for c in self.calls if c["actor"] == fid]


@pytest.fixture
def spy(monkeypatch):
    """suggest() counted, and quick (no playouts)."""
    return Spy(monkeypatch)


def wolves(make_char, *names, **kw):
    """Fighters named `names`, in that turn order (initiative bonuses ten apart)."""
    n = len(names)
    return [make_char(name, initiative=10 * (n - i), **kw.get(name, {})) for i, name in enumerate(names)]


def start(chars, *, auto, seed=7, delay=DELAY, streams=True, **kw):
    """A RecordingFight of `chars` on a harness (started: its first turn has begun), and the harness."""
    app = RecordingFight(chars, "", seed, auto=set(auto), delay=delay, **kw)
    app.streams = streams
    h = harness_for(app)
    return app, h


def acts(app) -> list[str]:
    return [line for line in app.logged if line.startswith("[ACT]")]


def play(app, h, turns: int) -> None:
    """Auto-play on until `turns` turns have begun (or the fight stops): the workers run, the clock moves."""
    for _ in range(turns * 20):
        if app.turn_no >= turns or app.over or app.auto_paused:
            return
        h.run_workers()
        h.advance(DELAY)


# ------------------------------------------------------------------ the cancel flag


def test_a_cancelled_suggestion_raises(make_char):
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "striking")
    flag = threading.Event()
    assert AI.suggest(a, [a, b], set(), cancel=flag) == AI.suggest(a, [a, b], set())  # a flag never set: the same
    flag.set()
    with pytest.raises(AI.Cancelled):
        AI.suggest(a, [a, b], set(), cancel=flag)


def test_a_flag_set_during_the_work_stops_it(make_char, monkeypatch):
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "striking")
    flag = threading.Event()
    real, seen = AI.value, []

    def value(*args, **kw):
        seen.append(1)
        if len(seen) == 3:
            flag.set()  # set while it is counting
        return real(*args, **kw)

    monkeypatch.setattr(AI, "value", value)
    with pytest.raises(AI.Cancelled):
        AI.suggest(a, [a, b], set(), cancel=flag)
    assert len(seen) == 3  # it stopped at that very count


# ------------------------------------------------------------------ the stream ahead


def test_the_next_pick_is_ready_when_its_turn_begins(make_char, spy):
    chars = wolves(make_char, "Wolf 1", "Wolf 2")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2"})
    h.run_workers()  # Wolf 1's turn: the stream plays ahead from it
    assert app.actor["name"] == "Wolf 1" and app.auto_best is not None
    nxt = app.turn_no + 1
    assert app.stream.picks[nxt].actor == "Wolf 2"  # held while Wolf 1's turn waits and plays
    n = len(spy.calls)
    h.advance(DELAY)  # Wolf 1 plays; Wolf 2's turn begins
    assert app.actor["name"] == "Wolf 2" and app.turn_no == nxt
    assert len(spy.calls) == n  # no suggest() for it
    assert app.auto_best is not None and app.auto_best[1] == nxt and not app.thinking


def test_it_stops_at_a_user_played_fighter(make_char, spy):
    chars = wolves(make_char, "Wolf 1", "Wolf 2", "Luz", "Wolf 3")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2", "Wolf 3"})
    h.run_workers()
    assert app.actor["name"] == "Wolf 1"
    assert [p.actor for _, p in sorted(app.stream.picks.items())] == ["Wolf 1", "Wolf 2"]
    assert [c["actor"] for c in spy.calls] == ["Wolf 1", "Wolf 2"]
    assert app.stream.tail is None  # a real stop: nothing to go on from


def test_bounded(make_char, spy):
    names = [f"Wolf {i}" for i in range(1, 11)]
    chars = wolves(make_char, *names)
    app, h = start(chars, auto=names)
    most = 0
    for _ in range(12):
        h.run_workers()
        most = max(most, app.stream.beyond(app.turn_no))
        h.advance(DELAY)
    assert most == ST.STREAM_AHEAD == 8
    assert app.turn_no > 10  # it played on all the while


def test_a_screen_close_behind_never_stops_it(make_char, spy, monkeypatch):
    """The limit counts the picks beyond the screen's turn: a screen right behind the stream keeps it going."""
    monkeypatch.setattr(ST, "STREAM_AHEAD", 2)
    chars = wolves(make_char, "Wolf 1", "Wolf 2", "Wolf 3")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2", "Wolf 3"})
    gens = []
    real = app.stream.posted
    monkeypatch.setattr(app.stream, "posted", lambda v: (gens.append(v.gen), real(v))[1])
    for n in range(2, 9):  # while the stream computes each next pick, the screen plays the one before
        spy.hooks[n] = lambda: h.advance(DELAY)
    spy.hooks[9] = app.action_pause_auto
    h.run_workers()
    assert len(acts(app)) == 7 and not app.notes[-1][0].startswith("Auto-play paused: the AI")
    assert len(set(gens)) == 1 and len(gens) >= 16  # one stream all along: 8 picks and their Computing posts


def test_a_skipped_turn_played_ahead(make_char, spy):
    chars = wolves(make_char, "Wolf 1", "Wolf 2", "Wolf 3", **{"Wolf 2": {"current": {"hp": 0}}})
    app, h = start(chars, auto={"Wolf 1", "Wolf 2", "Wolf 3"})
    h.run_workers()
    assert app.actor["name"] == "Wolf 1"
    n = len(spy.calls)
    h.advance(DELAY)  # Wolf 1 plays, Wolf 2 is out cold and skips (upkeep), Wolf 3's turn begins
    assert app.actor["name"] == "Wolf 3"
    assert any("Wolf 2 is" in line and "skips the turn" in line for line in app.logged)
    assert len(spy.calls) == n and app.auto_best is not None and app.auto_best[1] == app.turn_no


def test_not_in_the_textual_screen(make_char, spy):
    from fights.fight import FightApp  # noqa: PLC0415  Textual: imported only for this check

    assert FightApp.streams is False and FightLogic.streams is False
    chars = wolves(make_char, "Wolf 1", "Wolf 2")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2"}, streams=False)  # the Textual app's way, on the harness
    h.run_workers()
    assert [c["actor"] for c in spy.calls] == ["Wolf 1"]  # each pick when its turn begins
    h.advance(DELAY)
    assert app.actor["name"] == "Wolf 2" and app.thinking and app.stream.picks == {}
    h.run_workers()
    assert [c["actor"] for c in spy.calls] == ["Wolf 1", "Wolf 2"]


def fight_commands(app) -> bytes:
    return (app.session.folder / "fight.commands").read_bytes()


def two_fights(tmp_path, make_char, names, *, auto, seed):
    """The same fight twice, each in its own folder (one to play with the stream, one without)."""
    sheets = wolves(make_char, *names)  # written to tmp_path, joined to the test's own fight
    out = []
    for which in ("on", "off"):
        session = R.open_fight(tmp_path / which)
        chars = [session.join(R.load(c["_path"]), R.fresh_status(R.load(c["_path"]))) for c in sheets]
        app, h = start(chars, auto=auto, seed=seed, streams=which == "on")
        out.append((app, h))
    return out


def test_identical_with_and_without(tmp_path, make_char, monkeypatch):
    monkeypatch.setattr(AI, "FIGHT", AI.FIGHT._replace(runs=2, top=2))  # played out, and quicker
    names = ["Wolf 1", "Wolf 2", "Wolf 3", "Wolf 4"]
    (on, h_on), (off, h_off) = two_fights(tmp_path, make_char, names, auto=names, seed=11)
    restarts = []
    real = on.stream.start
    monkeypatch.setattr(on.stream, "start", lambda *a, **k: (restarts.append(on.turn_no), real(*a, **k)))
    play(on, h_on, 40)
    play(off, h_off, 40)
    assert on.turn_no >= 40 or on.over
    assert fight_commands(on) == fight_commands(off)
    said = [[x for x in f.logged if x.startswith(("[ACT]", "   AI ("))] for f in (on, off)]
    n = min(map(len, said))  # the last turn's pick may have landed in one only
    assert said[0][:n] == said[1][:n] and n > 40
    assert restarts == []  # every pick after the first came from the stream (no misprediction on the way)


def test_a_stop_ahead_while_the_next_turn_waits_restarts_it(make_char, spy, monkeypatch):
    """The stream stops on purpose after the first pick, just as the screen's next turn has begun waiting for it."""
    chars = wolves(make_char, "Wolf 1", "Wolf 2")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2"})
    real, seen = ST.Ahead.play, []

    def play_and_stop(ahead, ranked):  # the screen plays Wolf 1 meanwhile; the stream then stops (a loot, a wave...)
        if seen:
            return real(ahead, ranked)
        h.advance(DELAY)
        seen.append((app.actor["name"], app.thinking))
        return False

    monkeypatch.setattr(ST.Ahead, "play", play_and_stop)
    h.run_workers()
    assert seen == [("Wolf 2", True)]  # Wolf 2's turn was waiting when the stream ended
    assert not app.auto_paused  # not a broken stream: started again from Wolf 2's turn
    h.run_workers()
    h.advance(DELAY)
    assert len(acts(app)) == 2 and not app.auto_paused


def test_a_stream_broken_on_its_own_turn_pauses(make_char, spy, monkeypatch):
    chars = wolves(make_char, "Wolf 1", "Wolf 2")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2"})
    monkeypatch.setattr(ST.Inputs, "suggest", lambda *a, **k: (_ for _ in ()).throw(AI.Cancelled()))
    h.run_workers()  # Wolf 1's stream ended with no pick, the flag never set
    assert app.auto_paused and "stream stopped before Wolf 1's pick" in "".join(app.logged)


def test_a_change_of_setting_drops_it(make_char, spy):
    chars = wolves(make_char, "Wolf 1", "Wolf 2")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2"})
    h.run_workers()
    nxt = app.turn_no + 1
    assert nxt in app.stream.picks  # Wolf 2's next pick, computed with its own lethality
    app.lethal["Wolf 2"] = "lethal"  # the sides screen
    app.after_sides()
    assert app.stream.picks == {}
    h.advance(DELAY)  # Wolf 1 plays (its pick was in): Wolf 2's turn begins
    assert app.actor["name"] == "Wolf 2" and app.thinking
    h.run_workers()
    assert spy.of("Wolf 2")[-1]["lethal"].get("Wolf 2") == "lethal"
    h.advance(DELAY)
    assert len(acts(app)) == 2  # Wolf 2's turn played the pick computed with lethal


def test_a_misprediction_costs_only_time(tmp_path, make_char, monkeypatch):
    Spy(monkeypatch)
    names = ["Wolf 1", "Wolf 2", "Wolf 3"]
    fights = two_fights(tmp_path, make_char, names, auto=names, seed=5)
    for app, h in fights:
        h.run_workers()  # with the stream: it played ahead with Wolf 2 as he is
        wolf = app.by_name("Wolf 2")
        app.session.set_status(wolf, {**R.st(wolf), "hp": R.st(wolf)["hp"] - 7})  # what it didn't foresee
        play(app, h, 9)
    (on, _), (off, _) = fights
    assert fight_commands(on) == fight_commands(off)


def test_undo_during_an_ai_animation(make_char, spy, monkeypatch):
    chars = wolves(make_char, "Wolf 1", "Wolf 2")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2"}, motion=True)
    posts = []
    real = app.stream.posted
    monkeypatch.setattr(app.stream, "posted", lambda v: (posts.append(v), real(v))[1])
    h.run_workers()  # the stream played ahead
    assert len(app.stream.picks) > 1
    turn = app.turn_no
    h.advance(DELAY)  # Wolf 1 acts: the turn is animated
    assert app.board.map_view().playing
    h.press("u")
    assert app.turn_no == turn and app.actor["name"] == "Wolf 1"  # taken back at once
    assert any(line.startswith("# Undone") for line in app.logged)
    assert app.stream.picks == {} and app.auto_paused
    gen, n = app.stream.gen, len(acts(app))
    for p in list(posts):  # the old stream's posts, arriving now
        app.handle(PEV.WorkerProgress(ST.STREAM_WORKER, p))
    app.handle(PEV.WorkerDone(ST.STREAM_WORKER, ST.Tail(posts[-1].gen, None), None))
    h.run_workers()
    h.advance(5 * DELAY)
    assert app.stream.picks == {} and app.stream.gen == gen and len(acts(app)) == n and app.turn_no == turn


def test_pause_cancels_the_work(make_char, spy):
    chars = wolves(make_char, "Wolf 1", "Wolf 2", "Wolf 3")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2", "Wolf 3"})
    seen = []

    def pause():  # the user pauses while the third pick (Wolf 3's, ahead) is being computed
        flag = spy.calls[-1]["cancel"]
        app.action_pause_auto()
        seen.append(flag.is_set())

    spy.hooks[3] = pause
    h.run_workers()
    assert seen == [True]  # its cancel flag was set
    assert app.auto_paused and 3 not in app.stream.picks and app.stream.picks == {}
    assert len(spy.calls) == 3  # nothing computed after it


def test_work_ahead_leaves_the_controls_alone(make_char, spy):
    chars = wolves(make_char, "Luz", "Wolf 1", "Wolf 2")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2"})
    app.action_id = "guard" if any(a["id"] == "guard" for a in R.all_actions(app.actor)) else app.action_id
    app.action_act()  # Luz plays: Wolf 1's turn begins and the stream starts
    assert app.actor["name"] == "Wolf 1"
    seen = []

    def ahead():  # computing Wolf 2's pick ahead: Wolf 1's has landed
        seen.append((app.thinking, app.parts["act"].disabled, app.parts["dry"].disabled))
        app.action_undo()
        seen.append(app.actor["name"])

    spy.hooks[2] = ahead
    h.run_workers()
    assert seen == [(False, False, False), "Luz"]  # Act and Dry run on, and u took Luz's turn back
    assert app.stream.picks == {} and app.auto_paused


def test_the_picks_ahead_are_dropped_on_undo(make_char, spy):
    chars = wolves(make_char, "Zoya Mitchell", "Ilya")
    app, h = start(chars, auto={"Zoya Mitchell", "Ilya"})
    h.run_workers()
    h.advance(DELAY)  # Zoya plays; Ilya's turn takes its pick
    assert app.actor["name"] == "Ilya"
    nxt = app.turn_no + 2
    assert app.stream.picks[nxt].actor == "Ilya"  # Ilya's next pick, held
    h.press("u")
    assert app.stream.picks == {} and app.actor["name"] == "Zoya Mitchell"
    gen = app.stream.gen
    h.press("p")
    h.run_workers()
    h.advance(DELAY)  # Zoya plays again; Ilya's turn
    assert app.actor["name"] == "Ilya"
    taken = app.stream.picks[app.turn_no]
    assert taken.gen > gen and taken.inputs == app.autoplay.inputs()  # computed from the fight after the undo


# ------------------------------------------------------------------ the delay from the turn's start


def test_the_pick_counts_toward_the_delay(make_char, spy):
    chars = wolves(make_char, "Wolf 1", "Wolf 2")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2"})
    h.advance(0.5)
    h.run_workers()  # the pick lands 0.5 s after the turn began
    assert acts(app) == []
    h.advance(0.29)
    assert acts(app) == []
    h.advance(0.02)  # 0.81 s after the turn began
    assert len(acts(app)) == 1


def test_a_slow_pick_plays_at_once(make_char, spy):
    chars = wolves(make_char, "Wolf 1", "Wolf 2")
    app, h = start(chars, auto={"Wolf 1", "Wolf 2"})
    h.advance(2.0)  # the delay ran out with no pick
    assert acts(app) == [] and app.delay_over == app.turn_no
    h.run_workers()  # the pick lands 2 s after the turn began
    h.advance(AP.MIN_DELAY)
    assert len(acts(app)) == 1
