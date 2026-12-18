"""Fighter ids (v2-fighter-ids): every reference in a fight's state, an outcome and the apps' maps is the sheet file's
stem, never the display name; old name-keyed files migrate on read. The fixtures' stems (aida_grassi.json) differ
from their names ("Aida Grassi"), and uuid-named copies differ from both, so a site that still uses the name shows."""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import sys
import uuid
from pathlib import Path

import pytest
from fight_harness import served_fights

from conftest import ScriptedDice, action, common, state_of, made, rec
from fights.engine import fightfiles as FIGHTFILES
from fights import fight as F
from fights.engine import ai as AI
from fights.engine import filenames as FN
from fights.engine import objectives as OB
from fights.engine import paths
from fights.engine import resolve as R
from fights.engine import narration as N
from fights.engine import tournament as TN

HIT = {"attack": 6, "defense": 5}
AIDA, ZOIE, LUZ = "aida_grassi", "zoie_ross", "luz_avalos"


def fixture(stem: str) -> Path:
    return paths.FIGHTERS / f"{stem}.json"


def copy_sheet(folder: Path, stem: str, as_stem: str | None = None, **change) -> Path:
    """A copy of a fixture sheet in `folder` as `<as_stem>.json` (default: the fixture's stem), with `change`."""
    folder.mkdir(parents=True, exist_ok=True)
    data = json.loads(fixture(stem).read_text(encoding="utf-8")) | change
    out = folder / f"{as_stem or stem}.json"
    out.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return out


def pair(fight, folder: Path, stems=(AIDA, ZOIE), names: tuple | None = None):
    """Aida and Zoie joined to `fight` from copies named `names` (stems; default their own), at striking range."""
    names = names or stems
    a, z = (fight.join(R.load(str(copy_sheet(folder, s, n)))) for s, n in zip(stems, names, strict=True))
    fight.set_range(a, z, "striking")
    return a, z


def uuid_names() -> tuple[str, str]:
    return str(uuid.uuid4()), str(uuid.uuid4())


# --------------------------------------------------------------------------- the id


class TestTheId:
    def test_a_readable_file_name(self):
        c = R.load(str(fixture(AIDA)))
        assert R.fid(c) == AIDA and c["name"] == "Aida Grassi"

    def test_a_uuid_file_name(self, tmp_path):
        u = str(uuid.uuid4())
        c = R.load(str(copy_sheet(tmp_path, AIDA, u)))
        assert R.fid(c) == u and FN.is_uuid_name(c["_path"])

    def test_in_memory_only(self, tmp_path, fight):
        fight.join(R.load(str(fixture(AIDA))))
        fight.save()
        assert "_id" not in json.loads(fixture(AIDA).read_text(encoding="utf-8"))
        assert set(state_of(fight.folder)["fighters"]) == {AIDA}

    def test_no_id_no_fallback(self):
        with pytest.raises(KeyError):
            R.fid({"name": "Aida Grassi"})

    def test_built_in_memory(self):
        wolf = R.creature_sheet(R.creature_template("wolf"), "Wolf 1")
        assert R.fid(wolf) == "wolf_1"
        from fights.engine import balance as B

        assert R.fid(B.fighter(wolf, "Attacker")) == "attacker" and R.fid(B.baseline(5)) == "baseline"

    def test_same_stem_twice_is_refused(self, tmp_path, capsys):
        """fight-state, "Same stem twice": exits 1 naming both files and fights-uuid-names."""
        one = copy_sheet(tmp_path / "a", AIDA)
        two = copy_sheet(tmp_path / "b", AIDA, name="Other Aida")
        with pytest.raises(SystemExit) as e:
            R.main(["act", str(one), "jab", str(two)])
        msg = str(e.value.code)
        assert str(one) in msg and str(two) in msg and "fights-uuid-names" in msg
        assert "fights-uuid-names" in R.check_scene([R.load(str(one)), R.load(str(two))])

    def test_a_rename_keeps_the_state(self, tmp_path, fight):
        """fight-state, "Renamed in the editor": the id is the file's, so a new name keeps the fight state."""
        path = copy_sheet(tmp_path, LUZ, "marco", name="Marco")
        c = fight.join(R.load(str(path)))
        R.st(c)["hp"] = 6
        fight.save()
        data = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(data | {"name": "Marco Rossi"}), encoding="utf-8")
        back = R.open_fight(fight.folder).join(R.load(str(path)))
        assert back["name"] == "Marco Rossi" and R.st(back)["hp"] == 6


