"""Run the actual privileged workflow shell against a fake GitHub CLI."""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = textwrap.dedent(
    (ROOT / ".github/workflows/merge.yaml").read_text().split("        run: |\n", 1)[1]
)
REPO = "jckimble/devcontainer-features"
SHA = "a" * 40
BRANCH = "dependabot/devcontainers/example"
PR = {
    "number": 9, "state": "open", "draft": False,
    "base": {"ref": "main", "repo": {"full_name": REPO}},
    "head": {"ref": BRANCH, "sha": SHA, "repo": {"full_name": REPO}},
    "user": {"login": "dependabot[bot]", "id": 49699333, "type": "Bot"},
}
GH = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["CALLS"], "a") as f:
    f.write(json.dumps(args) + "\\n")
if args[:3] == ["api", "--method", "GET"]:
    if os.getenv("LOOKUP_ERROR"):
        sys.exit(1)
    print(os.environ["PR_PAGES"])
elif args[0] == "api" and "/compare/" in args[1]:
    print(os.environ["COMPARE"])
elif args[0] == "api" and "/jobs" in args[1]:
    print(os.environ["JOBS"])
elif args[:2] in (["pr", "merge"], ["pr", "update-branch"], ["workflow", "run"]):
    pass
else:
    sys.exit(2)
"""

class MergeWorkflow(unittest.TestCase):
    def run_workflow(self, prs=None, jobs=None, branch=BRANCH,
                     compare="ahead", error=False):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            gh = folder / "gh"
            gh.write_text(GH)
            gh.chmod(0o755)
            calls = folder / "calls"
            env = dict(os.environ, PATH=f"{temp}:{os.environ['PATH']}",
                       GH_REPO=REPO, HEAD_SHA=SHA, HEAD_BRANCH=branch,
                       RUN_ID="123", RUN_ATTEMPT="2", CALLS=str(calls),
                       PR_PAGES=json.dumps([PR] if prs is None else prs),
                       COMPARE=compare, JOBS=json.dumps({"jobs": [
                           {"name": "test-devcontainer", "conclusion": "success"}
                       ] if jobs is None else jobs}))
            if error:
                env["LOOKUP_ERROR"] = "1"
            result = subprocess.run(["bash", "-c", SCRIPT], env=env,
                                    capture_output=True, text=True)
            return result, [json.loads(line) for line in calls.read_text().splitlines()]

    def test_dependabot(self):
        result, calls = self.run_workflow()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(["pr", "merge", "9", "--squash", "--match-head-commit",
                       SHA, "--delete-branch"], calls)
        self.assertIn(["workflow", "run", "test.yaml", "--ref", "main"], calls)
        self.assertIn(["api", f"repos/{REPO}/actions/runs/123/attempts/2/jobs",
                       "--paginate"], calls)

    def test_upstream_bot(self):
        pr = copy.deepcopy(PR)
        branch = "automation/upstream-123-1"
        pr["head"]["ref"] = branch
        pr["user"] = {"login": "github-actions[bot]", "id": 41898282, "type": "Bot"}
        result, calls = self.run_workflow([pr], branch=branch)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(any(c[:2] == ["pr", "merge"] for c in calls))

    def test_reject_untrusted_or_stale(self):
        for field, value in [
            ("user", {"login": "dependabot", "type": "User", "id": 123}),
            ("user", {"login": "dependabot[bot]", "type": "Bot", "id": 123}),
            ("head", dict(PR["head"], sha="b" * 40)),
            ("head", dict(PR["head"], repo={"full_name": "fork/example"})),
            ("head", dict(PR["head"], ref="dependabot/other")),
            ("base", dict(PR["base"], ref="other")),
            ("draft", True),
            ("state", "closed"),
        ]:
            with self.subTest(field=field, value=value):
                result, calls = self.run_workflow([dict(PR, **{field: value})])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(len(calls), 1)

    def test_stale_base_retests(self):
        result, calls = self.run_workflow(compare="diverged")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(["pr", "update-branch", "9"], calls)
        self.assertIn(["workflow", "run", "test.yaml", "--ref", BRANCH], calls)
        self.assertFalse(any(c[:2] == ["pr", "merge"] for c in calls))

    def test_missing_failed_or_skipped_devcontainer(self):
        for jobs in [[], *[[{"name": "test-devcontainer", "conclusion": status}]
                           for status in ("failure", "skipped", "cancelled")]]:
            with self.subTest(jobs=jobs):
                result, calls = self.run_workflow(jobs=jobs)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(any(c[:2] == ["pr", "merge"] for c in calls))

    def test_lookup_error_and_ambiguous_pr_fail_closed(self):
        for kwargs in [{"error": True}, {"prs": [PR, PR]}]:
            result, calls = self.run_workflow(**kwargs)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(len(calls), 1)

if __name__ == "__main__":
    unittest.main()
