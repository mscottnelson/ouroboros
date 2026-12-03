"""The fork's upstream check-in (.claude/hooks/upstream-checkin.sh): once a week, says what Shepherdr has that main hasn't taken."""
import home_guard  # noqa: F401  (first: every test on a throwaway home, never the real one)
import json
import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, ".claude", "hooks", "upstream-checkin.sh")
QUIET = ["-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@t"]


def git(cwd, *args):
    return subprocess.run(["git", *QUIET, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


class UpstreamCheckin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.up = os.path.join(self.tmp.name, "up")
        os.mkdir(self.up)
        git(self.up, "init", "-q", "-b", "main")
        self.release(self.up, "1.0.0")
        self.fork = os.path.join(self.tmp.name, "fork")
        git(self.tmp.name, "clone", "-q", self.up, self.fork)
        git(self.fork, "remote", "rename", "origin", "upstream")
        self.release(self.up, "1.0.1")
        self.release(self.up, "1.0.2")

    def tearDown(self):
        self.tmp.cleanup()

    def release(self, repo, version):
        with open(os.path.join(repo, "package.json"), "w") as f:
            json.dump({"name": "x", "version": version}, f, indent=2)
        git(repo, "add", "package.json")
        git(repo, "commit", "-qm", version)

    def hook(self, **env):
        e = {k: v for k, v in os.environ.items() if k not in ("SHEPHERDR_BROWSER_TASK", "OUROBOROS_BROWSER_TASK", "OURO_UPSTREAM_DAYS")}
        e.update(CLAUDE_PROJECT_DIR=self.fork, **env)
        r = subprocess.run(["bash", HOOK], env=e, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_says_what_is_new_then_waits_a_week(self):
        out = self.hook()
        self.assertIn("2 commits", out)
        self.assertIn("1.0.0 -> 1.0.2", out)
        self.assertEqual(self.hook(), "", "a second session the same week stays quiet")

    def test_one_commit_is_one_commit(self):
        git(self.fork, "fetch", "-q", "upstream")
        git(self.fork, "merge", "-q", "--ff-only", "upstream/main~1")
        self.assertIn("has 1 commit this fork", self.hook())

    def test_quiet_once_main_has_taken_everything(self):
        git(self.fork, "fetch", "-q", "upstream")
        git(self.fork, "merge", "-q", "--ff-only", "upstream/main")
        self.assertEqual(self.hook(OURO_UPSTREAM_DAYS="0"), "")

    def test_quiet_in_a_shepherdr_task(self):
        self.assertEqual(self.hook(SHEPHERDR_BROWSER_TASK="T-1"), "")

    def test_quiet_in_an_ouroboros_task(self):
        self.assertEqual(self.hook(OUROBOROS_BROWSER_TASK="T-1"), "")

    def taken_renamed(self, rev, merge=True):
        """What bin/rename-upstream's header does: rev's tree (renamed; here as it is) on upstream-renamed, merged."""
        git(self.fork, "fetch", "-q", "upstream")
        parent = ["-p", "upstream-renamed"] if git(self.fork, "branch", "--list", "upstream-renamed").strip() else []
        c = git(self.fork, "commit-tree", f"{rev}^{{tree}}", *parent, "-p", rev, "-m", "renamed").strip()
        git(self.fork, "branch", "-f", "upstream-renamed", c)
        if merge:
            git(self.fork, "merge", "-q", "-s", "ours", "-m", "take", "upstream-renamed")

    def test_upstream_taken_renamed_counts_as_taken(self):
        self.taken_renamed("upstream/main~1")
        self.assertIn("has 1 commit this fork", self.hook())
        self.taken_renamed("upstream/main")
        self.assertEqual(self.hook(OURO_UPSTREAM_DAYS="0"), "")

    def test_a_renamed_release_not_merged_yet_is_not_taken(self):
        self.taken_renamed("upstream/main", merge=False)
        self.assertIn("2 commits", self.hook())


if __name__ == "__main__":
    unittest.main()
