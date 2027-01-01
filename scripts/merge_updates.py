"""Privileged merge coordinator: only execute from trusted main, never a PR."""
import json
import os
import subprocess
import time
from pathlib import Path

BOTS = {
    "automation/upstream-": ("github-actions[bot]", 41898282),
    "dependabot/": ("dependabot[bot]", 49699333),
}


class GitHub:
    def __init__(self, repo):
        self.repo = repo

    def cli(self, *args):
        return subprocess.check_output(["gh", *args], text=True)

    def api(self, path, *args):
        return json.loads(self.cli("api", f"repos/{self.repo}/{path}", *args))

    def pages(self, path, *args):
        # gh --paginate emits successive JSON documents.
        output = self.cli("api", f"repos/{self.repo}/{path}", "--paginate", *args)
        decoder = json.JSONDecoder()
        while output.strip():
            page, offset = decoder.raw_decode(output.lstrip())
            yield page
            output = output.lstrip()[offset:]

    def pulls(self):
        return [
            pr for page in self.pages("pulls", "--method", "GET",
                                      "-f", "state=open", "-f", "base=main")
            for pr in page
        ]

    def pull(self, number):
        return self.api(f"pulls/{number}")

    def ahead(self, sha):
        return self.api(f"compare/main...{sha}")["status"] == "ahead"

    def update(self, number, sha):
        self.api(f"pulls/{number}/update-branch", "--method", "PUT",
                 "-f", f"expected_head_sha={sha}")

    def dispatch(self, workflow, branch):
        result = self.api(f"actions/workflows/{workflow}/dispatches",
                          "--method", "POST",
                          "-H", "X-GitHub-Api-Version: 2026-03-10",
                          "-f", f"ref={branch}")
        run_id = result["workflow_run_id"]
        if not isinstance(run_id, int) or run_id <= 0:
            raise RuntimeError("Dispatch did not return a workflow run ID")
        print(f"Dispatched {workflow} on {branch}: run {run_id}", flush=True)
        return run_id

    def workflow_id(self):
        return self.api("actions/workflows/test.yaml")["id"]

    def run(self, run_id):
        return self.api(f"actions/runs/{run_id}")

    def jobs(self, run_id, attempt):
        return [job for page in self.pages(
            f"actions/runs/{run_id}/attempts/{attempt}/jobs") for job in page["jobs"]]

    def merge(self, number, sha):
        self.cli("pr", "merge", str(number), "--squash",
                 "--match-head-commit", sha, "--delete-branch")


def trusted(pr, repo):
    head = pr.get("head") or {}
    base = pr.get("base") or {}
    user = pr.get("user") or {}
    bot = next((identity for prefix, identity in BOTS.items()
                if head.get("ref", "").startswith(prefix)), None)
    return (
        pr.get("state") == "open" and pr.get("draft") is False
        and base.get("ref") == "main"
        and (base.get("repo") or {}).get("full_name") == repo
        and (head.get("repo") or {}).get("full_name") == repo
        and user.get("type") == "Bot"
        and bot == (user.get("login"), user.get("id"))
    )


def select_pr(api, *, upstream_only=False, branch=None, sha=None):
    matches = [
        pr for pr in api.pulls() if trusted(pr, api.repo)
        and (not upstream_only or pr["head"]["ref"].startswith("automation/upstream-"))
        and (branch is None or pr["head"]["ref"] == branch)
        and (sha is None or pr["head"]["sha"] == sha)
    ]
    if len(matches) > 1:
        raise RuntimeError("Ambiguous trusted PR")
    return matches[0] if matches else None


def current_pr(api, pr):
    current = api.pull(pr["number"])
    if (not trusted(current, api.repo)
            or current["head"]["ref"] != pr["head"]["ref"]):
        raise RuntimeError("PR closed or identity changed; refusing to merge")
    return current


def ensure_current_base(api, pr, sleep):
    sha = pr["head"]["sha"]
    if api.ahead(sha):
        return pr, False
    print("Base changed; update the PR and retest its new head.", flush=True)
    api.update(pr["number"], sha)
    for _ in range(60):
        current = current_pr(api, pr)
        if current["head"]["sha"] != sha and api.ahead(current["head"]["sha"]):
            return current, True
        sleep(5)
    raise RuntimeError("Timed out waiting for the updated PR branch")


