"""K1: the knowledge graph's contract against the default store, and the loop's nodes derived from a task list and
terminals."""
import home_guard  # noqa: F401  (first: every test on a throwaway home, never the real one)
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "mods", "tasks", "bin")
sys.path.insert(0, BIN)
sys.dont_write_bytecode = True
from ouroboros_task import graph  # noqa: E402

N = [
    {"id": "plan:p1", "kind": "plan", "scope": "shop", "title": "Ship checkout"},
    {"id": "q1", "kind": "question", "scope": "shop", "state": "open", "text": "Which payment provider?", "options": ["a", "b"]},
    {"id": "q2", "kind": "question", "scope": "shop", "state": "answered", "text": "Dark mode?"},
    {"id": "d1", "kind": "decision", "scope": "shop", "by": "me", "state": "settled", "why": "cheaper"},
    {"id": "d2", "kind": "decision", "scope": "shop", "by": "self", "state": "open", "why": "reversible"},
    {"id": "m1", "kind": "memory", "scope": "shop", "text": "Run the checkout tests with the sandbox key"},
    {"id": "m2", "kind": "memory", "scope": "shop", "text": "The logo is blue"},
    {"id": "m3", "kind": "memory", "scope": "shop", "text": "The logo is blue"},
    {"id": "m4", "kind": "memory", "scope": "shop", "text": "Old checkout note"},
    {"id": "task:SHOP-1", "kind": "task", "scope": "loop", "state": "running", "machine": "vm-demo"},
    {"id": "task:SHOP-2", "kind": "task", "scope": "loop", "state": "todo", "machine": "vm-demo"},
]
E = [
    {"from": "task:SHOP-1", "type": "in-plan", "to": "plan:p1"},
    {"from": "task:SHOP-2", "type": "in-plan", "to": "plan:p1"},
    {"from": "task:SHOP-2", "type": "after", "to": "task:SHOP-1"},
    {"from": "d1", "type": "answers", "to": "q2"},
    {"from": "m1", "type": "supersedes", "to": "m4"},
]


