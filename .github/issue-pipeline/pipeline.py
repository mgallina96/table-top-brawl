"""The issue pipeline's plain steps: which stage an event starts, what Claude is given, the merge and the archive.

Run by `.github/workflows/issue-router.yml` and `.github/workflows/issue-agent.yml` with the runner's own Python
(standard library only). The how and the why: docs/dev/testing.md, "The issue pipeline".
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = os.environ.get("GITHUB_REPOSITORY", "")
OWNER = REPO.split("/", maxsplit=1)[0]
CLAUDE = "claude[bot]"
BRANCH = "changes/issue-"
TODO, APPROVED, SMALL = "to do", "spec approved", "small"
MAX_CI_FIXES = 3
FAILED = {"failure", "timed_out"}
HERE = Path(__file__).resolve().parent
NOTES = Path(".scratch/issue")  # gitignored; what Claude reads
PR_BODY = Path(".scratch/pr-body.md")
CHANGES = Path("openspec/changes")

Json = dict[str, Any]


class PipelineError(Exception):
    """A step can't go on; its message is for the issue."""


# ---------------------------------------------------------------------------------------- git, gh


def run(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Run a command and capture its output; a failure is a `PipelineError` carrying it."""
    done = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", check=False)  # noqa: S603 - fixed programs, no shell
    if check and done.returncode:
        msg = f"`{' '.join(args[:4])}` failed:\n{(done.stdout + done.stderr).strip()[-3000:]}"
        raise PipelineError(msg)
    return done


def git(*args: str) -> str:
    """What `git *args` prints."""
    return run("git", *args).stdout.strip()


def api(path: str, *args: str) -> Any:  # noqa: ANN401 - whatever JSON the endpoint returns
    """A REST call on this repository."""
    out = run("gh", "api", f"repos/{REPO}/{path}", *args).stdout
    return json.loads(out) if out.strip() else None


def pages(path: str) -> list[Json]:
    """Every item of a REST list."""
    return [item for page in api(path, "--paginate", "--slurp") for item in page]


def comment(number: int, body: str) -> None:
    """Comment on an issue or a PR. Made with GITHUB_TOKEN, it starts no workflow."""
    api(f"issues/{number}/comments", "-f", f"body={body}")


def output(**values: str) -> None:
    """Set the step's outputs."""
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as f:
        for name, value in values.items():
            f.write(f"{name}<<__PIPELINE_END__\n{value}\n__PIPELINE_END__\n")


def dispatch(stage: str, issue: int) -> None:
    """Start the agent workflow (a dispatch is one of the few events GITHUB_TOKEN may cause)."""
    run("gh", "workflow", "run", "issue-agent.yml", "-R", REPO, "-f", f"stage={stage}", "-f", f"issue={issue}")
    print(f"issue {issue}: {stage}")


# ---------------------------------------------------------------------------------------- the state on GitHub


def issue_of(branch: str) -> int | None:
    """The issue a pipeline branch belongs to."""
    number = branch.removeprefix(BRANCH)
    return int(number) if branch.startswith(BRANCH) and number.isdecimal() else None


def open_pr(issue: int) -> Json | None:
    """The issue's open PR, from this repository's own branch (a fork may use the same branch name)."""
    found = api(f"pulls?state=open&head={OWNER}:{BRANCH}{issue}")
    return next((p for p in found if ((p["head"] or {}).get("repo") or {}).get("full_name") == REPO), None)


def tests_passed(checks: list[Json]) -> bool:
    """Whether the last `pytest` job that ran on a commit passed (a PR event without a label skips it)."""
    ran = [c for c in checks if c["name"] == "pytest" and c["conclusion"] not in {"skipped", "cancelled"}]
    return bool(ran) and max(ran, key=lambda c: c["started_at"])["conclusion"] == "success"


def approved(reviews: list[Json], head: str) -> bool:
    """Whether the owner's last verdict approves exactly this commit."""
    verdicts = [
        r
        for r in reviews
        if (r["user"] or {}).get("login") == OWNER and r["state"] in {"APPROVED", "CHANGES_REQUESTED"}
    ]
    return bool(verdicts) and verdicts[-1]["state"] == "APPROVED" and verdicts[-1]["commit_id"] == head


def ready(pr: Json) -> bool:
    """Whether a PR can be merged: approved by the owner and tested, both at its head."""
    head = pr["head"]["sha"]
    checks = api(f"commits/{head}/check-runs?check_name=pytest&filter=all&per_page=100")["check_runs"]
    return approved(pages(f"pulls/{pr['number']}/reviews?per_page=100"), head) and tests_passed(checks)


def ci_failures(runs: list[Json], reviews: list[Json]) -> int:
    """How many test runs failed since the owner last reviewed the PR."""
    since = max((r["submitted_at"] for r in reviews if (r["user"] or {}).get("login") == OWNER), default="")
    return sum(r["conclusion"] in FAILED and r["created_at"] > since for r in runs)


# ---------------------------------------------------------------------------------------- route


def issue_stage(state: str, labels: set[str], has_pr: bool) -> str | None:  # noqa: FBT001 - a fact, not an option
    """The stage an issue is in, when its owner labels it or replies."""
    if state != "open" or TODO not in labels or has_pr:
        return None
    return "implement" if labels & {APPROVED, SMALL} else "spec"


def route_issue(event: Json) -> None:
    """A label or a comment of the owner's: the spec, or the implementation."""
    if "pull_request" in event["issue"] or event.get("label", {}).get("name", TODO) not in {TODO, APPROVED}:
        return
    number = event["issue"]["number"]
    issue = api(f"issues/{number}")  # as it is now: labels added together arrive as separate events
    stage = issue_stage(issue["state"], {x["name"] for x in issue["labels"]}, open_pr(number) is not None)
    if stage:
        dispatch(stage, number)


def route_review(event: Json) -> None:
    """The owner's review: fix what it asks, or merge."""
    number = issue_of(event["pull_request"]["head"]["ref"])
    pr = open_pr(number) if number else None
    if not number or not pr or pr["number"] != event["pull_request"]["number"]:
        return
    if event["review"]["state"] == "changes_requested":
        dispatch("fix", number)
    elif event["review"]["state"] == "approved" and ready(pr):
        dispatch("finish", number)


def route_tests(event: Json) -> None:
    """A finished test run: fix a failure (a few times), or merge what was approved meanwhile."""
    done = event["workflow_run"]
    number = issue_of(done["head_branch"] or "")
    pr = open_pr(number) if number else None
    if not number or not pr or pr["head"]["sha"] != done["head_sha"]:
        return
    if done["conclusion"] == "success" and ready(pr):
        dispatch("finish", number)
    elif done["conclusion"] in FAILED:
        runs = api(f"actions/workflows/tests.yml/runs?branch={BRANCH}{number}&per_page=100")["workflow_runs"]
        failures = ci_failures(runs, pages(f"pulls/{pr['number']}/reviews?per_page=100"))
        if failures <= MAX_CI_FIXES:
            dispatch("fix", number)
        else:
            text = f"The tests still fail after {MAX_CI_FIXES} fixes ([last run]({done['html_url']})). "
            comment(pr["number"], text + "Request changes, with a hint if you have one, and I'll go on.")


def route() -> None:
    """Start the stage the workflow's event calls for, if any."""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    routes = {"pull_request_review": route_review, "workflow_run": route_tests}
    routes.get(os.environ["GITHUB_EVENT_NAME"], route_issue)(event)


# ---------------------------------------------------------------------------------------- prepare


def edited_since_labelled(issue: Json, owner: str) -> bool:
    """Whether someone else's issue changed after the owner put `to do` on it (what they read isn't what is there)."""
    if (issue["author"] or {}).get("login") == owner:
        return False
    items = issue["timelineItems"]["nodes"]
    labelled = [
        i["createdAt"]
        for i in items
        if i["__typename"] == "LabeledEvent" and i["label"]["name"] == TODO and (i["actor"] or {}).get("login") == owner
    ]
    changes = [i["createdAt"] for i in items if i["__typename"] == "RenamedTitleEvent"]
    changes += [issue["lastEditedAt"]] if issue["lastEditedAt"] else []
    return not labelled or any(c >= max(labelled) for c in changes)


ISSUE_QUERY = """query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) { issue(number: $number) {
    title body lastEditedAt author { login }
    timelineItems(last: 100, itemTypes: [LABELED_EVENT, RENAMED_TITLE_EVENT]) { nodes {
      __typename
      ... on LabeledEvent { createdAt actor { login } label { name } }
      ... on RenamedTitleEvent { createdAt }
    } }
  } } }"""


def trusted(items: list[Json], *who: str) -> list[Json]:
    """The comments or reviews of these accounts: nobody else's words reach Claude."""
    return [i for i in items if (i["user"] or {}).get("login") in who]


def thread(items: list[Json]) -> str:
    """Comments or reviews as Markdown, oldest first."""
    parts = []
    for i in items:
        where = f" on `{i['path']}` line {i.get('line') or '?'}" if i.get("path") else ""
        when = i.get("created_at") or i.get("submitted_at")
        parts.append(f"## {i['user']['login']}, {when}{where} {i.get('state', '')}".rstrip() + f"\n\n{i['body'] or ''}")
    return "\n\n".join(parts)


def write_notes(number: int, pr: Json | None) -> None:
    """Write what Claude works from: the issue and its thread, the PR's reviews, the last failed tests."""
    owner, name = REPO.split("/")
    fields = ["-f", f"query={ISSUE_QUERY}", "-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={number}"]
    issue = json.loads(run("gh", "api", "graphql", *fields).stdout)["data"]["repository"]["issue"]
    if edited_since_labelled(issue, OWNER):
        msg = f"This issue was edited after `{TODO}` was added. Read it again, then remove and re-add the label."
        raise PipelineError(msg)
    NOTES.mkdir(parents=True, exist_ok=True)
    comments = trusted(pages(f"issues/{number}/comments?per_page=100"), OWNER, CLAUDE)
    text = f"# {issue['title']}\n\n{issue['body']}\n\n# Comments\n\n{thread(comments)}\n"
    (NOTES / "issue.md").write_text(text, encoding="utf-8")
    if pr is None:
        return
    n = pr["number"]
    reviews = trusted(pages(f"pulls/{n}/reviews?per_page=100"), OWNER)
    lines = trusted(pages(f"pulls/{n}/comments?per_page=100"), OWNER)
    talk = trusted(pages(f"issues/{n}/comments?per_page=100"), OWNER, CLAUDE)
    text = f"# Reviews\n\n{thread(reviews)}\n\n# On the code\n\n{thread(lines)}\n\n# Comments\n\n{thread(talk)}\n"
    (NOTES / "reviews.md").write_text(text, encoding="utf-8")
    runs = api(f"actions/workflows/tests.yml/runs?head_sha={pr['head']['sha']}&per_page=100")["workflow_runs"]
    failed = [r for r in runs if r["conclusion"] in FAILED]
    if failed:
        last = max(failed, key=lambda r: r["created_at"])
        log = run("gh", "run", "view", str(last["id"]), "-R", REPO, "--log-failed", check=False).stdout
        (NOTES / "ci-failure.log").write_text(log[-200_000:], encoding="utf-8")


def prompt(stage: str, number: int, pr: Json | None) -> str:
    """A stage's instructions, after the ones every stage shares."""
    text = "\n".join((HERE / f"{name}.md").read_text(encoding="utf-8") for name in ("common", stage))
    facts = {
        "ISSUE": number,
        "BRANCH": f"{BRANCH}{number}",
        "REPO": REPO,
        "OWNER": OWNER,
        "PR": pr["number"] if pr else "",
    }
    for name, value in facts.items():
        text = text.replace(f"{{{name}}}", str(value))
    return text


def prepare(stage: str, number: int) -> None:
    """Check that the stage still applies, write Claude's notes and check out the issue's branch."""
    pr = open_pr(number)
    issue = api(f"issues/{number}")
    if stage == "fix":
        go = pr is not None
    else:
        go = issue_stage(issue["state"], {x["name"] for x in issue["labels"]}, pr is not None) == stage
    if not go:
        print(f"issue {number}: nothing to do for {stage} any more")
        output(go="false")
        return
    write_notes(number, pr)
    output(go="true", prompt=prompt(stage, number, pr), deliver=prompt("deliver", number, pr))
    branch = f"{BRANCH}{number}"
    exists = run("git", "rev-parse", "--verify", "--quiet", f"origin/{branch}", check=False).returncode == 0
    git("checkout", "-B", branch, f"origin/{branch}" if exists else "origin/main")


# ---------------------------------------------------------------------------------------- after Claude


def undelivered(number: int) -> None:
    """Set `left`: whether commits or a PR stayed behind (the app's token lasts one hour, a session may not)."""
    branch = f"{BRANCH}{number}"
    remote = git("ls-remote", "origin", f"refs/heads/{branch}").split("\t")[0]
    head = git("rev-parse", branch)
    unpushed = head not in {remote, git("rev-parse", "origin/main")}
    output(left=str(unpushed or (PR_BODY.exists() and open_pr(number) is None)).lower())


def report(stage: str, number: int) -> None:
    """Say on the issue, or its PR, when a run died or left nothing to see."""
    pr = open_pr(number)
    where = pr["number"] if pr else number
    link = f"[run]({os.environ['GITHUB_SERVER_URL']}/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']})"
    if os.environ["JOB_STATUS"] != "success":
        retry = "Request changes" if pr else "Reply here"
        comment(where, f"The {stage} {link} stopped before the end. {retry} to try again, or re-run it from there.")
    elif not pr and stage != "fix":
        since = os.environ["STARTED_AT"]
        if not any(c["created_at"] >= since for c in trusted(pages(f"issues/{number}/comments?per_page=100"), CLAUDE)):
            comment(number, f"The {stage} {link} ended without a PR or a comment. Reply here to try again.")


# ---------------------------------------------------------------------------------------- finish


def change_names(paths: list[str]) -> list[str]:
    """The active OpenSpec changes among a PR's paths."""
    depth = len(CHANGES.parts)
    parts = [Path(p).parts for p in paths if p.startswith(f"{CHANGES.as_posix()}/")]
    return sorted({p[depth] for p in parts if len(p) > depth + 1 and p[depth] != "archive"})


def archive(names: list[str]) -> None:
    """Merge the changes' specs into the main ones and commit the archive."""
    for name in names:
        done = run("openspec", "archive", name, "--yes", check=False)
        if done.returncode or (CHANGES / name).exists():  # it can refuse and still exit 0
            msg = f"`openspec archive {name}` refused:\n```\n{(done.stdout + done.stderr).strip()[-3000:]}\n```"
            raise PipelineError(msg)
        git("add", "--all", "openspec")
        git("commit", "--message", f"Archive {name}")


def finish(number: int) -> None:
    """Merge the approved, tested PR and archive its change, both rehearsed first on a local merge."""
    pr = open_pr(number)
    if pr is None or not ready(pr):
        print(f"issue {number}: its PR isn't approved and green at its head")
        return
    head = pr["head"]["sha"]
    git("checkout", "-B", "main", "origin/main")
    if run("git", "merge", "--no-ff", "--no-edit", head, check=False).returncode:
        git("merge", "--abort")
        comment(pr["number"], "This conflicts with `main`. I'll merge it in; then it needs your approval again.")
        dispatch("fix", number)
        return
    paths = git("diff", "--name-only", f"origin/main...{head}").splitlines()
    names = [n for n in change_names(paths) if (CHANGES / n).is_dir()]
    try:
        archive(names)
    except PipelineError as e:
        msg = f"Not merged, because the change can't be archived. {e}\n\nRequest changes and I'll fix the specs."
        raise PipelineError(msg) from e
    api(f"pulls/{pr['number']}/merge", "-X", "PUT", "-f", "merge_method=merge", "-f", f"sha={head}")
    git("fetch", "origin", "main")
    git("checkout", "--force", "-B", "main", "origin/main")
    archive(names)
    if names:
        for _ in range(3):  # someone may push to main at the same moment
            if run("git", "push", "origin", "main", check=False).returncode == 0:
                break
            git("pull", "--rebase", "origin", "main")
        else:
            msg = f"Merged, but the archive of {', '.join(names)} couldn't be pushed: run `/opsx:archive`."
            raise PipelineError(msg)
    api(f"issues/{number}", "-X", "PATCH", "-f", "state=closed")
    run("git", "push", "origin", "--delete", f"{BRANCH}{number}", check=False)


def main(argv: list[str]) -> int:
    """`route`, or `prepare STAGE ISSUE`, `undelivered ISSUE`, `report STAGE ISSUE`, `finish ISSUE`."""
    step, *args = argv
    steps = {"route": route, "prepare": prepare, "undelivered": undelivered, "report": report, "finish": finish}
    values = [int(a) if a.isdecimal() else a for a in args]
    try:
        steps[step](*values)
    except PipelineError as e:
        print(e, file=sys.stderr)
        if values:
            number = int(values[-1])
            pr = open_pr(number)
            comment(pr["number"] if pr else number, str(e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