# --------------------------------------------------------------------------- references in the state


class TestReferences:
    def test_range_by_id(self, tmp_path, fight):
        """action-resolution, "Keyed by id"."""
        a, z = pair(fight, tmp_path)
        a.session.set_range(a, z, "clinch")
        assert R.reach_of(a) == {ZOIE: "clinch"} and R.reach_of(z) == {AIDA: "clinch"}
        assert [{g["holder"], g["held"]} for g in a.session.state.grapples] == [{AIDA, ZOIE}]  # one relation, by id

    def test_pin_and_choke_by_id(self, tmp_path, fight):
        """grappling, "Pin a downed opponent" and "A choke records the holder's id"."""
        a, z = pair(fight, tmp_path)
        a.session.set_range(a, z, "clinch")
        R.st(z)["conditions"]["prone"] = None
        a.session.resolve(R.Command(actor=a, action=common("pin"), target=z, others=[a, z]), ScriptedDice(HIT))
        assert R.pinned_by(z) == AIDA
        a.session.resolve(R.Command(actor=a, action=common("choke"), target=z, others=[a, z]), ScriptedDice(HIT))
        a.session.resolve(
            R.Command(actor=a, action=common("choke"), target=z, others=[a, z]), ScriptedDice(HIT | {"yield": 10})
        )  # the lock closes: one yield check
        assert R.hold_on(z)["holder"] == AIDA and R.pinned_by(z) == AIDA

    def test_compel_by_id(self, tmp_path, fight):
        """compulsion, "Ids, not names"."""
        a, z = pair(fight, tmp_path)
        R.set_range_scene(a, z, "apart")
        a["stats"]["WIT"] = 9
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("compel_duel"), target=z, others=[a, z]), ScriptedDice(HIT)
            )
        )
        comp = R.compulsion(z)
        assert comp["by"] == AIDA and comp["target"] == AIDA
        assert f"{ZOIE}:compelled" in ev["flags"] and ev["compelled"]["target"] == AIDA
        assert ev["names"] == {AIDA: "Aida Grassi", ZOIE: "Zoie Ross"}
        assert "Zoie Ross is compelled to use" in ev["summary"] and "against Aida Grassi" in ev["summary"]

    def test_the_target_flees(self, tmp_path, fight):
        """compulsion, "The target flees": the compulsion naming her id loses its target."""
        a, z = pair(fight, tmp_path)
        R.set_range_scene(a, z, "apart")
        a.session.resolve(R.Command(actor=a, action=common("compel_duel"), target=z, others=[a, z]), ScriptedDice(HIT))
        assert R.forget_target(z, AIDA) and R.compulsion(z)["target"] is None

    def test_death_forgets_the_target(self, tmp_path, fight):
        a, z = pair(fight, tmp_path)
        R.set_range_scene(a, z, "apart")
        a.session.resolve(R.Command(actor=a, action=common("compel_duel"), target=z, others=[a, z]), ScriptedDice(HIT))
        R.st(a)["hp"] = -R.st(a)["max_hp"]
        notes = R.cleanup_scene([a, z])
        assert R.compulsion(z)["target"] is None and (ZOIE, notes[-1][1]) in notes
        assert "Aida Grassi is dead" in notes[-1][1]

    def test_an_interrupt_releases_by_id(self, tmp_path, fight):
        a, z = pair(fight, tmp_path)
        luz = fight.join(R.load(str(copy_sheet(tmp_path, LUZ))))
        a.session.set_range(a, z, "clinch")
        R.st(z)["conditions"]["prone"] = None
        a.session.resolve(R.Command(actor=a, action=common("pin"), target=z, others=[a, z, luz]), ScriptedDice(HIT))
        R.set_range_scene(luz, a, "striking", [z])
        ev = rec(
            luz.session.resolve(
                R.Command(actor=luz, action=common("pull_off"), target=a, others=[a, z, luz]),
                ScriptedDice({"attack": 10, "defense": 1}),
            )
        )
        assert ev["released"] == [ZOIE] and f"{ZOIE}:released" in ev["flags"]
        assert ev["names"][ZOIE] == "Zoie Ross" and "Zoie Ross is pulled free of the hold" in ev["summary"]

    def test_kept_down_by_id(self, tmp_path, fight):
        a, z = pair(fight, tmp_path)
        a.session.set_range(a, z, "clinch")
        R.st(a)["conditions"]["prone"] = None
        ev = rec(
            a.session.resolve(
                R.Command(actor=a, action=common("scramble_up"), others=[a, z]),
                ScriptedDice({"attack": 1, "defense": 10}),
            )
        )
        assert ev["kept_down_by"] == [ZOIE] and ev["contests"][0]["vs"] == ZOIE
        assert "Aida Grassi is kept down by Zoie Ross" in ev["flags"]

    def test_sides_and_lethality_by_id(self, tmp_path, fight):
        """fight-ai, "Override beats the sheet": the fight's overrides are keyed by id."""
        a, z = pair(fight, tmp_path)
        a.sheet["side"] = "bar"
        assert R.side_of(a, {AIDA: "cops"}) == "cops" and R.side_of(a, {"Aida Grassi": "cops"}) == "bar"
        assert AI.lethality_of(a, {AIDA: "dead"}) == "dead"