def run_matches(run, api, pr, workflow_id, run_id, attempt):
    return (
        run.get("id") == run_id and run.get("workflow_id") == workflow_id
        and run.get("run_attempt") == attempt
        and run.get("event") in ("pull_request", "workflow_dispatch")
        and (run.get("repository") or {}).get("full_name") == api.repo
        and (run.get("head_repository") or {}).get("full_name") == api.repo
        and run.get("head_branch") == pr["head"]["ref"]
        and run.get("head_sha") == pr["head"]["sha"]
    )


def verify_ci(api, pr, run_id, attempt, sleep, dispatched=False):
    workflow_id = api.workflow_id()
    for _ in range(210):
        run = api.run(run_id)
        if not run_matches(run, api, pr, workflow_id, run_id, attempt):
            raise RuntimeError("CI run does not match the trusted PR and exact attempt")
        if dispatched and run.get("event") != "workflow_dispatch":
            raise RuntimeError("Expected an explicitly dispatched CI run")
        if run.get("status") == "completed":
            if run.get("conclusion") != "success":
                raise RuntimeError(f"CI run {run_id} did not succeed")
            break
        sleep(10)
    else:
        raise RuntimeError(f"Timed out waiting for CI run {run_id}")

    jobs = api.jobs(run_id, attempt)
    for name in ("discover", "validate", "test-devcontainer"):
        if sum(j.get("name") == name and j.get("conclusion") == "success"
               for j in jobs) != 1:
            raise RuntimeError(f"CI is missing a successful {name} job")
    for prefix in ("test-feature (", "test-options ("):
        if not any(j.get("name", "").startswith(prefix) for j in jobs):
            raise RuntimeError(f"CI is missing {prefix} matrix jobs")
    if any(j.get("conclusion") != ("skipped" if j.get("name") == "publish" else "success")
           for j in jobs):
        raise RuntimeError("One or more required CI jobs did not succeed")
    print(f"Verified successful CI {run_id} attempt {attempt} on {pr['head']['sha']}",
          flush=True)


def coordinate(api, event_name, event, sleep=time.sleep):
    if event_name == "workflow_dispatch":
        pr = select_pr(api, upstream_only=True)
        run_id = attempt = None
    elif event_name == "workflow_run":
        run = event["workflow_run"]
        if (run.get("conclusion") != "success"
                or (run.get("head_repository") or {}).get("full_name") != api.repo):
            return
        if run["head_branch"] == "main" and run["event"] == "push":
            # A human change to main can invalidate an outstanding upstream
            # PR. Resume through the same updater entry point rather than
            # merge against the old base; no-op if no trusted PR is open.
            if select_pr(api, upstream_only=True):
                api.dispatch("update.yaml", "main")
            return
        if run["event"] not in ("pull_request", "workflow_dispatch"):
            return
        pr = select_pr(api, branch=run["head_branch"], sha=run["head_sha"])
        run_id, attempt = run["id"], run["run_attempt"]
    else:
        raise RuntimeError("Unsupported merge trigger")

    if not pr:
        print("No matching trusted open PR.")
        return
    pr, changed = ensure_current_base(api, pr, sleep)
    dispatched = changed or run_id is None
    if dispatched:
        # Explicit dispatch returns an exact run ID. Wait in this coordinator
        # because GITHUB_TOKEN-generated runs may not emit workflow_run.
        run_id = api.dispatch("test.yaml", pr["head"]["ref"])
        attempt = 1
    verify_ci(api, pr, run_id, attempt, sleep, dispatched)
    latest = current_pr(api, pr)
    sha = pr["head"]["sha"]
    if latest["head"]["sha"] != sha or not api.ahead(sha):
        raise RuntimeError("PR or base moved during testing; refusing stale merge")
    api.merge(pr["number"], sha)
    api.dispatch("test.yaml", "main")


if __name__ == "__main__":
    if os.environ["GITHUB_REF"] != "refs/heads/main":
        raise RuntimeError("Merge coordinator must run on trusted main")
    coordinate(GitHub(os.environ["GH_REPO"]), os.environ["GITHUB_EVENT_NAME"],
               json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()))
