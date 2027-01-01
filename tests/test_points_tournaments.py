"""The points tournaments (free for all, agility, mixed) in the engine, from the points-tournaments spec's scenarios:
files and their lint, the scenarios that fit each type, the ladder and the pot, the order of falling, the rounds and
their points, the table; and every format's soil and tears from round to round (fighter-soil, torn-clothes).

Tournament files live in tmp_path; their sheets and scenarios are the fixtures' (test_tournaments.py)."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pytest

from fights.engine import balance as B
from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import tournament as T
from conftest import status
from test_tournaments import EIGHT, one, write

DUEL, FFA, COURSE = "tournament_duel", "tournament_free_for_all", "tournament_course"
WIN = {"type": "last_side", "text": "Red win: x"}
TYPES = "duel, free_for_all, agility or random_teams"
BASE = status(hp=20, stamina=10) | {"max_hp": 20, "max_stamina": 10}
DEAD = BASE | {"hp": -15, "conditions": {"down": None}}


def points(fmt: str, n: int = 4, rounds=None, **over) -> dict:
    """A points tournament of the fixtures' first `n` sheets."""
    own = {"free_for_all": FFA, "agility": COURSE}.get(fmt)
    people = {} if "teams" in over else {"participants": EIGHT[:n]}
    return {"name": "Points", "seed": 7, "format": fmt, "rounds": [own] if rounds is None else rounds, **people, **over}


def typed(kind: str, **more) -> dict:
    scenario = {"duel": DUEL, "agility": COURSE}.get(kind, FFA)
    return {"scenario": scenario, "type": kind, **more}


def load(tmp_path, data) -> dict:
    return T.load_tournament(write(tmp_path / "tournaments" / "t.json", data))


def started(tmp_path, data, folder="tour", **kw) -> T.TournamentState:
    return T.TournamentState.start(tmp_path / folder, load(tmp_path, data), **kw)


def refused(tmp_path, data) -> str:
    """The message loading `data` fails with, after the file's path."""
    with pytest.raises(SystemExit) as e:
        load(tmp_path, data)
    return str(e.value).split("t.json: ", 1)[1]


def crew(name: str, *people: dict) -> dict:
    return {"name": name, "members": list(people)}


CREWS = [crew("Night Shift", *EIGHT[:2]), crew("The Pack", *EIGHT[2:4]), crew("Regulars", *EIGHT[4:6])]


def place(state, places, statuses=None) -> None:
    """The current free for all over, its entrants placed `places` (the first placed first)."""
    si, mi = state.next_match()
    state.record_places(si, mi, places, WIN, statuses or {})


def run(state, turns: dict, statuses=None) -> None:
    """Every run of the current agility round over, in `turns` {name: turns, or None}."""
    si = len(state.stages) - 1
    for mi, m in enumerate(state.stages[si]["matches"]):
        state.record_run(si, mi, turns[m["slots"][0]], WIN, statuses or {})


def duels(state, pick=lambda m: m["slots"][0], statuses=None) -> None:
    """Every duel of the current round won by `pick(match)`."""
    si = len(state.stages) - 1
    for mi, m in enumerate(state.stages[si]["matches"]):
        state.record_result(si, mi, pick(m), WIN, statuses or {})


def got(state, si: int) -> dict:
    return state.stages[si]["points"]


# =========================================================================== files


