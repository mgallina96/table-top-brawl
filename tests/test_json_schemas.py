"""The JSON Schemas of the data files (schemas/, for text editors): up to date with the models, valid, never stricter
than the programs, with a help text on every field, and tied to their files in Zed's and VS Code's settings.

The shipped files are checked against them in test_shipped_data.py, the only test file that reads data/.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import random
import re
import sys
from pathlib import Path

import jsonschema
import pytest

from fights.engine import paths
from fights.engine import schema as S

ROOT = paths.ROOT
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "data"  # flat: the kinds' folders right under it


def generator():
    """schemas/generate.py as a module (schemas/ is no package)."""
    name = "json_schemas_generate"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "schemas" / "generate.py")
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


G = generator()
KINDS = sorted(G.BUILD)


def validator(kind: str) -> jsonschema.Draft7Validator:
    return jsonschema.Draft7Validator(json.loads((ROOT / "schemas" / f"{kind}.json").read_text(encoding="utf-8")))


def fixtures(kind: str) -> list[Path]:
    return sorted(FIXTURES.glob(G.FILES[kind].replace("settings/*/", "")))


def notes_out(record: dict) -> dict:
    return {k: v for k, v in record.items() if not k.startswith("_")}


def pool(key: str, check):
    """What the loaders and the lint say of a common file: its top-level keys, then each record's first problem."""

    def errors(data: dict) -> list[str]:
        if set(notes_out(data)) != {key} or not isinstance(data[key], list):
            return ["keys"]
        return [e for r in data[key] for e in ([check(r)] if isinstance(r, dict) else ["not an object"]) if e]

    return errors


def first(errors: list[str]) -> str | None:
    return errors[0] if errors else None


def with_actions(errors):
    """A sheet's or a creature's errors, its own actions' included (the editor lints each on its own)."""

    def check(c: dict) -> list[str]:
        found = errors(c)
        return found or [e for a in c.get("actions", []) for e in S.action_errors(a)]

    return check


ACCEPTS = {  # kind -> every reason the programs refuse a file's content, as the schema should see it
    "action": pool("actions", lambda a: first(S.action_errors(a))),
    "object": pool("objects", lambda o: S.check_object(o, template=True)),
    "creature": pool("creatures", lambda c: first(with_actions(lambda t: S.errors(S.CreatureTemplate, t))(c))),
    "fighter": with_actions(S.sheet_errors),
    "map": lambda d: S.errors(S.Map, d),
    "scenario": S.scenario_errors,
    "tournament": S.tournament_errors,
    "campaign": S.campaign_errors,
    "world": S.world_errors,
    "tileset": lambda d: S.errors(S.Tileset, notes_out(d)),
}


def test_the_schemas_are_up_to_date():
    assert not list(G.stale()), "run uv run python schemas/generate.py"


@pytest.mark.parametrize("kind", KINDS)
def test_a_schema_is_valid_and_every_field_has_its_help(kind):
    schema = validator(kind).schema
    jsonschema.Draft7Validator.check_schema(schema)
    assert kind in G.FILES
    nodes = {"": schema, **schema.get("$defs", {})}
    bare = [f"{n}.{k}" for n, d in nodes.items() for k, f in d.get("properties", {}).items() if not f.get("description")]
    assert not bare


@pytest.mark.parametrize("kind", sorted(ACCEPTS))
def test_the_fixtures_pass(kind):
    files = fixtures(kind)
    assert files
    for f in files:
        found = [f"{e.json_path}: {e.message}" for e in validator(kind).iter_errors(json.loads(f.read_text("utf-8")))]
        assert not found, f.name


def spots(node, at=()):
    """Every place in a record, as the path to it."""
    for k, v in node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ():
        yield (*at, k)
        yield from spots(v, (*at, k))


def singles(data: dict) -> list[dict]:
    """A common file as one file per entry (quicker to check after each change); any other file as it is."""
    key = next((k for k in ("actions", "objects", "creatures") if set(notes_out(data)) == {k}), None)
    return [{key: [entry]} for entry in data[key]] if key else [data]


VALUES = (None, True, False, 0, 1, -1, 3, 99, 0.5, "", " ", "x", "Two Words", "1d6", "STR", "STR|AGI", "win", "#a1b2c3")
VALUES += ([], ["x"], [1, 2], [1, 2, 3, 4], {}, {"x": 1})


