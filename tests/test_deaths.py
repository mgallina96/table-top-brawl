"""How the narrator tells each death (llm-narration, "How a death is told"): the treatments dealt and remembered."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from fight_harness import press, settled
from test_llm_narration import HIT, duel, dying, jab, killing, make_app, play, provider, run, slain, tells  # noqa: F401  killing is a fixture

from fights.engine import deaths as D
from fights.engine import narrator as NR
from fights.engine import paths

RAT = {"creature": "rat", "tags": ["rodent", "tiny"]}
MECH = {"creature": "siege_mech", "tags": ["machine", "war_machine"]}


def options(d: D.Dying, part: str) -> set[str]:
    """Every choice of `part` a treatment of `d` can have."""
    return {getattr(t, part) for t in D.fitting(d)}


def killed(tmp_path: Path, **kw) -> NR.Request:
    """A kills B with a jab: the request."""
    session, a, b = duel(tmp_path)
    jab(session, a, dying(session, b))
    return NR.request(session, NR.window(session.entries), **kw)


@pytest.mark.parametrize("chance", [0, 100])
def test_always_the_victims(tmp_path, chance):
    """Scenario "Always the victim's": with a finisher or without, the message says how to tell B's death."""
    req = killed(tmp_path, finisher_chance=chance)
    (t,) = req.deaths
    assert (t.who, t.name) == ("b-fighter", "B") and bool(req.finishers) is bool(chance)
    assert t.line() in req.message()
    for part, choices in D.PARTS.items():
        assert choices[getattr(t, part)] in t.line()


def test_nobody_dies(tmp_path):
    session, a, b = duel(tmp_path)
    jab(session, a, b)
    req = NR.request(session, NR.window(session.entries))
    assert req.deaths == () and "How to tell each death" not in req.message()


def test_a_ruined_throat(tmp_path):
    """Scenario "A ruined throat": the idea names the neck, so the voice is never the way in; it is with another."""
    session, a, b = duel(tmp_path)
    jab(session, a, dying(session, b))

    def ways(idea: str) -> set[str]:
        seen: list = []
        picked = NR.Choices((NR.Finisher("A", "B", "jab", idea),))
        # the pool as it is, with no history: every fitting treatment
        NR.request(session, NR.window(session.entries), choices=picked, pick=lambda xs: seen.extend(xs) or xs[0])
        return {t.way for t in seen}

    assert "voice" not in ways("stamps down on the neck") and "voice" in ways("breaks the ribs in")


def test_no_time(tmp_path):
    """Scenario "No time": past death by a whole health with no finisher, there is no time for some of it."""
    (dealt,) = slain(tmp_path, 1.4).deaths
    seen = D.fitting(D.Dying("b", "B", instant=True))
    assert dealt.pace != "drawn" and dealt.response in D.INSTANT["response"]
    assert seen and not {t.response for t in seen} & {"fights", "bargains", "rages"}
    assert "drawn" not in {t.pace for t in seen}


def test_a_rat_and_a_machine():
    """Scenario "A rat and a machine": neither bargains, speaks nor understands; a person can do it all."""
    assert (D.kind_of(RAT), D.kind_of(MECH), D.kind_of({})) == (D.BEAST, D.MACHINE, D.PERSON)
    assert D.kind_of({"creature": "thug", "tags": ["male", "street"]}) == D.PERSON
    for kind in (D.BEAST, D.MACHINE):
        d = D.Dying("x", "X", kind)
        assert "bargains" not in options(d, "response")
        assert not {"voice", "understanding", "theirs"} & options(d, "way")
    for part, choices in D.PARTS.items():
        assert options(D.Dying("x", "X"), part) == set(choices)


def test_every_death_has_a_treatment():
    """No limits together leave nothing to deal, and no treatment contradicts itself."""
    for kind in (D.PERSON, D.BEAST, D.MACHINE):
        for instant in (False, True):
            for voiceless in (False, True):
                fit = D.fitting(D.Dying("x", "X", kind, instant, voiceless))
                assert fit
                assert not any(c <= set(t.record().values()) for t in fit for c in D.CLASHES)


def test_the_same_fighter_counts_more():
    d = D.Dying("b", "B")
    t = D.fitting(d)[0]
    assert D.staleness(t, [t.record()]) > D.staleness(t, [{**t.record(), "who": "other"}]) > D.staleness(t, []) == 0


def test_several_deaths_differ():
    """The deaths of one passage are dealt away from each other."""
    a, b = D.deal([D.Dying("a", "A"), D.Dying("b", "B")], pick=lambda xs: xs[0])
    assert all(getattr(a, part) != getattr(b, part) for part in D.PARTS)


def test_across_fights(tmp_path):
    """Scenario "Across fights": another fight's treatment, read from its log, is dealt to nobody here; a log that
    can't be read counts for nothing."""
    first = D.fitting(D.Dying("b-fighter", "B"))[0]
    for name, line in (
        ("one", json.dumps({"op": "tell", "text": "Old.", "deaths": [first.record()]})),
        ("two", '{"op": "tell", "deaths": ['),
        ("three", json.dumps({"op": "tell", "text": "No treatment."})),
    ):
        (tmp_path / "saves" / name).mkdir(parents=True)
        (tmp_path / "saves" / name / "fight.commands").write_text(line + "\n", encoding="utf-8")
    recent = D.recent([], root=tmp_path / "saves")
    assert recent == [first.record()]
    (tmp_path / "f").mkdir()
    seen: list[D.Treatment] = []
    killed(tmp_path / "f", recent=recent, pick=lambda xs: seen.extend(xs) or xs[0])
    assert seen and not any(getattr(t, part) == getattr(first, part) for t in seen for part in D.PARTS)


def test_recent_order_and_own_log(tmp_path):
    """This fight's own first, newest first, and its file isn't read again; then the other fights by age."""

    def told(way: str) -> dict:
        return {"op": "tell", "text": "x", "deaths": [{"who": "b", "way": way}]}

    for k, name in enumerate(("old", "new", "here")):
        path = tmp_path / name / "fight.commands"
        path.parent.mkdir()
        path.write_text(json.dumps(told(name)) + "\n", encoding="utf-8")
        os.utime(path, (1000 + k, 1000 + k))
    got = D.recent([told("a"), {**told("b"), "op": "shelved"}], tmp_path / "here", tmp_path)
    assert [d["way"] for d in got] == ["b", "a", "new", "old"]


def test_a_retry(killing, monkeypatch, tmp_path):  # noqa: F811  the fixture
    """Scenario "A retry": the death is dealt another treatment, and the entry keeps the new one."""
    monkeypatch.setattr(paths, "SAVES", tmp_path / "none")

    async def t(app, pilot):
        await play(app, pilot, "jab", "B", HIT)
        for _ in range(2):
            await press(pilot, "N", "enter")
            await settled(pilot)
        first, second = (r.deaths[0] for r in provider(app).requests)
        assert all(getattr(first, part) != getattr(second, part) for part in D.PARTS)
        assert [e["deaths"] for e in tells(app)] == [[second.record()]]

    run(make_app(killing, ["B dies.", "Again."]), t)


def test_the_prompt_has_no_stock_death():
    """The reactions the models repeated in every death are named in no rule they always read."""
    for stock in ("rattles", "hands that keep moving", "clawing at it", "say that in the prose"):
        assert stock not in NR.SYSTEM