# --------------------------------------------------------------------------- the outcome


class TestTheOutcome:
    def test_a_jab_between_readable_stems(self, tmp_path, fight):
        """narration-output, "A jab between readable stems"."""
        a, z = pair(fight, tmp_path)
        ev = rec(
            a.session.resolve(R.Command(actor=a, action=common("jab"), target=z, others=[a, z]), ScriptedDice(HIT))
        )
        assert ev["actor"] == AIDA and ev["target"] == ZOIE
        assert ev["names"] == {AIDA: "Aida Grassi", ZOIE: "Zoie Ross"}
        assert ev["summary"].startswith("Aida Grassi") and ev["target_state"]["range"] == {AIDA: "striking"}

    def test_a_tag_flag_by_id(self):
        """narration-output, "A tag flag by id"."""
        e = made(
            actor="x",
            target=ZOIE,
            names={"x": "Aida", ZOIE: "Zoie Ross"},
            action_name="jab",
            category="strike",
            result="hit",
            flags=[f"{ZOIE}:down"],
        )
        assert "Zoie Ross goes down" in N.summary(e) and "Zoie Ross goes down" in N.beat(e)

    @pytest.mark.parametrize("aid", ["jab", "compel_duel", "pin"])
    def test_same_words_as_before(self, tmp_path, aid, fight):
        """narration-output, "Same words as before": the summary and the beat don't see the ids."""
        out = []
        for stems in ((("Aida Grassi", "Zoie Ross")), uuid_names()):
            session = R.open_fight(tmp_path / f"fight{len(out)}")
            a, z = pair(session, tmp_path / str(len(out)), names=stems)
            R.set_range_scene(a, z, "apart" if aid == "compel_duel" else "clinch")
            R.st(z)["conditions"]["prone"] = None
            ev = rec(
                a.session.resolve(
                    R.Command(actor=a, action=common(aid), target=z, others=[a, z]),
                    ScriptedDice(HIT | ({"damage": 2} if aid == "jab" else {})),
                )
            )
            out.append((ev["summary"], ev["beat"]))
        assert out[0] == out[1]

    def test_a_skipped_turn(self, tmp_path, fight):
        a, _ = pair(fight, tmp_path)
        R.st(a)["hp"] = 0
        ev = rec(R.upkeep_scene(a, ScriptedDice()))
        assert ev["actor"] == AIDA and ev["names"] == {AIDA: "Aida Grassi"} and ev["summary"] == "Aida Grassi is down."

    def test_ids_dont_move_a_decision(self, tmp_path, fight):
        """fight-ai, "Ids don't move a decision"."""
        out = []
        for stems in ((("Aida Grassi", "Zoie Ross")), uuid_names()):
            session = R.open_fight(tmp_path / f"fight{len(out)}")
            a, z = pair(session, tmp_path / str(len(out)), names=stems)
            ranked = AI.suggest(a, [a, z], set())
            out.append(
                [(r["action"]["id"], r["target"] and r["target"]["name"], r.get("to"), r["score"]) for r in ranked]
            )
        assert out[0] == out[1]


