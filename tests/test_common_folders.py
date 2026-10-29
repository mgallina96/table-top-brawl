"""data/common/actions/, objects/ and creatures/ are folders: every .json file under them, subfolders
included and whatever their names, holds an "actions" / "objects" / "creatures" list; `load_entries()` merges
them in path order and rejects malformed files and duplicates, naming the file(s)."""

from __future__ import annotations

import json

import pytest
from conftest import action, use_library

from fights.engine import resolve as R

WOLF = R.load_entries(R.COMMON_CREATURES_PATH, "creatures", lambda t: t.get("id"))[0][1]


def put(root, rel, data):
    f = root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data))
    return f


def ids(acts):
    return [a["id"] for a in acts]


def use_actions(monkeypatch, root):
    monkeypatch.setattr(R, "COMMON_PATH", root)
    return R.common_actions()


class TestFolders:
    def test_every_file_in_every_subfolder_in_path_order(self, tmp_path, monkeypatch):
        root = tmp_path / "pool"
        put(root, "zz.json", {"actions": [action(id="z")]})
        put(root, "strikes/b.json", {"_doc": "notes are fine", "actions": [action(id="b1"), action(id="b2")]})
        put(root, "a/deep/er/x.json", {"actions": [action(id="x")]})
        put(root, "strikes/a.json", {"actions": []})  # an empty file is fine
        assert ids(use_actions(monkeypatch, root)) == ["x", "b1", "b2", "z"]
        assert all(a["source"] == "common" for a in R.common_actions())

    def test_hidden_and_non_json_files_are_skipped(self, tmp_path, monkeypatch):
        root = tmp_path / "pool"
        put(root, "ok.json", {"actions": [action(id="ok")]})
        put(root, ".draft.json", {"nope": 1})
        put(root, ".git/x.json", {"nope": 1})
        (root / "readme.md").write_text("# notes")
        assert ids(use_actions(monkeypatch, root)) == ["ok"]

    def test_a_single_file_still_works(self, tmp_path, monkeypatch):
        f = put(tmp_path, "one.json", {"actions": [action(id="only")]})
        assert ids(use_actions(monkeypatch, f)) == ["only"]

    def test_missing_folder(self, tmp_path, monkeypatch):
        with pytest.raises(SystemExit, match="no such folder"):
            use_actions(monkeypatch, tmp_path / "nowhere")

    @pytest.mark.parametrize(
        "data, msg",
        [
            ({"objects": []}, "needs a 'actions' list"),
            ({"actions": {"id": "x"}}, "needs a 'actions' list"),
            ([], "needs a 'actions' list"),
            ({"actions": [], "action": []}, r"unknown top-level keys \['action'\]"),
            ({"actions": ["jab"]}, "must be an object"),
        ],
    )
    def test_malformed_file_is_named(self, tmp_path, monkeypatch, data, msg):
        root = tmp_path / "pool"
        put(root, "good.json", {"actions": [action(id="fine")]})
        bad = put(root, "sub/bad.json", data)
        with pytest.raises(SystemExit, match=msg) as e:
            use_actions(monkeypatch, root)
        assert str(bad) in str(e.value)

    def test_invalid_json_is_named(self, tmp_path, monkeypatch):
        root = tmp_path / "pool"
        (root / "sub").mkdir(parents=True)
        (root / "sub" / "broken.json").write_text("{")
        with pytest.raises(SystemExit, match="broken.json: invalid JSON"):
            use_actions(monkeypatch, root)

    def test_duplicate_across_files_names_both(self, tmp_path, monkeypatch):
        root = tmp_path / "pool"
        first = put(root, "a.json", {"actions": [action(id="jab")]})
        second = put(root, "more/b.json", {"actions": [action(id="jab")]})
        with pytest.raises(SystemExit, match="duplicate 'jab'") as e:
            use_actions(monkeypatch, root)
        assert f"{first} and {second}" in str(e.value)

    def test_duplicate_in_one_file(self, tmp_path, monkeypatch):
        root = tmp_path / "pool"
        put(root, "a.json", {"actions": [action(id="jab"), action(id="jab")]})
        with pytest.raises(SystemExit, match="duplicate 'jab' in .*a.json$"):
            use_actions(monkeypatch, root)

    def test_validation_error_names_the_entrys_file(self, tmp_path, monkeypatch):
        root = tmp_path / "pool"
        put(root, "a.json", {"actions": [action(id="fine")]})
        put(root, "x/y/z.json", {"actions": [action(id="bad", on_hit=["dazzled"])]})
        with pytest.raises(SystemExit, match=r"z\.json: action 'bad': .*unknown condition 'dazzled'"):
            use_actions(monkeypatch, root)


