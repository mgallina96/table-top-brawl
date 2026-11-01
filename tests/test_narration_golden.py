"""The narrator's words, frozen (v2-typed-events): the summary, the beat, the flags and the narration line of every
turn of seeded fights, and the CLI's JSON of a few `act` / `upkeep` runs. This snapshot is never updated by the change
that moves the outcome to typed events: whatever produces the outcome, these words come out byte-identical."""

from __future__ import annotations

import json
from collections import Counter

import pytest
from syrupy.extensions.json import JSONSnapshotExtension

from conftest import only, put, use_grid
from fights.engine import paths
from fights.engine import resolve as R
from invariants import COMPEL_FIRST, COMPELS, GRAPPLE, fight, frozen_pool

from fights.engine import narration as N

NEW_KEYS = ("events", "names")  # the JSON keys the typed events added: not part of the frozen words


@pytest.fixture
def snapshot_json(snapshot):
    return snapshot.use_extension(JSONSnapshotExtension)


@pytest.fixture(autouse=True)
def _frozen_pool():
    """The seeded fights play from the common pool they were frozen with (the pack actions came later)."""
    with frozen_pool():
        yield


def words(out) -> dict:
    """What the narrator reads of one turn."""
    return {
        "summary": N.summary(out),
        "beat": N.beat(out) if out.action is not None else None,
        "flags": N.flags(out),
        "line": N.narration_line(out),
    }


def map_of(name: str) -> dict:
    return R.load_map(str(paths.DATA / "maps" / f"{name}.json"))


def brawl(make_char, grid, around, seeds, **kw) -> list:
    log: list = []
    for seed in seeds:
        chars = [make_char(f"{n}{seed}", stats={"STR": 6, "AGI": 3, "TEC": 6}) for n in "ABCD"]
        fight(chars, seed, max_turns=40, grid=grid, around=around, log=log, **kw)
    return [words(ev) for ev in log]


def test_brawls_on_the_maps(make_char, snapshot_json):
    got = {
        "arena": brawl(make_char, None, None, range(4)),
        "warehouse": brawl(make_char, map_of("warehouse"), (24, 5), range(3)),
        "bar": brawl(make_char, map_of("bar"), (6, 8), range(3)),
        "bar back door": brawl(make_char, map_of("bar"), (20, 2), range(3)),
        "pit": brawl(make_char, map_of("pit_arena"), (14, 8), range(3)),
    }
    assert got == snapshot_json(name="maps")


def test_grapple_and_compel_pools(make_char, snapshot_json):
    log: list = []
    for seed in range(6):
        a, b, c, d = (make_char(f"{n}{seed}", stats={"STR": 6, "TEC": 9, "END": 3}) for n in "ABCD")
        only(a, b, c, d)
        a.session.set_range(a, b, "clinch")
        R.set_range_scene(c, a, "striking", [b, d])
        put(b, pinned_by=a["name"])
        R.st(b)["conditions"].update(prone=None)
        fight([a, b, c, d], seed, max_turns=40, prefer=GRAPPLE, log=log)
    grapple = [words(ev) for ev in log]
    log = []
    for seed in range(5):
        chars = [make_char(f"{n}{seed}", stats={"WIT": 8, "STR": 6}, actions=COMPELS) for n in "ABC"]
        only(*chars)
        R.set_range_scene(chars[0], chars[1], "striking")
        fight(chars, seed, max_turns=40, prefer=COMPEL_FIRST, log=log)
    compel = [words(ev) for ev in log]
    assert {"grapple": grapple, "compel": compel} == snapshot_json(name="pools")


def test_the_coverage_is_there(make_char):
    """The frozen fights reach the facts the events must keep telling (a snapshot of nothing proves nothing)."""
    seen: Counter = Counter()
    log: list = []
    for seed in range(6):
        a, b, c, d = (make_char(f"{n}{seed}", stats={"STR": 6, "TEC": 9, "END": 3}) for n in "ABCD")
        only(a, b, c, d)
        a.session.set_range(a, b, "clinch")
        R.set_range_scene(c, a, "striking", [b, d])
        put(b, pinned_by=a["name"])
        R.st(b)["conditions"].update(prone=None)
        fight([a, b, c, d], seed, max_turns=40, prefer=GRAPPLE, log=log)
    for out in log:
        seen.update(tag for _, tag in N.tags(out))
    assert seen["submission_locked"] and seen["down"]


def cli(capsys, *argv) -> dict:
    code = R.main([str(x) for x in argv])
    out = json.loads(capsys.readouterr().out)
    return {"code": code, **{k: v for k, v in out.items() if k not in NEW_KEYS}}


def test_the_cli_json(make_char, capsys, tmp_path, snapshot_json):
    a, b, c = make_char("A", initiative=3), make_char("B", initiative=1), make_char("C")
    d = make_char("D", current={"conditions": {"bleeding": [2, 1]}})
    R.set_range_scene(a, b, "apart")
    a.session.save()
    b.session.save()
    c.session.save()
    fa, fb, fc, fd = (tmp_path / f"{n}.json" for n in "ABCD")
    got = {
        "close_in": cli(capsys, "act", fa, "close_in", fb, "--seed", 1),
        "jab": cli(capsys, "act", fa, "jab", fb, "--seed", 3),
        "jab again": cli(capsys, "act", fb, "jab", fa, "--seed", 5),
        "shove": cli(capsys, "act", fa, "shove", fb, "--seed", 2),
        "guard": cli(capsys, "act", fa, "guard", "--seed", 4),
        "forced": cli(capsys, "act", fa, "jab", fc, "--force", "--seed", 3),
        "dry run": cli(capsys, "act", fb, "jab", fa, "--seed", 9, "--dry-run"),
        "upkeep": cli(capsys, "upkeep", fa),
        "bleeding upkeep": cli(capsys, "upkeep", fd),
    }
    assert got == snapshot_json(name="cli")
