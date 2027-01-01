"""Regression tests for the merge coordinator and explicit handoff."""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest
from unittest.mock import Mock

from merge_updates import GitHub, coordinate

REPO = "jckimble/devcontainer-features"
SHA = "a" * 40
NEW_SHA = "b" * 40
BRANCH = "automation/upstream-123-1"
PR = {
    "number": 11, "state": "open", "draft": False,
    "base": {"ref": "main", "repo": {"full_name": REPO}},
    "head": {"ref": BRANCH, "sha": SHA, "repo": {"full_name": REPO}},
    "user": {"login": "github-actions[bot]", "id": 41898282, "type": "Bot"},
}
JOBS = [
    {"name": name, "conclusion": "success"} for name in (
        "discover", "validate", "test-devcontainer",
        "test-feature (ngrok, ubuntu)", "test-options (ngrok, ubuntu)")
] + [{"name": "publish", "conclusion": "skipped"}]


def run(pr=PR, run_id=123, attempt=1, event="workflow_dispatch", **changes):
    data = {
        "id": run_id, "workflow_id": 456, "run_attempt": attempt,
        "event": event, "status": "completed", "conclusion": "success",
        "repository": {"full_name": REPO}, "head_repository": {"full_name": REPO},
        "head_branch": pr["head"]["ref"], "head_sha": pr["head"]["sha"],
    }
    return dict(data, **changes)


def fake_api(pr=PR):
    api = Mock(spec=GitHub)
    api.repo = REPO
    api.pulls.return_value = [copy.deepcopy(pr)]
    api.pull.return_value = copy.deepcopy(pr)
    api.ahead.return_value = True
    api.workflow_id.return_value = 456
    api.dispatch.side_effect = [123, 999]
    api.run.return_value = run(pr)
    api.jobs.return_value = copy.deepcopy(JOBS)
    return api


