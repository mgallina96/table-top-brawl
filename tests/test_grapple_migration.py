"""Older files with range maps and grapple keys load as relations (fight-state, "Older range maps and grapple keys
migrate on read"): a version-4 fight.state, a clinch the cells deny, a sheet's starting_status, a tournament's status,
and the old log's `relate` entry.
"""

from __future__ import annotations

import json
from pathlib import Path

from conftest import state_of
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import tournament as TN

AIDA, ZOIE = "aida_grassi", "zoie_ross"

LOCK = {"by": AIDA, "action": "choke", "name": "choke", "escape_penalty": 3, "hold": {"stamina": 1}}


def sheet_path(stem: str) -> str:
    return str(paths.FIGHTERS / f"{stem}.json")


def entry(stem: str, **over) -> dict:
    return R.fresh_status(json.loads(Path(sheet_path(stem)).read_text(encoding="utf-8"))) | over


def write_v4(folder: Path, aida: dict, zoie: dict) -> None:
    """A version-4 fight.state: the grapples still in the statuses."""
    folder.mkdir(parents=True, exist_ok=True)
    record = {
        "version": 4,
        "seq": 0,
        "fighters": {AIDA: aida, ZOIE: zoie},
        "present": [AIDA, ZOIE],
        "ground": [],
        "terrain": {"spent": [], "revealed": []},
        "sides": {},
        "env": [],
    }
    (folder / R.STATE).write_text(json.dumps(record, indent=2), encoding="utf-8")


def reopen(folder: Path):
    return R.open_fight(folder, sheets=[sheet_path(AIDA), sheet_path(ZOIE)])


class TestVersion4:
    def test_a_clinch_with_a_pin_a_locked_hold_and_a_let_go(self, tmp_path):
        folder = tmp_path / "old"
        write_v4(
            folder,
            entry(AIDA, position=[3, 4], range={ZOIE: "clinch"}),
            entry(
                ZOIE,
                position=[4, 4],
                range={AIDA: "clinch"},
                pinned_by=AIDA,
                submission_by=AIDA,
                submission_progress=2,
                submission_hold=LOCK,
                let_go=True,
                conditions={"pinned": None, "prone": None},
            ),
        )
        session = reopen(folder)
        by_kind = {g["kind"]: g for g in session.state.grapples}
        assert sorted(by_kind) == ["clinch", "hold", "pin"]
        assert by_kind["clinch"]["while_out"] == [ZOIE]
        assert (by_kind["pin"]["holder"], by_kind["pin"]["held"]) == (AIDA, ZOIE)
        assert by_kind["hold"]["progress"] == 2
        assert by_kind["hold"]["lock"] == {k: v for k, v in LOCK.items() if k != "by"}
        for c in session.chars:
            assert not set(R.st(c)) & set(R.LEGACY_GRAPPLE_KEYS)
        zoie = session.fighter(ZOIE)
        assert R.has(zoie, "pinned") and "pinned" not in R.st(zoie)["conditions"] and R.pinned_by(zoie) == AIDA

    def test_the_first_save_writes_the_new_shape(self, tmp_path):
        folder = tmp_path / "old"
        write_v4(
            folder,
            entry(AIDA, position=[3, 4], range={ZOIE: "clinch"}),
            entry(ZOIE, position=[4, 4], range={AIDA: "clinch"}, pinned_by=AIDA),
        )
        session = reopen(folder)
        session.save()
        data = state_of(folder)
        assert data["version"] == 7
        assert [g["kind"] for g in data["grapples"]] == ["clinch", "pin"]
        assert not any(set(s) & set(R.LEGACY_GRAPPLE_KEYS) for s in data["fighters"].values())

    def test_a_clinch_the_cells_deny(self, tmp_path):
        folder = tmp_path / "old"
        write_v4(
            folder,
            entry(AIDA, position=[3, 4], range={ZOIE: "clinch"}),
            entry(ZOIE, position=[7, 4], range={AIDA: "clinch"}, pinned_by=AIDA),
        )
        session = reopen(folder)
        assert session.state.grapples == ()
        assert R.band_between(session.fighter(AIDA), session.fighter(ZOIE)) == "apart"
        assert not R.has(session.fighter(ZOIE), "pinned")

    def test_a_recorded_striking_is_just_the_cells(self, tmp_path):
        folder = tmp_path / "old"
        write_v4(
            folder,
            entry(AIDA, position=[3, 4], range={ZOIE: "striking"}),
            entry(ZOIE, position=[4, 4], range={AIDA: "striking"}),
        )
        session = reopen(folder)
        assert session.state.grapples == ()
        assert R.band_between(session.fighter(AIDA), session.fighter(ZOIE)) == "striking"

    def test_a_pin_outside_a_clinch_is_dropped(self, tmp_path):
        folder = tmp_path / "old"
        write_v4(
            folder,
            entry(AIDA, position=[3, 4], range={ZOIE: "striking"}),
            entry(ZOIE, position=[4, 4], range={AIDA: "striking"}, pinned_by=AIDA, conditions={"pinned": None}),
        )
        session = reopen(folder)
        assert session.state.grapples == () and not R.has(session.fighter(ZOIE), "pinned")


class TestOlderRecords:
    def test_an_old_log_entry_relates(self, tmp_path):
        """A command log from before relations replays its `relate` entry as the clinch or its end."""
        from fights.engine import session as SE

        folder = tmp_path / "x"
        s = R.open_fight(folder, sheets=[sheet_path(AIDA), sheet_path(ZOIE)])
        a, z = s.join(R.load(sheet_path(AIDA))), s.join(R.load(sheet_path(ZOIE)))
        s.set_range(a, z, "striking")
        clinched = SE.apply_entry(s.state, {"op": "relate", "a": AIDA, "b": ZOIE, "r": "clinch", "n": 9})
        assert [g["kind"] for g in clinched.grapples] == ["clinch"]
        ended = SE.apply_entry(clinched, {"op": "relate", "a": AIDA, "b": ZOIE, "r": "striking", "n": 10})
        assert ended.grapples == ()

    def test_an_old_sheet_status(self, tmp_path):
        data = json.loads(Path(sheet_path(AIDA)).read_text(encoding="utf-8"))
        data["starting_status"] |= {"range": {}, "pinned_by": None, "submission_progress": 0}
        path = tmp_path / "old_aida.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        loaded = R.load(str(path))  # it loads
        status = R.fresh_status(loaded)  # and a fighter starts without the keys
        assert not set(status) & set(R.LEGACY_GRAPPLE_KEYS)

    def test_a_recovered_status_holds_no_grapple(self):
        recovered = TN.recover(entry(AIDA, range={ZOIE: "clinch"}, pinned_by=ZOIE, submission_progress=1))
        assert not set(recovered) & set(R.LEGACY_GRAPPLE_KEYS)
