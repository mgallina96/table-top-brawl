"""Variety in the fight screen's AI picks (ai.pick_varied(), ai.rank_recent(), ai.Recent): close calls are drawn
among, recently used actions weigh a little less. Pure functions on a ranking; suggest() itself is untouched."""

from __future__ import annotations

import random
from collections import Counter

from fights.engine import ai


def entry(action_id, score, tied=False, simulated=True, repeat=None):
    """A suggest() entry: only what pick_varied() reads."""
    r = {
        "action": {"id": action_id, "name": action_id},
        "target": None,
        "score": score,
        "parts": [],
        "simulated": simulated,
        "heuristic": score,
    }
    if tied:
        r["tied"] = True
    if repeat:
        r["repeat"] = repeat
    return r


def picks(make, n=400, seed=1, recent=None, name="A"):
    rng = random.Random(seed)
    return Counter(ai.pick_varied(make(), rng, recent or ai.Recent(), name)[0]["action"]["id"] for _ in range(n))


def ids(ranked):
    return [r["action"]["id"] for r in ranked]


class TestRecent:
    def test_keeps_the_last_two(self):
        rec = ai.Recent()
        rec.note("A", "jab")
        assert rec["A"] == ("jab", None)
        rec.note("A", "cross")
        rec.note("A", "hook")
        assert rec["A"] == ("hook", "cross")
        assert "B" not in rec


class TestCloseCalls:
    def test_tied_moves_are_both_picked(self):
        got = picks(lambda: [entry("jab", 3.0), entry("cross", 2.6, tied=True), entry("kick", 0.0)])
        assert got["jab"] > 100 and got["cross"] > 100  # tied: the same weight (the best's score)
        assert got["kick"] == 0

    def test_weights_favour_the_best(self):
        got = picks(lambda: [entry("jab", 3.0), entry("cross", 2.6)], n=2000)
        assert got["jab"] > got["cross"] > 0
        # exp(-0.4 / 0.5): cross is drawn about 31% of the time
        assert abs(got["cross"] / 2000 - 1 / (1 + 2.718281828**0.8)) < 0.04

    def test_a_clear_winner_is_always_picked(self):
        got = picks(lambda: [entry("choke", 5.0), entry("jab", 2.0), entry("cross", 1.0)])
        assert got == Counter({"choke": 400})

    def test_one_candidate_says_one(self):
        best, n = ai.pick_varied([entry("choke", 5.0), entry("jab", 2.0)], random.Random(1), ai.Recent(), "A")
        assert best["action"]["id"] == "choke" and n == 1
        best, n = ai.pick_varied(
            [entry("jab", 3.0), entry("cross", 3.0, tied=True), entry("hook", 2.8)], random.Random(1), ai.Recent(), "A"
        )
        assert n == 3

    def test_unplayed_entries_are_never_candidates(self):
        got = picks(
            lambda: [
                entry("jab", 3.0),
                entry("cross", 1.0),
                entry("rest", 9.0, simulated=False),
                entry("near", 3.0, simulated=False),
            ]
        )
        assert got == Counter({"jab": 400})

    def test_forced_takes_the_first(self):
        got = Counter(
            ai.pick_varied(
                [entry("jab", 3.0), entry("cross", 3.0, tied=True)], random.Random(i), ai.Recent(), "A", forced=True
            )[0]["action"]["id"]
            for i in range(50)
        )
        assert got == Counter({"jab": 50})

    def test_empty_and_nothing_played_out(self):
        assert ai.pick_varied([], random.Random(1), ai.Recent(), "A") == (None, 0)
        rest = [entry("x", 1.0, simulated=False), entry("y", 2.0, simulated=False)]
        assert ai.pick_varied(rest, random.Random(1), ai.Recent(), "A")[0] is rest[0]

    def test_the_same_rng_gives_the_same_picks(self):
        def make():
            return [entry("jab", 3.0), entry("cross", 2.9, tied=True), entry("hook", 2.7)]

        def seq(seed):
            rng = random.Random(seed)
            return [ai.pick_varied(make(), rng, ai.Recent(), "A")[0]["action"]["id"] for _ in range(30)]

        assert seq(5) == seq(5)
        assert len(set(seq(5))) > 1

    def test_the_repeat_penalty_counts(self):
        # Repeats.rank() has put cross first (jab paid 1.5): the draw uses the adjusted scores too
        got = picks(lambda: [entry("cross", 2.0), entry("jab", 3.0, repeat=1.5)])
        assert got["cross"] > got["jab"] > 0


class TestRecency:
    def test_flips_a_half_point_lead(self):
        rec = ai.Recent()
        rec.note("A", "jab")
        ranked = ai.rank_recent([entry("jab", 1.0), entry("cross", 0.5)], rec, "A")
        assert ids(ranked) == ["cross", "jab"]
        assert ranked[1]["recent"] == ai.RECENT_STEP
        assert (ai.RECENT_LAST, -ai.RECENT_STEP) in ranked[1]["parts"]
        assert "used last turn -0.75" in ai.explain(ranked[1])

    def test_a_four_point_lead_survives(self):
        rec = ai.Recent()
        rec.note("A", "choke")
        got = picks(lambda: [entry("choke", 5.0), entry("jab", 1.0), entry("cross", 0.8)], recent=rec)
        assert got == Counter({"choke": 400})

    def test_two_turns_back_is_half(self):
        rec = ai.Recent()
        rec.note("A", "jab")
        rec.note("A", "cross")
        ranked = ai.rank_recent([entry("jab", 2.0), entry("cross", 2.0), entry("hook", 1.0)], rec, "A")
        by = {r["action"]["id"]: r for r in ranked}
        assert by["jab"]["recent"] == ai.RECENT_STEP / 2 and by["cross"]["recent"] == ai.RECENT_STEP
        assert "recent" not in by["hook"]
        assert ids(ranked) == ["jab", "cross", "hook"]
        assert "used the turn before" in ai.explain(by["jab"])

    def test_another_fighter_is_not_affected(self):
        rec = ai.Recent()
        rec.note("B", "jab")
        ranked = ai.rank_recent([entry("jab", 1.0), entry("cross", 0.5)], rec, "A")
        assert ids(ranked) == ["jab", "cross"] and "recent" not in ranked[0]

    def test_twice_is_once(self):
        rec = ai.Recent()
        rec.note("A", "jab")
        ranked = [entry("jab", 1.0), entry("cross", 0.5)]
        once = ai.rank_recent(ranked, rec, "A")
        twice = ai.rank_recent(once, rec, "A")
        assert ids(twice) == ids(once)
        assert [p for p in twice[1]["parts"] if p[0] in ai.RECENT_LABELS] == [(ai.RECENT_LAST, -ai.RECENT_STEP)]
        assert twice[1]["varied"] == 1.0 - ai.RECENT_STEP

    def test_unplayed_moves_stay_behind(self):
        rec = ai.Recent()
        rec.note("A", "jab")
        ranked = ai.rank_recent([entry("jab", 1.0), entry("rest", 9.0, simulated=False), entry("cross", 0.5)], rec, "A")
        assert ids(ranked) == ["cross", "jab", "rest"]
