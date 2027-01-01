"""Tournaments: files and their lint, eligible scenarios, the draw, a match's winner, the tiebreak,
recovery between rounds, the state and its control, and a whole tournament played by the AI.

Tournament files live in tmp_path; their sheets and scenarios are the fixtures' (`fighters/x.json` resolves under
paths.DATA, `tournament_duel` is the fixtures' eligible duel on the small arena)."""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

import pytest

from fights.present.fight import setup as PF_SETUP
from fights.present.start import runs as PS_RUNS
from fights import fight as F
from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import events as EV
from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import tournament as T
from conftest import Dice, status
from invariants import check_chars

DUEL = "tournament_duel"
FOUR = [
    {"sheet": "fighters/aida_grassi.json"},
    {"sheet": "fighters/zoie_ross.json", "auto": True},
    {"creature": "wolf", "auto": True},
    {"sheet": "fighters/pete_rammer.json"},
]
EIGHT = [
    {"sheet": f"fighters/{n}.json"}
    for n in (
        "aida_grassi",
        "aria_calder",
        "britney_rogers",
        "daisy_murray",
        "hatsumi_masane",
        "irina_prikhodko",
        "julia_hartman",
        "lola_corredor",
    )
]


def write(path: Path, data) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, indent=2), encoding="utf-8")
    return path


def cup(**over) -> dict:
    data = {"name": "Test Cup", "seed": 7, "participants": FOUR, "rounds": [DUEL, DUEL]}
    data.update(over)
    return data


def tfile(tmp_path, **over) -> Path:
    return write(tmp_path / "tournaments" / "test_cup.json", cup(**over))


def duel(**over) -> dict:
    """An eligible two-slot scenario on the arena (red and blue, last side by default)."""
    data = {
        "name": "Duel",
        "map": "arena.json",
        "slots": [{"label": "Red", "side": "red", "at": [2, 2]}, {"label": "Blue", "side": "blue", "at": [7, 7]}],
    }
    data.update(over)
    return data


def problems(data, tmp_path):
    return B.scenario_tournament_problems(data, write(tmp_path / "scenarios" / "s.json", data))


def started(tmp_path, data=None, **kw) -> T.TournamentState:
    path = write(tmp_path / "tournaments" / "t.json", data or cup())
    return T.TournamentState.start(tmp_path / "tour", T.load_tournament(path), **kw)


def one(state: T.TournamentState, entrant: str) -> str:
    """A participant's fighter: the id of the one member of the entrant `entrant` (entrants are names)."""
    (fid,) = state.members(entrant)
    return fid


def win_all(state: T.TournamentState, pick=lambda m: m["slots"][0]) -> None:
    """Every match of the current stage won by `pick(match)`, by an objective, statuses untouched."""
    si = len(state.stages) - 1
    for mi, m in enumerate(state.stages[si]["matches"]):
        state.record_result(si, mi, pick(m), {"type": "last_side", "text": "Red win: x"}, {})


# =========================================================================== files


class TestFiles:
    def test_four_participants_two_rounds(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path))
        assert [p["name"] for p in rec["fighters"]] == ["Aida Grassi", "Zoie Ross", "Wolf", "Pete Rammer"]
        assert [p["auto"] for p in rec["fighters"]] == [False, True, True, False]
        assert all(Path(r).is_absolute() and Path(r).stem == DUEL for r in rec["rounds"])
        assert Path(rec["fighters"][0]["sheet"]).is_absolute()
        state = T.TournamentState.start(tmp_path / "tour", rec)
        assert len(state.stages[0]["matches"]) == 2
        win_all(state)
        assert len(state.stages[1]["matches"]) == 1

    def test_not_a_power_of_two(self, tmp_path):
        six = [*FOUR, {"creature": "rat"}, {"creature": "bear"}]
        with pytest.raises(SystemExit, match=re.escape("participants: 6 is not a power of 2 (2, 4, 8, 16 or 32)")):
            T.load_tournament(tfile(tmp_path, participants=six))

    def test_wrong_number_of_rounds(self, tmp_path):
        with pytest.raises(SystemExit, match=re.escape("rounds: 8 participants need 3 rounds, got 2")):
            T.load_tournament(tfile(tmp_path, participants=EIGHT))

    def test_both_sheet_and_creature(self):
        people = [FOUR[0], {"sheet": "fighters/zoie_ross.json", "creature": "wolf"}, *FOUR[2:]]
        assert S.tournament_error(cup(participants=people)) == "participants 2: give a sheet or a creature, not both"
        assert "participants 2: give a sheet or a creature" in S.tournament_errors(
            cup(participants=[FOUR[0], {}, *FOUR[2:]])
        )

    def test_an_unknown_creature(self, tmp_path):
        people = [*FOUR[:2], {"creature": "dragon"}, FOUR[3]]
        assert "participants 3: unknown creature 'dragon'" in B.tournament_errors(cup(participants=people))

    def test_schema_messages(self):
        assert S.tournament_errors(cup(round_limit=0)) == ["round_limit must be an integer >= 1"]
        assert S.tournament_errors(cup(colour="red")) == ["unknown fields ['colour']"]
        assert S.tournament_errors(cup(_note="fine")) == []
        assert S.tournament_errors(cup(participants=[{"creature": "wolf", "x": 1}, *FOUR[1:]])) == [
            "participants 1: unknown fields ['x']"
        ]
        assert S.tournament_errors(cup(participants=FOUR[:1], rounds=[])) == [
            "participants: 1 is not 2, 4, 8, 16 or 32"
        ]
        assert S.tournament_errors([]) == ["a tournament must be a JSON object"]
        assert S.TOURNAMENT_FIELDS == {
            "name",
            "seed",
            "round_limit",
            "format",
            "full_recovery",
            "participants",
            "teams",
            "rounds",
            "playoff",
            "playoff_rounds",
        }
        assert S.TEAM_FIELDS == {"name", "members"}
        assert S.PARTICIPANT_FIELDS == {"sheet", "creature", "auto"}

    def test_two_participants_one_round(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path, participants=FOUR[:2], rounds=[DUEL]))
        assert len(rec["rounds"]) == 1

    def test_names_are_numbered(self, tmp_path):
        people = [{"creature": "wolf"}, {"creature": "wolf"}, FOUR[0], FOUR[0]]
        rec = T.load_tournament(tfile(tmp_path, participants=people))
        assert [p["name"] for p in rec["fighters"]] == ["Wolf", "Wolf 2", "Aida Grassi", "Aida Grassi 2"]
        assert T.numbered(["A", "A", "A", "B"]) == ["A", "A 2", "A 3", "B"]

    def test_missing_files(self, tmp_path):
        people = [{"sheet": "fighters/nobody.json"}, *FOUR[1:]]
        errors = B.tournament_errors(cup(participants=people, rounds=[DUEL, "no_such"]))
        assert errors == ["participants 1: sheet 'fighters/nobody.json' not found", "rounds 2: no scenario 'no_such'"]

    def test_an_ineligible_round(self, tmp_path):
        with pytest.raises(
            SystemExit, match=re.escape("rounds 1: dogs_in_the_alley: needs exactly two slots on two different sides")
        ):
            T.load_tournament(tfile(tmp_path, rounds=["dogs_in_the_alley", DUEL]))

    def test_a_round_relative_to_the_tournament(self, tmp_path):
        write(tmp_path / "tournaments" / "duel_here.json", duel())
        rec = T.load_tournament(tfile(tmp_path, rounds=["duel_here.json", "Tournament Duel"]))
        assert Path(rec["rounds"][0]) == (tmp_path / "tournaments" / "duel_here.json").resolve()
        assert Path(rec["rounds"][1]).stem == DUEL

    def test_catalog_and_find(self, tmp_path):
        folder = tmp_path / "tournaments"
        tfile(tmp_path)
        write(folder / "broken.json", "{nope")
        cat = T.tournament_catalog(folder)
        assert [Path(e["path"]).name for e in cat] == ["broken.json", "test_cup.json"]
        assert cat[0]["tournament"] is None and "invalid JSON" in cat[0]["error"]
        assert cat[1]["tournament"]["name"] == "Test Cup"
        assert T.find_tournament("test cup", folder) == str((folder / "test_cup.json").resolve())
        assert T.find_tournament("TEST_CUP", folder) == str((folder / "test_cup.json").resolve())
        assert T.find_tournament("nothing", folder) is None

    def test_the_fixture_cup_loads(self):
        rec = T.load_tournament(T.find_tournament("back_alley_cup", R.TOURNAMENTS_PATH))
        assert rec["name"] == "Back Alley Cup" and len(rec["fighters"]) == 4


# =========================================================================== eligibility


