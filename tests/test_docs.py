"""The developer docs stay honest: `docs/dev/` is a fixed set; the docs, CLAUDE.md, the house rules and the
agent's instructions name only code and paths that exist (a stale name in a spec is a warning). Text and `ast` only:
no app is imported, so it runs in the core tier on every PR."""

from __future__ import annotations

import ast
import json
import re
import warnings
from pathlib import Path

import pytest

from fights.engine import paths

ROOT = paths.ROOT
DEV = ROOT / "docs" / "dev"
DEV_DOCS = (
    "architecture.md",
    "engine.md",
    "grid.md",
    "narration.md",
    "ai.md",
    "ui.md",
    "scenarios.md",
    "testing.md",
    "web.md",
    "presenters.md",
)
# Names from Textual, pydantic, pytest, the standard library and the tools that the docs may name.
THIRD_PARTY = frozenset(
    {
        "run_test",
        "export_screenshot",
        "model_validate",
        "model_dump",
        "model_copy",
        "model_fields",
        "pilot",
        "pause",
        "randint",
        "random",
        "Random",
        "choice",
        "perf_counter",
        "monkeypatch",
        "tmp_path",
        "parametrize",
        "mark",
        "fixture",
        "warns",
        "raises",
        "approx",
        "skip",
        "xfail",
        "filterwarnings",
        "snapshot",
        "settings",
        "given",
        "run_worker",
        "call_later",
        "call_after_refresh",
        "set_interval",
        "set_timer",
        "refresh",
        "query_one",
        "compose",
        "on_mount",
        "BINDINGS",
        "CSS",
        "DEFAULT_CSS",
        "ModalScreen",
        "Screen",
        "App",
        "Widget",
        "Static",
        "DataTable",
        "OptionList",
        "Input",
        "TextArea",
        "RichLog",
        "Tree",
        "TabbedContent",
        "TextualDiagnosticWarning",
        "BaseModel",
        "ConfigDict",
        "Field",
        "field_validator",
        "model_validator",
        "dataclass",
        "frozen",
        "slots",
        "lru_cache",
        "cache",
        "deepcopy",
        "json",
        "pathlib",
        "argparse",
        "uuid4",
        "wcwidth",
        "pyscn",
        "ruff",
        "noqa",
        "TYPE_CHECKING",
        "__file__",
        "__name__",
        "__main__",
        "UserWarning",
        "ValueError",
        "KeyError",
        "SystemExit",
        *(f"tui_{k}" for k in ("editor", "fight")),
        "PgUp",
        "PgDn",
        "ARG001",
        "grade",
        "health_score",
        "complexity_score",
        "duplication_score",
        "coupling_score",
        "cohesion_score",
        "dependency_score",
        "architecture_score",
        "dead_code_score",
        "uv_build",
        "JSON",
        "UTF",
        "CRLF",
        "LF",
        "SVG",
        "CBO",
        "CI",
        "UUID",
        "ANSI",
        "TUI",
        "CLI",
        "AI",
        "DSL",
        "RNG",
        "CLAUDE_CODE_REMOTE",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "GITHUB_ACTIONS",
        "GITHUB_TOKEN",
    }
)
# Sheet, creature, object and action ids the specs and docs use as worked examples (data, not code).
EXAMPLES = frozenset(
    {"aida_grassi", "aida_grassi_2", "zoie_ross", "wolf_1", "wolf_copy", "rat_king", "pool_table", "leg_kick"}
)
PATH_PREFIXES = ("src/", "tests/", "data/", "docs/", "openspec/", ".claude/", ".github/")
RUNTIME_PATHS = ("data/logs", "data/exports")  # made by running the apps, never committed
FILE_EXTENSIONS = frozenset(
    {
        "py",
        "json",
        "md",
        "yaml",
        "yml",
        "toml",
        "txt",
        "svg",
        "sh",
        "log",
        "jsonl",
        "state",
        "commands",
        "lock",
        "cfg",
        "ini",
        "html",
        "css",
        "png",
    }
)

IDENT = re.compile(r"[A-Za-z_]\w*")
FENCE = re.compile(r"^```.*?^```", re.S | re.M)
SPAN = re.compile(r"`([^`\n]+)`")
CALL = re.compile(r"^([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\([^()]*\)$")
DOTTED = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+$")
CAMEL = re.compile(r"^[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]*)+$")
UPPER = re.compile(r"^[A-Z][A-Z0-9_]{3,}$")
SNAKE = re.compile(r"^_*[a-z][a-z0-9]*(?:_[a-z0-9]+)+_*$")