class TestFiles:
    def test_six_in_three_rounds(self, tmp_path):
        state = started(tmp_path, points("free_for_all", 6, [FFA] * 3))
        assert state.stage_count() == 3
        for _ in range(3):
            (match,) = state.stages[-1]["matches"]
            assert len(match["slots"]) == 6
            place(state, match["slots"])
        assert len(state.stages) == 3 and state.winner

    @pytest.mark.parametrize("fmt", ["agility", "mixed"])
    def test_teams_that_run(self, tmp_path, fmt):
        rounds = [COURSE] if fmt == "agility" else [typed("duel")]
        assert refused(tmp_path, points(fmt, teams=CREWS, rounds=rounds)).startswith("teams: ")

    def test_teams_that_dont_divide(self, tmp_path):
        said = refused(tmp_path, points("mixed", 6, [typed("duel"), typed("random_teams", team_size=4)]))
        assert said.startswith("rounds 2: ") and "team_size 4" in said and "6 participants" in said

    def test_a_mixed_round_without_a_type(self, tmp_path):
        said = refused(tmp_path, points("mixed", 4, [typed("duel"), DUEL]))
        assert said.startswith("rounds 2: ") and TYPES in said

    def test_a_deadly_course(self, tmp_path):
        said = refused(tmp_path, points("agility", rounds=[{"scenario": COURSE, "high_risk": 1}]))
        assert said.startswith("rounds 1: ") and "a course can't be high risk" in said
        said = refused(tmp_path, points("mixed", rounds=[typed("agility", high_risk=1)]))
        assert said.startswith("rounds 1: ") and "a course can't be high risk" in said

    def test_a_type_outside_a_mixed_tournament(self, tmp_path):
        first = {"scenario": DUEL, "type": "duel"}
        knockout = {"name": "K", "participants": EIGHT[:2], "rounds": [first]}
        said = refused(tmp_path, knockout)
        assert said.startswith("rounds 1: ") and "only a mixed tournament's rounds have a type" in said
        for data in (points("free_for_all", rounds=[typed("free_for_all")]), points("agility", rounds=[typed("duel")])):
            assert refused(tmp_path, data).startswith("rounds 1: ")

    def test_team_sizes_and_other_types(self, tmp_path):
        assert refused(tmp_path, points("mixed", 4, [typed("duel", team_size=2)])).startswith("rounds 1: ")
        assert refused(tmp_path, points("mixed", 4, [typed("random_teams")])).startswith("rounds 1: ")
        assert refused(tmp_path, points("mixed", 4, [typed("random_teams", team_size=1)])).startswith("rounds 1: ")
        assert refused(tmp_path, points("mixed", 4, [typed("random_teams", team_size=4)])).startswith("rounds 1: ")

    @pytest.mark.parametrize(("fmt", "low", "high"), [("free_for_all", 2, 16), ("agility", 2, 32), ("mixed", 2, 16)])
    def test_sizes_and_round_counts(self, fmt, low, high):
        rounds = {"free_for_all": [FFA], "agility": [COURSE], "mixed": [typed("agility")]}[fmt]

        def errors(n: int, rounds=rounds, **over) -> list[str]:
            return S.tournament_errors(points(fmt, rounds=rounds, participants=[EIGHT[0]] * n, **over))

        assert errors(low) == errors(high) == errors(4, rounds * 20) == []
        assert errors(low - 1)[0].startswith("participants: ") and errors(high + 1)[0].startswith("participants: ")
        assert errors(4, [])[0].startswith("rounds") and errors(4, rounds * 21)[0].startswith("rounds")
        assert any("playoff" in e for e in errors(4, playoff=2, playoff_rounds=[DUEL]))

    @pytest.mark.parametrize("name", ["points_free_for_all", "points_teams", "points_agility", "points_mixed"])
    def test_the_fixture_tournaments_load(self, name):
        rec = T.load_tournament(T.find_tournament(name, R.TOURNAMENTS_PATH))
        assert rec["format"] in S.POINTS_FORMATS and len(rec["round_types"]) == len(rec["rounds"])


# =========================================================================== eligibility


SIDES = ("red", "blue", "green", "yellow", "white", "black")


def arena(slots: list[tuple[str, int]], **over) -> dict:
    """A scenario on the arena with `n` slots on each (side, n)."""
    at = iter([x, y] for y in range(1, 9) for x in range(1, 9))
    places = [{"label": f"{side} {i}", "side": side, "at": next(at)} for side, n in slots for i in range(n)]
    return {"name": "Crowd", "map": "arena.json", "slots": places, **over}


def course(**over) -> dict:
    return json.loads((R.SCENARIOS_PATH / f"{COURSE}.json").read_text(encoding="utf-8")) | over


def problems(tmp_path, data, kind, sides=2, size=1) -> list[str]:
    path = write(tmp_path / "scenarios" / "s.json", data)
    return B.scenario_tournament_problems(data, path, team_size=size, kind=kind, sides=sides)