class TestEligibility:
    def test_a_death_match(self, tmp_path):
        assert problems(duel(), tmp_path) == []
        objectives = [{"type": "last_side", "side": "red"}, {"type": "last_side", "side": "blue"}]
        assert problems(duel(objectives=objectives), tmp_path) == []

    def test_one_slot_side(self, tmp_path):
        slots = [{"label": "A", "side": "players", "at": [2, 2]}, {"label": "B", "side": "players", "at": [7, 7]}]
        assert problems(duel(slots=slots), tmp_path) == [B.TWO_SLOTS]
        assert B.TWO_SLOTS == "needs exactly two slots on two different sides"

    def test_slot_counts_and_sides(self, tmp_path):
        three = duel()["slots"] + [{"label": "C", "side": "green", "at": [5, 5]}]
        assert problems(duel(slots=three), tmp_path) == [B.TWO_SLOTS]
        no_side = [duel()["slots"][0], {"label": "B", "at": [7, 7]}]
        assert problems(duel(slots=no_side, fighters=[{"creature": "rat", "at": [5, 5], "side": "red"}]), tmp_path) == [
            B.TWO_SLOTS
        ]

    def test_a_third_side(self, tmp_path):
        dog = [{"creature": "guard_dog", "at": [5, 5], "side": "dogs"}]
        assert problems(duel(fighters=dog), tmp_path)[0] == "preset 'Guard dog 1' is on side 'dogs'"

    def test_a_preset_on_their_own(self, tmp_path):
        rat = [{"creature": "rat", "at": [5, 5]}]
        assert problems(duel(fighters=rat), tmp_path)[0] == "preset 'Rat 1' is on their own"

    def test_fixed_presets_and_slot_side_presets_pass(self, tmp_path):
        fighters = [{"creature": "blade_trap", "at": [5, 5]}, {"creature": "rat", "at": [4, 4], "side": "red"}]
        assert problems(duel(fighters=fighters), tmp_path) == []

    def test_a_wave_on_a_third_side(self, tmp_path):
        wave = [{"when": {"round": 3}, "message": "A ghoul.", "fighters": [{"creature": "ghoul", "side": "ghoul"}]}]
        assert problems(duel(waves=wave), tmp_path) == ["wave 1: 'Ghoul 1' is on side 'ghoul'"]

    def test_objectives(self, tmp_path):
        third = [
            {"type": "last_side", "side": "red"},
            {"type": "last_side", "side": "blue"},
            {"type": "last_side", "side": "green"},
        ]
        trap = [{"creature": "blade_trap", "at": [5, 5], "side": "green"}]  # fixed: it may stand on a third side
        found = problems(duel(objectives=third, fighters=trap), tmp_path)
        assert "objective 3: side 'green' isn't a slot side" in found
        assert problems(duel(objectives=[{"type": "last_side", "side": "red"}]), tmp_path) == [
            "side 'blue' can never win"
        ]

    def test_a_protect_lets_the_other_side_win(self, tmp_path):
        fighters = [{"creature": "rat", "id": "pet", "at": [4, 4], "side": "red"}]
        objectives = [
            {"type": "survive", "side": "red", "rounds": 5},
            {"type": "protect", "side": "red", "who": ["pet"]},
        ]
        assert problems(duel(fighters=fighters, objectives=objectives), tmp_path) == []

    def test_lint_errors_first(self, tmp_path):
        found = problems(duel(map="nowhere.json"), tmp_path)
        assert found[0] == "map 'nowhere.json' not found"

    def test_the_fixture_scenarios(self):
        folder = R.SCENARIOS_PATH
        assert B.scenario_file_problems(folder / "dogs_in_the_alley.json") == [B.TWO_SLOTS]
        assert B.scenario_file_problems(folder / "wolves_in_the_park.json") == [B.TWO_SLOTS]
        assert B.scenario_file_problems(folder / "death_match.json") == ["wave 1: 'Ghoul 1' is on side 'ghoul'"]
        assert B.scenario_file_problems(folder / f"{DUEL}.json") == []


# =========================================================================== the draw


class TestDraw:
    def test_pairs(self):
        names = [f"P{i}" for i in range(8)]
        pairs = T.draw(names, random.Random(1))
        assert len(pairs) == 4 and sorted(n for p in pairs for n in p) == sorted(names)

    def test_replayed(self, tmp_path):
        def run(folder):
            state = T.TournamentState.start(
                folder, T.load_tournament(tfile(tmp_path, participants=EIGHT, rounds=[DUEL] * 3))
            )
            for _ in range(3):
                win_all(state)
            return [[m["slots"] for m in s["matches"]] for s in state.stages]

        assert run(tmp_path / "one") == run(tmp_path / "two")

    def test_the_seed_changes_the_draw(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path, participants=EIGHT, rounds=[DUEL] * 3))
        draws = {
            json.dumps(T.TournamentState.start(tmp_path / f"t{s}", rec, seed=s).stages[0]["matches"]) for s in range(6)
        }
        assert len(draws) > 1

    def test_a_random_seed_is_recorded(self, tmp_path):
        state = started(tmp_path, cup(seed=None))
        assert isinstance(state.seed, int)
        assert T.TournamentState.load(state.folder).seed == state.seed

    def test_different_rounds_new_pairs(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path, participants=EIGHT, rounds=[DUEL] * 3))
        fixed_bracket = 0
        for seed in range(8):
            state = T.TournamentState.start(tmp_path / f"t{seed}", rec, seed=seed)
            win_all(state)
            winners = [m["winner"] for m in state.stages[0]["matches"]]
            second = [set(m["slots"]) for m in state.stages[1]["matches"]]
            assert sorted(n for p in second for n in p) == sorted(winners)  # drawn among the winners
            fixed_bracket += second == [set(winners[:2]), set(winners[2:])]
        assert fixed_bracket < 8  # not always the fixed tree's pairs

    def test_slots_are_tossed(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path, participants=FOUR[:2], rounds=[DUEL]))
        firsts = {
            T.TournamentState.start(tmp_path / f"t{s}", rec, seed=s).stages[0]["matches"][0]["slots"][0]
            for s in range(12)
        }
        assert firsts == {"Aida Grassi", "Zoie Ross"}


# =========================================================================== a match and its winner


def open_first(state: T.TournamentState):
    """Match 1 of the state's stage, set up as the fight screen does (scenario_setup() in its folder)."""
    m = state.open_match(0, 0)
    grid = R.load_map(m["scenario"]["map_path"])
    chars, sides, *_ = PF_SETUP.scenario_setup(m["session"], m["scenario"], m["files"], m["folder"], grid)
    return m, chars, sides, grid


class TestMatch:
    def test_winner_of(self):
        sides = {"A": "red", "B": "blue"}
        assert T.winner_of({"side": "red", "result": "win"}, sides) == "A"
        assert T.winner_of({"side": "red", "result": "lose"}, sides) == "B"
        assert T.winner_of({"side": "ghoul", "result": "win"}, sides) is None

    def test_last_one_standing(self, tmp_path):
        state = started(tmp_path, cup(participants=FOUR[:2], rounds=[DUEL]))
        m, chars, sides, grid = open_first(state)
        red, blue = m["names"]  # their ids, in slot order
        assert sides == {red: "red", blue: "blue"} and m["sides"] == sides
        c = next(x for x in chars if R.fid(x) == blue)
        R.st(c)["hp"] = 0
        R.st(c)["conditions"]["down"] = 1
        outcome = OB.check_outcome(OB.defaults(m["scenario"]), chars, grid, sides, OB.ScenarioState())
        assert T.winner_of(outcome, m["sides"]) == red

    def test_the_match_starts_from_the_tournament_status(self, tmp_path):
        state = started(tmp_path, cup(participants=FOUR[:2], rounds=[DUEL]))
        fid = one(state, state.match(0, 0)["slots"][1])
        state.status[fid] = T.recover(status(hp=3, stamina=1) | {"max_hp": 20, "max_stamina": 10})
        _, chars, _, _ = open_first(state)
        c = next(x for x in chars if R.fid(x) == fid)
        assert R.st(c)["hp"] == 13 and R.position(c) == (7, 7)

    def test_a_creature_participant_gets_a_sheet(self, tmp_path):
        state = started(tmp_path, cup(participants=[{"creature": "wolf"}, {"creature": "wolf"}], rounds=[DUEL]))
        m, chars, _, _ = open_first(state)
        assert sorted(c["name"] for c in chars) == ["Wolf", "Wolf 2"]
        assert all(Path(f).parent == state.folder / "participants" for f in m["files"])

    def test_both_out_for_good(self, tmp_path):
        state = started(tmp_path, cup(participants=FOUR[:2], rounds=[DUEL]))
        _, chars, _, _ = open_first(state)
        assert not T.stalled(chars)
        for c in chars:
            R.st(c)["hp"] = -R.st(c)["max_hp"]
        assert all(R.dead(c) for c in chars) and T.stalled(chars)
        winner = T.tiebreak(chars[0], chars[1], random.Random(3))
        assert winner in chars
        text = T.referee_outcome("red")["text"]
        assert text == "Red win: the referee calls it for them" and not re.search(r"\d", text)
        assert T.referee_outcome("red")["type"] == "tiebreak"

    def test_the_unconscious_keep_it_going(self, tmp_path):
        state = started(tmp_path, cup(participants=FOUR[:2], rounds=[DUEL]))
        _, chars, _, _ = open_first(state)
        R.st(chars[0])["hp"] = -2
        R.st(chars[1])["conditions"]["unconscious"] = 2
        assert not T.stalled(chars)

    def test_tiebreak_by_share(self, tmp_path):
        state = started(tmp_path, cup(participants=FOUR[:2], rounds=[DUEL]))
        _, (a, b), _, _ = open_first(state)
        R.st(a)["hp"], R.st(b)["hp"] = 1, R.st(b)["max_hp"] // 2
        assert T.tiebreak(a, b, random.Random(0)) is b
        R.st(b)["hp"] = -R.st(b)["max_hp"]
        assert R.dead(b) and T.tiebreak(a, b, random.Random(0)) is a
        R.st(a)["hp"], R.st(b)["hp"] = 5, 5
        R.st(a)["max_hp"] = R.st(b)["max_hp"] = 10
        assert {T.tiebreak(a, b, random.Random(s))["name"] for s in range(20)} == {a["name"], b["name"]}

    def test_stage_names(self):
        assert [T.stage_name(i, 3) for i in range(3)] == ["Round 1 of 3", "Semifinal", "Final"]
        assert [T.stage_name(i, 1) for i in range(1)] == ["Final"]
        assert T.stage_name(0, 5) == "Round 1 of 5"