def read(path: Path) -> str:
    """A text file, UTF-8, with LF newlines (some files are CRLF in the working tree)."""
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def defined_names(root: Path) -> set[str]:
    """Every name `src/`, `tests/` and `docs/manual/*.py` define: functions, classes, methods, module-level,
    class-level and `self.` assignments, parameters and module (file or package) names; plus the identifier-shaped
    string literals of `src/` (status keys, event types, action fields) and the keys and strings of the test
    fixtures' JSON (action ids, creature ids), which the docs name as data, not as code."""
    names: set[str] = set()
    files = [*(root / "src").rglob("*.py"), *(root / "tests").rglob("*.py"), *(root / "docs" / "manual").glob("*.py")]
    for file in files:
        names.add(file.stem)
        names.add(file.parent.name)
        try:
            tree = ast.parse(read(file))
        except SyntaxError:
            continue
        in_src = file.relative_to(root).parts[0] == "src"
        for node in ast.walk(tree):
            names |= _node_names(node)
            if (
                in_src
                and isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and IDENT.fullmatch(node.value)
            ):
                names.add(node.value)
    for file in (root / "tests" / "fixtures" / "data").rglob("*.json"):
        names |= json_names(read(file))
    return names


def json_names(text: str) -> set[str]:
    """The identifier-shaped keys and string values of a JSON document."""
    try:
        data = json.loads(text)
    except ValueError:
        return set()
    found: set[str] = set()
    stack = [data]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            found |= {k for k in item if IDENT.fullmatch(k)}
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, str) and IDENT.fullmatch(item):
            found.add(item)
    return found


def _node_names(node: ast.AST) -> set[str]:
    """The names one AST node defines."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        args = node.args
        return {node.name, *(a.arg for a in [*args.posonlyargs, *args.args, *args.kwonlyargs])}
    if isinstance(node, ast.ClassDef):
        return {node.name}
    if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(getattr(node, "ctx", None), ast.Store):
        return {node.id if isinstance(node, ast.Name) else node.attr}
    if isinstance(node, ast.alias):
        return {(node.asname or node.name).split(".")[-1]}
    return set()


def blank_fences(text: str) -> str:
    """The text with its fenced code blocks emptied (same line numbers): their lines aren't spans."""
    return FENCE.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def spans(text: str):
    """(line number, span) for every backticked span outside the fenced blocks."""
    for number, line in enumerate(blank_fences(text).split("\n"), 1):
        for m in SPAN.finditer(line):
            yield number, m.group(1).strip()


def identifier(span: str) -> str | None:
    """The identifier a span names when it is shaped like code, else None (prose, a path, a command)."""
    if "/" in span or " " in span:
        return None
    call = CALL.match(span)
    word = call.group(1) if call else span
    last = word.split(".")[-1]
    if DOTTED.match(word) and last in FILE_EXTENSIONS:
        return None
    shaped = (
        bool(call)
        or bool(DOTTED.match(word))
        or bool(UPPER.match(last))
        or bool(CAMEL.match(last))
        or bool(SNAKE.match(last))
    )
    return last if shaped and re.fullmatch(r"[A-Za-z_]\w*", last) else None


def stale_names(text: str, defined: set[str]) -> list[tuple[int, str]]:
    """(line, span) for each code-shaped span whose identifier nothing defines."""
    found = []
    for number, span in spans(text):
        name = identifier(span)
        if name and name not in defined and name not in THIRD_PARTY | EXAMPLES:
            found.append((number, span))
    return found


def missing_paths(text: str, root: Path) -> list[tuple[int, str]]:
    """(line, path) for each path a span names (a token starting with a repository folder) that doesn't exist; a
    `*` pattern must match something, a `<placeholder>` or `{a,b}` is skipped."""
    found = []
    for number, span in spans(text):
        for token in span.split():
            token = token.rstrip(".,;:)")
            if not token.startswith(PATH_PREFIXES) or any(c in token for c in "<>{}"):
                continue
            if token.rstrip("/").startswith(RUNTIME_PATHS):
                continue
            target = token.rstrip("/")
            if "*" in target:
                ok = any(root.glob(target))
            else:
                ok = (root / target).exists()
            if not ok:
                found.append((number, token))
    return found


def checked_docs(root: Path) -> list[Path]:
    """The files whose names and paths must be real."""
    docs = sorted((root / "docs" / "dev").glob("*.md"))
    docs += [
        root / "CLAUDE.md",
        root / "openspec" / "config.yaml",
        root / ".claude" / "agents" / "change-implementer.md",
    ]
    return [d for d in docs if d.exists()]


def set_findings(root: Path, names: tuple[str, ...]) -> list[str]:
    """The files `docs/dev/` has that it shouldn't, and the ones it lacks."""
    dev = root / "docs" / "dev"
    found = []
    present = {p.name for p in dev.glob("*") if p.is_file()} if dev.exists() else set()
    for name in sorted(present - set(names)):
        found.append(f"docs/dev/{name} is not in the set of developer docs ({sorted(names)})")
    for name in sorted(set(names) - present):
        found.append(f"docs/dev/{name} is missing")
    return found


def link_findings(root: Path, names: tuple[str, ...]) -> list[str]:
    """`architecture.md` links every other file of `docs/dev/`; CLAUDE.md links `architecture.md`."""
    found = []
    architecture = root / "docs" / "dev" / "architecture.md"
    text = read(architecture) if architecture.exists() else ""
    for name in sorted(set(names) - {"architecture.md"}):
        if f"]({name}" not in text:
            found.append(f"docs/dev/architecture.md doesn't link {name}")
    claude = root / "CLAUDE.md"
    if not claude.exists() or "docs/dev/architecture.md" not in read(claude):
        found.append("CLAUDE.md doesn't link docs/dev/architecture.md")
    return found