def altered(record: dict, rng: random.Random) -> tuple[dict, str]:
    """A copy of the record with one value replaced, one key taken out or one unknown key put in, and what was done."""
    out = copy.deepcopy(record)
    *way, last = rng.choice(list(spots(out)))
    node = out
    for k in way:
        node = node[k]
    what = rng.choice(("set", "set", "drop", "add"))
    if what == "set":
        node[last] = rng.choice(VALUES)
    elif what == "drop":
        del node[last]
    elif isinstance(node, dict):
        node["zap"] = 1
    return out, f"{what} {[*way, last]}"


@pytest.mark.parametrize("kind", sorted(ACCEPTS))
def test_a_schema_is_never_stricter_than_the_programs(kind):
    """Whatever a schema marks as an error, the programs refuse too (the other way round, cross-field rules escape)."""
    rng = random.Random(kind)
    check, records = validator(kind), [r for f in fixtures(kind) for r in singles(json.loads(f.read_text("utf-8")))]
    caught = 0
    for _ in range(300):
        data, what = altered(rng.choice(records), rng)
        if problem := next(check.iter_errors(data), None):
            caught += 1
            assert ACCEPTS[kind](data), f"{what}: the schema alone refuses it ({problem.json_path}: {problem.message[:200]})"
    assert caught > 50  # and it does catch the typos


@pytest.mark.parametrize(
    "change",
    [
        {"hit_spott": True},
        {"category": "punch"},
        {"cost": -1},
        {"on_hit": [{"step": "push", "cels": 2}]},
        {"on_hit": [{"step": "condition", "cond": "sleepy"}]},
        {"hits": 9},
        {"roll": {"attack": "LUCK"}},
        {"light": None},
    ],
)
def test_the_action_schema_catches_a_slip(change):
    action = {"id": "jab", "name": "jab", "category": "strike", "target": "opponent", "range": ["striking"], "cost": 1}
    check = validator("action")
    before = len(list(check.iter_errors({"actions": [action]})))
    assert len(list(check.iter_errors({"actions": [action | change]}))) > before


def test_a_validator_with_no_shape_stops_the_generator(monkeypatch):
    monkeypatch.setattr(G.Generator, "unknown", set())
    monkeypatch.delitem(G.SHAPES, S._side)
    with pytest.raises(SystemExit, match=r"no shape.*_side"):
        G.text_of("scenario")


def test_a_field_with_no_help_stops_the_generator(monkeypatch):
    monkeypatch.delitem(G.HELP["Wave"], "every")
    with pytest.raises(SystemExit, match=r"no help.*Wave\.every"):
        G.text_of("scenario")


def test_check_writes_nothing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(G, "stale", lambda: {"action": "new"})
    monkeypatch.setattr(G, "HERE", tmp_path)
    assert G.main(["--check"]) == 1
    assert not list(tmp_path.iterdir())
    assert G.main([]) == 0
    assert (tmp_path / "action.json").read_text(encoding="utf-8") == "new"
    assert "schemas/action.json: written" in capsys.readouterr().out


def jsonc(path: Path) -> dict:
    """A settings file, its comment lines and trailing commas dropped."""
    text = re.sub(r"(?m)^\s*//.*$", "", path.read_text(encoding="utf-8"))
    return json.loads(re.sub(r",(\s*[\]}])", r"\1", text))


def test_vscode_ties_each_schema_to_its_files():
    wanted = [{"fileMatch": [f"data/{glob}"], "url": f"./schemas/{kind}.json"} for kind, glob in G.FILES.items()]
    assert jsonc(ROOT / ".vscode" / "settings.json")["json.schemas"] == wanted


def test_zed_ties_each_schema_to_its_files(tmp_path):
    """By a whole file: address: on Windows its JSON server can't load a relative one. Settings there are kept."""
    assert G.write_zed(tmp_path) == 0
    assert G.write_zed(tmp_path) == 1
    found = jsonc(tmp_path / ".zed" / "settings.json")["lsp"]["json-language-server"]["settings"]["json"]["schemas"]
    assert [s["fileMatch"] for s in found] == [[f"data/{glob}"] for glob in G.FILES.values()]
    folders = {s["url"].removesuffix(f"/{kind}.json") for s, kind in zip(found, G.FILES, strict=True)}
    assert len(folders) == 1
    assert re.fullmatch(r"file:///.+/schemas", folders.pop())