# =========================================================================== recovery


class TestRecovery:
    def test_a_hurt_winner(self):
        s = status(hp=6, stamina=2) | {"max_hp": 30, "max_stamina": 16}
        s["conditions"] = {"bleeding": 2, "wounded": 1}
        out = T.recover(s)
        assert (out["hp"], out["stamina"], out["conditions"]) == (21, 16, {})

    def test_a_winner_below_zero(self):
        assert T.recover(status(hp=-2) | {"max_hp": 30})["hp"] == 13
        assert T.recover(status(hp=-5) | {"max_hp": 30})["hp"] == 10  # how badly they went down counts
        assert T.recover(status(hp=-15) | {"max_hp": 30})["hp"] == 1  # at least 1: able to fight

    def test_never_above_the_max(self):
        assert T.recover(status(hp=25) | {"max_hp": 30})["hp"] == 30

    def test_every_key_cleared(self):
        s = status(hp=4) | {"max_hp": 20}
        s.update(
            conditions={"down": 1, "guarding": 1},
            knockdowns=1,
            holding={"name": "brick", "tags": []},
            pinned_by="B",
            submission_progress=2,
            submission_hold={"x": 1},
            submission_by="B",
            compelled={"by": "B"},
            low_hp_checked=True,
            range={"B": "clinch"},
            position=[1, 1],
            died_at=[1, 1],
            let_go=True,
        )
        out = T.recover(s)
        assert out["conditions"] == {} and out["knockdowns"] == 0 and out["holding"] is None
        assert out["low_hp_checked"] is False
        for key in (
            "pinned_by",
            "submission_progress",
            "range",
            "submission_hold",
            "submission_by",
            "compelled",
            "position",
            "died_at",
            "let_go",
        ):
            assert key not in out  # a status holds no grapple
        assert s["hp"] == 4  # the status given is left as it was

    def test_winners_recover_between_rounds_and_losers_leave(self, tmp_path):
        state = started(tmp_path)
        si = 0
        for mi, m in enumerate(state.stages[0]["matches"]):
            winner, loser = m["slots"]
            hurt = status(hp=2, stamina=0) | {"max_hp": 20, "max_stamina": 10, "conditions": {"bleeding": 1}}
            statuses = {one(state, winner): hurt, one(state, loser): status(hp=-5)}
            state.record_result(si, mi, winner, {"type": "last_side"}, statuses)
        winners = [m["winner"] for m in state.stages[0]["matches"]]
        assert sorted(state.remaining()) == sorted(winners)
        for w in winners:
            assert state.status[one(state, w)]["hp"] == 12 and state.status[one(state, w)]["conditions"] == {}
        assert sorted(state.stages[1]["matches"][0]["slots"]) == sorted(winners)
        win_all(state)
        assert state.winner == state.stages[1]["matches"][0]["slots"][0] and state.next_match() is None

    def test_sheets_are_never_written(self, tmp_path):
        before = {f: f.read_bytes() for f in (R.Path(R.SCENARIOS_PATH).parent / "fighters").glob("*.json")}
        state = started(tmp_path)
        open_first(state)
        win_all(state)
        win_all(state)
        assert {f: f.read_bytes() for f in before} == before


# =========================================================================== state and control


class TestState:
    def test_round_trip(self, tmp_path):
        state = started(tmp_path)
        state.begin(0, 1)
        back = T.TournamentState.load(state.folder)
        assert back.to_json() == state.to_json()
        assert back.current == [0, 1] and back.draws == 1

    def test_saved_at_start_outcome_and_between_rounds(self, tmp_path):
        state = started(tmp_path)
        path = state.folder / T.STATE_FILE
        assert json.loads(path.read_text(encoding="utf-8"))["stages"][0]["matches"][0]["winner"] is None
        state.begin(0, 0)
        assert json.loads(path.read_text(encoding="utf-8"))["current"] == [0, 0]
        winner = state.match(0, 0)["slots"][0]
        state.record_result(0, 0, winner, {"type": "tiebreak", "text": "Red win: x"}, {})
        saved = json.loads(path.read_text(encoding="utf-8"))
        assert saved["current"] is None and saved["stages"][0]["matches"][0]["winner"] == winner
        assert saved["stages"][0]["matches"][0]["how"] == "tiebreak"
        state.record_result(0, 1, state.match(0, 1)["slots"][0], {"type": "last_side"}, {})
        assert len(json.loads(path.read_text(encoding="utf-8"))["stages"]) == 2

    def test_the_generator_goes_on_after_a_load(self, tmp_path):
        one = started(tmp_path / "a", cup(participants=EIGHT, rounds=[DUEL] * 3))
        win_all(one)
        two = started(tmp_path / "b", cup(participants=EIGHT, rounds=[DUEL] * 3))
        two = T.TournamentState.load(two.folder)
        win_all(two)
        assert [m["slots"] for m in one.stages[1]["matches"]] == [m["slots"] for m in two.stages[1]["matches"]]
        assert one.rng().random() == two.rng().random()

    def test_quit_between_matches(self, tmp_path):
        state = started(tmp_path)
        state.begin(0, 0)
        state.record_result(0, 0, state.match(0, 0)["slots"][1], {"type": "last_side", "text": "Blue win: x"}, {})
        back = T.TournamentState.load(state.folder)
        assert back.match(0, 0)["winner"] == state.match(0, 0)["slots"][1] and back.next_match() == (0, 1)

    def test_starting_control(self, tmp_path):
        state = started(tmp_path, auto=["pete_rammer"])
        assert state.control == {"aida_grassi": "player", "zoie_ross": "ai", "wolf": "ai", "pete_rammer": "ai"}

    def test_set_control_saves_at_once_and_carries(self, tmp_path):
        state = started(tmp_path)
        assert state.set_control("zoie_ross", T.PLAYER) is True
        assert state.set_control("zoie_ross", T.PLAYER) is False
        assert T.TournamentState.load(state.folder).control["zoie_ross"] == "player"
        two = started(tmp_path / "two", cup(participants=FOUR[1:3], rounds=[DUEL]))
        two.set_control("wolf", T.PLAYER)
        two = T.TournamentState.load(two.folder)
        assert two.open_match(0, 0)["auto"] == {"zoie_ross"}

    def test_the_match_folders(self, tmp_path):
        state = started(tmp_path)
        assert state.match_folder(0, 1) == state.folder / "stage1_match2"


# =========================================================================== a whole tournament, by the AI