class TestEligibility:
    def test_twelve_slots_for_six(self, tmp_path):
        twelve = arena([(f"side{i}", 1) for i in range(12)])
        assert problems(tmp_path, twelve, "free_for_all", 6) == []
        path = write(tmp_path / "tournaments" / "twelve.json", twelve)
        assert load(tmp_path, points("free_for_all", 6, [path.name]))["rounds"] == [str(path.resolve())]

    def test_a_duel_for_three(self, tmp_path):
        said = refused(tmp_path, points("free_for_all", 3, [DUEL]))
        assert said == "rounds 1: tournament_duel: needs slots on at least 3 sides"

    def test_two_random_teams_of_three(self, tmp_path):
        path = write(tmp_path / "tournaments" / "threes.json", arena([("red", 3), ("blue", 3)]))
        rounds = [typed("random_teams", team_size=3) | {"scenario": path.name}]
        assert load(tmp_path, points("mixed", 6, rounds))["round_team_sizes"] == [3]

    def test_too_few_slots_for_a_team(self, tmp_path):
        assert problems(tmp_path, arena([("red", 2), ("blue", 1)]), "random_teams", 2, 2) == [
            "needs at least 2 slots on each side"
        ]

    def test_a_crowds_objectives_and_presets(self, tmp_path):
        slots = [(side, 1) for side in SIDES[:3]]
        last = [{"type": "last_side", "side": side} for side in SIDES[:3]]
        assert problems(tmp_path, arena(slots, objectives=last), "free_for_all", 3) == []
        assert problems(tmp_path, arena(slots, objectives=last[:2]), "free_for_all", 3)
        prize = [*last, {"type": "reach", "side": "red", "zone": [1, 1, 2, 2]}]
        assert problems(tmp_path, arena(slots, objectives=prize), "free_for_all", 3)
        dog = {"creature": "wolf", "side": "dogs", "at": [8, 8]}
        assert problems(tmp_path, arena(slots, fighters=[dog]), "free_for_all", 3)

    def test_no_finish_line(self, tmp_path):
        assert refused(tmp_path, points("agility", rounds=[DUEL])).endswith("needs a finish objective")

    def test_a_course_with_guards(self, tmp_path):
        def guard(side: str, x: int) -> dict:
            return {"creature": "wolf", "side": side, "at": [x, 3]}

        guards = [guard("guards", 5), guard("guards", 6)]
        assert problems(tmp_path, course(fighters=guards), "agility", 1) == []
        said = problems(tmp_path, course(fighters=[guard("players", 5)]), "agility", 1)
        assert said and "would be a runner too" in said[0]

    def test_a_duel_round_in_a_mixed_tournament(self, tmp_path):
        rounds = [typed("duel") | {"scenario": "tournament_teams"}]
        assert refused(tmp_path, points("mixed", rounds=rounds)).endswith(
            "needs exactly two slots on two different sides"
        )


# =========================================================================== the ladder


def test_eight_places():
    assert T.ladder(8) == [0, 1, 2, 3, 5, 8, 13, 21] and T.pot(8) == 53
    assert T.ladder(1) == [0] and T.ladder(2) == [0, 1]


def test_run_points_share_the_better_place():
    def runs(**turns) -> list[dict]:
        return [{"slots": [n], "turns": t} for n, t in turns.items()]

    assert T.run_points(runs(A=7, B=5, C=None)) == {"B": 2, "A": 1, "C": 0}
    assert T.run_points(runs(A=6, B=6, C=8, D=9)) == {"A": 3, "B": 3, "C": 1, "D": 0}
    assert T.run_points(runs(A=None, B=None)) == {"A": 0, "B": 0}


# =========================================================================== the order of falling


@pytest.fixture
def crowd(make_char):
    """`crowd("A", "B")`: fighters of 30 max HP, a side each, and a scenario state that keeps the order of falling."""

    def make(*names: str):
        chars = {n: make_char(n, current={"hp": 30, "max_hp": 30}) for n in names}
        sides = {R.fid(c): n.lower() for n, c in chars.items()}
        state = OB.ScenarioState()
        state.start(list(chars.values()), sides)
        state.fallen = []
        return chars, sides, state

    return make