class TestObjectsAndCreatures:
    def test_objects_from_a_tree(self, tmp_path, monkeypatch, fight):
        root = tmp_path / "objs"
        put(root, "weapons/blades.json", {"objects": [{"name": "dagger", "tags": ["light", "sharp"]}]})
        put(root, "junk.json", {"objects": [{"name": "brick", "tags": ["heavy", "throwable"]}]})
        monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", root)
        use_library(fight)
        assert [o["name"] for o in R.common_objects()] == ["brick", "dagger"]
        (d,) = fight.spawn_object("Dagger")
        assert d["tags"] == ["light", "sharp"] and list(fight.state.ground) == [d]

    def test_object_names_are_unique_ignoring_case(self, tmp_path, monkeypatch):
        root = tmp_path / "objs"
        put(root, "a.json", {"objects": [{"name": "Brick", "tags": ["heavy"]}]})
        put(root, "b.json", {"objects": [{"name": "brick", "tags": ["heavy"]}]})
        monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", root)
        with pytest.raises(SystemExit, match="duplicate 'brick'"):
            R.common_objects()

    def test_bad_object_names_its_file(self, tmp_path, monkeypatch):
        root = tmp_path / "objs"
        put(root, "sub/odd.json", {"objects": [{"name": "thing", "tags": [], "damage": "lots"}]})
        monkeypatch.setattr(R, "COMMON_OBJECTS_PATH", root)
        with pytest.raises(SystemExit, match=r"odd\.json: thing: damage must look like"):
            R.common_objects()

    def test_creatures_from_a_tree(self, tmp_path, monkeypatch):
        root = tmp_path / "beasts"
        put(root, "forest/canines.json", {"creatures": [WOLF]})
        put(root, "city.json", {"creatures": [dict(WOLF, id="stray", name="Stray")]})
        monkeypatch.setattr(R, "COMMON_CREATURES_PATH", root)
        assert [t["id"] for t in R.common_creatures()] == ["stray", "wolf"]
        (c,) = R.spawn_creature("wolf", tmp_path / "fight")
        assert c["creature"] == "wolf"

    def test_creature_ids_unique_across_files(self, tmp_path, monkeypatch):
        root = tmp_path / "beasts"
        put(root, "a.json", {"creatures": [WOLF]})
        put(root, "b/c.json", {"creatures": [WOLF]})
        monkeypatch.setattr(R, "COMMON_CREATURES_PATH", root)
        with pytest.raises(SystemExit, match="duplicate 'wolf' in .*a.json and .*c.json"):
            R.common_creatures()


def test_cli_common_takes_a_folder(tmp_path, capsys, make_char):
    a, b = make_char("A"), make_char("B")
    R.set_range_scene(a, b, "apart")  # the CLI needs everyone placed
    a.session.save()
    b.session.save()
    root = tmp_path / "pool"
    put(root, "x/only.json", {"actions": [{"id": "only", "name": "only", "category": "recovery", "target": "self"}]})
    R.main(["--common", str(root), "options", a["_path"], b["_path"]])
    out = json.loads(capsys.readouterr().out)
    assert [u["id"] for u in out["usable"]] == ["only"]


def test_shipped_folders_load():
    """The real folders: something in each, and nothing loaded twice."""
    for load in (R.common_actions, R.common_objects, R.common_creatures):
        assert load()


class TestLibraries:
    """A Library is the pools of one set of folders; two of them live side by side."""

    def test_two_libraries_give_two_pools(self, tmp_path):
        one, two = tmp_path / "one", tmp_path / "two"
        put(one, "a.json", {"actions": [action(id="first")]})
        put(two, "a.json", {"actions": [action(id="second")]})
        lib1 = R.library(one, R.COMMON_OBJECTS_PATH, R.COMMON_CREATURES_PATH)
        lib2 = R.library(two, R.COMMON_OBJECTS_PATH, R.COMMON_CREATURES_PATH)
        sheet = {"name": "X", "actions": [action(id="mine")]}
        assert ids(lib1.pool(sheet)) == ["first", "mine"]
        assert ids(lib2.pool(sheet)) == ["second", "mine"]

    def test_a_pool_is_computed_once_per_sheet(self, tmp_path):
        put(tmp_path, "a.json", {"actions": [action(id="first")]})
        lib = R.library(tmp_path, R.COMMON_OBJECTS_PATH, R.COMMON_CREATURES_PATH)
        sheet = {"name": "X", "actions": [action(id="mine")]}
        assert lib.pool(sheet) is lib.pool(sheet)
        assert lib.pool({"name": "Y", "actions": []}) is not lib.pool(sheet)

    def test_the_same_folders_are_one_library_until_reloaded(self):
        lib = R.library()
        assert R.library() is lib
        R.reload_library()
        assert R.library() is not lib