def play_match(state: T.TournamentState, si: int, mi: int, rng: Dice, limit: int = 12) -> str:
    """A match played to its end by the AI (every invariant checked after every turn); records it; the winner."""
    m = state.open_match(si, mi)
    sc = m["scenario"]
    grid = R.load_map(sc["map_path"])
    session = m["session"]
    chars, sides, lethal, *_ = PF_SETUP.scenario_setup(session, sc, m["files"], m["folder"], grid)
    session.set_sides(sides)
    objectives = OB.defaults(sc)
    sst = OB.ScenarioState()
    sst.start(chars, sides)
    order = sorted(
        chars,
        key=lambda c: (rng.roll("initiative", c) + R.initiative_of(c), rng.tiebreak("initiative", c)),
        reverse=True,
    )
    outcome = None
    while outcome is None:
        for actor in list(order):
            if actor not in chars:
                continue
            session.state, ev = AI.play_turn(session.state, R.fid(actor), rng, lethal)
            if ev is not None:
                if ev.has(EV.Fled):
                    chars.remove(actor)
                    session.leave(actor)
                    sst.flee(actor, sides)
                check_chars(chars, ev, grid)
            outcome = OB.check_outcome(objectives, chars, grid, sides, sst, ended_turn=actor)
            if outcome is None and T.stalled(chars):
                outcome = "tiebreak"
            if outcome is not None:
                break
        sst.round += 1
        if outcome is None and sst.round > limit:
            outcome = "tiebreak"
    by = {R.fid(c): c for c in [*chars, *order]}
    a, b = ([by[n] for n in m["fighters"][e]] for e in m["entrants"])
    if outcome == "tiebreak":
        w = T.tiebreak(a, b, state.rng())
        outcome = T.referee_outcome(m["entrant_sides"][m["entrants"][0 if w is a else 1]])
    winner = T.winner_of(outcome, m["entrant_sides"])
    state.record_result(si, mi, winner, outcome, {n: R.st(by[n]) for n in m["names"]})
    return winner


def check_recovered(state: T.TournamentState) -> None:
    """Between stages, without full recovery: every living fighter still in has between 1 HP and their max, all
    their stamina, no condition but a wound (with a knockdown) and no position."""
    for name in state.fighters_in():
        s = state.status.get(name)
        if s is None:
            continue
        assert 1 <= s["hp"] <= s["max_hp"] and s["stamina"] == s["max_stamina"]
        assert set(s["conditions"]) <= {"wounded"} and "position" not in s
        assert ("wounded" in s["conditions"]) == (s["knockdowns"] > 0)


def play_all(state: T.TournamentState, seed: int) -> int:
    """Every match played by the AI, the recovery checked whenever a stage ends; how many fights were played."""
    rng = Dice(seed)
    played = 0
    while (nxt := state.next_match()) is not None:
        stage_before = len(state.stages)
        winner = play_match(state, *nxt, rng)
        played += 1
        assert winner in state.match(*nxt)["slots"]
        if len(state.stages) > stage_before:
            check_recovered(state)
    return played


def test_a_four_participant_tournament_played_by_the_ai(tmp_path):
    state = started(tmp_path)
    assert play_all(state, 11) == 3 and state.winner in state.entrant_names()
    assert state.winner == state.stages[1]["matches"][0]["winner"]


def test_a_round_robin_with_a_playoff_played_by_the_ai(tmp_path):
    state = started(tmp_path, rr(4, playoff=2, playoff_rounds=[DUEL]))
    played = play_all(state, 5)
    walkovers = sum(m["how"] == "walkover" for s in state.stages for m in s["matches"])
    assert played + walkovers == 7 and [s["kind"] for s in state.stages] == ["matchday"] * 3 + ["playoff"]
    assert state.winner == state.stages[-1]["matches"][0]["winner"]
    assert set(state.stages[-1]["matches"][0]["slots"]) == set(state.seeds)


def test_a_team_knockout_played_by_the_ai(tmp_path):
    state = started(tmp_path, {"name": "Crews", "seed": 4, "teams": crews(4), "rounds": [TEAMS, TEAMS]})
    played = play_all(state, 3)
    walkovers = sum(m["how"] == "walkover" for s in state.stages for m in s["matches"])
    assert played + walkovers == 3 and state.winner in state.entrant_names()
    for m in (m for s in state.stages for m in s["matches"] if "sides" in m):  # each match played: two per side
        sides = list(m["sides"].values())
        assert len(set(sides)) == 2 and all(sides.count(x) <= 2 for x in sides)


# =========================================================================== formats, teams and playoffs (files)

TEAMS = "tournament_teams"
SIX = [
    {"sheet": f"fighters/{n}.json"}
    for n in ("aida_grassi", "aria_calder", "britney_rogers", "daisy_murray", "hatsumi_masane", "irina_prikhodko")
]


def team(name, *members) -> dict:
    return {"name": name, "members": list(members)}


def crews(n=4, size=2) -> list[dict]:
    """`n` teams of `size`, each member a different fixture sheet (Night 1 is Aida Grassi and Aria Calder, ...)."""
    sheets = [p["sheet"] for p in EIGHT]
    return [
        team(f"Crew {i + 1}", *({"sheet": sheets[(i * size + j) % len(sheets)]} for j in range(size))) for i in range(n)
    ]


def rr(n=4, **over) -> dict:
    """A round robin of the first `n` of EIGHT, one duel per matchday."""
    data = {
        "name": "RR Cup",
        "seed": 7,
        "format": "round_robin",
        "participants": EIGHT[:n],
        "rounds": [DUEL] * S.matchdays_needed(n),
    }
    data.update(over)
    return data


class TestFormatFiles:
    def test_a_round_robin_of_five(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path, **rr(5)))
        assert rec["format"] == "round_robin" and len(rec["rounds"]) == 5
        state = T.TournamentState.start(tmp_path / "tour", rec)
        assert len(state.schedule) == 5
        with pytest.raises(SystemExit, match=re.escape("rounds: 5 participants need 5 matchdays, got 4")):
            T.load_tournament(tfile(tmp_path, **rr(5, rounds=[DUEL] * 4)))

    def test_old_files_load_as_a_knockout_of_participants(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path))
        assert rec["format"] == "knockout" and rec["full_recovery"] is False and rec["team_size"] == 1
        assert [e["members"] for e in rec["entrants"]] == [[f["id"]] for f in rec["fighters"]]
        assert [e["name"] for e in rec["entrants"]] == ["Aida Grassi", "Zoie Ross", "Wolf", "Pete Rammer"]

    def test_round_robin_sizes(self):
        assert S.tournament_error(rr(2, rounds=[DUEL])) == "participants: a round robin needs 3 to 16, got 2"
        assert S.tournament_errors(rr(4)) == [] and S.tournament_errors(rr(3)) == []
        assert S.matchdays_needed(4) == 3 and S.matchdays_needed(5) == 5

    def test_teams_of_different_sizes(self, tmp_path):
        teams = [team("A", FOUR[0], FOUR[1]), team("B", FOUR[2], FOUR[3], EIGHT[4])]
        with pytest.raises(SystemExit, match=re.escape("teams: every team needs the same number of members (2, 3)")):
            T.load_tournament(tfile(tmp_path, participants=None, teams=teams, rounds=[TEAMS]))

    def test_two_wolves_in_two_teams(self, tmp_path):
        teams = [team("A", FOUR[0], {"creature": "wolf"}), team("B", {"creature": "wolf"}, FOUR[1])]
        data = cup(teams=teams, rounds=[TEAMS])
        del data["participants"]
        rec = T.load_tournament(write(tmp_path / "t.json", data))
        assert [f["name"] for f in rec["fighters"]] == ["Aida Grassi", "Wolf", "Wolf 2", "Zoie Ross"]
        assert [f["id"] for f in rec["fighters"]] == ["aida_grassi", "wolf", "wolf_2", "zoie_ross"]
        assert rec["entrants"] == [
            {"name": "A", "members": ["aida_grassi", "wolf"]},
            {"name": "B", "members": ["wolf_2", "zoie_ross"]},
        ]
        assert rec["team_size"] == 2 and rec["fighters"][1]["team"] == "A"

    def test_a_team_members_creature(self):
        teams = [team("A", FOUR[0], {"creature": "dragon"}), team("B", FOUR[1], FOUR[3])]
        data = {"name": "x", "teams": teams, "rounds": [TEAMS]}
        assert "teams 1: members 2: unknown creature 'dragon'" in B.tournament_errors(data)
        bad = [team("A", FOUR[0], {"sheet": "fighters/aida_grassi.json", "creature": "wolf"}), teams[1]]
        assert S.tournament_error({**data, "teams": bad}) == "teams 1: members 2: give a sheet or a creature, not both"

    def test_team_rules(self):
        data = {"name": "x", "teams": [team("A", FOUR[0], FOUR[1]), team("A", FOUR[2], FOUR[3])], "rounds": [TEAMS]}
        assert S.tournament_error(data) == "teams: two teams are named 'A'"
        assert S.tournament_error({**data, "teams": [team("A", FOUR[0]), team("B", FOUR[1])]}) == (
            "teams 1: members: a team needs at least 2 members"
        )
        named = [team("Wolf", FOUR[0], FOUR[1]), team("B", {"creature": "wolf"}, FOUR[3])]
        assert B.tournament_errors({**data, "teams": named}) == ["teams: 'Wolf' is also a fighter's name"]
        both = {**data, "teams": named, "participants": FOUR}
        assert S.tournament_error(both) == "give participants or teams, not both"
        assert S.tournament_error({"name": "x", "rounds": []}) == "give participants or teams"

    def test_a_playoff_in_a_knockout(self):
        assert S.tournament_error(cup(playoff=2, playoff_rounds=[DUEL])) == "playoff: only a round robin has a playoff"

    def test_too_big_a_playoff(self):
        assert "playoff: 4 is more than the 3 entrants" in B.tournament_errors(
            rr(3, playoff=4, playoff_rounds=[DUEL, DUEL])
        )
        assert S.tournament_error(rr(4, playoff=4, playoff_rounds=[DUEL])) == (
            "playoff_rounds: a playoff of 4 needs 2 rounds, got 1"
        )
        assert S.tournament_error(rr(4, playoff=3)) == "playoff must be 2, 4 or 8"
        assert S.tournament_error(rr(4, playoff_rounds=[DUEL])) == "playoff_rounds: only a playoff has playoff rounds"

    def test_a_playoff_round_must_be_eligible(self):
        assert B.tournament_errors(rr(4, playoff=2, playoff_rounds=["dogs_in_the_alley"])) == [
            "playoff_rounds 1: dogs_in_the_alley: needs exactly two slots on two different sides"
        ]

    def test_the_fixture_tournaments_load(self):
        for name in ("round_robin_cup", "crew_cup"):
            assert T.load_tournament(T.find_tournament(name, R.TOURNAMENTS_PATH))["entrants"]