class Contract(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.g = graph.Store(self.dir.name)
        self.ask({"op": "put", "nodes": N, "edges": E})

    def tearDown(self):
        self.dir.cleanup()

    def ask(self, req):
        # Every operation is one JSON request and one JSON answer: go through JSON both ways.
        return json.loads(json.dumps(graph.answer(self.g, json.loads(json.dumps(req)))))

    def ids(self, nodes):
        return sorted(n["id"] for n in nodes)

    def files(self):
        out = {}
        for f in sorted(os.listdir(self.dir.name)):
            with open(os.path.join(self.dir.name, f)) as fh:
                out[f] = fh.read()
        return out

    def test_hello_lists_operations(self):
        h = self.ask({"op": "hello"})
        self.assertEqual(h["contract"], graph.CONTRACT)
        self.assertEqual(set(h["ops"]), {"hello", "put", "node", "nodes", "subtree", "open_questions", "decisions",
                                         "memory", "plan", "related", "compress", "graph", "changes"})

    def test_put_is_idempotent(self):
        before = self.files()
        self.assertEqual(self.ask({"op": "put", "nodes": N, "edges": E}), {"changed": 0})
        self.assertEqual(self.files(), before, "a repeated put writes nothing")
        self.assertEqual(self.ask({"op": "put", "nodes": [{**N[0], "title": "Ship checkout v2"}]}), {"changed": 1})
        self.assertEqual(self.ask({"op": "node", "id": "plan:p1"})["node"]["title"], "Ship checkout v2")
        # a fresh Store over the same files reads the same graph
        again = graph.answer(graph.Store(self.dir.name), {"op": "node", "id": "plan:p1"})
        self.assertEqual(again["node"]["title"], "Ship checkout v2")

    def test_put_refuses_a_node_without_id_or_kind(self):
        self.assertIn("error", self.ask({"op": "put", "nodes": [{"kind": "memory", "scope": "x"}]}))
        self.assertIn("error", self.ask({"op": "put", "nodes": [{"id": "x", "kind": "nonsense", "scope": "x"}]}))
        self.assertIn("error", self.ask({"op": "put", "edges": [{"from": "a", "type": "likes", "to": "b"}]}))
        self.assertIn("error", self.ask({"op": "nope"}))

    def test_node_and_nodes(self):
        self.assertEqual(self.ask({"op": "node", "id": "q1"})["node"]["text"], "Which payment provider?")
        self.assertIsNone(self.ask({"op": "node", "id": "zzz"})["node"])
        self.assertEqual(self.ids(self.ask({"op": "nodes", "state": "running"})["nodes"]), ["task:SHOP-1"])
        self.assertEqual(self.ids(self.ask({"op": "nodes", "kind": "task"})["nodes"]), ["task:SHOP-1", "task:SHOP-2"])
        self.assertEqual(len(self.ask({"op": "nodes", "scope": "shop"})["nodes"]), 9)

    def test_open_questions(self):
        self.assertEqual(self.ids(self.ask({"op": "open_questions", "scope": "shop"})["nodes"]), ["q1"])
        self.assertEqual(self.ask({"op": "open_questions", "scope": "other"})["nodes"], [])

    def test_decisions(self):
        self.assertEqual(self.ids(self.ask({"op": "decisions", "scope": "shop"})["nodes"]), ["d1", "d2"])
        self.assertEqual(self.ids(self.ask({"op": "decisions", "scope": "shop", "settled": True})["nodes"]), ["d1"])
        self.assertEqual(self.ids(self.ask({"op": "decisions", "scope": "shop", "settled": False})["nodes"]), ["d2"])

    def test_memory_by_words(self):
        got = self.ask({"op": "memory", "scope": "shop", "text": "how do I run checkout tests?", "limit": 1})["nodes"]
        self.assertEqual(self.ids(got), ["m1"])
        self.assertEqual(self.ask({"op": "memory", "scope": "shop", "text": "unrelated words", "limit": 5})["nodes"], [])

    def test_plan(self):
        p = self.ask({"op": "plan", "id": "plan:p1"})
        self.assertEqual(p["plan"]["id"], "plan:p1")
        self.assertEqual(self.ids(p["nodes"]), ["task:SHOP-1", "task:SHOP-2"])
        self.assertIn({"from": "task:SHOP-2", "type": "after", "to": "task:SHOP-1"}, p["edges"])

    def test_related(self):
        self.assertEqual(self.ids(self.ask({"op": "related", "id": "task:SHOP-1"})["nodes"]), ["plan:p1", "task:SHOP-2"])
        self.assertEqual(self.ids(self.ask({"op": "related", "id": "task:SHOP-1", "edge": "after"})["nodes"]), ["task:SHOP-2"])

    def test_compress_proposes_only(self):
        props = self.ask({"op": "compress", "scope": "shop"})["proposals"]
        self.assertIn({"drop": "m3", "why": "duplicate", "of": "m2"}, props)
        self.assertIn({"drop": "m4", "why": "superseded", "of": "m1"}, props)
        self.assertIsNotNone(self.ask({"op": "node", "id": "m3"})["node"], "compress never applies its proposals")

    def test_subtree(self):
        loop = graph.derive(LISTS, GUIDES, TERMS, "vm-demo")
        self.ask({"op": "put", **loop})
        t = self.ask({"op": "subtree", "id": "guide:t3"})
        self.assertEqual(self.ids(t["nodes"]), ["agent:vm-demo/t8", "agent:vm-demo/t9", "guide:t3", "task:SHOP-1", "task:SHOP-2"])
        self.assertIn({"from": "task:SHOP-2", "type": "after", "to": "task:SHOP-1"}, t["edges"])
        self.assertIn({"from": "agent:vm-demo/t8", "type": "oversees", "to": "agent:vm-demo/t9"}, t["edges"])
        self.assertEqual(self.ids(self.ask({"op": "subtree", "id": "okeanos"})["nodes"]),
                         ["agent:vm-demo/t8", "agent:vm-demo/t9", "guide:t3", "okeanos", "task:SHOP-1", "task:SHOP-2"])

    def test_graph_is_a_whole_scope(self):
        g = self.ask({"op": "graph", "scope": "loop"})
        self.assertEqual(self.ids(g["nodes"]), ["task:SHOP-1", "task:SHOP-2"])
        self.assertEqual(g["edges"], [{"from": "task:SHOP-2", "type": "after", "to": "task:SHOP-1"}],
                         "only the edges whose two ends are in the scope")
        self.assertEqual(g["at"], self.ask({"op": "changes"})["at"])

    def test_changes_moves_only_on_a_change(self):
        at = self.ask({"op": "changes"})["at"]
        self.assertEqual(self.ask({"op": "changes", "since": at}), {"at": at, "changed": False})
        self.ask({"op": "put", "nodes": N})
        self.assertFalse(self.ask({"op": "changes", "since": at})["changed"], "a put that changes nothing")
        self.ask({"op": "put", "nodes": [{**N[9], "state": "done"}]})
        c = self.ask({"op": "changes", "since": at})
        self.assertTrue(c["changed"])
        self.assertGreater(c["at"], at)
        # another process's write shows too: a fresh Store over the same files
        self.assertEqual(graph.answer(graph.Store(self.dir.name), {"op": "changes"})["at"], c["at"])

    def test_serves_json_lines(self):
        out = io.StringIO()
        graph.serve(self.g, io.StringIO('{"op":"hello"}\nnot json\n{"op":"node","id":"q1"}\n'), out)
        lines = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual([("ops" in lines[0]), ("error" in lines[1]), lines[2]["node"]["id"]], [True, True, "q1"])


class Durable(unittest.TestCase):
    """The store keeps every write: across a torn line, a compaction, colliding scope names and a scope move."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.d = self.dir.name

    def tearDown(self):
        self.dir.cleanup()

    def node(self, i, scope="s", **f):
        return {"id": i, "kind": "memory", "scope": scope, **f}

    def fresh(self, i):
        return graph.answer(graph.Store(self.d), {"op": "node", "id": i})["node"]

    def test_torn_line_keeps_the_next_write(self):
        graph.Store(self.d).write([self.node("a")], [])
        with open(os.path.join(self.d, os.listdir(self.d)[0]), "a") as fh:
            fh.write('{"node": {"id": "x", "ki')
        graph.Store(self.d).write([self.node("b")], [])
        self.assertIsNotNone(self.fresh("b"))

    def test_compaction_keeps_another_writers_append(self):
        a = graph.Store(self.d)
        a.write([self.node("old", n=k) for k in range(300)], [])
        a.load()
        graph.Store(self.d).write([self.node("new")], [])
        a.compact()
        self.assertIsNotNone(self.fresh("new"))
        self.assertEqual(self.fresh("old")["n"], 299)

    def test_scopes_whose_names_look_alike_stay_apart(self):
        g = graph.Store(self.d)
        g.write([self.node("p", "a:b"), self.node("q", "a_b")], [])
        g.compact()
        self.assertEqual((self.fresh("p")["scope"], self.fresh("q")["scope"]), ("a:b", "a_b"))

    def test_last_write_wins_across_scopes(self):
        g = graph.Store(self.d)
        g.write([self.node("m", "zeta")], [])
        g.write([self.node("m", "alpha")], [])
        self.assertEqual(self.fresh("m")["scope"], "alpha")
        self.assertEqual(graph.Store(self.d).write([self.node("m", "alpha")], []), 0)


LISTS = [{"folder": "~/dev/shop", "prefix": "SHOP", "tasks": [
    {"id": 1, "title": "Checkout", "state": "running", "space": "sp1",
     "agents": [{"address": "t8", "parent": "t3"}]},
    {"id": 2, "title": "Receipts", "state": "todo", "space": "sp1", "after": [1], "agents": []},
]}]
GUIDES = [{"target": "t2", "address": "t2", "space": "home", "space_name": "Okeanos", "role": "everything", "machine": "vm-demo"},
          {"target": "t3", "address": "t3", "space": "sp1", "space_name": "shop", "machine": "vm-demo"}]
TERMS = [{"address": "t2", "status": "done"}, {"address": "t3", "status": "working"},
         {"address": "t8", "status": "working", "parent": "t3"}, {"address": "t9", "status": "idle", "parent": "t8"}]


class Loop(unittest.TestCase):
    def test_derive(self):
        g = graph.derive(LISTS, GUIDES, TERMS, "vm-demo")
        nodes = {n["id"]: n for n in g["nodes"]}
        self.assertEqual(nodes["okeanos"]["kind"], "okeanos")
        self.assertEqual(nodes["guide:t3"]["state"], "working")
        self.assertEqual(nodes["space:sp1"]["kind"], "space")
        self.assertEqual((nodes["task:SHOP-1"]["state"], nodes["task:SHOP-1"]["machine"], nodes["task:SHOP-1"]["title"]),
                         ("running", "vm-demo", "Checkout"))
        self.assertEqual((nodes["agent:vm-demo/t8"]["kind"], nodes["agent:vm-demo/t9"]["kind"]), ("agent", "subagent"))
        for e in [{"from": "okeanos", "type": "oversees", "to": "guide:t3"},
                  {"from": "guide:t3", "type": "in-space", "to": "space:sp1"},
                  {"from": "guide:t3", "type": "oversees", "to": "task:SHOP-1"},
                  {"from": "guide:t3", "type": "oversees", "to": "task:SHOP-2"},
                  {"from": "task:SHOP-1", "type": "oversees", "to": "agent:vm-demo/t8"},
                  {"from": "agent:vm-demo/t8", "type": "oversees", "to": "agent:vm-demo/t9"},
                  {"from": "task:SHOP-2", "type": "after", "to": "task:SHOP-1"}]:
            self.assertIn(e, g["edges"])

    def test_sync_marks_what_left_gone(self):
        with tempfile.TemporaryDirectory() as d:
            s = graph.Store(d)
            graph.sync(s, graph.derive(LISTS, GUIDES, TERMS, "vm-demo"))
            graph.sync(s, graph.derive(LISTS, GUIDES, [t for t in TERMS if t["address"] != "t9"], "vm-demo"))
            self.assertEqual(graph.answer(s, {"op": "node", "id": "agent:vm-demo/t9"})["node"]["state"], "gone")
            self.assertEqual(graph.answer(s, {"op": "node", "id": "agent:vm-demo/t8"})["node"]["state"], "working")

    def test_sync_retracts_edges_it_no_longer_derives(self):
        moved = [{**LISTS[0], "tasks": [{**LISTS[0]["tasks"][0], "agents": [{"address": "t8", "parent": "t3"}, {"address": "t7", "parent": "t3"}]},
                                        {**LISTS[0]["tasks"][1], "after": []}]}]
        with tempfile.TemporaryDirectory() as d:
            s = graph.Store(d)
            graph.sync(s, graph.derive(LISTS, GUIDES, TERMS, "vm-demo"))
            graph.sync(s, graph.derive(moved, GUIDES, TERMS + [{"address": "t7", "status": "working", "parent": "t3"}], "vm-demo"))
            got = graph.answer(s, {"op": "subtree", "id": "task:SHOP-1"})
            self.assertEqual(sorted(n["id"] for n in got["nodes"]), ["agent:vm-demo/t7", "task:SHOP-1"])
            self.assertEqual(graph.answer(s, {"op": "related", "id": "task:SHOP-2", "edge": "after"})["nodes"], [])

    def test_spaces_and_guides_on_other_machines_stay_apart(self):
        far = [{"target": "vm-b/t3", "address": "t3", "space": "sp1", "space_name": "notes", "machine": "vm-b", "route": "vm-b"}]
        g = graph.derive(LISTS, GUIDES + far, TERMS, "vm-demo")
        nodes = {n["id"]: n for n in g["nodes"]}
        self.assertEqual((nodes["space:sp1"]["name"], nodes["space:vm-b/sp1"]["name"]), ("shop", "notes"))
        self.assertIn({"from": "guide:vm-b/t3", "type": "in-space", "to": "space:vm-b/sp1"}, g["edges"])
        self.assertIn({"from": "okeanos", "type": "oversees", "to": "guide:vm-b/t3"}, g["edges"])
        self.assertEqual((nodes["guide:t3"]["space"], nodes["guide:vm-b/t3"]["space"]), ("sp1", "vm-b/sp1"))
        self.assertEqual(nodes["guide:vm-b/t3"]["name"], "notes")

    def test_a_guide_without_its_terminal_is_gone(self):
        g = graph.derive([], GUIDES, [t for t in TERMS if t["address"] != "t3"], "vm-demo")
        self.assertEqual({n["id"]: n for n in g["nodes"]}["guide:t3"]["state"], "gone")

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, "OUROBOROS_GRAPH": d}
            run = lambda *a, inp=None: subprocess.run([sys.executable, os.path.join(BIN, "ouroboros-task"), "graph", *a],
                                                     input=inp, capture_output=True, text=True, env=env)
            r = run("hello")
            self.assertEqual(json.loads(r.stdout)["contract"], graph.CONTRACT, r.stderr)
            r = run("put", inp=json.dumps({"nodes": N[:1]}))
            self.assertEqual(json.loads(r.stdout), {"changed": 1}, r.stderr)
            r = run("node", "--id", "plan:p1")
            self.assertEqual(json.loads(r.stdout)["node"]["title"], "Ship checkout", r.stderr)


if __name__ == "__main__":
    unittest.main()
