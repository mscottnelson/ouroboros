"""5.5 Model routing (ouroboros_task/routing.py, launch.route): per task kind, the ledger ranks harness, model and
effort; a kind with too few tasks keeps its priors, past that the top route is a task's default and a set share tries
the next."""
import home_guard  # noqa: F401  (first: every test on a throwaway home, never the real one)
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "mods", "tasks", "bin"))
from ouroboros_task import launch, routing as R  # noqa: E402


def row(kind, harness, model, effort, sent_back=0, reopened=0, **more):
    return {"task": "x", "kind": kind, "harness": harness, "model": model, "effort": effort, "sent_back": sent_back,
            "review_rounds": 0, "reopened": reopened, "thumbs_up": 0, "thumbs_down": 0, "follow_up_fix": None,
            "reverted": None, "tokens_in": None, "tokens_out": None, **more}


# a worker kind past the threshold: codex clean five times, claude sent back on two of three; a writer kind below it
ROWS = [row("worker", "codex", "gpt-5", "medium") for _ in range(5)] + \
       [row("worker", "claude", "opus", "high", sent_back=1), row("worker", "claude", "opus", "high", reopened=1),
        row("worker", "claude", "opus", "high")] + \
       [row("writer", "codex", "gpt-5", "low") for _ in range(R.MIN_TASKS - 1)] + \
       [row("worker", None, None, None) for _ in range(9)]   # no harness on record: nowhere to route to


class Pick(unittest.TestCase):
    def test_too_few_tasks_keep_their_priors(self):
        self.assertEqual(R.ranked(ROWS, "writer"), [])
        self.assertIsNone(R.pick(ROWS, "writer", "S-1"))
        self.assertIsNone(R.pick(ROWS, "nobody-yet", "S-1"))

    def test_top_route_is_the_default_and_a_set_share_tries_the_next(self):
        top, nxt = R.ranked(ROWS, "worker")
        self.assertEqual((top["harness"], top["model"], top["effort"]), ("codex", "gpt-5", "medium"))
        self.assertEqual(nxt["harness"], "claude")
        picks = [R.pick(ROWS, "worker", f"S-{i}") for i in range(2000)]
        tried = sum(p["harness"] == "claude" for p in picks) / len(picks)
        self.assertAlmostEqual(tried, R.SHARE, delta=0.02)
        self.assertEqual(R.pick(ROWS, "worker", "S-7"), R.pick(ROWS, "worker", "S-7"))  # one task, one route

    def test_one_lucky_task_never_outranks_a_long_record(self):
        rows = [row("worker", "claude", "opus", "high", sent_back=i % 3 == 0) for i in range(30)] + \
               [row("worker", "codex", "gpt-5-mini", "low")]
        self.assertEqual(R.pick(rows, "worker", "S-1")["harness"], "claude")

    def test_a_custom_argvs_binary_is_no_route(self):
        rows = [row("worker", "sh", None, None) for _ in range(12)] + [row("worker", "claude", "opus", "high") for _ in range(5)]
        self.assertEqual([r["harness"] for r in R.ranked(rows, "worker")], ["claude"])

    def test_routed_reaches_the_ledger_and_an_own_pick_clears_it(self):
        from ouroboros_task import analytics as A, settings
        t = {"id": 4, "state": "ready", "ready_at": 1000, "agent": "codex", "routed": "next"}
        done = A.changes(A.snapshot([t]), [dict(t, state="done", done_at=2000, ref="T-4")], now_ms=2000)[0][1]
        self.assertEqual(A.clean(done)["routed"], "next")
        self.assertIsNone(A.clean({"routed": "sideways"}).get("routed"))
        settings.set_task(t, "model", "opus")
        self.assertNotIn("routed", t)

    def test_only_a_usable_harness(self):
        p = R.pick(ROWS, "worker", "S-1", usable=lambda h: h != "codex")
        self.assertEqual(p["harness"], "claude")
        self.assertIsNone(R.pick(ROWS, "worker", "S-1", usable=lambda h: False))


class Route(unittest.TestCase):
    """launch.route: only a task's first start on its default pick is routed, and the route is kept on the task (its
    ledger row then names it)."""

    def setUp(self):
        self.s = SimpleNamespace(ref=lambda t: f"S-{t['id']}")
        argv = lambda s, t, space: [t.get("agent") or "claude", *(["--model", t["model"]] if t.get("model") else [])]
        for p in (mock.patch.object(launch, "worker_argv", argv), mock.patch.object(R, "rows", lambda: ROWS),
                  mock.patch.object(launch, "cli_usable", lambda h: True), mock.patch.object(R, "SHARE", 0)):
            p.start()
            self.addCleanup(p.stop)

    def test_first_default_start_takes_the_route(self):
        t = {"id": 1, "archetype": "worker"}
        self.assertEqual(launch.route(self.s, t, ["claude"], "sp1"), ["codex", "--model", "gpt-5"])
        self.assertEqual((t["agent"], t["model"], t["effort"], t["routed"]), ("codex", "gpt-5", "medium", "top"))

    def test_an_own_pick_or_a_custom_argv_is_never_routed(self):
        for t, argv in (({"id": 1, "archetype": "worker", "model": "sonnet"}, ["claude", "--model", "sonnet"]),
                        ({"id": 1, "archetype": "worker", "agents": [{}]}, ["claude"]),
                        ({"id": 1, "archetype": "worker"}, ["sh", "-c", "true"]),
                        ({"id": 1, "archetype": "writer"}, ["claude"]),
                        ({"id": 1, "archetype": "worker", "speed": "fast"}, ["claude"]),
                        ({"id": 1}, ["claude"])):
            before = dict(t)
            self.assertEqual(launch.route(self.s, t, argv, "sp1"), argv)
            self.assertEqual(t, before)

    def test_a_pick_that_cannot_be_built_keeps_the_argv(self):
        def fail(s, t, space):
            raise launch.Fail("Unknown Agent")
        t = {"id": 1, "archetype": "worker"}
        with mock.patch.object(launch, "worker_argv", fail):
            self.assertEqual(launch.route(self.s, t, ["my-agent"], "sp1"), ["my-agent"])
        self.assertNotIn("routed", t)


if __name__ == "__main__":
    unittest.main()