class TestTeamEligibility:
    def test_a_duel_in_a_team_tournament(self, tmp_path):
        data = duel()
        path = write(tmp_path / "scenarios" / "s.json", data)
        assert B.scenario_tournament_problems(data, path, team_size=2) == ["needs 2 slots on each of two sides"]
        with pytest.raises(
            SystemExit, match=re.escape("rounds 1: tournament_duel: needs 2 slots on each of two sides")
        ):
            T.load_tournament(write(tmp_path / "t.json", {"name": "x", "teams": crews(2), "rounds": [DUEL]}))

    def test_a_team_sized_scenario(self):
        path = R.SCENARIOS_PATH / f"{TEAMS}.json"
        assert B.scenario_file_problems(path, 2) == []
        assert B.scenario_file_problems(path) == [B.TWO_SLOTS]
        assert B.scenario_file_problems(path, 3) == ["needs 3 slots on each of two sides"]

    def test_slot_counts(self):
        assert B.slots_problem(["red", "blue", "red", "blue"], 2) is None
        assert B.slots_problem(["red", "red", "red", "blue"], 2) == "needs 2 slots on each of two sides"
        assert B.slots_problem(["red", "blue", "green", "blue"], 2) == "needs 2 slots on each of two sides"
        assert B.slots_problem(["red", "blue"]) is None


# =========================================================================== the round robin


def rr_state(tmp_path, n=4, **over) -> T.TournamentState:
    return started(tmp_path, rr(n, **over))


def decide(state: T.TournamentState, pick) -> None:
    """Every match still to play of the current stage won by `pick(match)` (the entrant's name), statuses untouched."""
    si = len(state.stages) - 1
    for mi, m in enumerate(state.stages[si]["matches"]):
        if not m["winner"]:
            state.record_result(si, mi, pick(m), {"type": "last_side", "text": "Red win: x"}, {})


def beats(order: list[str]):
    """A pick: the entrant earlier in `order` wins."""
    return lambda m: min(m["slots"], key=order.index)


class TestRoundRobin:
    def test_everyone_meets_everyone(self, tmp_path):
        state = rr_state(tmp_path)
        assert len(state.schedule) == 3
        pairs = [frozenset(p) for day in state.schedule for p in day["pairs"]]
        assert len(pairs) == 6 and len(set(pairs)) == 6
        assert all(day["bye"] is None for day in state.schedule)
        assert state.stages[0]["kind"] == "matchday" and len(state.stages[0]["matches"]) == 2

    def test_a_bye_each(self, tmp_path):
        state = rr_state(tmp_path, 5)
        assert len(state.schedule) == 5
        assert all(len(day["pairs"]) == 2 for day in state.schedule)
        assert sorted(day["bye"] for day in state.schedule) == sorted(state.entrant_names())
        pairs = [frozenset(p) for day in state.schedule for p in day["pairs"]]
        assert len(set(pairs)) == 10
        assert state.stages[0]["bye"] == state.schedule[0]["bye"]

    def test_circle(self):
        days = T.circle(["A", "B", "C", "D"])
        assert days[0] == {"pairs": [["A", "D"], ["B", "C"]], "bye": None}
        three = T.circle(["A", "B", "C"])
        assert sorted(d["bye"] for d in three) == ["A", "B", "C"] and all(len(d["pairs"]) == 1 for d in three)

    def test_replayed(self, tmp_path):
        def run(folder):
            state = T.TournamentState.start(folder, T.load_tournament(tfile(tmp_path, **rr(5))))
            for _ in range(5):
                decide(state, lambda m: m["slots"][0])
            return state.schedule, [[m["slots"] for m in s["matches"]] for s in state.stages], state.winner

        assert run(tmp_path / "one") == run(tmp_path / "two")

    def test_the_schedule_is_drawn_from_the_seed(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path, **rr(6)))
        schedules = {json.dumps(T.TournamentState.start(tmp_path / f"t{s}", rec, seed=s).schedule) for s in range(6)}
        assert len(schedules) > 1

    def test_the_table(self, tmp_path):
        state = rr_state(tmp_path)
        names = state.entrant_names()
        si = 0
        m = state.match(si, 0)
        state.record_result(si, 0, m["slots"][1], {"type": "last_side"}, {})
        top = state.table()[0]
        assert top == {"entrant": m["slots"][1], "played": 1, "won": 1, "lost": 0, "points": 1}
        rest = [r["entrant"] for r in state.table()[1:]]
        assert rest == sorted(n for n in names if n != m["slots"][1])  # level on none: by name while matchdays remain

    def test_head_to_head(self, tmp_path):
        state = rr_state(tmp_path, 3)
        # A beats both, B beats C: A 2, B 1, C 0
        a, b, c = state.entrant_names()
        order = [a, b, c]
        for _ in range(3):
            decide(state, beats(order))
        assert [r["entrant"] for r in state.table()] == [a, b, c]
        assert state.winner == a

    def test_head_to_head_breaks_a_tie(self, tmp_path):
        state = rr_state(tmp_path, 4)
        a, b, c, d = sorted(state.entrant_names())
        # A and B both on two points, B beat A
        wins = {
            frozenset((a, b)): b,
            frozenset((a, c)): a,
            frozenset((a, d)): a,
            frozenset((b, c)): c,
            frozenset((b, d)): b,
            frozenset((c, d)): d,
        }
        for _ in range(3):
            decide(state, lambda m: wins[frozenset(m["slots"])])
        points = {r["entrant"]: r["points"] for r in state.table()}
        assert points[a] == points[b] == 2
        ranks = [r["entrant"] for r in state.table()]
        assert ranks.index(b) < ranks.index(a)  # B beat A

    def test_a_three_way_tie(self, tmp_path):
        state = rr_state(tmp_path, 3)
        a, b, c = state.entrant_names()
        wins = {frozenset((a, b)): a, frozenset((b, c)): b, frozenset((a, c)): c}
        for _ in range(3):
            decide(state, lambda m: wins[frozenset(m["slots"])])
        assert {r["points"] for r in state.table()} == {1}
        order = [r["entrant"] for r in state.table()]
        assert state.tiebreak is not None and order == [n for n in state.tiebreak]
        assert [r["entrant"] for r in T.TournamentState.load(state.folder).table()] == order
        assert state.winner == order[0]

    def test_the_coin_is_drawn_once(self, tmp_path):
        state = rr_state(tmp_path, 3)
        for _ in range(2):
            decide(state, lambda m: m["slots"][0])
        assert state.tiebreak is None
        decide(state, lambda m: m["slots"][0])
        coin, draws = state.tiebreak, state.draws
        state.settle_table()
        assert state.tiebreak == coin and state.draws == draws

    def test_stage_labels(self, tmp_path):
        state = rr_state(tmp_path, 6, playoff=4, playoff_rounds=[DUEL, DUEL])
        assert [state.stage_label(i) for i in range(7)] == [
            "Matchday 1 of 5",
            "Matchday 2 of 5",
            "Matchday 3 of 5",
            "Matchday 4 of 5",
            "Matchday 5 of 5",
            "Semifinal",
            "Final",
        ]
        assert state.stage_count() == 7


