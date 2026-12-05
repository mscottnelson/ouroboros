"""Scope follows selection, the agents' side: what a Guide or Okeanos is told comes from the graph's subtree of its node,
over a fixture fleet of 40 tasks in three streams."""
import home_guard  # noqa: F401  (first: every test on a throwaway home, never the real one)
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "mods", "tasks", "bin"))
sys.dont_write_bytecode = True
from ouroboros_task import graph, home, scope  # noqa: E402

# Seven spaces: two streams of three, one of one; 40 tasks, a few in each state, some waiting on the person.
SPACES = {"sp1": "shop", "sp2": "api", "sp3": "docs", "sp4": "infra", "sp5": "ci", "sp6": "billing", "sp7": "notes"}
STREAMS = [{"id": "s-web", "name": "web", "spaces": ["sp1", "sp2", "sp3"]},
           {"id": "s-ops", "name": "ops", "spaces": ["sp4", "vm-demo/sp5", "sp6"]}]
STATES = ["running", "running", "ready", "todo", "done"]


def fleet():
    tasks = []
    for i in range(1, 41):
        sp = f"sp{(i - 1) % 7 + 1}"
        st = STATES[i % len(STATES)]
        t = {"id": i, "title": f"Task {i} in {SPACES[sp]}", "state": st, "space": sp, "agents": []}
        if st == "running" and i % 3 == 0:
            t["waits"] = "Which branch?"
        tasks.append(t)
    guides = [{"target": "t0", "address": "t0", "space": "home", "space_name": "Okeanos", "role": "everything", "machine": "vm-demo"}]
    guides += [{"target": f"t{n}", "address": f"t{n}", "space": sp, "space_name": name, "machine": "vm-demo"}
               for n, (sp, name) in enumerate(SPACES.items(), 1)]
    terms = [{"address": g["address"], "status": "idle"} for g in guides]
    return graph.derive([{"folder": "~/dev/shop", "prefix": "F", "tasks": tasks}], guides, terms, "vm-demo", STREAMS)


