"""Callouts on the map (expanded-map-log): the labels a resolved turn calls out (callout_specs()), where they go
(place_callouts(): above, below, beside, never over the actor or the target, inside the window), the 12-character
cut, map_text(callouts=) drawing them as the top layer, their timing with an Animation (callout_frames()), the
hidden plate (nothing before it springs) and the fight screen showing, holding and clearing them.

Sheets live in tmp_path; rolls are scripted; the app tests use tiny timings and the tests/tui.py helpers.
"""

from __future__ import annotations

import asyncio
import copy
import json
from pathlib import Path

import pytest

from fights import fight as F
from fights.ui import mapview as M
from fights.present.map import draw as MD  # the module that reads the motion and callout constants
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine.steps.migrate import migrate_action
from conftest import use_grid, ScriptedDice, common, initiative, Ground, made, rec
from fight_harness import HarnessFight, RecordingFight, fight_app, press, settled, start, until

BAR = paths.MAPS / "bar.json"
PLATE_CELL = (20, 1)


def put(chars, cells, grid=None):
    for i, (c, cell) in enumerate(zip(chars, cells, strict=True)):
        R.place_scene(c, cell, chars[:i], grid)
    for c in chars:
        c.session.save()
    return chars


@pytest.fixture
def ground(fight):
    return Ground(fight)


def texts(specs) -> dict:
    return {kind: text for kind, _, text, _ in specs}


def specs_of(ev, chars, action=None):
    by = {c["name"]: c for c in chars}
    cell = lambda n: (
        R.position(by[n]) or (tuple(R.st(by[n])["died_at"]) if R.st(by[n]).get("died_at") else None) if n else None
    )
    return M.callout_specs(ev.out, cell(ev["actor"]), cell(ev.get("target")), "#e69f00", action)


def row_text(text, y: int) -> str:
    return text.plain.split("\n")[y]


# =========================================================================== what is called out