class TestPlayoffs:
    def test_bracket_order(self):
        assert T.bracket_order(2) == [1, 2]
        assert T.bracket_order(4) == [1, 4, 2, 3]
        assert T.bracket_order(8) == [1, 8, 4, 5, 2, 7, 3, 6]

    def test_top_four(self, tmp_path):
        state = rr_state(tmp_path, 6, playoff=4, playoff_rounds=[DUEL, DUEL])
        order = sorted(state.entrant_names())  # earlier in the alphabet beats later: the table is that order
        for _ in range(5):
            decide(state, beats(order))
        assert [r["entrant"] for r in state.table()] == order
        semi = state.stages[-1]
        assert semi["kind"] == "playoff" and state.seeds == order[:4]
        assert [m["slots"] for m in semi["matches"]] == [[order[0], order[3]], [order[1], order[2]]]
        assert state.stage_label(len(state.stages) - 1) == "Semifinal"
        decide(state, lambda m: m["slots"][1])  # the underdogs win both semifinals
        final = state.stages[-1]
        assert final["matches"][0]["slots"] == [order[2], order[3]]  # the better seed first
        decide(state, lambda m: m["slots"][1])
        assert state.winner == order[3] and state.next_match() is None

    def test_eight_seeds(self, tmp_path):
        state = rr_state(tmp_path, 8, playoff=8, playoff_rounds=[DUEL] * 3)
        order = sorted(state.entrant_names())
        for _ in range(7):
            decide(state, beats(order))
        seeds = [[order.index(n) + 1 for n in m["slots"]] for m in state.stages[-1]["matches"]]
        assert seeds == [[1, 8], [4, 5], [2, 7], [3, 6]]

    def test_without_a_playoff_the_top_wins(self, tmp_path):
        state = rr_state(tmp_path, 4)
        order = sorted(state.entrant_names(), reverse=True)
        for _ in range(3):
            decide(state, beats(order))
        assert state.winner == order[0] and len(state.stages) == 3


# =========================================================================== recovery, walkovers, teams


def downed(s: dict) -> dict:
    """`s` knocked down once more (as R.knock_down() leaves a status)."""
    out = dict(s, knockdowns=s.get("knockdowns", 0) + 1)
    out["conditions"] = {**s.get("conditions", {}), "down": None, "wounded": None}
    return out


def fight_status(state, si, mi, name):
    """The status a fighter starts match (si, mi) with: the fight state open_match() wrote, else fresh."""
    return state.open_match(si, mi)["session"].state.fighters.get(name)


def play_out(state, si, mi, winner, statuses):
    state.record_result(si, mi, winner, {"type": "last_side", "text": "Red win: x"}, statuses)


def entrant_match(state, name):
    """(si, mi) of the current stage's match of entrant `name`."""
    si = len(state.stages) - 1
    return si, next(j for j, m in enumerate(state.stages[si]["matches"]) if name in m["slots"])


BASE = status(hp=20, stamina=10) | {"max_hp": 20, "max_stamina": 10}


class TestRecoveryModes:
    def test_a_hurt_winner(self):
        s = status(hp=6, stamina=2) | {"max_hp": 30, "max_stamina": 16, "conditions": {"bleeding": 2}}
        out = T.recover(s, start=0)
        assert (out["hp"], out["stamina"], out["conditions"], out["knockdowns"]) == (21, 16, {}, 0)

    def test_a_winner_below_zero(self, tmp_path):
        state = started(tmp_path)
        m = state.match(0, 0)
        winner = m["slots"][0]
        state.open_match(0, 0)
        left = downed(status(hp=-2) | {"max_hp": 30, "max_stamina": 10})
        play_out(state, 0, 0, winner, {one(state, winner): left})
        play_out(state, 0, 1, state.match(0, 1)["slots"][0], {})
        s = state.status[one(state, winner)]
        assert s["hp"] == 13 and s["conditions"] == {"wounded": None} and s["knockdowns"] == 1

    def test_a_wound_for_one_match(self, tmp_path):
        state = rr_state(tmp_path)
        name = state.match(0, 0)["slots"][0]
        fid = one(state, name)
        si, mi = entrant_match(state, name)
        state.open_match(si, mi)
        play_out(state, si, mi, name, {fid: downed(BASE)})
        decide(state, lambda m: m["slots"][0])
        assert state.status[fid]["conditions"] == {"wounded": None} and state.status[fid]["knockdowns"] == 1
        si, mi = entrant_match(state, name)
        start = fight_status(state, si, mi, fid)
        assert start["conditions"] == {"wounded": None} and start["knockdowns"] == 1  # matchday 2: wounded
        assert state.match(si, mi)["start_knockdowns"][fid] == 1
        play_out(state, si, mi, name, {fid: start})  # won without going down
        decide(state, lambda m: m["slots"][0])
        s = state.status[fid]
        assert s["conditions"] == {} and s["knockdowns"] == 0  # matchday 3: neither

    def test_knocked_down_again_stacks(self, tmp_path):
        state = rr_state(tmp_path)
        name = state.match(0, 0)["slots"][0]
        fid = one(state, name)
        state.open_match(*entrant_match(state, name))
        play_out(state, *entrant_match(state, name), name, {fid: downed(BASE)})
        decide(state, lambda m: m["slots"][0])
        si, mi = entrant_match(state, name)
        start = fight_status(state, si, mi, fid)
        play_out(state, si, mi, name, {fid: downed(start)})
        decide(state, lambda m: m["slots"][0])
        assert state.status[fid]["knockdowns"] == 1 and "wounded" in state.status[fid]["conditions"]  # 1 - 1 + 1

    def test_old_wounds_heal_one_a_round(self, tmp_path):
        state = rr_state(tmp_path)
        name = state.match(0, 0)["slots"][0]
        fid = one(state, name)
        state.open_match(*entrant_match(state, name))
        play_out(state, *entrant_match(state, name), name, {fid: downed(downed(BASE))})  # down twice
        decide(state, lambda m: m["slots"][0])
        assert state.status[fid]["knockdowns"] == 2  # new wounds kept whole
        si, mi = entrant_match(state, name)
        play_out(state, si, mi, name, {fid: fight_status(state, si, mi, fid)})  # a clean match
        decide(state, lambda m: m["slots"][0])
        s = state.status[fid]
        assert s["knockdowns"] == 1 and s["conditions"] == {"wounded": None}  # one off the old ones

    def test_wounds_after(self):
        assert [T.wounds_after(a, b) for a, b in [(0, 0), (0, 1), (1, 1), (1, 2), (2, 2), (0, 2), (2, 3)]] == [
            0,
            1,
            0,
            1,
            1,
            2,
            2,
        ]

    def test_out_cold_is_not_a_wound(self, tmp_path):
        state = rr_state(tmp_path)
        name = state.match(0, 0)["slots"][0]
        fid = one(state, name)
        state.open_match(0, 0)
        play_out(state, 0, 0, name, {fid: downed(BASE)})
        decide(state, lambda m: m["slots"][0])
        si, mi = entrant_match(state, name)
        start = fight_status(state, si, mi, fid)
        cold = dict(start, hp=-3, conditions={**start["conditions"], "unconscious": 2})
        other = next(n for n in state.match(si, mi)["slots"] if n != name)
        play_out(state, si, mi, other, {fid: cold})
        decide(state, lambda m: m["slots"][0])
        s = state.status[fid]
        assert s["conditions"] == {} and s["knockdowns"] == 0 and s["hp"] == 7  # -3 of 20, then half back

    def test_the_bye_recovers_and_clears_a_wound(self, tmp_path):
        state = rr_state(tmp_path, 5)
        bye1 = state.schedule[1]["bye"]
        si, mi = entrant_match(state, bye1)
        state.open_match(si, mi)
        fid = one(state, bye1)
        play_out(state, si, mi, bye1, {fid: downed(BASE | {"hp": 2, "stamina": 1})})
        decide(state, lambda m: m["slots"][0])
        assert state.status[fid]["hp"] == 12 and state.status[fid]["knockdowns"] == 1
        decide(state, lambda m: m["slots"][0])  # matchday 2: their bye
        s = state.status[fid]
        assert s["hp"] == 20 and s["conditions"] == {} and s["knockdowns"] == 0

    def test_fresh_every_match(self, tmp_path):
        state = rr_state(tmp_path, full_recovery=True)
        name = state.match(0, 0)["slots"][0]
        fid = one(state, name)
        dead = downed(BASE | {"hp": -15, "stamina": 0, "conditions": {"bleeding": 1}})
        play_out(state, 0, 0, next(n for n in state.match(0, 0)["slots"] if n != name), {fid: dead})
        decide(state, lambda m: m["slots"][0])
        assert state.status[fid]["hp"] == -15  # recorded as they left it, never carried
        si, mi = entrant_match(state, name)
        assert state.match(si, mi)["how"] is None  # no walkover: they play on
        assert fight_status(state, si, mi, fid) is None  # fresh: nothing carried into the fight
        m = state.open_match(si, mi)
        chars, *_ = PF_SETUP.scenario_setup(
            m["session"], m["scenario"], m["files"], m["folder"], R.load_map(m["scenario"]["map_path"])
        )
        c = next(x for x in chars if R.fid(x) == fid)
        assert R.st(c)["hp"] == R.st(c)["max_hp"] and R.st(c)["conditions"] == {}