# --------------------------------------------------------------------------- the command line


def run(capsys, *argv):
    code = R.main([str(x) for x in argv])
    return code, json.loads(capsys.readouterr().out)


class TestCli:
    def test_range_by_id(self, capsys):
        """resolve-cli, "Range by id"."""
        code, out = run(capsys, "range", "Aida Grassi", "Zoie Ross", "clinch")
        assert code == 0 and set(out["positions"]) == {AIDA, ZOIE} and out["between"] == [AIDA, ZOIE]
        assert out["names"] == {AIDA: "Aida Grassi", ZOIE: "Zoie Ross"}

    def test_a_compel_target_by_name(self, capsys, tmp_path):
        """resolve-cli, "A compel target by name"."""
        goad = action(
            id="goad",
            name="goad",
            category="dirty",
            range=["apart", "striking", "clinch"],
            attack="WIT",
            defense="NRV",
            compel={"category": "strike", "target": "choose", "resist": {"stat": "NRV", "dc": 20}},
        )
        del goad["source"]
        a = copy_sheet(tmp_path, AIDA, actions=[goad])
        z, luz = copy_sheet(tmp_path, ZOIE), copy_sheet(tmp_path, LUZ)
        run(capsys, "range", a, z, "apart")
        run(capsys, "range", a, luz, "striking", "--with", z)
        for seed in range(50):
            code, out = run(
                capsys, "act", a, "goad", luz, "--with", z, "--compel-target", "zoie ross", "--seed", seed, "--dry-run"
            )
            assert code == 0, out
            if out["result"] != "miss":
                break
        assert code == 0 and out["compelled"]["target"] == ZOIE and out["names"][ZOIE] == "Zoie Ross"

    def test_status_by_id(self, capsys):
        code, out = run(capsys, "status", "Aida Grassi")
        assert code == 0 and AIDA in out and out["names"] == {AIDA: "Aida Grassi"}


# --------------------------------------------------------------------------- old fight states


def old_state(folder: Path, status: dict) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / R.STATE
    path.write_text(json.dumps({"status": status, "ground": []}, indent=2), encoding="utf-8")
    return path


def entry(c_path: Path, **over) -> dict:
    s = R.fresh_status(json.loads(c_path.read_text(encoding="utf-8")))
    return s | over