def falls(c, hp: int = 0) -> None:
    R.st(c)["hp"] = hp
    R.st(c)["conditions"] = {"down": None, "unconscious": None}


def gets_up(c) -> None:
    R.st(c)["hp"] = 5
    R.st(c)["conditions"] = {}


def tick(chars, sides, state, turn: int) -> None:
    OB.check_outcome([], list(chars.values()), None, sides, state, turn=turn)


def fallen(state) -> list[str]:
    return [f["id"] for f in state.fallen]


class TestFallen:
    def test_back_on_their_feet(self, crowd):
        chars, sides, state = crowd("Aida", "Zoie", "Pete")
        falls(chars["Aida"])
        tick(chars, sides, state, 1)
        assert fallen(state) == ["Aida"]
        falls(chars["Zoie"])
        tick(chars, sides, state, 2)
        gets_up(chars["Aida"])
        tick(chars, sides, state, 3)
        assert fallen(state) == ["Zoie"]
        falls(chars["Aida"])
        state.round = 2
        tick(chars, sides, state, 4)
        assert [(f["id"], f["round"], f["turn"]) for f in state.fallen] == [("Zoie", 1, 2), ("Aida", 2, 4)]

    def test_gone_from_the_fight(self, crowd):
        chars, sides, state = crowd("Aida", "Zoie")
        del chars["Zoie"]
        tick(chars, sides, state, 1)
        assert fallen(state) == ["Zoie"]

    def test_saved_with_the_fight(self, crowd):
        chars, sides, state = crowd("Aida", "Zoie", "Pete")
        falls(chars["Zoie"])
        tick(chars, sides, state, 1)
        back = OB.ScenarioState.from_json(json.loads(json.dumps(state.to_json())))
        assert back.fallen == state.fallen and fallen(back) == ["Zoie"]

    def test_other_fights_dont_keep_it(self, crowd):
        chars, sides, _ = crowd("Aida", "Zoie")
        state = OB.ScenarioState()
        state.start(list(chars.values()), sides)
        falls(chars["Zoie"])
        tick(chars, sides, state, 1)
        assert state.fallen is None and "fallen" not in state.to_json()


class TestPlaces:
    """T.fall_places() on the order the scenario state kept."""

    def placed(self, crowd, falls_by_turn, *, teams=None, hp=None) -> list[str]:
        names = sorted({n for turn in falls_by_turn for n in turn} | set(hp or {}) | {"C"})
        chars, sides, state = crowd(*names)
        for n, left in (hp or {}).items():
            R.st(chars[n])["hp"] = left
        for turn, down in enumerate(falls_by_turn, 1):
            for n, left in down.items():
                falls(chars[n], left)
            tick(chars, sides, state, turn)
        groups = {t: [chars[n] for n in ns] for t, ns in (teams or {n: [n] for n in names}).items()}
        return T.fall_places(state.fallen, groups, T.random.Random(1))

    def points(self, places: list[str]) -> dict[str, int]:
        return dict(zip(places, reversed(T.ladder(len(places))), strict=True))

    def test_four_alone(self, crowd):
        places = self.placed(crowd, [{"B": 0}, {"D": -3}, {"A": 0}])
        assert self.points(places) == {"B": 0, "D": 1, "A": 2, "C": 3}

    def test_teams_at_once(self, crowd):
        teams = {"Night Shift": ["A", "C"], "The Pack": ["D", "E"], "Regulars": ["F", "G"]}
        order = [{"A": 0}, {"D": 0}, {"E": 0}, {"F": 0}, {"G": 0}]
        places = self.placed(crowd, order, teams=teams)
        assert self.points(places) == {"The Pack": 0, "Regulars": 1, "Night Shift": 2}

    def test_time(self, crowd):
        places = self.placed(crowd, [{"B": 0}, {"D": 0}], hp={"A": 20, "C": 10})
        assert self.points(places) == {"B": 0, "D": 1, "C": 2, "A": 3}

    def test_two_in_one_turn(self, crowd):
        places = self.placed(crowd, [{"B": -2, "D": -9}])
        assert places == ["C", "B", "D"]

    def test_level_by_a_coin(self, crowd):
        chars, _, state = crowd("A", "B", "C", "D")
        groups = {n: [c] for n, c in chars.items()}
        orders = {tuple(T.fall_places(state.fallen, groups, T.random.Random(k))) for k in range(30)}
        assert len(orders) > 5
        assert T.fall_places([], groups, T.random.Random(4)) == T.fall_places([], groups, T.random.Random(4))