def dead_status():
    return BASE | {"hp": -15, "conditions": {"down": None}}


class TestDeadFighters:
    def test_a_dead_participants_matchdays(self, tmp_path):
        state = rr_state(tmp_path)
        m = state.match(0, 0)
        victim, killer = m["slots"]
        play_out(state, 0, 0, killer, {one(state, victim): dead_status()})
        decide(state, lambda m: m["slots"][0])
        for si in (1, 2):
            mi = next(j for j, x in enumerate(state.stages[si]["matches"]) if victim in x["slots"])
            x = state.match(si, mi)
            assert x["how"] == "walkover" and x["winner"] != victim
            assert x["text"] == f"{x['winner']} win: the other side can't field anyone"
            assert not re.search(r"\d", x["text"].replace(x["winner"], ""))
            assert not state.match_folder(si, mi).exists()
            decide(state, lambda m: m["slots"][0])
        assert {r["entrant"]: r["lost"] for r in state.table()}[victim] == 3

    def test_a_team_short_of_one(self, tmp_path):
        data = {"name": "Crews", "seed": 3, "teams": crews(4), "rounds": [TEAMS, TEAMS]}
        state = started(tmp_path, data)
        m = state.match(0, 0)
        team_a, team_b = m["slots"]
        first, second = state.members(team_a)
        play_out(state, 0, 0, team_a, {first: dead_status(), second: BASE})
        decide(state, lambda m: m["slots"][0])
        assert state.fielded(team_a) == [second]
        si, mi = entrant_match(state, team_a)
        opened = state.open_match(si, mi)
        sides = state.entrant_sides(si, mi)
        assert opened["fighters"][team_a] == [second]
        slots = state.stages[si]["scenario"]["slots"]
        first_slot = next(s for s in slots if s["side"] == sides[team_a])
        kept = [s for s in opened["scenario"]["slots"] if s["side"] == sides[team_a]]
        assert kept == [first_slot] and len(opened["names"]) == 3
        assert opened["sides"][second] == sides[team_a]

    def test_a_knockouts_dead_winner_forfeits(self, tmp_path):
        state = started(tmp_path)
        m = state.match(0, 0)
        winner = m["slots"][0]
        play_out(state, 0, 0, winner, {one(state, winner): dead_status()})
        assert state.status[one(state, winner)]["hp"] == -15  # the dead don't recover
        play_out(state, 0, 1, state.match(0, 1)["slots"][0], {})
        final = state.match(1, 0)
        assert final["how"] == "walkover" and final["winner"] != winner
        assert state.winner == final["winner"] and state.next_match() is None

    def test_both_sides_empty(self, tmp_path):
        state = started(tmp_path)
        for mi in (0, 1):
            m = state.match(0, mi)
            play_out(state, 0, mi, m["slots"][0], {one(state, m["slots"][0]): dead_status()})
        final = state.match(1, 0)
        assert final["how"] == "walkover" and final["winner"] in final["slots"]
        assert state.winner == final["winner"]

    def test_no_walkover_with_full_recovery(self, tmp_path):
        state = started(tmp_path, cup(full_recovery=True))
        for mi in (0, 1):
            m = state.match(0, mi)
            play_out(state, 0, mi, m["slots"][0], {one(state, m["slots"][0]): dead_status()})
        assert state.match(1, 0)["how"] is None and state.next_match() == (1, 0)


class TestTeams:
    def test_a_team_fight(self, tmp_path):
        data = {"name": "Crews", "seed": 3, "teams": crews(2), "rounds": [TEAMS]}
        state = started(tmp_path, data)
        m = state.open_match(0, 0)
        a, b = state.match(0, 0)["slots"]
        assert m["entrant_sides"] == {a: "red", b: "blue"}
        assert m["fighters"] == {a: state.members(a), b: state.members(b)}
        grid = R.load_map(m["scenario"]["map_path"])
        chars, sides, *_ = PF_SETUP.scenario_setup(m["session"], m["scenario"], m["files"], m["folder"], grid)
        by = {R.fid(c): c for c in chars}
        assert [R.position(by[n]) for n in state.members(a)] == [(2, 2), (2, 4)]
        assert [R.position(by[n]) for n in state.members(b)] == [(7, 7), (7, 5)]
        assert all(sides[n] == "red" for n in state.members(a)) and all(sides[n] == "blue" for n in state.members(b))
        assert T.winner_of({"side": "blue", "result": "win"}, m["entrant_sides"]) == b

    def test_the_team_tiebreak(self):
        def c(hp, top=10):
            return R.Fighter.stub({"_id": "x", "name": "x"}, status(hp=hp) | {"max_hp": top})

        a, b = [c(10), c(0)], [c(4), c(4)]
        assert T.side_share(a) == 0.5 and T.tiebreak(a, b, random.Random(0)) is a
        assert R.st(T.tiebreak([c(10), c(-10)], [c(1)], random.Random(0))[0])["hp"] == 1  # dead: lowest

    def test_one_member_of_a_team(self, tmp_path):
        data = {"name": "Crews", "seed": 3, "teams": crews(2), "rounds": [TEAMS]}
        state = started(tmp_path, data)
        for n in state.fighters_in():
            state.set_control(n, T.AI)
        first = state.members(state.match(0, 0)["slots"][0])[0]
        state.set_control(first, T.PLAYER)
        assert state.open_match(0, 0)["auto"] == set(state.fighters_in()) - {first}


# =========================================================================== old states


def test_a_state_saved_before_formats(tmp_path):
    state = started(tmp_path)
    data = json.loads((state.folder / T.STATE_FILE).read_text(encoding="utf-8"))
    rec = data["tournament"]
    rec["participants"] = [{k: v for k, v in f.items() if k != "team"} for f in rec.pop("fighters")]
    for key in ("entrants", "format", "full_recovery", "team_size", "playoff", "playoff_rounds"):
        rec.pop(key)
    for key in ("schedule", "tiebreak", "seeds"):
        data.pop(key)
    for stage in data["stages"]:
        stage.pop("kind")
    (state.folder / T.STATE_FILE).write_text(json.dumps(data), encoding="utf-8")
    old = T.TournamentState.load(state.folder)
    assert old.stages[0]["kind"] == "knockout" and old.record["format"] == "knockout"
    assert old.remaining() == state.remaining() and old.next_match() == (0, 0)
    assert old.stage_label(0) == "Semifinal"
    win_all(old)
    win_all(old)
    assert old.winner in old.entrant_names()


# =========================================================================== high-risk rounds

RISKY = {"scenario": DUEL, "high_risk": True}