class TestMigration:
    def test_an_old_cli_fight(self, capsys):
        """fight-state, "An old CLI fight"."""
        old_state(
            R.CLI_FIGHT,
            {
                "Aida Grassi": entry(fixture(AIDA), hp=6, position=[3, 4], range={"Zoie Ross": "clinch"}),
                "Zoie Ross": entry(fixture(ZOIE), position=[4, 4], range={"Aida Grassi": "clinch"}),
            },
        )
        code, ev = run(capsys, "act", "Aida Grassi", "jab", "Zoie Ross", "--seed", 1)
        assert code == 0 and ev["actor_state"]["hp"] == 6
        data = state_of(R.CLI_FIGHT)
        assert data["version"] == 7 and set(data["fighters"]) == {AIDA, ZOIE}
        assert [(g["kind"], {g["holder"], g["held"]}) for g in data["grapples"]] == [("clinch", {AIDA, ZOIE})]
        assert "range" not in data["fighters"][AIDA]

    def test_a_dry_run_migrates_nothing_on_disk(self, capsys):
        """fight-state, "A dry run migrates nothing on disk"."""
        path = old_state(
            R.CLI_FIGHT,
            {
                "Aida Grassi": entry(fixture(AIDA), position=[3, 4], range={"Zoie Ross": "striking"}),
                "Zoie Ross": entry(fixture(ZOIE), position=[4, 4], range={"Aida Grassi": "striking"}),
            },
        )
        before = path.read_bytes()
        code, out = run(capsys, "act", "Aida Grassi", "jab", "Zoie Ross", "--seed", 1, "--dry-run")
        assert code == 0, out
        assert path.read_bytes() == before

    def test_someone_who_fled(self, tmp_path):
        """fight-state, "Someone who fled": the settings still list her sheet."""
        folder = tmp_path / "old"
        luz = copy_sheet(tmp_path, LUZ, "lucia", name="Lucia")
        aida = copy_sheet(tmp_path, AIDA)
        old_state(folder, {"Lucia": entry(luz, hp=5), "Aida Grassi": entry(aida)})
        (folder / FIGHTFILES.SETTINGS).write_text(json.dumps({"sheets": [str(luz), str(aida)]}), encoding="utf-8")
        session = R.open_fight(folder, sheets=[str(luz), str(aida)])
        session.join(R.load(str(aida)))
        session.save()
        assert state_of(folder, "lucia")["hp"] == 5 and state_of(folder)["version"] == 7

    def test_nobody_by_that_name(self, tmp_path, capsys):
        """fight-state, "Nobody by that name"."""
        folder = tmp_path / "old"
        aida = copy_sheet(tmp_path, AIDA)
        old_state(
            folder, {"Ghost": entry(aida), "Aida Grassi": entry(aida, range={"Ghost": "striking"}, pinned_by="Ghost")}
        )
        session = R.open_fight(folder, sheets=[str(aida)])
        assert "fight.state: no sheet named 'Ghost'; their state is dropped" in capsys.readouterr().err
        c = session.join(R.load(str(aida)))
        assert R.reach_of(c) == {} and R.pinned_by(c) is None and set(session.state.fighters) == {AIDA}

    def test_an_older_fight_folder(self, tmp_path):
        """fight-state, "Resuming an old fight": a sheet's leftover names the others by name."""
        folder = tmp_path / "old"
        folder.mkdir()
        dario = copy_sheet(tmp_path, ZOIE, "dario", name="Dario")
        data = json.loads(fixture(LUZ).read_text(encoding="utf-8"))
        data |= {"name": "Marco", "current_status": entry(fixture(LUZ), hp=6, range={"Dario": "striking"})}
        marco = tmp_path / "marco.json"
        marco.write_text(json.dumps(data), encoding="utf-8")
        (folder / FIGHTFILES.SETTINGS).write_text(json.dumps({"sheets": [str(marco), str(dario)]}), encoding="utf-8")
        session = R.open_fight(folder, sheets=[str(marco), str(dario)])
        c = session.join(R.load(str(marco)))
        assert R.st(c)["hp"] == 6 and "range" not in R.st(c)  # the leftover's range is not kept: nothing stores one

    def test_an_old_settings_file(self, tmp_path, monkeypatch):
        """fight-screen, "An old settings file": sides by name read as ids, written back by id."""
        folder = tmp_path / "old"
        folder.mkdir()
        luz, aida = copy_sheet(tmp_path, LUZ), copy_sheet(tmp_path, AIDA)
        (folder / FIGHTFILES.SETTINGS).write_text(
            json.dumps(
                {
                    "sheets": [str(luz), str(aida)],
                    "sides": {"Luz Avalos": "cops"},
                    "lethal": {},
                    "env": "",
                    "auto": ["Aida Grassi"],
                }
            ),
            encoding="utf-8",
        )
        apps = []
        served_fights(monkeypatch, apps)  # the fight main() would serve, not started
        monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder), "--no-log"])
        assert F.main() == 0
        app = apps[0]
        assert app.sides == {LUZ: "cops"} and app.auto == {AIDA}
        assert R.side_of(app.by_id(LUZ), app.sides) == "cops"
        saved = app.settings()
        assert saved["version"] == 2 and saved["auto"] == [AIDA] and "sides" not in saved  # the state's now
        assert state_of(app.creature_dir)["sides"] == {LUZ: "cops"}

    def test_an_old_scenario_state(self, tmp_path):
        """scenarios, "An old scenario state"."""
        folder = tmp_path / "old"
        folder.mkdir()
        aida = copy_sheet(tmp_path, AIDA)
        (folder / FIGHTFILES.SETTINGS).write_text(
            json.dumps(
                {
                    "sheets": [str(aida)],
                    "objectives": [],
                    "scenario_state": {
                        "refs": {"aida": "Aida Grassi"},
                        "fled": ["Aida Grassi"],
                        "seen": {"Aida Grassi": "players"},
                        "started": {"players": ["Aida Grassi"]},
                    },
                }
            ),
            encoding="utf-8",
        )
        st = OB.ScenarioState.from_json(FIGHTFILES.load_settings(folder)["scenario_state"])
        assert st.refs == {"aida": AIDA} and st.fled == [AIDA] and st.seen == {AIDA: "players"}
        assert st.started == {"players": [AIDA]} and st.names == {AIDA: "Aida Grassi"}

    def test_protecting_someone_who_goes_down(self, tmp_path, fight):
        """scenarios, "Protecting someone who goes down"."""
        a, z = pair(fight, tmp_path)
        st = OB.ScenarioState(refs={"aida": AIDA})
        R.st(a)["hp"] = 0
        R.st(a)["conditions"]["down"] = None
        out = OB.check_outcome([{"type": "protect", "side": "players", "who": ["aida"]}], [a, z], None, None, st)
        assert out["text"] == "Players lose: Aida Grassi is down" and st.refs == {"aida": AIDA}