class Scoped(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.g = graph.Store(self.tmp.name)
        self.f = fleet()
        graph.sync(self.g, self.f)

    def test_derive_files_guides_in_their_streams_and_marks_what_needs_the_person(self):
        n = {x["id"]: x for x in self.f["nodes"]}
        self.assertEqual((n["guide:t1"]["stream"], n["guide:t1"]["stream_name"]), ("s-web", "web"))
        self.assertEqual(n["guide:t5"]["stream"], "s-ops", "another machine's space id, matched by its bare id")
        self.assertNotIn("stream", n["guide:t7"])
        self.assertIn({"from": "space:sp1", "type": "in-stream", "to": "stream:s-web"}, self.f["edges"])
        self.assertTrue(n["task:F-15"]["needs"])
        self.assertNotIn("needs", n["task:F-1"])

    def test_a_guides_line_holds_only_its_own_subtree(self):
        words = scope.line({"kind": "guide", "space": "sp1"}, "t1", g=self.g)
        self.assertTrue(words.startswith("Your tasks: "), words)
        self.assertIn("Task 15 in shop", words)  # F-15: running and waiting, in sp1
        for other in ("api", "infra", "billing", "notes"):
            self.assertNotIn(other, words, "another space's or stream's task")
        self.assertLessEqual(len(words), scope.GUIDE_CAP)

    def test_a_streams_lead_sees_its_streams_tasks_only(self):
        words = scope.line({"kind": "guide", "lead": True, "stream": "s-ops"}, "t9", g=self.g)
        self.assertIn("Task", words)
        self.assertFalse({"shop", "api", "docs", "notes"} & set(words.replace('"', " ").split()), words)

    def test_okeanos_gets_a_summary_within_its_budget(self):
        words = scope.line({"kind": "guide", "space": "home"}, "t0", g=self.g)
        self.assertTrue(words.startswith("Across your streams ("), words)
        for name in ("web", "ops", "notes"):
            self.assertIn(f"{name}: ", words)
        self.assertNotIn("Task 15", words, "no task lines")
        self.assertLessEqual(len(words), scope.OKEANOS_CAP)

    def test_a_summary_over_its_budget_says_how_many_streams_it_left_out(self):
        by = {f"stream {i}": [{"id": "task:x", "kind": "task", "state": "running", "needs": True}] for i in range(60)}
        words = scope.summary(by, cap=200)
        self.assertLessEqual(len(words), 200)
        self.assertRegex(words, r"\+\d+ more streams$")

    def test_anyone_else_or_no_graph_gets_nothing(self):
        self.assertEqual(scope.line({"kind": "worker"}, "t1", g=self.g), "")
        self.assertEqual(scope.line({"kind": "guide"}, "t99", g=self.g), "")
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(scope.line({"kind": "guide"}, "t1", g=graph.Store(d)), "")

    def test_the_overview_is_one_line_by_stream(self):
        entries = [{"stream": "web", "event": "needs-you"}] * 5 + [{"stream": "ops", "event": "failed"}] * 2 + \
            [{"stream": "notes", "event": "needs-you"}]
        words = scope.overview(entries)
        self.assertEqual(words, "Task news its Guides have, by stream: web: 5 need you; ops: 2 failed; notes: 1 needs you")
        self.assertEqual(scope.overview([{"stream": "web", "event": "needs-you"}] * 11), "Task news its Guides have, by stream: web: 11 need you")


class Up(unittest.TestCase):
    """Escalation climbs one level: a space's stream's live lead, else Okeanos; never Okeanos past itself."""

    def test_lead_then_okeanos(self):
        from unittest import mock
        from ouroboros_task import agents, base, launch, streams
        lead = {"s-web": "t20", "s-ops": "t21"}  # ops's lead waits at its own start
        with mock.patch.object(streams, "stream_of", lambda sp: next((s for s in STREAMS if sp in s["spaces"]), None)), \
                mock.patch.object(streams, "guide_of", lambda sid: lead.get(sid)), \
                mock.patch.object(base, "hc_json", lambda *a: {"address": a[-1]}), \
                mock.patch.object(agents, "startup_asked", lambda live, t=None: live[0]["address"] == "t21" and ("t21", "x", {})), \
                mock.patch.object(launch, "coordinator_in", lambda sp: {"home": "t0"}.get(sp)):
            self.assertEqual(scope.up("sp1", "home"), "t20")
            self.assertEqual(scope.up("sp4", "home"), "t0", "ops's lead is stuck at its start")
            self.assertEqual(scope.up("sp7", "home"), "t0", "in no stream")
            self.assertIsNone(scope.up("home", "home"))


class Measured(unittest.TestCase):
    """The size of what a Guide and Okeanos are told over the fixture fleet, before and after (in characters). Before:
    Okeanos's overview carried one line a task that needed the person, a Guide's SessionStart nothing of its tasks."""

    def test_sizes(self):
        with tempfile.TemporaryDirectory() as d:
            g = graph.Store(d)
            graph.sync(g, fleet())
            nodes = {n["id"]: n for n in fleet()["nodes"]}
            need = [n for n in nodes.values() if n.get("kind") == "task" and n.get("needs")]
            # Okeanos's overview as main sends it: a tagged line each (home_pass), then as this branch sends it.
            before = "\n".join(home.tagged("ouroboros-overview", f"{SPACES[t['space']]}: {t['title']} needs you: Which branch?",
                                           machine="", space=SPACES[t["space"]], task=t["id"][5:], event="needs-you")
                               for t in need)
            sid = {sp: st["name"] for st in STREAMS for sp in st["spaces"]}
            after = home.tagged("ouroboros-overview", scope.overview(
                [{"stream": sid.get(t["space"], SPACES[t["space"]]), "event": "needs-you"} for t in need]), event="summary")
            oke = scope.line({"kind": "guide"}, "t0", g=g)
            guide = scope.line({"kind": "guide"}, "t1", g=g)
        print(f"\n40-task fleet: Okeanos overview {len(before)} -> {len(after)} chars; Okeanos SessionStart +{len(oke)}; "
              f"a Guide's SessionStart +{len(guide)}", file=sys.stderr)
        self.assertLess(len(after) + len(oke), len(before))
        self.assertLessEqual(len(oke), scope.OKEANOS_CAP)
        self.assertLessEqual(len(guide), scope.GUIDE_CAP)


if __name__ == "__main__":
    unittest.main()