class TestHighRiskFiles:
    def test_a_high_risk_final(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path, rounds=[DUEL, RISKY]))
        assert rec["rounds"][0] == rec["rounds"][1] and Path(rec["rounds"][1]).stem == DUEL
        assert rec["high_risk_rounds"] == [False, True] and rec["high_risk_playoff_rounds"] == []

    def test_playoff_rounds(self, tmp_path):
        data = rr(4, playoff=2, playoff_rounds=[RISKY], rounds=[DUEL, RISKY, DUEL])
        rec = T.load_tournament(write(tmp_path / "tournaments" / "t.json", data))
        assert rec["high_risk_rounds"] == [False, True, False] and rec["high_risk_playoff_rounds"] == [True]
        assert Path(rec["playoff_rounds"][0]).stem == DUEL

    def test_a_round_object_without_a_scenario(self, tmp_path):
        errors = S.tournament_errors(cup(rounds=[{"high_risk": True}, DUEL]))
        assert errors and errors[0].startswith("rounds 1: ")
        with pytest.raises(SystemExit, match=re.escape("rounds 1: ")):
            T.load_tournament(tfile(tmp_path, rounds=[{"high_risk": True}, DUEL]))

    def test_unknown_keys_and_bad_entries(self):
        assert S.tournament_errors(cup(rounds=[DUEL, {"scenario": DUEL, "risk": True}])) == [
            "rounds 2: unknown fields ['risk']"
        ]
        assert S.tournament_errors(cup(rounds=[DUEL, 3])) == ["rounds 2: must be a scenario reference or an object"]
        assert S.tournament_errors(cup(rounds=[DUEL, {"scenario": DUEL, "high_risk": "yes"}]))[0].startswith(
            "rounds 2: "
        )
        assert S.ROUND_FIELDS == {"scenario", "high_risk", "type", "team_size"}

    def test_an_objects_scenario_is_linted(self):
        assert "rounds 2: no scenario 'nowhere'" in B.tournament_errors(cup(rounds=[DUEL, {"scenario": "nowhere"}]))

    def test_round_helpers(self):
        assert S.round_scenario(DUEL) == DUEL and S.round_scenario(RISKY) == DUEL
        assert S.round_high_risk(RISKY) == 1 and S.round_high_risk(DUEL) == 0
        assert S.round_high_risk({"scenario": DUEL}) == 0
        assert S.round_high_risk({"scenario": DUEL, "high_risk": 2}) == 2
        assert S.round_high_risk({"scenario": DUEL, "high_risk": False}) == 0
        assert S.round_high_risk({"scenario": DUEL, "high_risk": 11}) == 0  # the lint reports it

    def test_two_extra_turns(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path, rounds=[DUEL, {"scenario": DUEL, "high_risk": 2}]))
        assert rec["high_risk_rounds"] == [0, 2]

    def test_true_is_one_false_and_zero_normal(self, tmp_path):
        for value, want in ((True, 1), (False, 0), (0, 0)):
            rec = T.load_tournament(tfile(tmp_path, rounds=[DUEL, {"scenario": DUEL, "high_risk": value}]))
            assert rec["high_risk_rounds"] == [0, want] and type(rec["high_risk_rounds"][1]) is int

    def test_too_many_or_negative_extra_turns(self, tmp_path):
        for value in (11, -1, 2.5):
            errors = S.tournament_errors(cup(rounds=[{"scenario": DUEL, "high_risk": value}, DUEL]))
            assert errors and errors[0].startswith("rounds 1: "), value
            with pytest.raises(SystemExit, match=re.escape("rounds 1: ")):
                T.load_tournament(tfile(tmp_path, rounds=[{"scenario": DUEL, "high_risk": value}, DUEL]))
        assert S.tournament_errors(cup(rounds=[{"scenario": DUEL, "high_risk": S.HIGH_RISK_MAX}, DUEL])) == []

    def test_the_start_menus_summary(self, tmp_path):

        rec = T.load_tournament(tfile(tmp_path, rounds=[RISKY, {"scenario": DUEL, "high_risk": 2}]))
        lines = [ln for ln in PS_RUNS.tournament_summary(rec).plain.splitlines() if ln.startswith("  ")]
        assert lines[-2].endswith("Duel  (high risk)") and lines[-1].endswith("  (high risk, 2 extra turns)")

    def test_a_round_object_with_only_a_number(self):
        errors = S.tournament_errors(cup(rounds=[{"high_risk": 1}, DUEL]))
        assert errors and errors[0].startswith("rounds 1: ")


class TestHighRiskState:
    def test_the_stage_keeps_it(self, tmp_path):
        state = started(tmp_path, cup(rounds=[RISKY, DUEL]))
        assert state.stages[0]["high_risk"] == 1 and state.stage_high_risk(0) == 1
        assert state.stage_high_risk(1) == 0  # not drawn yet: the file says no
        back = T.TournamentState.load(state.folder)
        assert back.stage_high_risk(0) and back.killed == []
        win_all(back)
        assert back.stages[1]["high_risk"] == 0

    def test_two_extra_turns_through_a_save(self, tmp_path):
        state = started(tmp_path, cup(rounds=[{"scenario": DUEL, "high_risk": 2}, DUEL]))
        assert state.stages[0]["high_risk"] == 2 and state.open_match(0, 0)["high_risk"] == 2
        back = T.TournamentState.load(state.folder)
        assert back.stage_high_risk(0) == 2 and back.record["high_risk_rounds"] == [2, 0]

    def test_an_old_true_reads_one(self, tmp_path):
        state = started(tmp_path, cup(rounds=[RISKY, DUEL]))
        data = json.loads((state.folder / T.STATE_FILE).read_text(encoding="utf-8"))
        data["stages"][0]["high_risk"] = True
        data["tournament"]["high_risk_rounds"] = [True, False]
        (state.folder / T.STATE_FILE).write_text(json.dumps(data), encoding="utf-8")
        old = T.TournamentState.load(state.folder)
        assert old.stage_high_risk(0) == 1 and old.round_high_risk(0) == 1 and old.record["high_risk_rounds"] == [1, 0]
        m = old.open_match(0, 0)
        assert m["high_risk"] == 1 and m["lethal"] == dict.fromkeys(m["names"], "dead")

    def test_open_match_lethal(self, tmp_path):
        state = started(tmp_path, cup(rounds=[RISKY, DUEL]))
        m = state.open_match(0, 0)
        assert m["high_risk"] == 1 and m["lethal"] == dict.fromkeys(m["names"], "dead")
        win_all(state)
        m = state.open_match(1, 0)
        assert m["high_risk"] == 0 and m["lethal"] == {}

    def test_killed_with_full_recovery_forfeits(self, tmp_path):
        state = started(tmp_path, cup(rounds=[RISKY, DUEL], full_recovery=True))
        m = state.match(0, 0)
        winner, loser = m["slots"]
        play_out(state, 0, 0, winner, {one(state, loser): dead_status(), one(state, winner): BASE})
        assert state.killed == [one(state, loser)]
        state.status[one(state, winner)] = dead_status()  # dead without a high-risk match: still comes back fresh
        play_out(state, 0, 1, state.match(0, 1)["slots"][0], {})
        assert state.fielded(winner) == [one(state, winner)] and state.match(1, 0)["how"] is None

    def test_a_killed_round_robin_participant_forfeits(self, tmp_path):
        state = rr_state(tmp_path, full_recovery=True, rounds=[RISKY, DUEL, DUEL])
        m = state.match(0, 0)
        victim, killer = m["slots"]
        play_out(state, 0, 0, killer, {one(state, victim): dead_status()})
        assert state.fielded(victim) == [] and one(state, victim) not in state.fighters_in()
        decide(state, lambda m: m["slots"][0])
        for si in (1, 2):
            x = next(x for x in state.stages[si]["matches"] if victim in x["slots"])
            assert x["how"] == "walkover" and x["winner"] != victim
            decide(state, lambda m: m["slots"][0])

    def test_a_team_plays_short(self, tmp_path):
        data = {
            "name": "Crews",
            "seed": 3,
            "teams": crews(4),
            "rounds": [{"scenario": TEAMS, "high_risk": True}, TEAMS],
            "full_recovery": True,
        }
        state = started(tmp_path, data)
        team_a = state.match(0, 0)["slots"][0]
        first, second = state.members(team_a)
        play_out(state, 0, 0, team_a, {first: dead_status(), second: BASE})
        decide(state, lambda m: m["slots"][0])
        assert state.killed == [first] and state.fielded(team_a) == [second]
        si, mi = entrant_match(state, team_a)
        assert state.open_match(si, mi)["fighters"][team_a] == [second]

    def test_a_normal_round_with_full_recovery_brings_the_dead_back(self, tmp_path):
        state = started(tmp_path, cup(full_recovery=True))
        m = state.match(0, 0)
        play_out(state, 0, 0, m["slots"][1], {one(state, m["slots"][0]): dead_status()})
        assert state.killed == [] and state.fielded(m["slots"][0]) == [one(state, m["slots"][0])]

    def test_an_old_state_loads_and_plays(self, tmp_path):
        state = started(tmp_path)
        data = json.loads((state.folder / T.STATE_FILE).read_text(encoding="utf-8"))
        data.pop("killed")
        for key in ("high_risk_rounds", "high_risk_playoff_rounds"):
            data["tournament"].pop(key)
        for stage in data["stages"]:
            stage.pop("high_risk")
        (state.folder / T.STATE_FILE).write_text(json.dumps(data), encoding="utf-8")
        old = T.TournamentState.load(state.folder)
        assert old.killed == [] and not old.stage_high_risk(0) and not old.stage_high_risk(1)
        assert old.open_match(0, 0)["lethal"] == {}
        win_all(old)
        win_all(old)
        assert old.winner in old.entrant_names()