def doc_findings(root: Path, defined: set[str]) -> list[str]:
    """Every stale name and missing path of the checked docs, as 'file:line names `x`, ...' lines."""
    found = []
    for doc in checked_docs(root):
        rel = doc.relative_to(root).as_posix()
        text = read(doc)
        found += [f"{rel}:{n} names `{s}`, defined nowhere" for n, s in stale_names(text, defined)]
        found += [f"{rel}:{n} names the path {p}, which doesn't exist" for n, p in missing_paths(text, root)]
    return found


@pytest.fixture(scope="module")
def defined() -> set[str]:
    return defined_names(ROOT)


def test_the_docs_name_only_code_and_paths_that_exist(defined):
    """Every code name and repository path the developer docs, CLAUDE.md, the house rules and the agent name."""
    found = doc_findings(ROOT, defined)
    assert not found, "stale names or paths:\n" + "\n".join(found)


def test_the_set_of_the_developer_docs():
    """docs/dev/ holds exactly the known files."""
    found = set_findings(ROOT, DEV_DOCS)
    assert not found, "\n".join(found)


def test_the_doc_map_links():
    """architecture.md links the other docs, CLAUDE.md links architecture.md."""
    found = link_findings(ROOT, DEV_DOCS)
    assert not found, "\n".join(found)


def test_stale_names_in_the_specs_are_only_warnings(defined):
    """A spec is edited through a change, so a rename mustn't block a PR: each stale name is a warning."""
    for spec in sorted((ROOT / "openspec" / "specs").glob("*/spec.md")):
        for number, span in stale_names(read(spec), defined):
            warnings.warn(f"{spec.relative_to(ROOT).as_posix()}:{number} names `{span}`, defined nowhere", stacklevel=1)


# The checks themselves, on synthetic docs.


def synthetic(tmp_path: Path, files: dict[str, str]) -> Path:
    """A repository of `files` in tmp_path."""
    for name, content in files.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return tmp_path


def test_a_removed_function_is_found(tmp_path):
    root = synthetic(
        tmp_path,
        {
            "src/fights/a.py": "def kept():\n    pass\n",
            "docs/dev/engine.md": "line one\n\n`R.fork()` copies a scene, `kept()` doesn't.\n",
        },
    )
    found = doc_findings(root, defined_names(root))
    assert found == ["docs/dev/engine.md:3 names `R.fork()`, defined nowhere"]


def test_a_missing_path_is_found(tmp_path):
    root = synthetic(tmp_path, {"CLAUDE.md": "See `docs/v2/plan.md` and `docs/dev/*.md` and `data/logs/<date>`.\n"})
    found = doc_findings(root, set())
    assert found == [
        "CLAUDE.md:1 names the path docs/v2/plan.md, which doesn't exist",
        "CLAUDE.md:1 names the path docs/dev/*.md, which doesn't exist",
    ]


def test_a_pattern_path_matches_at_least_one_file(tmp_path):
    root = synthetic(
        tmp_path,
        {
            "CLAUDE.md": "`docs/dev/*.md` and `uv run python docs/manual/generate.py`\n",
            "docs/dev/a.md": "x\n",
            "docs/manual/generate.py": "x = 1\n",
        },
    )
    assert doc_findings(root, defined_names(root)) == []


def test_a_third_party_name_passes(tmp_path):
    root = synthetic(
        tmp_path, {"docs/dev/testing.md": "Use `export_screenshot()` and `run_test()`, `other_thing()`.\n"}
    )
    assert THIRD_PARTY >= {"export_screenshot", "run_test"}
    assert doc_findings(root, set()) == ["docs/dev/testing.md:1 names `other_thing()`, defined nowhere"]


def test_prose_and_commands_are_not_names(tmp_path):
    root = synthetic(
        tmp_path, {"CLAUDE.md": "`uv run fight`, `jab`, `a.json`, `1.5`, `Aida Grassi`\n```\nnot_a_span()\n```\n"}
    )
    assert doc_findings(root, set()) == []


def test_the_set_check(tmp_path):
    root = synthetic(tmp_path, {"docs/dev/grid.md": "x", "docs/dev/editor.md": "x"})
    found = set_findings(root, ("grid.md", "ai.md"))
    assert any("docs/dev/editor.md is not in the set" in f for f in found) and "docs/dev/ai.md is missing" in found
    assert set_findings(synthetic(tmp_path / "ok", {"docs/dev/grid.md": "x"}), ("grid.md",)) == []


def test_the_doc_map_check(tmp_path):
    root = synthetic(tmp_path, {"docs/dev/architecture.md": "[engine](engine.md)\n", "CLAUDE.md": "no link\n"})
    found = link_findings(root, ("architecture.md", "engine.md", "grid.md"))
    assert found == ["docs/dev/architecture.md doesn't link grid.md", "CLAUDE.md doesn't link docs/dev/architecture.md"]
