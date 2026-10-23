"""Tournaments without Textual: files and their lint, eligible scenarios, the draw, a match's winner, the tiebreak,
recovery between rounds, the state and its control, and a whole tournament played by the AI.

Tournament files live in tmp_path; their sheets and scenarios are the fixtures' (`fighters/x.json` resolves under
paths.DATA, `tournament_duel` is the fixtures' eligible duel on the small arena)."""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

import pytest

from fights import fight as F
from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import objectives as OB
from fights.engine import resolve as R
from fights.engine import schema as S
from fights.engine import tournament as T
from conftest import status
from invariants import check_invariants

DUEL = "tournament_duel"
FOUR = [
    {"sheet": "fighters/aida_grassi.json"},
    {"sheet": "fighters/zoie_ross.json", "auto": True},
    {"creature": "wolf", "auto": True},
    {"sheet": "fighters/pete_rammer.json"},
]
EIGHT = [{"sheet": f"fighters/{n}.json"} for n in (
    "aida_grassi", "aria_calder", "britney_rogers", "daisy_murray", "hatsumi_masane", "irina_prikhodko",
    "julia_hartman", "lola_corredor")]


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


def win_all(state: T.TournamentState, pick=lambda m: m["slots"][0]) -> None:
    """Every match of the current stage won by `pick(match)`, by an objective, statuses untouched."""
    si = len(state.stages) - 1
    for mi, m in enumerate(state.stages[si]["matches"]):
        state.record_result(si, mi, pick(m), {"type": "last_side", "text": "Red win: x"}, {})


# =========================================================================== files


class TestFiles:
    def test_four_participants_two_rounds(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path))
        assert [p["name"] for p in rec["participants"]] == ["Aida Grassi", "Zoie Ross", "Wolf", "Pete Rammer"]
        assert [p["auto"] for p in rec["participants"]] == [False, True, True, False]
        assert all(Path(r).is_absolute() and Path(r).stem == DUEL for r in rec["rounds"])
        assert Path(rec["participants"][0]["sheet"]).is_absolute()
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
            cup(participants=[FOUR[0], {}, *FOUR[2:]]))

    def test_an_unknown_creature(self, tmp_path):
        people = [*FOUR[:2], {"creature": "dragon"}, FOUR[3]]
        assert "participants 3: unknown creature 'dragon'" in B.tournament_errors(cup(participants=people))

    def test_schema_messages(self):
        assert S.tournament_errors(cup(round_limit=0)) == ["round_limit must be an integer >= 1"]
        assert S.tournament_errors(cup(colour="red")) == ["unknown fields ['colour']"]
        assert S.tournament_errors(cup(_note="fine")) == []
        assert S.tournament_errors(cup(participants=[{"creature": "wolf", "x": 1}, *FOUR[1:]])) == [
            "participants 1: unknown fields ['x']"]
        assert S.tournament_errors(cup(participants=FOUR[:1], rounds=[])) == [
            "participants: 1 is not 2, 4, 8, 16 or 32"]
        assert S.tournament_errors([]) == ["a tournament must be a JSON object"]
        assert S.TOURNAMENT_FIELDS == {"name", "seed", "round_limit", "participants", "rounds"}
        assert S.PARTICIPANT_FIELDS == {"sheet", "creature", "auto"}

    def test_two_participants_one_round(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path, participants=FOUR[:2], rounds=[DUEL]))
        assert len(rec["rounds"]) == 1

    def test_names_are_numbered(self, tmp_path):
        people = [{"creature": "wolf"}, {"creature": "wolf"}, FOUR[0], FOUR[0]]
        rec = T.load_tournament(tfile(tmp_path, participants=people))
        assert [p["name"] for p in rec["participants"]] == ["Wolf", "Wolf 2", "Aida Grassi", "Aida Grassi 2"]
        assert T.numbered(["A", "A", "A", "B"]) == ["A", "A 2", "A 3", "B"]

    def test_missing_files(self, tmp_path):
        people = [{"sheet": "fighters/nobody.json"}, *FOUR[1:]]
        errors = B.tournament_errors(cup(participants=people, rounds=[DUEL, "no_such"]))
        assert errors == ["participants 1: sheet 'fighters/nobody.json' not found", "rounds 2: no scenario 'no_such'"]

    def test_an_ineligible_round(self, tmp_path):
        with pytest.raises(SystemExit, match=re.escape(
                "rounds 1: dogs_in_the_alley: needs exactly two slots on two different sides")):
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
        assert rec["name"] == "Back Alley Cup" and len(rec["participants"]) == 4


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
        assert problems(duel(slots=no_side, fighters=[{"creature": "rat", "at": [5, 5], "side": "red"}]),
                        tmp_path) == [B.TWO_SLOTS]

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
        third = [{"type": "last_side", "side": "red"}, {"type": "last_side", "side": "blue"},
                 {"type": "last_side", "side": "green"}]
        trap = [{"creature": "blade_trap", "at": [5, 5], "side": "green"}]  # fixed: it may stand on a third side
        found = problems(duel(objectives=third, fighters=trap), tmp_path)
        assert "objective 3: side 'green' isn't a slot side" in found
        assert problems(duel(objectives=[{"type": "last_side", "side": "red"}]), tmp_path) == [
            "side 'blue' can never win"]

    def test_a_protect_lets_the_other_side_win(self, tmp_path):
        fighters = [{"creature": "rat", "id": "pet", "at": [4, 4], "side": "red"}]
        objectives = [{"type": "survive", "side": "red", "rounds": 5}, {"type": "protect", "side": "red", "who": ["pet"]}]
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
            state = T.TournamentState.start(folder, T.load_tournament(tfile(tmp_path, participants=EIGHT,
                                                                             rounds=[DUEL] * 3)))
            for _ in range(3):
                win_all(state)
            return [[m["slots"] for m in s["matches"]] for s in state.stages]

        assert run(tmp_path / "one") == run(tmp_path / "two")

    def test_the_seed_changes_the_draw(self, tmp_path):
        rec = T.load_tournament(tfile(tmp_path, participants=EIGHT, rounds=[DUEL] * 3))
        draws = {json.dumps(T.TournamentState.start(tmp_path / f"t{s}", rec, seed=s).stages[0]["matches"])
                 for s in range(6)}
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
        firsts = {T.TournamentState.start(tmp_path / f"t{s}", rec, seed=s).stages[0]["matches"][0]["slots"][0]
                  for s in range(12)}
        assert firsts == {"Aida Grassi", "Zoie Ross"}