class TestLabels:
    def test_a_jab_that_lands(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario")], [(3, 4), (4, 4)])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 4, "damage": 1}),
            )
        )
        assert ev["result"] == "hit"
        specs = specs_of(ev, [a, b])
        assert texts(specs) == {"actor": "jab", "target": "hit"}
        assert specs[0][1] == (3, 4) and specs[1][1] == (4, 4)
        assert specs[1][3] == "bold #e69f00"  # the actor's side colour

    def test_a_miss(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario")], [(3, 4), (4, 4)])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["result"] == "miss"
        specs = specs_of(ev, [a, b])
        assert texts(specs) == {"actor": "jab", "target": "miss"} and specs[1][3] == M.CALLOUT_MISS

    def test_a_crit(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario")], [(3, 4), (4, 4)])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
                ScriptedDice({"attack": 9, "defense": 1, "damage": 2}),
            )
        )
        assert ev["result"] == "crit" and texts(specs_of(ev, [a, b]))["target"] == "crit!"

    def test_down_and_dead(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario", current={"hp": 1})], [(3, 4), (4, 4)])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
                ScriptedDice({"attack": 6, "defense": 4, "damage": 4}),
            )
        )
        assert "Dario:down" in ev["flags"]
        assert texts(specs_of(ev, [a, b]))["target"] == "down!"
        a, b = put([make_char("Aida"), make_char("Bo", current={"hp": -9})], [(3, 4), (4, 4)])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
                ScriptedDice({"attack": 9, "defense": 1, "damage": 4}),
            )
        )
        R.cleanup_scene([a, b])
        assert "Bo:dead" in ev["flags"] and R.position(b) is None
        specs = specs_of(ev, [a, b])
        assert texts(specs)["target"] == "dead" and specs[1][1] == (4, 4)  # over the body, where it fell

    def test_out_cold_and_one_condition(self):
        ev = migrate_action(
            {
                "actor": "A",
                "action": "x",
                "action_name": "x",
                "category": "strike",
                "target": "B",
                "result": "hit",
                "damage": 2,
                "target_conditions": ["unconscious"],
                "flags": ["B:unconscious"],
            }
        )
        assert texts(M.callout_specs(made(**ev), (1, 1), (2, 1)))["target"] == "out cold"
        ev |= {"target_conditions": ["prone"], "flags": []}
        assert texts(M.callout_specs(made(**ev), (1, 1), (2, 1)))["target"] == "prone"
        ev |= {"target_conditions": ["off_balance"]}
        assert texts(M.callout_specs(made(**ev), (1, 1), (2, 1)))["target"] == "off balance"
        ev |= {"target_conditions": ["prone", "dazed"], "result": "crit"}  # two: the result instead
        assert texts(M.callout_specs(made(**ev), (1, 1), (2, 1)))["target"] == "crit!"

    def test_a_tackle_puts_them_down(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario")], [(3, 4), (5, 4)])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("tackle"), target=b, others=[a, b]),
                ScriptedDice({"attack": 7, "defense": 2, "damage": 1}),
            )
        )
        assert "prone" in ev["target_conditions"]
        assert texts(specs_of(ev, [a, b])) == {"actor": "tackle", "target": "prone"}

    def test_a_self_action_has_no_target_callout(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario")], [(3, 4), (4, 4)])
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("guard"), others=[a, b]), ScriptedDice()))
        assert texts(specs_of(ev, [a, b])) == {"actor": "cover up"}

    def test_a_pure_move_and_a_wait_say_nothing(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario")], [(2, 4), (7, 4)])
        dash = common("close_in")
        ev = rec(a.session.resolve(R.Command(actor=a, action=dash, target=b, others=[a, b], to=(6, 4)), ScriptedDice()))
        assert specs_of(ev, [a, b], dash) == [] and specs_of(ev, [a, b]) == []
        ev = rec(b.session.resolve(R.Command(actor=b, action=common("wait"), others=[a, b], to=(7, 3)), ScriptedDice()))
        assert specs_of(ev, [a, b]) == []

    def test_a_shove_that_misses_says_miss(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario")], [(3, 4), (4, 4)])
        shove = common("shove")
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=shove, target=b, others=[a, b]), ScriptedDice({"attack": 1, "defense": 10})
            )
        )
        assert texts(specs_of(ev, [a, b], shove)) == {"actor": "shove", "target": "miss"}

    def test_a_skipped_turn_says_nothing(self):
        assert M.callout_specs(made(actor="A", skipped=True), (1, 1), None) == []

    def test_the_twelve_character_cut(self):
        assert M.cut("close the distance") == "close the d…" and len(M.cut("close the distance")) == 12
        assert M.cut("haymaker") == "haymaker"
        ev = {
            "actor": "A",
            "action": "x",
            "action_name": "a very long signature move",
            "category": "strike",
            "target": None,
            "result": "auto",
            "flags": [],
        }
        (spec,) = M.callout_specs(made(**ev), (1, 1), None)
        assert spec[2] == "a very long…"

    def test_no_numbers(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario")], [(3, 4), (4, 4)])
        for rolls in ((6, 4, 1), (1, 10), (9, 1, 2)):
            ev = rec(
                a.session.resolve(
                    R.Command(actor=a, action=common("jab"), target=b, others=[a, b]),
                    ScriptedDice(dict(zip(("attack", "defense", "damage"), rolls))),
                )
            )
            assert not any(ch.isdigit() for _, _, text, _ in specs_of(ev, [a, b]) for ch in text)

    def test_trap_only_when_sprung(self):
        ev = {
            "actor": "A",
            "action": "wait",
            "flags": [],
            "terrain": [
                {"name": "A", "feature": "plate", "when": "enter", "at": [5, 5], "sprung": True},
                {"name": "A", "feature": "plate", "when": "enter", "at": [6, 5]},
            ],
        }
        assert M.callout_specs(made(**ev), (5, 5), None) == [("trap", (5, 5), "trap!", M.CALLOUT_TRAP)]


# =========================================================================== where they go


def grid(w=10, h=10):
    return {"w": w, "h": h}


class TestPlacement:
    def test_above_by_default(self):
        (c,) = M.place_callouts([("actor", (4, 5), "jab", "s")], grid())
        assert c.cell == (4, 4) and c.side == "above" and c.anchor == (4, 5)

    def test_below_on_the_top_row(self):
        (c,) = M.place_callouts([("actor", (4, 0), "jab", "s")], grid())
        assert c.cell == (4, 1) and c.side == "below"
        win = M.Viewport(0, 3, 10, 5, w=10, h=10)  # the window's top row, not the map's
        (c,) = M.place_callouts([("actor", (4, 3), "jab", "s")], grid(), win)
        assert c.cell == (4, 4) and c.side == "below"

    def test_moved_left_at_the_right_edge(self):
        (c,) = M.place_callouts([("actor", (9, 5), "haymaker", "s")], grid())  # 4 cells
        assert c.cell == (6, 4) and all(0 <= x < 10 for x in range(6, 10))

    def test_never_over_the_actor_or_the_target(self):
        specs = [("actor", (3, 5), "haymaker", "s"), ("target", (4, 4), "hit", "s")]
        calls = M.place_callouts(specs, grid())
        covered = {k: set(cells(c)) for k, c in ((c.kind, c) for c in calls)}
        assert (3, 5) not in covered["actor"] | covered["target"]
        assert (4, 4) not in covered["actor"] | covered["target"]
        assert not covered["actor"] & covered["target"]
        assert calls[0].side == "below"  # the row above held the target

    def test_overlap_goes_below(self):
        calls = M.place_callouts([("actor", (3, 5), "jab", "s"), ("target", (4, 5), "hit", "s")], grid())
        assert [c.side for c in calls] == ["above", "below"]

    def test_beside_when_above_and_below_are_out(self):
        (c,) = M.place_callouts([("actor", (2, 0), "jab", "s")], grid(10, 1))
        assert c.side == "right" and c.cell == (3, 0)
        (c,) = M.place_callouts([("actor", (9, 0), "jab", "s")], grid(10, 1))
        assert c.side == "left" and c.cell == (7, 0)

    def test_off_the_window_is_left_out(self):
        win = M.Viewport(0, 0, 5, 5, w=10, h=10)
        assert M.place_callouts([("actor", (7, 7), "jab", "s")], grid(), win) == []

    def test_every_placement_stays_in_the_window_and_off_the_anchors(self):
        win = M.Viewport(2, 2, 6, 5, w=10, h=10)
        for ax in range(2, 8):
            for ay in range(2, 7):
                for tx, ty in ((ax + 1, ay), (ax, ay - 1), (ax - 1, ay + 1)):
                    if not win.contains((tx, ty)):
                        continue
                    calls = M.place_callouts(
                        [("actor", (ax, ay), "a long name…", "s"), ("target", (tx, ty), "crit!", "s")], grid(), win
                    )
                    seen = set()
                    for c in calls:
                        for cell in cells(c):
                            assert win.contains(cell) and cell not in {(ax, ay), (tx, ty)} and cell not in seen
                            seen.add(cell)


def cells(c):
    return [(c.cell[0] + i, c.cell[1]) for i in range((len(c.text) + 1) // 2)]


# =========================================================================== drawing and timing


class TestDrawing:
    def test_drawn_over_the_composed_cells(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario")], [(3, 4), (4, 4)])
        g = R.default_grid()
        plain = M.map_text(g, [a, b])
        calls = M.place_callouts([("actor", (3, 4), "jab", "bold #fff"), ("target", (4, 4), "hit", "bold #f00")], g)
        text = M.map_text(g, [a, b], callouts=calls)
        assert row_text(text, 3)[6:10] == "jab " and row_text(text, 5)[8:12] == "hit "
        assert row_text(text, 4) == row_text(plain, 4)  # the fighters' row untouched
        start = len("\n".join(text.plain.split("\n")[:3])) + 1 + 6
        assert any(s.start <= start < s.end and f"on {M.CALLOUT_BG}" in str(s.style) for s in text.spans)

    def test_no_callouts_draw_as_before(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario")], [(3, 4), (4, 4)])
        g = R.default_grid()
        assert M.map_text(g, [a, b], callouts=[]) == M.map_text(g, [a, b])

    def test_the_callouts_end_before_the_move_after(self, make_char, ground):
        """A jab, then a step: the hit, its callouts read for CALLOUT_HOLD in position (the action's own animation),
        then the step with none; nothing is held after the motion. Before the step the actor's callout is anchored
        where each frame draws them."""
        a, b = put([make_char("Aida"), make_char("Dario")], [(3, 2), (4, 2)])
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b], then=(4, 1)),
                ScriptedDice({"attack": 9, "defense": 2, "damage": 3}),
            )
        )
        anim = M.build_animation(ev.out, before, [a, b], R.default_grid())
        specs = specs_of(ev, [a, b])
        held = M.callout_frames(anim, specs, ev.out.actor, ev.out.target)
        actor = R.fid(a)
        assert [f.phase for f in anim] == [M.ACT] * (len(anim) - 1) + [M.AFTER]
        beat = anim[-2]
        assert beat.duration == M.CALLOUT_HOLD and beat.fighters[actor] == (3, 2) and not beat.flash  # in position
        assert [s[0] for s in beat.calls] == ["actor", "target"]
        assert all(next(s[1] for s in f.calls if s[0] == "actor") == (3, 2) for f in anim[:-1])
        assert anim[-1].fighters[actor] == (4, 1) and anim[-1].calls == ()  # walking: no callout
        assert held == []

    def test_a_miss_is_called_before_the_move_after_it(self, make_char, ground):
        """A jab that misses, then a step: no flash, so the beat is the action's moment: "miss" shows from it, in
        position, not once the actor has walked away."""
        a, b = put([make_char("Aida"), make_char("Dario")], [(3, 2), (4, 2)])
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b], then=(4, 1)),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["result"] == "miss" and ev["moved_after"]["path"] == [[4, 1]]
        anim = M.build_animation(ev.out, before, [a, b], R.default_grid())
        M.callout_frames(anim, specs_of(ev, [a, b]), ev.out.actor, ev.out.target)
        assert [(f.phase, f.duration) for f in anim] == [(M.ACT, M.CALLOUT_HOLD), (M.AFTER, M.MOVE_STEP)]
        assert texts(anim[0].calls) == {"actor": "jab", "target": "miss"}  # at the action, before the step
        assert anim[1].calls == ()
        assert anim[0].fighters[R.fid(a)] == (3, 2) and anim[1].fighters[R.fid(a)] == (4, 1)

    def test_a_dash_gets_no_beat(self, make_char, ground):
        """A pure move has no action's moment to hold: its steps only."""
        a, b = put([make_char("Aida"), make_char("Dario")], [(2, 4), (8, 4)])
        before = R.copy_fighters([a, b])
        ev = rec(a.session.resolve(R.Command(actor=a, action=common("close_in"), target=b, others=[a, b]), ScriptedDice({})))
        anim = M.build_animation(ev.out, before, [a, b], R.default_grid())
        assert anim and all(f.phase == M.MOVE and f.duration != M.ACT_BEAT for f in anim)

    def test_a_beat_between_the_sections(self, make_char, ground):
        """Scenario "A beat between the sections": a walk up and a jab hold ACT_BEAT between the last step and the
        flash, where the walk left them; a jab from beside the foe is its own frames only."""
        a, b = put([make_char("Aida"), make_char("Dario")], [(2, 4), (6, 4)])
        before = R.copy_fighters([a, b])
        cmd = R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(5, 4))
        ev = rec(a.session.resolve(cmd, ScriptedDice({"attack": 6, "defense": 4, "damage": 1})))
        anim = M.build_animation(ev.out, before, [a, b], R.default_grid())
        steps = [i for i, f in enumerate(anim) if f.phase == M.MOVE]
        beat = anim[steps[-1]]
        assert beat.duration == M.ACT_BEAT and beat.fighters[R.fid(a)] == (5, 4) and not beat.flash
        assert anim[steps[-1] + 1].phase == M.ACT and anim[steps[-1] + 1].flash
        before = R.copy_fighters([a, b])
        cmd = R.Command(actor=a, action=common("jab"), target=b, others=[a, b])  # beside them now: no move
        ev = rec(a.session.resolve(cmd, ScriptedDice({"attack": 6, "defense": 4, "damage": 1})))
        anim = M.build_animation(ev.out, before, [a, b], R.default_grid())
        assert [f.duration for f in anim] == [M.HIT_FLASH] + [M.HIT_FADE_STEP] * len(M.HIT_FADE)

    def test_timed_with_the_frames(self, make_char, ground):
        a, b = put([make_char("Aida"), make_char("Dario")], [(2, 4), (6, 4)])
        before = R.copy_fighters([a, b])
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("jab"), target=b, others=[a, b], to=(5, 4)),
                ScriptedDice({"attack": 6, "defense": 4, "damage": 1}),
            )
        )
        anim = M.build_animation(ev.out, before, [a, b], R.default_grid())
        specs = specs_of(ev, [a, b])
        M.callout_frames(anim, specs)
        kinds = [[s[0] for s in f.calls] for f in anim]
        hit = len(anim) - 1 - len(M.HIT_FADE)  # the hit's flash, then its fading frames
        assert all(f.phase == M.MOVE for f in anim[:hit]) and all(k == [] for k in kinds[:hit])  # walking: none yet
        assert all(k == ["actor", "target"] for k in kinds[hit:])  # the action: the actor's, the target's from the hit
        ev = rec(
            b.session.resolve(
                R.Command(actor=b, action=common("jab"), target=a, others=[a, b]),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )  # a miss, no frame of its own
        anim = M.Animation([M.Frame(0.1, {"Dario": (6, 4)}), M.Frame(0.1, {"Dario": (6, 4)})])
        M.callout_frames(anim, specs_of(ev, [a, b]))
        assert [[s[0] for s in f.calls] for f in anim] == [["actor"], ["actor", "target"]]  # the last frame


def plain_bar(tmp_path):
    data = json.loads(BAR.read_text(encoding="utf-8"))
    data["rows"] = [r.replace("p", ".") for r in data["rows"]]
    del data["legend"]["p"]
    path = tmp_path / "plain_bar.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return R.load_map(str(path))


class TestHiddenPlate:
    def test_a_turn_next_to_the_plate_calls_out_nothing_of_it(self, make_char, ground, tmp_path):
        """A jab next to the unrevealed plate: the same callouts, drawn the same, as on the bar without a plate;
        none covers the plate's cell."""
        bar, plain = R.load_map(str(BAR)), plain_bar(tmp_path)
        drawn, placed = [], []
        for g in (bar, plain):
            aida, bo = put([make_char("Aida"), make_char("Bo")], [(21, 2), (20, 2)], g)
            use_grid(aida.session, g)
            ev = rec(
                aida.session.resolve(
                    R.Command(actor=aida, action=common("jab"), target=bo, others=[aida, bo]),
                    ScriptedDice({"attack": 6, "defense": 4, "damage": 2}),
                )
            )
            assert "terrain" not in ev
            calls = M.place_callouts(specs_of(ev, [aida, bo]), g)
            assert not any(PLATE_CELL in cells(c) for c in calls) and not any(c.kind == "trap" for c in calls)
            placed.append(calls)
            drawn.append(M.map_text(g, [aida, bo], actor=aida, tileset="dark", callouts=calls))
        assert R.unrevealed(bar, PLATE_CELL)
        assert placed[0] == placed[1] and drawn[0] == drawn[1]

    def test_once_it_springs_it_says_trap(self, make_char, ground):
        g = R.load_map(str(BAR))
        aida = put([make_char("Aida")], [(20, 2)], g)[0]
        use_grid(aida.session, g)
        ev = rec(
            aida.session.resolve(
                R.Command(actor=aida, action=common("guard"), others=[aida], to=PLATE_CELL),
                ScriptedDice({"cell_check": 6}),
            )
        )
        assert not R.unrevealed(g, PLATE_CELL)
        assert ("trap", PLATE_CELL, "trap!", M.CALLOUT_TRAP) in specs_of(ev, [aida])

    def test_the_ai_playouts_record_nothing(self, make_char, ground):
        g = R.load_map(str(BAR))
        aida = put([make_char("Aida")], [(22, 1)], g)[0]
        use_grid(aida.session, g)
        _, ev = R.resolve(
            aida.session.state.ai_view(),
            R.Command(actor=aida, action=common("wait"), others=[], to=PLATE_CELL),
            ScriptedDice(),
        )
        ev = rec(ev)
        assert M.callout_specs(ev.out, PLATE_CELL, None) == []


# =========================================================================== the fight screen


class App(HarnessFight):
    def __init__(self, *args, **kw):
        self.logged: list[str] = []
        super().__init__(*args, **kw)

    def log_line(self, text, style=""):
        self.logged.append(text)
        super().log_line(text, style)


@pytest.fixture
def scene(make_char, ground):
    a, b = make_char("A", initiative=5), make_char("B", initiative=1)
    return put([a, b], [(3, 4), (4, 4)])


@pytest.fixture
def hold(monkeypatch):
    def set_hold(seconds):
        monkeypatch.setattr(MD, "CALLOUT_HOLD", seconds)

    return set_hold


def run(app, test, *, rolls=(5, 5), size=(180, 60)):
    app.dice = initiative(app.chars, rolls)

    async def go():
        async with app.run_test(size=size) as pilot:
            await start(app, pilot)
            await test(app, pilot)

    asyncio.run(go())
    return app


async def jab(app, pilot, *rolls, target="B"):
    app.actions.set_target(target)
    await settled(pilot)
    ol = app.query_one("#actions")
    ol.highlighted = ol.get_option_index("jab")
    await settled(pilot)
    assert app.action_id == "jab" and app.target_id == target
    app.dice = ScriptedDice(dict(zip(("attack", "defense", "damage"), rolls)))


def shown(app) -> str:
    return str(app.part("map").render())


class TestScreen:
    def test_off_by_default(self, scene):
        assert fight_app(scene, "", None).callouts is False

        async def t(app, pilot):
            await jab(app, pilot, 6, 4, 1)
            await press(pilot, "x")
            assert app.part("map").held == () and "hit" not in shown(app)

        run(App(scene, "", None), t)

    def test_a_jab_that_lands_then_the_hold_ends(self, scene, hold):
        hold(0.2)

        async def t(app, pilot):
            await jab(app, pilot, 6, 4, 1)
            app.action_act()
            view = app.part("map")
            assert texts(view.held) == {"actor": "jab", "target": "hit"}
            assert "jab" in shown(app) and "hit" in shown(app) and app.actor["name"] == "B"
            await until(pilot, lambda: view.held == () and "hit" not in shown(app), what="the hold to end")

        run(App(scene, "", None, callouts=True), t)

    def test_a_miss(self, scene, hold):
        hold(30)

        async def t(app, pilot):
            await jab(app, pilot, 1, 10)
            app.action_act()
            await settled(pilot)
            assert texts(app.part("map").held)["target"] == "miss" and "miss" in shown(app)

        run(App(scene, "", None, callouts=True), t)

    def test_a_key_clears_them(self, scene, hold):
        hold(30)

        async def t(app, pilot):
            await jab(app, pilot, 6, 4, 1)
            app.action_act()
            view = app.part("map")
            assert view.held
            await press(pilot, "t")
            assert view.held == () and "hit" not in shown(app)

        run(App(scene, "", None, callouts=True), t)

    def test_the_next_turn_replaces_them(self, scene, hold):
        hold(30)

        async def t(app, pilot):
            await jab(app, pilot, 6, 4, 1)
            app.action_act()
            view = app.part("map")
            await jab_back(app, pilot)
            app.action_act()
            await settled(pilot)
            assert texts(view.held) == {"actor": "jab", "target": "miss"} and view.held[0][1] == (4, 4)

        run(App(scene, "", None, callouts=True), t)

    def test_dry_runs_call_out_nothing(self, scene, hold):
        hold(30)

        async def t(app, pilot):
            await jab(app, pilot, 6, 4, 1)
            app.action_dry_run()
            await settled(pilot)
            assert app.part("map").held == () and "hit" not in shown(app)

        run(App(scene, "", None, callouts=True), t)

    def test_not_with_the_map_hidden(self, scene, hold):
        hold(30)

        async def t(app, pilot):
            app.board.show_map(on=False)
            await settled(pilot)
            await jab(app, pilot, 6, 4, 1)
            app.action_act()
            await settled(pilot)
            assert app.part("map").held == ()

        run(App(scene, "", None, callouts=True), t)

    def test_with_motion_timed_then_held_then_a_key(self, make_char, ground, hold, monkeypatch):
        hold(30)
        for name in ("MOVE_STEP", "FLY_STEP", "FLASH", "HIT_FLASH", "HIT_FADE_STEP"):
            monkeypatch.setattr(MD, name, 30)
        monkeypatch.setattr(MD, "MOVE_MAX", 300)
        chars = put([make_char("A", initiative=5), make_char("B", initiative=1)], [(2, 4), (6, 4)])

        async def t(app, pilot):
            await jab(app, pilot, 6, 4, 1)
            app.board.map_pick((5, 4))
            await settled(pilot)
            app.action_act()
            view = app.part("map")
            assert view.playing and view.frame_now.calls == ()  # stepping into position: no callout yet
            assert "jab" not in shown(app) and "hit" not in shown(app)
            view.finish_motion()  # as the end of the animation: then the hold
            await settled(pilot)
            assert not view.playing and texts(view.held) == {"actor": "jab", "target": "hit"}
            assert app.actor["name"] == "B"
            await press(pilot, "t")  # a key clears them
            assert view.held == ()

        run(App(chars, "", None, callouts=True, motion=True), t)

    def test_a_key_during_the_motion_clears_them_too(self, make_char, ground, hold, monkeypatch):
        hold(30)
        for name in ("MOVE_STEP", "FLY_STEP", "FLASH", "HIT_FLASH", "HIT_FADE_STEP"):
            monkeypatch.setattr(MD, name, 30)
        chars = put([make_char("A", initiative=5), make_char("B", initiative=1)], [(2, 4), (6, 4)])

        async def t(app, pilot):
            await jab(app, pilot, 6, 4, 1)
            app.board.map_pick((5, 4))
            await settled(pilot)
            app.action_act()
            view = app.part("map")
            assert view.playing
            await press(pilot, "t")
            assert not view.playing and view.held == () and app.actor["name"] == "B"

        run(App(chars, "", None, callouts=True, motion=True), t)

    def test_main_passes_callouts(self, scene, monkeypatch):
        apps = []
        monkeypatch.setattr(
            F.FightApp, "run", lambda self: apps.append(self.fight)
        )  # the presenter: the fight it built
        for argv, want in (([], True), (["--callouts", "off"], False), (["--callouts", "on"], True)):
            monkeypatch.setattr(
                "sys.argv",
                [
                    "fight.py",
                    *[c["_path"] for c in scene],
                    "--no-log",
                    "--auto-place",
                    "--map",
                    str(R.default_map_path()),
                    *argv,
                ],
            )
            assert F.main() == 0
            assert apps[-1].callouts is want


async def jab_back(app, pilot):
    assert app.actor["name"] == "B"
    await jab(app, pilot, 1, 10, target="A")
