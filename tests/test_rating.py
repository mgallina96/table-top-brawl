"""rating.py: duels against the ladder of every-stat-N baselines, and the AI that plays them.

Runs on in-memory copies of the real sheets and creatures (read-only), with few duels per rung.
"""

from __future__ import annotations

import glob
import json
from pathlib import Path

import pytest

from fights.engine import ai as AI
from fights.engine import balance as B
from fights.engine import rating as RT
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps import query as Q
from conftest import action, sample, use_grid

ROOT = paths.ROOT
SHEETS = sorted(glob.glob(str(paths.DATA / "fighters" / "*.json")))


def sheet(stem: str) -> dict:
    return json.loads((paths.DATA / "fighters" / f"{stem}.json").read_text(encoding="utf-8"))


def sampled(items: list, key, ids: list[str]) -> list:
    """`items` as parameters: conftest.sample()'s in the core, the rest `slow` (a full run rates every one)."""
    keep = sample(items, key)
    return [
        pytest.param(item, id=name, marks=() if item in keep else pytest.mark.slow)
        for item, name in zip(items, ids, strict=True)
    ]


def tier_of(path: str) -> str:
    return json.loads(Path(path).read_text(encoding="utf-8")).get("tier", "")


CREATURES = [t["id"] for t in R.common_creatures()]


def creature_kind(cid: str) -> tuple:
    t = R.creature_template(cid)
    return (R.fixed(t), t.get("size"))


@pytest.mark.slow
def test_the_ladder_rates_itself():
    """A baseline with every stat at N rates about N, and a stronger one higher."""
    five, six = RT.rate(B.baseline(5), n=40), RT.rate(B.baseline(6), n=40)
    assert abs(five["level"] - 5) <= 0.6 and abs(six["level"] - 6) <= 0.6
    assert six["level"] > five["level"]
    assert five["breakdown"]["drawn"] < 0.2  # the AI finishes fights


def test_a_style_doesnt_move_the_rating():
    """Rating duels play every fighter neutral (add-ai-personalities): the style is the AI's taste, not strength."""
    c = sheet("aida_grassi")
    plain = {k: v for k, v in c.items() if k not in ("style", "ai_style")}
    grappler = {**plain, "style": "grappler"}
    trickster = {**plain, "style": "tank", "ai_style": "trickster"}
    a, b, t = RT.rate(plain, n=6), RT.rate(grappler, n=6), RT.rate(trickster, n=6)
    assert a["level"] == b["level"] == t["level"] and a["rungs"] == b["rungs"] == t["rungs"]


@pytest.mark.slow
def test_ratings_are_repeatable():
    c = sheet("aida_grassi")
    a, b = RT.rate(c, n=20), RT.rate(c, n=20)
    assert a["level"] == b["level"] and a["rungs"] == b["rungs"]


@pytest.mark.parametrize("path", sampled(SHEETS, tier_of, [Path(p).stem for p in SHEETS]))
def test_every_sheet_rates(path):
    r = RT.rate(json.loads(Path(path).read_text(encoding="utf-8")), n=6)
    assert 0 <= r["low"] <= r["level"] <= r["high"] <= RT.LEVELS[-1] + 1 and r["breakdown"]["used"]


@pytest.mark.parametrize("cid", sampled(CREATURES, creature_kind, CREATURES))
def test_every_creature_rates(cid):
    t = R.creature_template(cid)
    r = RT.rate(R.creature_sheet(t, t["name"]), n=6)
    if R.fixed(t):  # a trap doesn't duel: the reason instead of a level
        assert r == {"error": RT.FIXED_UNRATED}
    else:
        assert r["breakdown"]["used"]