# =========================================================================== a match and its winner


def open_first(state: T.TournamentState):
    """Match 1 of the state's stage, set up as the fight screen does (scenario_setup() in its folder)."""
    m = state.open_match(0, 0)
    grid = R.load_map(m["scenario"]["map_path"])
    chars, sides, *_ = F.scenario_setup(m["scenario"], m["files"], m["folder"], grid)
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
        red, blue = m["names"]
        assert sides == {red: "red", blue: "blue"} and m["sides"] == sides
        c = next(x for x in chars if x["name"] == blue)
        R.st(c)["hp"] = 0
        R.st(c)["conditions"]["down"] = 1
        outcome = OB.check_outcome(OB.defaults(m["scenario"]), chars, grid, sides, OB.ScenarioState())
        assert T.winner_of(outcome, m["sides"]) == red

    def test_the_match_starts_from_the_tournament_status(self, tmp_path):
        state = started(tmp_path, cup(participants=FOUR[:2], rounds=[DUEL]))
        name = state.match(0, 0)["slots"][1]
        state.status[name] = T.recover(status(hp=3, stamina=1) | {"max_hp": 20, "max_stamina": 10})
        _, chars, _, _ = open_first(state)
        c = next(x for x in chars if x["name"] == name)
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
        assert T.recover(status(hp=-2) | {"max_hp": 30})["hp"] == 15

    def test_never_above_the_max(self):
        assert T.recover(status(hp=25) | {"max_hp": 30})["hp"] == 30

    def test_every_key_cleared(self):
        s = status(hp=4) | {"max_hp": 20}
        s.update(conditions={"down": 1, "guarding": 1}, knockdowns=2, holding={"name": "brick", "tags": []},
                 pinned_by="B", submission_progress=2, submission_hold={"x": 1}, submission_by="B",
                 compelled={"by": "B"}, low_hp_checked=True, range={"B": "clinch"}, position=[1, 1],
                 died_at=[1, 1], let_go=True)
        out = T.recover(s)
        assert out["conditions"] == {} and out["knockdowns"] == 0 and out["holding"] is None
        assert out["pinned_by"] is None and out["submission_progress"] == 0 and out["range"] == {}
        assert out["low_hp_checked"] is False
        for key in ("submission_hold", "submission_by", "compelled", "position", "died_at", "let_go"):
            assert key not in out
        assert s["hp"] == 4  # the status given is left as it was

    def test_winners_recover_between_rounds_and_losers_leave(self, tmp_path):
        state = started(tmp_path)
        si = 0
        for mi, m in enumerate(state.stages[0]["matches"]):
            winner, loser = m["slots"]
            hurt = status(hp=2, stamina=0) | {"max_hp": 20, "max_stamina": 10, "conditions": {"bleeding": 1}}
            state.record_result(si, mi, winner, {"type": "last_side"}, {winner: hurt, loser: status(hp=-5)})
        winners = [m["winner"] for m in state.stages[0]["matches"]]
        assert sorted(state.remaining()) == sorted(winners)
        for w in winners:
            assert state.status[w]["hp"] == 12 and state.status[w]["conditions"] == {}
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
        state = started(tmp_path, auto=["Pete Rammer"])
        assert state.control == {"Aida Grassi": "player", "Zoie Ross": "ai", "Wolf": "ai", "Pete Rammer": "ai"}

    def test_set_control_saves_at_once_and_carries(self, tmp_path):
        state = started(tmp_path)
        assert state.set_control("Zoie Ross", T.PLAYER) is True
        assert state.set_control("Zoie Ross", T.PLAYER) is False
        assert T.TournamentState.load(state.folder).control["Zoie Ross"] == "player"
        two = started(tmp_path / "two", cup(participants=FOUR[1:3], rounds=[DUEL]))
        two.set_control("Wolf", T.PLAYER)
        two = T.TournamentState.load(two.folder)
        assert two.open_match(0, 0)["auto"] == {"Zoie Ross"}

    def test_the_match_folders(self, tmp_path):
        state = started(tmp_path)
        assert state.match_folder(0, 1) == state.folder / "stage1_match2"