# =========================================================================== a free for all


class TestFreeForAll:
    def test_a_side_each(self, tmp_path):
        state = started(tmp_path, points("free_for_all", 4, [FFA] * 2))
        drawn = state.entrant_sides(0, 0)
        assert set(drawn) == set(state.entrant_names()) and len(set(drawn.values())) == 4
        m = state.open_match(0, 0)
        assert {m["sides"][one(state, e)]: e for e in drawn} == {side: e for e, side in drawn.items()}
        assert len(m["scenario"]["slots"]) == 4
        others = [started(tmp_path, points("free_for_all", 4, seed=k), f"t{k}").entrant_sides(0, 0) for k in range(8)]
        assert len({tuple(d.items()) for d in others}) > 1  # drawn, not in order

    def test_teams_take_the_first_slots_of_their_side(self, tmp_path):
        state = started(tmp_path, points("free_for_all", rounds=[FFA] * 2, teams=CREWS))
        m = state.open_match(0, 0)
        assert len(m["names"]) == 6 and {len(v) for v in m["fighters"].values()} == {2}
        for e, side in state.entrant_sides(0, 0).items():
            labels = [s["label"] for s in m["scenario"]["slots"] if s["side"] == side]
            ids = [n for n, s in zip(m["names"], m["scenario"]["slots"], strict=True) if s["side"] == side]
            assert labels == [side.capitalize(), f"{side.capitalize()} mate"] and ids == state.members(e)
        # a team short of a member takes the first slot
        killed = {state.members("The Pack")[0]: DEAD}
        place(state, ["Night Shift", "Regulars", "The Pack"], killed)
        again = state.open_match(1, 0)
        assert again["fighters"]["The Pack"] == [state.members("The Pack")[1]]
        assert got(state, 0) == {"Night Shift": 2, "Regulars": 1, "The Pack": 0}

    def test_a_death_in_round_one(self, tmp_path):
        state = started(tmp_path, points("free_for_all", 4, [FFA] * 2))
        names = state.entrant_names()
        place(state, names, {one(state, names[3]): DEAD})
        assert sorted(state.match(1, 0)["slots"]) == sorted(names[:3])
        place(state, names[:3])
        assert got(state, 1) == dict(zip(names, (2, 1, 0, 0), strict=True))
        row = next(r for r in state.points_table() if r["entrant"] == names[3])
        assert row["rounds"] == [0, 0]

    def test_finished_off_after_the_outcome(self, tmp_path):
        rounds = [{"scenario": FFA, "high_risk": 1}, FFA]
        state = started(tmp_path, points("free_for_all", 4, rounds, full_recovery=True))
        names = state.entrant_names()
        place(state, names, {one(state, names[0]): DEAD})
        assert got(state, 0)[names[0]] == 3 and state.killed == [one(state, names[0])]
        assert names[0] not in state.match(1, 0)["slots"]


# =========================================================================== an agility round