class MergeWorkflow(unittest.TestCase):
    def execute(self, api, event_name="workflow_dispatch", event=None):
        coordinate(api, event_name, event or {}, sleep=lambda _: None)

    def test_explicit_upstream_dispatch_waits_and_merges_without_event(self):
        api = fake_api()
        api.run.side_effect = [run(status="in_progress", conclusion=None), run()]
        self.execute(api)
        api.dispatch.assert_any_call("test.yaml", BRANCH)
        api.jobs.assert_called_once_with(123, 1)
        api.merge.assert_called_once_with(11, SHA)
        api.dispatch.assert_called_with("test.yaml", "main")
        self.assertEqual(api.run.call_count, 2)

    def test_dependabot_workflow_run(self):
        pr = copy.deepcopy(PR)
        pr["head"]["ref"] = "dependabot/devcontainers/example"
        pr["user"] = {"login": "dependabot[bot]", "id": 49699333, "type": "Bot"}
        api = fake_api(pr)
        event = run(pr, run_id=321, attempt=2, event="pull_request")
        api.run.return_value = event
        self.execute(api, "workflow_run", {"workflow_run": event})
        api.jobs.assert_called_once_with(321, 2)
        api.merge.assert_called_once_with(11, SHA)
        api.dispatch.assert_called_once_with("test.yaml", "main")

    def test_main_push_resumes_via_updater(self):
        api = fake_api()
        event = run(event="push", head_branch="main")
        self.execute(api, "workflow_run", {"workflow_run": event})
        api.dispatch.assert_called_once_with("update.yaml", "main")
        api.merge.assert_not_called()
        api.pulls.return_value = []
        api.dispatch.reset_mock()
        self.execute(api, "workflow_run", {"workflow_run": event})
        api.dispatch.assert_not_called()

    def test_stale_base_updates_then_tests_exact_new_head(self):
        api = fake_api()
        updated = copy.deepcopy(PR)
        updated["head"]["sha"] = NEW_SHA
        api.ahead.side_effect = [False, True, True]
        api.pull.side_effect = [PR, updated, updated]
        api.run.return_value = run(updated)
        self.execute(api)
        api.update.assert_called_once_with(11, SHA)
        api.dispatch.assert_any_call("test.yaml", BRANCH)
        api.merge.assert_called_once_with(11, NEW_SHA)

    def test_reject_untrusted_prs(self):
        for field, value in [
            ("user", {"login": "github-actions", "type": "User", "id": 123}),
            ("user", {"login": "github-actions[bot]", "type": "Bot", "id": 123}),
            ("head", dict(PR["head"], repo={"full_name": "fork/example"})),
            ("head", dict(PR["head"], ref="not-automation")),
            ("base", dict(PR["base"], ref="other")),
            ("draft", True), ("state", "closed"),
        ]:
            with self.subTest(field=field, value=value):
                api = fake_api(dict(PR, **{field: value}))
                self.execute(api)
                api.dispatch.assert_not_called()
                api.merge.assert_not_called()
        api = fake_api()
        self.execute(api, "workflow_run", {"workflow_run": run(head_sha=NEW_SHA)})
        api.merge.assert_not_called()

    def test_wrong_run_or_failed_ci_never_merges(self):
        for changes in [
            {"id": 999}, {"workflow_id": 999}, {"run_attempt": 2},
            {"event": "pull_request"}, {"head_sha": NEW_SHA},
            {"head_branch": "different"},
            {"head_repository": {"full_name": "fork/example"}},
            {"repository": {"full_name": "fork/example"}},
            {"conclusion": "failure"},
        ]:
            with self.subTest(changes=changes):
                api = fake_api()
                api.run.return_value = run(**changes)
                with self.assertRaises(RuntimeError):
                    self.execute(api)
                api.merge.assert_not_called()

    def test_missing_failed_or_skipped_jobs_never_merge(self):
        for jobs in [
            [j for j in JOBS if j["name"] != "test-devcontainer"],
            [j for j in JOBS if not j["name"].startswith("test-feature (")],
            [dict(j, conclusion="skipped") if j["name"] == "test-devcontainer" else j
             for j in JOBS],
            [dict(j, conclusion="failure") if j["name"].startswith("test-options (") else j
             for j in JOBS],
        ]:
            api = fake_api()
            api.jobs.return_value = jobs
            with self.assertRaises(RuntimeError):
                self.execute(api)
            api.merge.assert_not_called()

    def test_head_or_base_moves_after_ci_never_merges(self):
        api = fake_api()
        api.pull.return_value["head"]["sha"] = NEW_SHA
        with self.assertRaises(RuntimeError):
            self.execute(api)
        api.merge.assert_not_called()
        api = fake_api()
        api.ahead.side_effect = [True, False]
        with self.assertRaises(RuntimeError):
            self.execute(api)
        api.merge.assert_not_called()

    def test_api_error_and_ambiguous_fail_closed(self):
        for action in ("error", "ambiguous"):
            api = fake_api()
            if action == "error":
                api.pulls.side_effect = RuntimeError("API failure")
            else:
                api.pulls.return_value = [PR, PR]
            with self.assertRaises(RuntimeError):
                self.execute(api)
            api.merge.assert_not_called()

    def test_dispatch_requires_real_run_id_and_passes_api_version(self):
        api = GitHub(REPO)
        api.cli = Mock(return_value=json.dumps({"workflow_run_id": 123}))
        self.assertEqual(api.dispatch("test.yaml", BRANCH), 123)
        api.cli.assert_called_once_with(
            "api", f"repos/{REPO}/actions/workflows/test.yaml/dispatches",
            "--method", "POST", "-H", "X-GitHub-Api-Version: 2026-03-10",
            "-f", f"ref={BRANCH}")
        api.cli.return_value = "{}"
        with self.assertRaises(KeyError):
            api.dispatch("test.yaml", BRANCH)

    def test_updater_resume_handoff(self):
        """Exercise the actual updater shell on its existing-PR path."""
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/update.yaml").read_text()
        script = textwrap.dedent(workflow.rsplit("        run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as folder:
            gh = Path(folder) / "gh"
            calls = Path(folder) / "calls"
            gh.write_text("""#!/usr/bin/env python3
import json, os, sys
with open(os.environ["CALLS"], "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1] == "api":
    print(os.environ["PR"])
""")
            gh.chmod(0o755)
            env = dict(os.environ, PATH=f"{folder}:{os.environ['PATH']}",
                       GITHUB_REPOSITORY=REPO, CALLS=str(calls), PR=json.dumps([PR]))
            subprocess.run(["bash", "-c", script], env=env, check=True)
            self.assertEqual(json.loads(calls.read_text().splitlines()[-1]),
                             ["workflow", "run", "merge.yaml", "--ref", "main"])


if __name__ == "__main__":
    unittest.main()