# --------------------------------------------------------------------------- tournaments


def tournament(tmp_path, participants) -> TN.TournamentState:
    data = {"name": "Id Cup", "seed": 7, "participants": participants, "rounds": ["tournament_duel"]}
    path = tmp_path / "tournaments" / "cup.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return TN.TournamentState.start(tmp_path / "tour", TN.load_tournament(path))


class TestTournaments:
    def test_a_numbered_copy(self, tmp_path):
        """tournaments, "A numbered copy"."""
        state = tournament(tmp_path, [{"sheet": "fighters/aida_grassi.json"}] * 2)
        assert [(f["name"], f["id"]) for f in state.record["fighters"]] == [
            ("Aida Grassi", AIDA),
            ("Aida Grassi 2", "aida_grassi_2"),
        ]
        assert Path(state.sheet_for("aida_grassi_2")).stem == "aida_grassi_2"
        assert state.record["entrants"][1] == {"name": "Aida Grassi 2", "members": ["aida_grassi_2"]}

    def test_an_old_tournament_state(self, tmp_path):
        """tournaments, "An old tournament state"."""
        state = tournament(tmp_path, [{"sheet": "fighters/aida_grassi.json"}, {"sheet": "fighters/zoie_ross.json"}])
        data = json.loads((state.folder / TN.STATE_FILE).read_text(encoding="utf-8"))
        data.pop("version")
        for f in data["tournament"]["fighters"]:
            f.pop("id")
        names = {AIDA: "Aida Grassi", ZOIE: "Zoie Ross"}
        data["tournament"]["entrants"] = [
            {"name": e["name"], "members": [names[m] for m in e["members"]]} for e in data["tournament"]["entrants"]
        ]
        data["status"] = {
            "Aida Grassi": {
                "hp": 4,
                "range": {"Zoie Ross": "clinch"},
                "pinned_by": "Zoie Ross",
                "conditions": {"pinned": None},
            }
        }  # grapple keys of an old status
        data["control"] = {names[k]: v for k, v in data["control"].items()}
        data["killed"] = ["Zoie Ross"]
        (state.folder / TN.STATE_FILE).write_text(json.dumps(data), encoding="utf-8")
        back = TN.TournamentState.load(state.folder)
        assert back.status == {AIDA: {"hp": 4, "conditions": {}}} and back.killed == [ZOIE]  # no grapple keys
        assert set(back.control) == {AIDA, ZOIE} and back.members("Aida Grassi") == [AIDA]
        back.save()
        assert json.loads((state.folder / TN.STATE_FILE).read_text(encoding="utf-8"))["version"] == 2


# --------------------------------------------------------------------------- the uuid migration