class TestAgility:
    def test_three_runs(self, tmp_path):
        state = started(tmp_path, points("agility", 3, [COURSE] * 2))
        assert [len(m["slots"]) for m in state.stages[0]["matches"]] == [1, 1, 1]
        a, b, c = state.entrant_names()
        run(state, {a: 7, b: 5, c: None})
        assert got(state, 0) == {b: 2, a: 1, c: 0} and state.stages[0]["first"] == [b]

    def test_the_same_time(self, tmp_path):
        state = started(tmp_path, points("agility", 4, [COURSE] * 2))
        a, b, c, d = state.entrant_names()
        run(state, {a: 6, b: 6, c: 8, d: 9})
        assert got(state, 0) == {a: 3, b: 3, c: 1, d: 0} and sorted(state.stages[0]["first"]) == sorted([a, b])

    def test_alone_in_the_first_slot(self, tmp_path):
        state = started(tmp_path, points("agility", 3))
        m = state.open_match(0, 1)
        runner = state.match(0, 1)["slots"][0]
        assert m["names"] == [one(state, runner)]
        assert [s["label"] for s in m["scenario"]["slots"]] == ["Runner 1"]

    def test_the_order_is_drawn(self, tmp_path):
        orders = {
            tuple(m["slots"][0] for m in started(tmp_path, points("agility", 4, seed=k), f"t{k}").stages[0]["matches"])
            for k in range(8)
        }
        assert len(orders) > 1

    def test_quit_between_runs(self, tmp_path):
        state = started(tmp_path, points("agility", 4))
        for mi, turns in enumerate((6, None)):
            state.record_run(0, mi, turns, WIN, {})
        back = T.TournamentState.load(state.folder)
        assert [m.get("turns") for m in back.stages[0]["matches"][:2]] == [6, None]
        assert [T.decided(m) for m in back.stages[0]["matches"]] == [True, True, False, False]
        assert back.next_match() == (0, 2)
        assert "points" not in back.stages[0]


# =========================================================================== a mixed tournament


class TestMixed:
    def test_four_duels(self, tmp_path):
        state = started(tmp_path, points("mixed", 8, [typed("duel")] * 2))
        winners = {m["slots"][0] for m in state.stages[0]["matches"]}
        duels(state)
        assert got(state, 0) == {e: 13 if e in winners else 0 for e in state.entrant_names()} and len(winners) == 4
        assert set(state.stages[0]["first"]) == winners

    def test_two_teams_of_four(self, tmp_path):
        path = write(tmp_path / "tournaments" / "fours.json", arena([("red", 4), ("blue", 4)]))
        rounds = [typed("random_teams", team_size=4) | {"scenario": path.name}] * 2
        state = started(tmp_path, points("mixed", 8, rounds))
        first = {state.name_of(n) for n in state.members("Team Two", 0)}
        place(state, ["Team Two", "Team One"], {one(state, next(iter(first))): BASE | {"hp": -3}})
        assert got(state, 0) == {e: 13 if e in first else 0 for e in state.entrant_names()} and len(first) == 4

    def test_three_teams_of_two(self, tmp_path):
        state = started(tmp_path, points("mixed", 6, [typed("random_teams", team_size=2)] * 2))
        assert T.pot(6) == 19 and [t["name"] for t in state.stages[0]["teams"]] == [
            "Team One",
            "Team Two",
            "Team Three",
        ]
        places = ["Team Three", "Team One", "Team Two"]
        teams = [[state.name_of(n) for n in state.members(t, 0)] for t in places]
        place(state, places)
        assert [[got(state, 0)[e] for e in team] for team in teams] == [[6, 6], [3, 3], [0, 0]]
        assert sorted(state.stages[0]["first"]) == sorted(teams[0])

    def test_new_teams(self, tmp_path):
        def teams(folder: str) -> list:
            state = started(tmp_path, points("mixed", 6, [typed("random_teams", team_size=2)] * 2), folder)
            place(state, ["Team One", "Team Two", "Team Three"])
            place(state, ["Team One", "Team Two", "Team Three"])
            return [[set(t["members"]) for t in s["teams"]] for s in state.stages]

        first, second = teams("a")
        assert [first, second] == teams("b")
        assert first != second

    def test_one_short(self, tmp_path):
        path = write(tmp_path / "tournaments" / "fours.json", arena([("red", 4), ("blue", 4)]))
        rounds = [typed("duel"), typed("random_teams", team_size=4) | {"scenario": path.name}]
        state = started(tmp_path, points("mixed", 8, rounds))
        loser = state.match(0, 0)["slots"][1]
        duels(state, statuses={one(state, loser): DEAD})
        assert sorted(len(t["members"]) for t in state.stages[1]["teams"]) == [3, 4]
        assert one(state, loser) not in [n for t in state.stages[1]["teams"] for n in t["members"]]
        assert len(state.open_match(1, 0)["names"]) == 7

    def test_five_in_a_duel_round(self, tmp_path):
        state = started(tmp_path, points("mixed", 5, [typed("duel")] * 5))
        for _ in range(5):
            assert len(state.stages[-1]["matches"]) == 2
            duels(state)
        byes = [s["bye"] for s in state.stages]
        assert byes[0] != byes[1] and Counter(byes) == Counter(state.entrant_names())  # each once before any twice
        assert all(got(state, i)[bye] == 0 for i, bye in enumerate(byes))

    def test_a_round_of_each_type_saved_halfway(self, tmp_path):
        """Loaded back after every round, a mixed tournament goes on as the one never closed."""

        def play(folder: str, *, reload: bool) -> dict:
            rounds = [typed("free_for_all"), typed("duel"), typed("agility"), typed("random_teams", team_size=2)]
            state = started(tmp_path, points("mixed", 6, rounds), folder)
            names = state.entrant_names()
            for k in range(4):
                if k == 0:
                    place(state, names)
                elif k == 1:
                    duels(state)
                elif k == 2:
                    run(state, {e: 5 + i for i, e in enumerate(names)})
                else:
                    place(state, [t["name"] for t in state.stages[3]["teams"]])
                if reload:
                    state = T.TournamentState.load(state.folder)
            return state.to_json()

        whole, halves = play("a", reload=False), play("b", reload=True)
        assert whole["winner"] and json.loads(json.dumps(whole)) == halves


