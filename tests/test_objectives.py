"""objectives.py: every objective type met and not met, list order, the default `last_side`, every wave trigger,
waves only once, ScenarioState's round trip. Pure: synthetic sheets in memory (conftest's `sheet`), nothing saved."""

from __future__ import annotations

from fights.engine import objectives as OB
from fights.engine import resolve as R
from conftest import stub as sheet

SIDES = {"A": "players", "B": "players", "X": "dogs", "Y": "dogs"}
GRID = R.default_grid()


def fighters(**cells):
    """Sheets named by the keys, on their cells (A at 1,1 ...)."""
    out = []
    for name, cell in cells.items():
        c = sheet(name)
        R.st(c)["position"] = list(cell)
        out.append(c)
    return out


def scene():
    return fighters(A=(1, 1), B=(2, 1), X=(6, 6), Y=(7, 6))


def by(chars, name):
    return next(c for c in chars if c["name"] == name)


def down(c):
    R.st(c)["hp"] = 0


def state(chars, **kw):
    s = OB.ScenarioState(**kw)
    s.start(chars, SIDES)
    return s


def check(objs, chars, s, ended=None):
    return OB.check_outcome(objs, chars, GRID, SIDES, s, ended_turn=ended)


class TestObjectives:
    def test_last_side(self):
        chars = scene()
        s = state(chars)
        objs = [{"type": "last_side", "side": "players"}]
        assert check(objs, chars, s) is None
        down(by(chars, "X"))
        assert check(objs, chars, s) is None
        R.st(by(chars, "Y"))["conditions"]["unconscious"] = 2  # out cold can't act either
        out = check(objs, chars, s)
        assert out == {"side": "players", "result": "win", "type": "last_side",
                       "text": "Players win: everyone left standing is with them"}

    def test_last_side_needs_someone_able(self):
        chars = scene()
        for c in chars:
            down(c)
        assert check([{"type": "last_side", "side": "players"}], chars, state(chars)) is None

    def test_fixtures_dont_count(self):
        chars = scene()
        trap = sheet("Trap", fixed=True)
        down(by(chars, "X"))
        down(by(chars, "Y"))
        out = check([{"type": "last_side", "side": "players"}], chars + [trap], state(chars))
        assert out["result"] == "win"

    def test_defeat_by_default_every_enemy_ever_seen(self):
        chars = scene()
        s = state(chars)
        objs = [{"type": "defeat", "side": "players"}]
        down(by(chars, "X"))
        assert check(objs, chars, s) is None
        y = by(chars, "Y")
        chars.remove(y)  # fled: gone from the fight
        s.flee(y, SIDES)
        assert check(objs, chars, s)["text"] == "Players win: every foe is out of the fight"

    def test_defeat_who(self):
        chars = scene()
        s = state(chars, refs={"boss": "X"})
        objs = [{"type": "defeat", "side": "players", "who": ["boss"], "text": "the boss is down"}]
        assert check(objs, chars, s) is None
        down(by(chars, "X"))
        assert check(objs, chars, s)["text"] == "Players win: the boss is down"

    def test_defeat_who_not_in_the_fight_yet(self):
        chars = scene()
        assert check([{"type": "defeat", "side": "players", "who": ["boss"]}], chars, state(chars)) is None

    def test_survive(self):
        chars = scene()
        objs = [{"type": "survive", "side": "players", "rounds": 8}]
        assert check(objs, chars, state(chars, round=8)) is None
        assert check(objs, chars, state(chars, round=9))["text"] == "Players win: they held out"
        for n in "AB":
            down(by(chars, n))
        assert check(objs, chars, state(chars, round=9)) is None

    def test_escape(self):
        chars = scene()
        s = state(chars)
        a = by(chars, "A")
        objs = [{"type": "escape", "side": "players", "count": 1}]
        assert check(objs, chars, s) is None
        chars.remove(a)
        s.flee(a, SIDES)
        assert check(objs, chars, s)["text"] == "Players win: they got away"

    def test_escape_everyone_by_default(self):
        chars = scene()
        s = state(chars)
        objs = [{"type": "escape", "side": "players"}]
        a = by(chars, "A")
        chars.remove(a)
        s.flee(a, SIDES)
        assert check(objs, chars, s) is None
        b = by(chars, "B")
        chars.remove(b)
        s.flee(b, SIDES)
        assert check(objs, chars, s)["result"] == "win"

    def test_an_enemy_fleeing_isnt_an_escape(self):
        chars = scene()
        s = state(chars)
        x = by(chars, "X")
        chars.remove(x)
        s.flee(x, SIDES)
        assert check([{"type": "escape", "side": "players", "count": 1}], chars, s) is None

    def test_reach(self):
        chars = scene()
        s = state(chars)
        objs = [{"type": "reach", "side": "players", "zone": [3, 3, 1, 1]}]  # corners in any order
        a, x = by(chars, "A"), by(chars, "X")
        assert check(objs, chars, s) is None  # nobody's turn just ended
        assert check(objs, chars, s, ended=a)["text"] == "Players win: the job is done"
        R.st(x)["position"] = [2, 2]
        assert check(objs, chars, s, ended=x) is None  # not of the side
        R.st(a)["position"] = [5, 5]
        assert check(objs, chars, s, ended=a) is None

    def test_take(self):
        chars = scene()
        s = state(chars)
        a = by(chars, "A")
        objs = [{"type": "take", "side": "players", "object": "Brick"}]
        assert check(objs, chars, s, ended=a) is None
        R.st(a)["holding"] = {"name": "brick", "tags": ["throwable"]}
        assert check(objs, chars, s) is None
        assert check(objs, chars, s, ended=a)["result"] == "win"
        x = by(chars, "X")
        R.st(x)["holding"] = {"name": "brick", "tags": []}
        assert check(objs, chars, s, ended=x) is None

    def test_protect(self):
        chars = scene()
        s = state(chars, refs={"witness": "B"})
        objs = [{"type": "protect", "side": "players", "who": ["witness"]}]
        assert check(objs, chars, s) is None
        down(by(chars, "B"))
        assert check(objs, chars, s) == {"side": "players", "result": "lose", "type": "protect",
                                         "text": "Players lose: B is down"}

    def test_list_order(self):
        chars = scene()
        s = state(chars, round=9)
        down(by(chars, "X"))
        down(by(chars, "Y"))
        objs = [{"type": "survive", "side": "players", "rounds": 8, "text": "first"},
                {"type": "last_side", "side": "players", "text": "second"}]
        assert check(objs, chars, s)["text"] == "Players win: first"
        assert check(objs[::-1], chars, s)["text"] == "Players win: second"


