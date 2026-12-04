"""Main lands live (ouroboros_task/main_lands.py): when the source checkout's main moves, the serving machine installs
that commit by itself, after its checks pass, without stopping the service, and rolls back to the last commit when the
install fails. These use a real throwaway git repo and a fake `ouroboros` installer; nothing touches a real install."""
import home_guard  # noqa: F401  (first: a throwaway HOME)

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "mods", "tasks", "bin"))

from ouroboros_task import main_lands  # noqa: E402

FAKE_OUROBOROS = """#!/bin/sh
echo "$*" >> "$FAKE_LOG"
[ -n "$FAKE_BAD" ] && case "$*" in *"--commit $FAKE_BAD"*) echo "boom: the install failed" >&2; exit 1 ;; esac
exit 0
"""


class Decide(unittest.TestCase):
    """When the pass acts: only when main moved past what main lands knows is installed; off, mid-merge and a commit
    that just moved wait; a failed one isn't tried again; an install of something else (a branch, a changed tree)
    makes it stand down until main is installed again."""

    def d(self, st, **kw):
        args = dict(on=True, installed="a1", main="b2", busy=False)
        args.update(kw)
        return main_lands.decide(dict(st), **args)

    def test_off_or_nothing_new_does_nothing(self):
        self.assertEqual(self.d({"landed": "a1"}, on=False)[0], "none")
        self.assertEqual(self.d({"landed": "a1"}, main="a1")[0], "none")
        self.assertEqual(self.d({"landed": "a1"}, main=None)[0], "none")

    def test_the_first_look_only_notes_main(self):
        act, st = self.d({})
        self.assertEqual((act, st["landed"]), ("none", "b2"))

    def test_a_commit_lands_once_it_has_stayed_a_whole_pass(self):
        act, st = self.d({"landed": "a1"})
        self.assertEqual((act, st["seen"]), ("wait", "b2"))
        self.assertEqual(self.d(st)[0], "go")
        # it moved again meanwhile: wait for that one to settle
        self.assertEqual(self.d(st, main="c3")[0], "wait")

    def test_mid_merge_waits(self):
        self.assertEqual(self.d({"landed": "a1", "seen": "b2"}, busy=True)[0], "wait")

    def test_a_commit_that_failed_is_not_tried_again_but_the_next_one_is(self):
        self.assertEqual(self.d({"landed": "a1", "seen": "b2", "failed": "b2"})[0], "none")
        self.assertEqual(self.d({"landed": "a1", "seen": "c3", "failed": "b2"}, main="c3")[0], "go")

    def test_a_branch_or_a_changed_tree_installed_by_hand_is_left_alone(self):
        # main landed a1; then the person installed their branch (or a tree with changes, which records no commit)
        self.assertEqual(self.d({"landed": "a1", "seen": "b2"}, installed="feature1")[0], "none")
        self.assertEqual(self.d({"landed": "a1", "seen": "b2"}, installed=None)[0], "none")
        # they install main again: it lands from there on
        act, st = self.d({"landed": "a1"}, installed="b2", main="b2")
        self.assertEqual((act, st["landed"]), ("none", "b2"))
        self.assertEqual(self.d(dict(st, seen="c3"), installed="b2", main="c3")[0], "go")


class Checks(unittest.TestCase):
    """The checks AGENTS.md names for the areas a commit changed, and always the cheap ones."""

    def names(self, changed):
        return [c[0] for c in main_lands.checks_for(changed)]

    def test_each_area_gets_its_checks(self):
        self.assertEqual(self.names(["README.md"]), ["sync-shared"])
        web = self.names(["web/src/kernel.ts"])
        self.assertIn("tsc", web)
        self.assertIn("bun test web", web)
        self.assertIn("bun test service core", self.names(["service/main.ts", "core/settings.js"]))
        self.assertIn("ouroboros-task tests", self.names(["mods/tasks/bin/ouroboros_task/tick.py"]))
        self.assertIn("installer tests", self.names(["bin/ouroboros"]))
        self.assertIn("bash -n hooks/x.sh", self.names(["hooks/x.sh"]))