def test_fixed_creatures_arent_rated(capsys):
    """The CLI prints the reason for the turret and goes on with the wolf."""
    assert RT.main(["--creature", "crossbow_turret", "--creature", "wolf", "-n", "2", "-j", "1"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "crossbow_turret: fixed creatures aren't rated: they don't duel"
    assert any(line.startswith("wolf") and "level" in line for line in out[1:])


def test_the_ai_only_plays_legal_moves(monkeypatch, fight):
    """Everything the AI resolves passes why_not first, and the pool is left as it was."""
    real = R.resolve_scene

    def checked(actor, a, target, obj, rng, others=(), compel_target=None, **kw):
        why = R.why_not_scene(
            a,
            actor,
            target,
            set(),
            obj,
            others,
            compel_target,
            to=kw.get("to"),
            sides=kw.get("sides"),
            grid=kw.get("grid"),
        )
        assert why is None, (a["id"], kw.get("to"))
        assert a["id"] != "help" and not Q.flee(a) or R.compulsion(actor), a["id"]
        return real(actor, a, target, obj, rng, others, compel_target, **kw)

    monkeypatch.setattr(R, "resolve_scene", checked)
    fight.set_ground([{"name": "stone", "tags": ["light", "throwable"]}])
    for i, stem in enumerate(("pete_rammer", "zoya_mitchell", "luz_avalos")):
        RT.duel(sheet(stem), B.baseline(5), i, R.common_actions())
    assert list(fight.state.ground) == [{"name": "stone", "tags": ["light", "throwable"]}]


def test_duels_start_on_the_arena_with_the_sides_swapped(monkeypatch):
    """Both fighters begin 4 cells apart on the centre row; who starts on the west alternates between duels."""
    real = R.resolve_scene

    first = {}

    def watch(actor, a, target, obj, rng, others=(), compel_target=None, **kw):
        for c in others:
            first.setdefault(c["name"], R.position(c))
        return real(actor, a, target, obj, rng, others, compel_target, **kw)

    monkeypatch.setattr(R, "resolve_scene", watch)
    west = []
    for seed in (0, 1, 2, 3):
        first.clear()
        RT.duel(B.baseline(5), B.baseline(5), seed, R.common_actions(), max_turns=1)
        assert (
            abs(first["Fighter"][0] - first["Opponent"][0]) == RT.DUEL_GAP
            and first["Fighter"][1] == first["Opponent"][1]
        )
        west.append(first["Fighter"][0] < first["Opponent"][0])
    assert west == [True, False, True, False]


def test_a_given_pool_counts():
    """Unsaved common edits reach the duels: a pool where jab hits like a truck makes a jabber stronger."""
    pool = [dict(a) for a in R.common_actions()]
    jab = next(a for a in pool if a["id"] == "jab")
    jab.update(damage="4d12", cost=0)
    base = RT.rate(B.baseline(5), n=20)
    boosted = RT.rate(B.baseline(5), pool=pool, n=20)  # the opponents get it too: same level, but used a lot
    assert dict(boosted["breakdown"]["used"]).get("jab", 0) > dict(base["breakdown"]["used"]).get("jab", 0)


def test_stop_aborts():
    assert RT.rate(B.baseline(5), n=10, stop=lambda: True) is None


def test_estimate_edges():
    top = RT.LEVELS[-1]
    assert RT.estimate({5: 1.0, 8: 1.0, top: 1.0}, 20)["beyond"] == "above"
    assert RT.estimate({5: 1.0, 8: 1.0}, 20)["beyond"] is None  # the ladder goes higher
    assert RT.estimate({1: 0.0, 5: 0.0}, 20)["beyond"] == "below"
    mid = RT.estimate({5: 0.75, 6: 0.25}, 20)
    assert mid["level"] == 5.5 and mid["low"] <= 5.5 <= mid["high"]
    assert RT.tier_of(30) == "average" and RT.tier_of(54) == "above elite" and RT.tier_of(12) == "below frail"


def test_monsters_get_a_number():
    """The ladder goes up to the engine's stat cap, so a monster above every human is still measured."""
    t = R.creature_template("cyclops")
    r = RT.rate(R.creature_sheet(t, t["name"]), n=20)
    assert r["beyond"] is None and r["level"] > 10


def test_cli(capsys):
    assert RT.main(["--level", "5", "-n", "6"]) == 0
    assert "baseline 5" in capsys.readouterr().out


def test_jobs_give_the_same_rating():
    """The duels of a rung in two worker processes: the same level, rung scores and breakdown as in one."""
    c = sheet("aida_grassi")
    assert RT.rate(c, n=8, jobs=1) == RT.rate(c, n=8, jobs=2)


def test_stop_with_a_pool():
    """A stop while the duels run in processes returns nothing."""
    calls = []

    def stop():
        calls.append(1)
        return len(calls) > 1

    assert RT.rate(B.baseline(5), n=12, jobs=2, stop=stop) is None


def test_the_default_picker_is_choose():
    pool = R.common_actions()
    a, b = sheet("pete_rammer"), B.baseline(5)
    plain = RT.duel(a, b, 3, pool)
    assert RT.duel(a, b, 3, pool, picker=RT.pick_choose) == plain
    assert RT.duel(a, b, 3, pool, picker=(RT.pick_choose, RT.pick_choose)) == plain


def test_duels_play_the_best_move(monkeypatch):
    """Every duel turn plays the heuristic's best-valued move (ties by option order), whatever the duel's rng, and
    the same duel twice is the same duel."""
    real = R.resolve_scene
    played = []

    def watch(actor, a, target, obj, rng, others=(), compel_target=None, **kw):
        opts = RT.AI.moves(
            actor,
            next(c for c in others if c is not actor),
            RT.actions_for(actor, R.common_actions()),
            set(),
            others,
            sides=RT.DUEL_SIDES,
            grid=kw.get("grid"),
        )
        vals = [
            RT.AI.value(
                m.action,
                actor,
                m.target,
                m.object,
                others,
                sides=RT.DUEL_SIDES,
                ct=m.compel_target,
                to=m.to,
                extra=m.extra,
                grid=kw.get("grid"),
            )
            for m in opts
        ]
        top = max(vals)
        first = opts[vals.index(top)]
        assert (a["id"], kw.get("to")) == (first.action["id"], first.to)
        played.append(a["id"])
        return real(actor, a, target, obj, rng, others, compel_target, **kw)

    monkeypatch.setattr(R, "resolve_scene", watch)
    one = RT.duel(sheet("zoie_ross"), B.baseline(5), 4, R.common_actions(), max_turns=20)
    first = list(played)
    two = RT.duel(sheet("zoie_ross"), B.baseline(5), 4, R.common_actions(), max_turns=20)
    assert one == two and played == first * 2 and first


def test_cli_report_and_jobs(capsys):
    assert RT.main(["--level", "5", "-n", "6", "-j", "2", "--report"]) == 0
    out = capsys.readouterr().out
    head, row = out.splitlines()[:2]
    assert "tier" in head and "stats" in head and row.startswith("baseline 5") and " 30 " in row
    assert RT.main(["--level", "5", "-n", "6", "-j", "1", "--report"]) == 0
    assert capsys.readouterr().out == out  # the same for any number of jobs


def test_candidate_pickers_play_legal_repeatable_duels():
    """Each side can have its own picker: the best heuristic move, or suggest()'s lookahead (tiny here)."""
    pool = R.common_actions()
    small = AI.DUEL._replace(name="tiny", top=2, runs=3)
    pickers = (RT.PickSuggest(small), RT.pick_choose)
    one = RT.duel(sheet("luz_avalos"), B.baseline(5), 5, pool, max_turns=16, picker=pickers)
    assert one == RT.duel(sheet("luz_avalos"), B.baseline(5), 5, pool, max_turns=16, picker=pickers)
    assert one["own_turns"] and sum(one["used"].values()) == one["own_turns"]


# =========================================================================== party-and-scenario-rating: the single
# rating's refinements (roster, gated actions, the tag-matched ladder, map and scene tags) and the command line


def own(c: dict, *acts: dict) -> dict:
    """`c` with these own actions (source: own)."""
    return {**c, "actions": [{**a, "source": "own"} for a in acts]}


class TestRoster:
    def test_not_its_own_opponent(self):
        """A sheet of the fixture fighters folder against that folder: every other sheet, itself left out."""
        paths_ = sorted(str(p) for p in (paths.DATA / "fighters").glob("*.json"))
        roster = [R.load(p) for p in paths_]
        r = RT.roster(R.load(paths_[0]), roster, n=1)
        assert r["of"] == len(paths_) - 1 and len(r["members"]) == len(paths_) - 1
        assert 0 <= r["beats"] <= r["of"] and 0 <= r["score"] <= 1
        unsaved = {k: v for k, v in roster[0].items() if k != "_path"}  # an editor sheet: left out by name
        assert len(RT.roster_of(unsaved, roster)) == len(paths_) - 1
        assert RT.roster_text({"beats": 7, "of": 12, "score": 0.61}) == "beats 7 of 12, 61% of duels"

    @pytest.mark.slow
    def test_strong_beats_more(self):
        roster = [R.load(str(p)) for p in sorted((paths.DATA / "fighters").glob("*.json"))]
        strong, weak = RT.roster(B.baseline(9), roster, n=4), RT.roster(B.baseline(2), roster, n=4)
        assert strong["beats"] > weak["beats"]

    def test_progress_and_stop(self):
        roster = [B.baseline(3, "Three"), B.baseline(4, "Four")]
        seen = []
        r = RT.roster(B.baseline(5), roster, n=1, progress=seen.append)
        assert [len(p["members"]) for p in seen] == [1, 2] and r["of"] == 2
        assert RT.roster(B.baseline(5), roster, n=1, stop=lambda: True) is None


class TestGated:
    def test_a_move_for_beasts(self):
        beastly = action(id="hamstring", requires={"target_type": ["beast"]})
        c = own(B.baseline(5), beastly, action(id="a"), action(id="b"), action(id="c"))
        g = RT.gated(c)
        assert [aid for aid, _ in g["actions"]] == ["hamstring"] and g["share"] == 0.25
        assert "defender: beast" in g["actions"][0][1]
        assert "hamstring" in RT.gated_text(g) and "25%" in RT.gated_text(g)

    def test_nothing_gated(self):
        g = RT.gated(own(B.baseline(5), action(id="a"), action(id="b")))
        assert g["actions"] == [] and g["share"] == 0 and RT.gated_text(g) == ""

    def test_tags_and_sizes(self):
        c = own(
            B.baseline(5),
            action(id="opener", requires={"target_tags": ["armored"]}),
            action(id="either", requires={"target_tags_any": ["wolf", "undead"]}),
            action(id="not_these", requires={"target_tags_not": ["armored"]}),
            action(id="giant_killer", requires={"target_size": {"min": "large"}}),
            action(id="bully", requires={"target_vs_self": "smaller"}),
        )
        got = [aid for aid, _ in RT.gated(c)["actions"]]
        assert got == ["opener", "either", "giant_killer", "bully"]


class TestMatchedTags:
    def test_gated_moves_get_used(self):
        opener = action(id="can_opener", requires={"target_tags": ["armored"]}, damage="3d6", cost=0)
        c = own(B.baseline(5), opener)
        assert RT.matched_tags(c) == ["armored"]
        r = RT.rate(c, n=4, tags=RT.matched_tags(c))
        assert "can_opener" in dict(r["breakdown"]["used"])

    def test_an_excluded_tag_is_never_given(self):
        c = own(
            B.baseline(5),
            action(id="opener", requires={"target_tags": ["armored", "slow"]}),
            action(id="soft", requires={"target_tags_not": ["armored"]}),
            action(id="any", requires={"target_tags_any": [["undead", "slow"], "wolf"]}),
        )
        assert RT.matched_tags(c) == ["slow", "undead"]
        assert "armored" not in RT.opponent(5, RT.matched_tags(c)).get("tags", [])


class TestScene:
    def test_throwing_dirt(self):
        """throw_dirt needs the scene tag `blinding`: used when the duels have it, never without."""
        c = B.baseline(5)
        with_dirt = RT.rate(c, n=4, env=["blinding"])
        without = RT.rate(c, n=4)
        assert "throw_dirt" in dict(with_dirt["breakdown"]["used"])
        assert "throw_dirt" not in dict(without["breakdown"]["used"])

    def test_default_unchanged(self):
        """No map and no scene tags: the numbers the rating gave before party-and-scenario-rating."""
        r = RT.rate(sheet("aida_grassi"), n=4)
        assert (r["level"], r["low"], r["high"], r["rungs"]) == (5.0, 4.5, 5.5, {5: 0.5, 6: 0.0})
        assert r["breakdown"]["used"][:2] == [("low_blow", 0.5), ("compel_duel", pytest.approx(0.2571428571428571))]
        assert r == RT.rate(sheet("aida_grassi"), n=4, grid=R.default_grid(), env=())

    def test_on_a_map(self):
        """A duel on a given map: the two start on free cells of it."""
        grid = R.load_map(paths.DATA / "maps" / "alley.json")
        res = RT.duel(B.baseline(5), B.baseline(5), 0, R.common_actions(), max_turns=4, grid=grid)
        assert res["turns"] == 4


class TestCommandLine:
    def test_a_party_in_a_scenario(self, capsys):
        assert (
            RT.main(
                [
                    "--party",
                    "Aida Grassi",
                    "--party",
                    "Zoie Ross",
                    "--scenario",
                    "Dogs in the Alley",
                    "-n",
                    "2",
                    "-j",
                    "1",
                ]
            )
            == 0
        )
        out = capsys.readouterr().out
        assert "score" in out and "deaths" in out and any(b in out for b in ("trivial", "easy", "hard", "deadly"))
        for name in ("Aida Grassi", "Zoie Ross", "Guard dog 1", "Guard dog 2", "Guard dog 3"):
            assert name in out

    def test_a_scenario_alone(self, capsys):
        assert RT.main(["--scenario", "Dogs in the Alley", "-n", "1", "-j", "1"]) == 0
        assert "for 2" in capsys.readouterr().out

    @pytest.mark.slow
    def test_wolves_alone(self, capsys):
        assert RT.main(["--scenario", "Wolves in the Park", "-n", "4"]) == 0
        assert "for 3" in capsys.readouterr().out

    def test_a_pack(self, capsys):
        assert RT.main(["--creature", "rat", "--pack", "-n", "6", "-j", "1"]) == 0
        out = capsys.readouterr().out
        assert "rat" in out and "level" in out and "pack:" in out

    def test_a_party_level(self, capsys):
        assert RT.main(["--party", "creature:rat", "-n", "2", "-j", "1"]) == 0
        assert "for 1" in capsys.readouterr().out

    def test_quick(self, capsys):
        assert (
            RT.main(["--party", "creature:rat", "--scenario", "Dogs in the Alley", "--quick", "-n", "1", "-j", "1"])
            == 0
        )
        assert "simulate: the party has 1, the scenario rates for 2" not in capsys.readouterr().out

    def test_party_status(self, capsys, tmp_path):
        """--party-status: a campaign folder's living party, hurt as it is."""
        from fights.engine import campaign as C

        record = C.load_campaign(paths.DATA / "campaigns" / "fixture_night.json")
        state = C.CampaignState.start(
            tmp_path / "camp",
            record,
            [{"name": "Aida Grassi", "sheet": str(paths.DATA / "fighters" / "aida_grassi.json")}],
        )
        fid = state.party[0]
        st = R.fresh_status(R.load(state.sheet_for(fid)))
        st["hp"] = 5
        state.status[fid] = st
        state.save()
        assert (
            RT.main(["--party-status", str(tmp_path / "camp"), "--scenario", "Dogs in the Alley", "-n", "1", "-j", "1"])
            == 0
        )
        assert "Aida Grassi" in capsys.readouterr().out