def test_a_fight_state_follows_the_rename(tmp_path, monkeypatch, fight):
    """data-file-names, "A fight state follows the rename"."""
    data = tmp_path / "data"
    shutil.copytree(paths.DATA, data)
    monkeypatch.setattr(paths, "DATA", data)
    monkeypatch.setattr(R, "FIGHTERS_PATH", data / "fighters")
    aida, zoie = data / "fighters" / f"{AIDA}.json", data / "fighters" / f"{ZOIE}.json"
    folder = data / "logs" / "2026-10-01_120000"
    session = R.open_fight(folder)
    a, z = session.join(R.load(str(aida))), session.join(R.load(str(zoie)))
    session.set_range(a, z, "clinch")
    session.set_status(a, {**R.st(a), "hp": 6})
    (folder / FIGHTFILES.SETTINGS).write_text(
        json.dumps(
            {
                "version": 2,
                "sheets": [os.path.abspath(aida), os.path.abspath(zoie)],
                "sides": {AIDA: "red"},
                "lethal": {},
                "env": "",
                "auto": [ZOIE],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    renames = dict(FN.migrate(data))
    new_aida, new_zoie = renames[aida].stem, renames[zoie].stem
    state = state_of(folder)
    assert set(state["fighters"]) == {new_aida, new_zoie}
    assert [{g["holder"], g["held"]} for g in state["grapples"]] == [{new_aida, new_zoie}]
    log = (folder / "fight.commands").read_text(encoding="utf-8")
    assert AIDA not in log, re.findall(r".{50}aida_grassi.{50}", log)[:3]
    assert new_aida in log and f"$DATA/fighters/{renames[aida].name}" in log  # the log follows too (portable)
    settings = json.loads((folder / FIGHTFILES.SETTINGS).read_text(encoding="utf-8"))
    assert settings["sides"] == {new_aida: "red"} and settings["auto"] == [new_zoie]
    back = R.open_fight(folder).join(R.load(str(renames[aida])))
    assert R.st(back)["hp"] == 6 and R.clinch_partners(back) == [new_zoie]
    before = {p: p.read_bytes() for p in folder.iterdir()}
    assert FN.migrate(data) == [] and {p: p.read_bytes() for p in folder.iterdir()} == before  # idempotent


def test_a_renamed_sheet_resumes(tmp_path, monkeypatch, capsys, fight):
    """fight-screen, "A renamed sheet resumes": HP, cell and side kept, no warning."""
    folder = tmp_path / "logs" / "2026-10-01_120000"
    luz, aida = copy_sheet(tmp_path, LUZ, "luz", name="Luz"), copy_sheet(tmp_path, AIDA)
    session = R.open_fight(folder)
    a, b = session.join(R.load(str(luz))), session.join(R.load(str(aida)))
    session.place(a, (3, 4))
    session.place(b, (8, 4))
    session.set_status(a, {**R.st(a), "hp": 6})
    session.set_sides({"luz": "cops"})
    (folder / FIGHTFILES.SETTINGS).write_text(
        json.dumps({"version": 2, "sheets": [str(luz), str(aida)], "sides": {"luz": "cops"}}), encoding="utf-8"
    )
    data = json.loads(luz.read_text(encoding="utf-8"))
    luz.write_text(json.dumps(data | {"name": "Luz Avalos"}), encoding="utf-8")
    apps = []
    served_fights(monkeypatch, apps)  # the fight main() would serve, not started
    monkeypatch.setattr(sys, "argv", ["fight.py", "--resume", str(folder), "--no-log"])
    assert F.main() == 0
    c = apps[0].by_id("luz")
    assert c["name"] == "Luz Avalos" and R.st(c)["hp"] == 6 and R.position(c) == (3, 4)
    assert R.side_of(c, apps[0].sides) == "cops" and "no sheet" not in capsys.readouterr().err


def test_check_scene_names_still_unique(tmp_path):
    a = R.load(str(copy_sheet(tmp_path / "a", AIDA)))
    b = R.load(str(copy_sheet(tmp_path / "b", ZOIE, name="Aida Grassi")))
    assert R.check_scene([a, b]) == "the same character was given twice"
    assert R.check_scene([a, copy.deepcopy(R.load(str(fixture(ZOIE))))]) is None