class Land(unittest.TestCase):
    """The runner: checks in a copy of exactly that commit, then a gentle install; a failed install puts the last
    commit back and says so."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = os.path.join(self.tmp, "src")
        os.makedirs(self.repo)
        g = ["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@example.test"]
        self.git = lambda *a: subprocess.run([*g, *a], check=True, capture_output=True, text=True).stdout.strip()
        self.git("init", "-q", "-b", "main")
        with open(os.path.join(self.repo, "README.md"), "w") as f:
            f.write("one\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "one")
        self.one = self.git("rev-parse", "HEAD")
        for n in ("two", "three"):
            with open(os.path.join(self.repo, "README.md"), "a") as f:
                f.write(n + "\n")
            self.git("commit", "-qam", n)
        self.three = self.git("rev-parse", "HEAD")
        self.log = os.path.join(self.tmp, "log")
        self.inst = os.path.join(self.tmp, "ouroboros")
        with open(self.inst, "w") as f:
            f.write(FAKE_OUROBOROS)
        os.chmod(self.inst, 0o755)
        self.status = os.path.join(self.tmp, "status.json")
        os.environ["FAKE_LOG"] = self.log
        self.addCleanup(os.environ.pop, "FAKE_LOG", None)
        self.addCleanup(os.environ.pop, "FAKE_BAD", None)

    def land(self, checks=lambda work, changed, base=None: None, quiet=lambda: True):
        return main_lands.land(self.repo, self.one, self.three, installer=[self.inst], status=self.status, run_checks=checks, quiet=quiet)

    def test_it_installs_only_at_a_quiet_moment_and_never_without_one(self):
        asked = []
        self.assertIsNone(self.land(quiet=lambda: asked.append(1) or False), "no quiet moment: not now, and not a failure")
        self.assertEqual(asked, [1])
        self.assertFalse(os.path.exists(self.log), "nothing was installed")
        self.assertEqual(json.load(open(self.status))["state"], "checking")

    def test_the_health_check_says_when_it_is_quiet(self):
        answers = iter([{"calls": True, "quiet": True}, {"calls": False, "quiet": False}, {"calls": False, "quiet": True}])
        self.assertTrue(main_lands.wait_quiet(get=lambda: next(answers), every=0, timeout=5))
        self.assertTrue(main_lands.wait_quiet(get=lambda: None, every=0, timeout=5), "no service answering: nothing to cut")
        self.assertFalse(main_lands.wait_quiet(get=lambda: {"calls": True}, every=0, timeout=0.01))

    def test_checks_pass_then_a_gentle_install_of_that_commit(self):
        seen = {}
        def checks(work, changed, base=None):
            seen["readme"] = open(os.path.join(work, "README.md")).read()
            seen["changed"] = changed
        with open(os.path.join(self.repo, "README.md"), "a") as f:
            f.write("not committed\n")
        self.assertTrue(self.land(checks))
        self.assertEqual(seen["readme"], "one\ntwo\nthree\n", "the checks see the commit, never the working tree")
        self.assertEqual(seen["changed"], ["README.md"])
        self.assertEqual(open(self.log).read().split(), ["update", "--commit", self.three, "--gentle", "--source", self.repo])
        st = json.load(open(self.status))
        self.assertEqual((st["state"], st["to"], st["from"], st["n"], st["subject"]), ("ok", self.three, self.one, 2, "three"))

    def test_failed_checks_install_nothing(self):
        def checks(work, changed, base=None):
            raise main_lands.CheckFailed("bun test web: 2 fail")
        self.assertFalse(self.land(checks))
        self.assertFalse(os.path.exists(self.log))
        st = json.load(open(self.status))
        self.assertEqual(st["state"], "failed")
        self.assertIn("bun test web", st["error"])
        self.assertEqual(st["to"], self.three)

    def test_a_failed_install_puts_the_last_commit_back(self):
        os.environ["FAKE_BAD"] = self.three
        self.assertFalse(self.land())
        calls = [line.split() for line in open(self.log).read().splitlines()]
        self.assertEqual([c[2] for c in calls], [self.three, self.one], "then the last good commit, the same way")
        st = json.load(open(self.status))
        self.assertEqual(st["state"], "failed")
        self.assertIn("put back", st["error"])
        self.assertIn("boom", st["error"])


if __name__ == "__main__":
    unittest.main()


class NewFailures(unittest.TestCase):
    """A suite already red at the installed commit doesn't hold main back: only a test that passed there and fails now
    does (bun's "(fail)" lines, unittest's FAIL:/ERROR: lines)."""

    def test_only_tests_failing_now_and_not_before_count(self):
        before = "(pass) a\n(fail) b [2ms]\nFAIL: test_x (test_y.Z.test_x)\n"
        after = "(fail) b [3ms]\n(fail) c > d [1ms]\nFAIL: test_x (test_y.Z.test_x)\nERROR: test_w (test_y.Z.test_w)\n"
        self.assertEqual(main_lands.failing(before), {"b", "test_x (test_y.Z.test_x)"})
        self.assertEqual(sorted(main_lands.failing(after) - main_lands.failing(before)), ["c > d", "test_w (test_y.Z.test_w)"])

    def test_a_suite_that_broke_without_naming_a_test_still_counts(self):
        self.assertEqual(main_lands.failing("error: Cannot find module './x'\n", code=1), {"(the run itself)"})
        self.assertEqual(main_lands.failing("all fine\n", code=0), set())
