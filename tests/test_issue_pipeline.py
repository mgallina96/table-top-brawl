"""The issue pipeline's decisions (.github/issue-pipeline/pipeline.py): the `issue-pipeline` spec."""

import importlib.util
import json
from pathlib import Path

import pytest

FOLDER = Path(__file__).resolve().parents[1] / ".github" / "issue-pipeline"


@pytest.fixture
def P(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    spec = importlib.util.spec_from_file_location("issue_pipeline", FOLDER / "pipeline.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def review(state, commit="head", who="owner", at="2026-01-02"):
    return {"user": {"login": who}, "state": state, "commit_id": commit, "submitted_at": at}


def check(conclusion, at="1"):
    return {"name": "pytest", "conclusion": conclusion, "started_at": at}


@pytest.mark.parametrize(
    ("state", "labels", "has_pr", "stage"),
    [
        ("open", {"to do"}, False, "spec"),
        ("open", {"to do", "small"}, False, "implement"),
        ("open", {"to do", "spec approved"}, False, "implement"),
        ("open", {"to do", "spec approved"}, True, None),
        ("open", {"spec approved"}, False, None),
        ("closed", {"to do"}, False, None),
    ],
)
def test_the_stage_of_an_issue(P, state, labels, has_pr, stage):
    assert P.issue_stage(state, labels, has_pr) == stage


@pytest.mark.parametrize(("label", "started"), [("to do", ["spec"]), ("visuals", []), (None, ["spec"])])
def test_a_label_or_a_comment_starts_the_stage(P, monkeypatch, tmp_path, label, started):
    event = {"issue": {"number": 7}} | ({"label": {"name": label}} if label else {})
    path = tmp_path / "event.json"
    path.write_text(json.dumps(event))
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "issues" if label else "issue_comment")
    monkeypatch.setattr(P, "api", lambda *_: {"state": "open", "labels": [{"name": "to do"}]})
    monkeypatch.setattr(P, "open_pr", lambda _: None)
    out = []
    monkeypatch.setattr(P, "dispatch", lambda stage, _: out.append(stage))
    P.route()
    assert out == started


def test_only_the_pipelines_branches_have_an_issue(P):
    assert P.issue_of("changes/issue-12") == 12
    assert P.issue_of("changes/keyboard-layers") is None
    assert P.issue_of("changes/issue-12-more") is None


def test_a_forks_branch_is_not_the_issues_pr(P, monkeypatch):
    prs = [{"head": {"repo": {"full_name": "stranger/repo"}}}, {"head": {"repo": None}}]
    monkeypatch.setattr(P, "api", lambda _: prs)
    assert P.open_pr(1) is None


def test_strangers_are_left_out(P):
    items = [{"user": {"login": w}, "body": w, "created_at": "1"} for w in ("owner", "stranger", "claude[bot]", "claude")]
    items.append({"user": None, "body": "ghost", "created_at": "1"})
    assert [i["body"] for i in P.trusted(items, "owner", "claude[bot]")] == ["owner", "claude[bot]"]


@pytest.mark.parametrize(
    ("author", "edited", "renamed", "stops"),
    [
        ("stranger", None, None, False),
        ("stranger", "2026-01-01", None, False),
        ("stranger", "2026-01-03", None, True),
        ("stranger", None, "2026-01-03", True),
        ("owner", "2026-01-03", None, False),
    ],
)
def test_an_issue_edited_after_the_label(P, author, edited, renamed, stops):
    nodes = [
        {"__typename": "LabeledEvent", "createdAt": "2026-01-02", "actor": {"login": "owner"}, "label": {"name": "to do"}}
    ]
    if renamed:
        nodes.append({"__typename": "RenamedTitleEvent", "createdAt": renamed})
    issue = {"author": {"login": author}, "lastEditedAt": edited, "timelineItems": {"nodes": nodes}}
    assert P.edited_since_labelled(issue, "owner") is stops


@pytest.mark.parametrize(
    ("reviews", "yes"),
    [
        ([review("APPROVED")], True),
        ([review("APPROVED", commit="older")], False),
        ([review("APPROVED"), review("CHANGES_REQUESTED")], False),
        ([review("APPROVED"), review("COMMENTED")], True),
        ([review("APPROVED", who="stranger")], False),
        ([], False),
    ],
)
def test_the_approval_is_the_owners_on_the_head(P, reviews, yes):
    assert P.approved(reviews, "head") is yes


@pytest.mark.parametrize(
    ("checks", "yes"),
    [
        ([check("success")], True),
        ([check("skipped")], False),
        ([check("success", "1"), check("skipped", "2")], True),
        ([check("success", "1"), check("failure", "2")], False),
        ([check("success", "1"), check(None, "2")], False),
        ([], False),
    ],
)
def test_the_tests_must_have_run_and_passed(P, checks, yes):
    assert P.tests_passed(checks) is yes


@pytest.mark.parametrize(("failures", "fixes"), [(3, True), (4, False)])
def test_the_fixes_run_out(P, monkeypatch, failures, fixes):
    runs = [{"conclusion": "failure", "created_at": f"2026-01-0{3 + i}"} for i in range(failures)]
    runs.append({"conclusion": "failure", "created_at": "2026-01-01"})  # before the owner's review: forgiven
    monkeypatch.setattr(P, "open_pr", lambda _: {"number": 9, "head": {"sha": "s"}})
    monkeypatch.setattr(P, "api", lambda _: {"workflow_runs": runs})
    monkeypatch.setattr(P, "pages", lambda _: [review("CHANGES_REQUESTED")])
    out = []
    monkeypatch.setattr(P, "dispatch", lambda stage, _: out.append(stage))
    monkeypatch.setattr(P, "comment", lambda *_: out.append("comment"))
    done = {"head_branch": "changes/issue-7", "head_sha": "s", "conclusion": "failure", "html_url": "u"}
    P.route_tests({"workflow_run": done})
    assert out == (["fix"] if fixes else ["comment"])


def test_the_changes_of_a_pr(P):
    paths = [
        "openspec/changes/gore-marks/specs/a/spec.md",
        "openspec/changes/gore-marks/tasks.md",
        "openspec/changes/archive/2026-01-01-old/tasks.md",
        "src/fights/fight.py",
    ]
    assert P.change_names(paths) == ["gore-marks"]


@pytest.mark.parametrize("stage", ["spec", "implement", "fix", "deliver"])
def test_a_prompt_has_no_placeholder_left(P, stage):
    text = P.prompt(stage, 7, {"number": 9})
    assert "changes/issue-7" in text
    assert not any(f"{{{name}}}" in text for name in ("ISSUE", "BRANCH", "REPO", "OWNER", "PR"))