class TestDefaults:
    def test_last_side_for_every_side(self):
        sc = {"fighters": [{"side": "dogs"}, {"side": "dogs"}, {}], "slots": [{"side": "players"}, {}],
              "objectives": []}
        assert OB.defaults(sc) == [{"type": "last_side", "side": "dogs"}, {"type": "last_side", "side": "players"}]

    def test_own_objectives_win(self):
        objs = [{"type": "survive", "side": "p", "rounds": 2}]
        assert OB.defaults({"fighters": [{"side": "dogs"}], "objectives": objs}) == objs


class TestWaves:
    def test_round(self):
        chars = scene()
        waves = [{"when": {"round": 3}}]
        assert OB.due_waves(waves, chars, SIDES, state(chars, round=2), round_started=True) == []
        assert OB.due_waves(waves, chars, SIDES, state(chars, round=3)) == []  # not at a round's start
        assert OB.due_waves(waves, chars, SIDES, state(chars, round=3), round_started=True) == [0]

    def test_entered(self):
        chars = scene()
        s = state(chars)
        waves = [{"when": {"entered": [0, 0, 2, 2], "side": "players"}}]
        a, x = by(chars, "A"), by(chars, "X")
        assert OB.due_waves(waves, chars, SIDES, s) == []
        assert OB.due_waves(waves, chars, SIDES, s, ended_turn=a) == [0]
        R.st(x)["position"] = [0, 0]
        assert OB.due_waves(waves, chars, SIDES, s, ended_turn=x) == []

    def test_down(self):
        chars = scene()
        s = state(chars)
        waves = [{"when": {"down": "dogs", "count": 2}}]
        down(by(chars, "X"))
        assert OB.due_waves(waves, chars, SIDES, s) == []
        down(by(chars, "Y"))
        assert OB.due_waves(waves, chars, SIDES, s) == [0]

    def test_only_once(self):
        chars = scene()
        s = state(chars)
        waves = [{"when": {"entered": [0, 0, 2, 2], "side": "players"}}, {"when": {"round": 1}}]
        a = by(chars, "A")
        assert OB.due_waves(waves, chars, SIDES, s, ended_turn=a, round_started=True) == [0, 1]
        s.waves_done += [0, 1]
        assert OB.due_waves(waves, chars, SIDES, s, ended_turn=a, round_started=True) == []


class TestState:
    def test_round_trip(self):
        chars = scene()
        s = state(chars, round=5, refs={"boss": "X"}, waves_done=[0])
        s.flee(by(chars, "A"), SIDES)
        s.outcome = {"side": "players", "result": "win", "type": "escape", "text": "Players win: they got away"}
        s.done = True
        s.aftermath = ["B", "X"]
        s.aftermath_cycle = ["Y", "A", "B", "X"]
        s.aftermath_left = 2
        data = s.to_json()
        back = OB.ScenarioState.from_json(data)
        assert back == s and back.to_json() == data
        assert data["started"] == {"players": ["A", "B"], "dogs": ["X", "Y"]}

    def test_fresh_from_nothing(self):
        assert OB.ScenarioState.from_json(None) == OB.ScenarioState()
        assert OB.ScenarioState.from_json({"round": 0, "refs": {"a": "A"}}) == OB.ScenarioState(refs={"a": "A"})
        assert OB.ScenarioState.from_json({"done": True}).aftermath is None  # saved before high-risk rounds
        old = OB.ScenarioState.from_json({"aftermath": ["B"]})  # saved before extra turns were a number
        assert old.aftermath == ["B"] and old.aftermath_cycle is None and old.aftermath_left == 0

    def test_start_keeps_a_resumed_state(self):
        chars = scene()
        s = OB.ScenarioState(started={"players": ["A"]})
        s.start(chars, SIDES)
        assert s.started == {"players": ["A"]}

    def test_hint(self):
        chars = scene()
        s = state(chars)
        assert OB.hint([{"type": "last_side", "side": "dogs"}], chars, SIDES, s) == ""
        assert OB.hint([{"type": "last_side", "side": "dogs"}, {"type": "survive", "side": "players", "rounds": 8}],
                       chars, SIDES, s) == "survive to round 8"
        s.flee(by(chars, "A"), SIDES)
        assert OB.hint([{"type": "escape", "side": "players"}], chars, SIDES, s) == "1 of 2 out"