# =========================================================================== the table


class TestTable:
    def test_over_three_rounds(self, tmp_path):
        state = started(tmp_path, points("agility", 4, [COURSE] * 3))
        a, b, c, d = state.entrant_names()
        for order in ((a, b, c, d), (b, c, d, a), (c, a, b, d)):  # A 3, 0, 2; B 2, 3, 1
            assert state.winner is None
            run(state, {e: 5 + i for i, e in enumerate(order)})
        rows = {r["entrant"]: r for r in state.points_table()}
        assert rows[a]["rounds"] == [3, 0, 2] and rows[b]["rounds"] == [2, 3, 1]
        assert state.winner == b and rows[b]["points"] == 6

    def test_level_at_the_top(self, tmp_path):
        state = started(tmp_path, points("free_for_all", 4, [FFA] * 3))
        a, b, c, d = state.entrant_names()
        place(state, [b, a, c, d])
        place(state, [b, c, a, d])
        place(state, [a, c, d, b])  # A 2+1+3 once first, B 3+3+0 twice
        top = state.points_table()[:2]
        assert [(r["entrant"], r["points"], r["first"]) for r in top] == [(b, 6, 2), (a, 6, 1)]
        assert state.winner == b

    def test_level_to_the_end_by_a_coin(self, tmp_path):
        state = started(tmp_path, points("agility", 2, [COURSE] * 2))
        a, b = state.entrant_names()
        run(state, {a: 5, b: 5})
        assert [r["entrant"] for r in state.points_table()] == sorted([a, b]) and state.tiebreak is None
        run(state, {a: 7, b: 7})
        assert state.winner == state.tiebreak[0] == state.points_table()[0]["entrant"]
        assert T.TournamentState.load(state.folder).winner == state.winner

    def test_nobody_left_to_fight(self, tmp_path):
        state = started(tmp_path, points("mixed", 3, [typed("free_for_all")] * 4))
        a, b, c = state.entrant_names()
        place(state, [a, b, c], {one(state, c): DEAD})
        place(state, [a, b], {one(state, a): DEAD})
        assert [s.get("skipped", False) for s in state.stages] == [False, False, True, True]
        assert state.stages[2]["matches"] == [] and got(state, 2) == got(state, 3) == {}
        assert state.winner == a  # dead, and the winner
        assert state.points_table()[0]["rounds"] == [2, 1, None, None]


# =========================================================================== soil and tears, in every format