# =========================================================================== a whole tournament, by the AI


def play_match(state: T.TournamentState, si: int, mi: int, rng: random.Random, limit: int = 12) -> str:
    """A match played to its end by the AI (every invariant checked after every turn); records it; the winner."""
    m = state.open_match(si, mi)
    sc = m["scenario"]
    grid = R.load_map(sc["map_path"])
    chars, sides, lethal, *_ = F.scenario_setup(sc, m["files"], m["folder"], grid)
    objectives = OB.defaults(sc)
    sst = OB.ScenarioState()
    sst.start(chars, sides)
    order = sorted(chars, key=lambda c: (rng.randint(1, 10) + R.initiative_of(c), rng.random()), reverse=True)
    outcome = None
    while outcome is None:
        for actor in list(order):
            if actor not in chars:
                continue
            ev = AI.play_turn(actor, chars, rng, sides, lethal, env=set(), grid=grid)
            if ev is not None:
                if ev.get("fled"):
                    chars.remove(actor)
                    sst.flee(actor, sides)
                check_invariants(chars, ev, grid)
            outcome = OB.check_outcome(objectives, chars, grid, sides, sst, ended_turn=actor)
            if outcome is None and T.stalled(chars):
                outcome = "tiebreak"
            if outcome is not None:
                break
        sst.round += 1
        if outcome is None and sst.round > limit:
            outcome = "tiebreak"
    by = {c["name"]: c for c in [*chars, *order]}
    a, b = (by[n] for n in m["names"])
    if outcome == "tiebreak":
        w = T.tiebreak(a, b, state.rng())
        outcome = T.referee_outcome(m["sides"][w["name"]])
    winner = T.winner_of(outcome, m["sides"])
    state.record_result(si, mi, winner, outcome, {n: by[n]["current_status"] for n in m["names"]})
    return winner


def test_a_four_participant_tournament_played_by_the_ai(tmp_path):
    state = started(tmp_path)
    rng = random.Random(11)
    played = 0
    while (nxt := state.next_match()) is not None:
        stage_before = len(state.stages)
        winner = play_match(state, *nxt, rng)
        played += 1
        if len(state.stages) > stage_before:  # a new round: its participants start recovered
            for name in state.remaining():
                s = state.status[name]
                assert s["hp"] >= s["max_hp"] // 2 and s["stamina"] == s["max_stamina"] and s["conditions"] == {}
                assert "position" not in s
        assert winner in state.match(*nxt)["slots"]
    assert played == 3 and state.winner in {p["name"] for p in state.record["participants"]}
    assert state.winner == state.stages[1]["matches"][0]["winner"]