KNOCKOUT = {"name": "K", "seed": 7, "participants": EIGHT, "rounds": [DUEL] * 3}
ROBIN = {"name": "R", "seed": 7, "format": "round_robin", "participants": EIGHT[:4], "rounds": [DUEL] * 3}
FORMATS = {
    "knockout": KNOCKOUT,
    "round_robin": ROBIN,
    "free_for_all": points("free_for_all", 4, [FFA] * 3),
    "agility": points("agility", 4, [COURSE] * 3),
    "mixed": points("mixed", 4, [typed("duel"), typed("random_teams", team_size=2), typed("agility")]),
}


def rip(number: int) -> dict:
    """A tear as a hit leaves it, the cell it was made on included."""
    return {"seed": number, "at": [number, 1]}


def finish_stage(state, statuses) -> None:
    """The current round played to its end (the first entrants win), each fighter left as `statuses` say."""
    si = len(state.stages) - 1
    for mi, m in enumerate(list(state.stages[si]["matches"])):
        ids = {n: statuses[n] for e in m["slots"] for n in state.members(e, si)}
        if state.match_type(si) == S.AGILITY:
            state.record_run(si, mi, 5 + mi, WIN, ids)
        elif state.match_type(si) == S.DUEL:
            state.record_result(si, mi, m["slots"][0], WIN, ids)
        else:
            state.record_places(si, mi, m["slots"], WIN, ids)


@pytest.mark.parametrize("full", [False, True])
@pytest.mark.parametrize("name", FORMATS)
def test_through_a_tournament(tmp_path, name, full):
    """Soil gone before every round, tears kept and adding up, with either recovery and after a save and a load."""
    state = started(tmp_path, FORMATS[name] | {"full_recovery": full})
    for k in range(3):
        si = len(state.stages) - 1
        left = {}
        for mi, m in enumerate(state.stages[si]["matches"]):
            fight = state.open_match(si, mi)["session"]
            for n in (n for e in m["slots"] for n in state.members(e, si)):
                start = fight.state.fighters.get(n) or R.fresh_status(R.load(state.sheet_for(n)))
                rips = start.get("rips") or []
                assert [r["seed"] for r in rips] == list(range(1, k + 1)), (k, n)
                assert all("at" not in r for r in rips) and "soil" not in start
                hurt = {"hp": start["hp"] - 4, "soil": {"blood": 9 + k, "acid": 3}, "rips": [*rips, rip(k + 1)]}
                left[n] = json.loads(json.dumps(start)) | hurt
        finish_stage(state, left)
        state = T.TournamentState.load(state.folder)
    assert state.winner


def test_full_recovery_of_the_dead(tmp_path):
    """torn-clothes, "Full recovery": dead with two rips, then full HP, no condition, the same two rips."""
    state = started(tmp_path, ROBIN | {"full_recovery": True})
    a = state.match(0, 0)["slots"][0]
    fid = one(state, a)
    top = R.fresh_status(R.load(state.sheet_for(fid)))
    dead = top | {"hp": -99, "knockdowns": 2, "stamina": 0, "conditions": {"down": None, "bleeding": {"turns": 2}},
                  "soil": {"blood": 8}, "rips": [rip(1), rip(2)]}  # fmt: skip
    finish_stage(state, {n: (dead if n == fid else top) for n in (f["id"] for f in state.fighter_records())})
    mi = next(i for i, m in enumerate(state.stages[1]["matches"]) if a in m["slots"])
    now = state.open_match(1, mi)["session"].state.fighters[fid]
    assert (now["hp"], now["stamina"], now.get("knockdowns", 0)) == (top["max_hp"], top["max_stamina"], 0)
    assert now["conditions"] == {} and "soil" not in now
    assert now["rips"] == [{"seed": 1}, {"seed": 2}]


def test_unknown_formats_are_named(tmp_path):
    said = refused(tmp_path, points("free_for_all") | {"format": "league"})
    assert re.search("knockout.*round_robin.*free_for_all.*agility.*mixed", said), said


def test_sheets_are_never_written(tmp_path):
    sheet = Path(R.FIGHTERS_PATH) / "aida_grassi.json"
    before = sheet.read_bytes()
    state = started(tmp_path, points("free_for_all", 2, [FFA] * 2))
    state.open_match(0, 0)
    place(state, state.entrant_names(), {"aida_grassi": BASE | {"rips": [rip(1)]}})
    assert sheet.read_bytes() == before
