"""K1: the knowledge graph's contract against the default store, and the loop's nodes derived from a task list and
terminals."""
import home_guard  # noqa: F401  (first: every test on a throwaway home, never the real one)
import io
import json
import os
import subprocess
import sys
import tempfile
import time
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

    def test_a_streams_own_guide_is_in_its_stream(self):
        dreamer = {"target": "t5", "address": "t5", "space": None, "stream": "dreamers", "dreamer": "dreamer-gardener", "machine": "vm-demo"}
        g = graph.derive(LISTS, [*GUIDES, dreamer], TERMS, "vm-demo")
        self.assertIn({"from": "guide:t5", "type": "in-stream", "to": "stream:dreamers"}, g["edges"])
        self.assertEqual(next(n for n in g["nodes"] if n["id"] == "guide:t5")["name"], "dreamer-gardener")

    def test_scope_subtrees_by_node_kind(self):
        """Scope follows selection: one subtree query per node kind. A stream oversees its spaces' Guides; a task its
        side tasks and its worker's subagents."""
        lists = [{**LISTS[0], "tasks": LISTS[0]["tasks"] + [{"id": 3, "title": "Refunds", "state": "todo", "space": "sp1", "side_of": 1}]}]
        guides = [{**GUIDES[0]}, {**GUIDES[1], "stream": "billing"},
                  {"target": "t4", "address": "t4", "space": "sp2", "space_name": "blog", "machine": "vm-demo"}]
        with tempfile.TemporaryDirectory() as d:
            s = graph.Store(d)
            graph.sync(s, graph.derive(lists, guides, TERMS + [{"address": "t4", "status": "idle"}], "vm-demo"))
            sub = lambda i: sorted(n["id"] for n in graph.answer(s, {"op": "subtree", "id": i})["nodes"])
            tasks = ["task:SHOP-1", "task:SHOP-2", "task:SHOP-3"]
            agents = ["agent:vm-demo/t8", "agent:vm-demo/t9"]
            self.assertEqual(sub("stream:billing"), sorted(agents + ["guide:t3", "stream:billing"] + tasks))
            self.assertEqual(sub("guide:t3"), sorted(agents + ["guide:t3"] + tasks))
            self.assertEqual(sub("task:SHOP-1"), sorted(agents + ["task:SHOP-1", "task:SHOP-3"]))
            self.assertEqual(sub("guide:t4"), ["guide:t4"])
            self.assertTrue(set(tasks + ["guide:t4", "stream:billing"]) <= set(sub("okeanos")))

    def test_a_stream_oversees_the_guides_filed_in_it_and_okeanos_the_stream(self):
        g = graph.derive(LISTS, GUIDES, TERMS, "vm-demo", [{"id": "billing", "name": "Billing", "spaces": ["sp1"]}])
        self.assertIn({"from": "stream:billing", "type": "oversees", "to": "guide:t3"}, g["edges"])
        self.assertIn({"from": "okeanos", "type": "oversees", "to": "stream:billing"}, g["edges"])
        # Okeanos labelled with a stream oversees it, never the other way round (no cycle)
        g = graph.derive([], [{**GUIDES[0], "stream": "billing"}], TERMS, "vm-demo")
        self.assertNotIn({"from": "stream:billing", "type": "oversees", "to": "okeanos"}, g["edges"])

    def test_the_web_apps_subtree_mirror_answers_the_same(self):
        """web/shared/scope.ts's subtree() mirrors the contract's; both read test/fixtures/scope-graph.json."""
        with open(os.path.join(ROOT, "test", "fixtures", "scope-graph.json")) as f:
            fix = json.load(f)
        d = fix["derive"]  # the fixture is derive's own output, never written by hand
        self.assertEqual(graph.derive(d["lists"], d["guides"], d["terms"], "m", d["sections"]),
                         {"nodes": fix["nodes"], "edges": fix["edges"]})
        with tempfile.TemporaryDirectory() as d:
            s = graph.Store(d)
            graph.answer(s, {"op": "put", "nodes": fix["nodes"], "edges": fix["edges"]})
            for i, want in fix["subtree"].items():
                self.assertEqual(sorted(n["id"] for n in graph.answer(s, {"op": "subtree", "id": i})["nodes"]), want, i)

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


FAKE = """import json, os, sys, time
sys.path.insert(0, %r)
from ouroboros_task import graph
store, log, mode = sys.argv[1:4]
g = graph.Store(store)
for line in sys.stdin:
    req = json.loads(line)
    with open(log, "a") as f:
        f.write(line)
    if os.path.exists(os.path.join(store, "slow")):
        time.sleep(1)
    a = graph.answer(g, req)
    if mode == "broken" and req.get("op") == "memory":
        a = {"nodes": sorted(g.nodes.values(), key=lambda n: n["id"])}  # ignores the scope and the words
    if mode == "partial" and req.get("op") == "hello":
        a["ops"] = ["hello", "put", "node"]
    print(json.dumps(a), flush=True)
""" % BIN


class Providers(unittest.TestCase):
    """K2: a provider named in the settings file's `graph` gets the requests; a slow one never holds up a hook."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.local, self.pstore = os.path.join(self.tmp.name, "local"), os.path.join(self.tmp.name, "provider")
        os.makedirs(self.pstore)
        self.log = os.path.join(self.tmp.name, "requests.jsonl")
        self.fake = os.path.join(self.tmp.name, "fake.py")
        with open(self.fake, "w") as f:
            f.write(FAKE)

    def tearDown(self):
        self.tmp.cleanup()

    def spec(self, mode="honest"):
        return {"command": sys.executable, "args": [self.fake, self.pstore, self.log, mode]}

    def ops(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(x)["op"] for x in f]

    def client(self, mode="honest"):
        c = graph.Client(self.spec(mode), self.local)
        self.addCleanup(c.close)
        return c

    def test_a_provider_named_in_settings_gets_the_requests(self):
        settings = os.path.join(self.tmp.name, "settings.json")
        with open(settings, "w") as f:
            json.dump({"graph": self.spec()}, f)
        env = {**os.environ, "OUROBOROS_GRAPH": self.local, "OUROBOROS_TASK_SETTINGS": settings}
        run = lambda *a, inp=None: subprocess.run([sys.executable, os.path.join(BIN, "ouroboros-task"), "graph", *a],
                                                 input=inp, capture_output=True, text=True, env=env)
        r = run("put", inp=json.dumps({"nodes": N[:1]}))
        self.assertEqual(json.loads(r.stdout), {"changed": 1}, r.stderr)
        r = run("node", "--id", "plan:p1")
        self.assertEqual(json.loads(r.stdout)["node"]["title"], "Ship checkout", r.stderr)
        self.assertEqual(self.ops(), ["hello", "put", "hello", "node"])
        self.assertFalse([f for f in os.listdir(self.local) if f.endswith(".jsonl")] if os.path.isdir(self.local) else [],
                         "a provider that serves every operation is the only store")

    def test_a_slow_provider_leaves_the_hook_without_it_and_its_writes_replay(self):
        open(os.path.join(self.pstore, "slow"), "w").close()
        c = self.client()
        t = time.monotonic()
        self.assertIsNone(c.ask({"op": "memory", "scope": "shop", "text": "checkout"}, wait=graph.HOOK_WAIT))
        self.assertEqual(c.ask({"op": "put", "nodes": N[:1]}, wait=graph.HOOK_WAIT), {"queued": 1})
        self.assertLess(time.monotonic() - t, 2 * graph.HOOK_WAIT + 0.2, "the hook waited past its 300 ms")
        self.assertNotIn("put", self.ops())
        os.unlink(os.path.join(self.pstore, "slow"))
        later = self.client()
        self.assertEqual(later.ask({"op": "node", "id": "plan:p1"})["node"]["title"], "Ship checkout")
        self.assertIn("put", self.ops(), "the queued write replayed once the provider answered")
        self.assertEqual(later.ask({"op": "put", "nodes": N[:1]}), {"changed": 0}, "the queue is empty after a replay")

    def test_operations_a_provider_leaves_out_go_to_the_default(self):
        c = self.client("partial")
        self.assertEqual(c.ask({"op": "put", "nodes": N, "edges": E}), {"changed": len(N) + len(E)})
        got = c.ask({"op": "memory", "scope": "shop", "text": "run the checkout tests", "limit": 1})
        self.assertEqual([n["id"] for n in got["nodes"]], ["m1"])
        self.assertNotIn("memory", self.ops())

    def test_check_passes_an_honest_provider_and_fails_a_broken_one(self):
        self.assertEqual(graph.check(self.client()), [])
        broken = graph.Client(self.spec("broken"), os.path.join(self.tmp.name, "other"))
        self.addCleanup(broken.close)
        bad = graph.check(broken)
        self.assertTrue(bad and all("memory" in f for f in bad), bad)

    def test_check_passes_the_default_served_as_a_provider(self):
        from unittest import mock
        spec = {"command": sys.executable, "args": [os.path.join(BIN, "ouroboros-task"), "graph", "serve"],
                "env": {"OUROBOROS_GRAPH": "${OUROBOROS_GRAPH}"}}
        with mock.patch.dict(os.environ, {"OUROBOROS_GRAPH": self.pstore}):
            c = graph.Client(spec, self.local)
            self.addCleanup(c.close)
            self.assertEqual(graph.check(c), [])

    def test_check_from_the_cli(self):
        for mode, code in (("honest", 0), ("broken", 1)):
            settings = os.path.join(self.tmp.name, f"{mode}.json")
            with open(settings, "w") as f:
                json.dump({"graph": self.spec(mode)}, f)
            r = subprocess.run([sys.executable, os.path.join(BIN, "ouroboros-task"), "graph", "check"], capture_output=True,
                               text=True, env={**os.environ, "OUROBOROS_GRAPH": os.path.join(self.tmp.name, mode),
                                               "OUROBOROS_TASK_SETTINGS": settings})
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)

    def test_env_passes_only_named_references(self):
        from unittest import mock
        with mock.patch.dict(os.environ, {"GRAPH_KEY": "k"}):
            env = graph.provider_env({"env": {"GRAPH_KEY": "${GRAPH_KEY}", "OTHER": "literal", "X": "${GRAPH_KEY}"}})
        self.assertEqual(env.get("GRAPH_KEY"), "k")
        self.assertNotIn("OTHER", env)
        self.assertNotIn("X", env)

    def test_sync_through_a_provider_marks_what_left_gone(self):
        c = self.client()
        graph.sync(c, graph.derive(LISTS, GUIDES, TERMS, "vm-demo"))
        graph.sync(c, graph.derive(moved_lists(), GUIDES, [t for t in TERMS if t["address"] != "t9"], "vm-demo"))
        self.assertEqual(c.ask({"op": "node", "id": "agent:vm-demo/t9"})["node"]["state"], "gone")
        self.assertEqual(c.ask({"op": "related", "id": "task:SHOP-2", "edge": "after"})["nodes"], [])


def moved_lists():
    return [{**LISTS[0], "tasks": [LISTS[0]["tasks"][0], {**LISTS[0]["tasks"][1], "after": []}]}]


class SchedulerPass(unittest.TestCase):
    def test_the_scheduler_round_runs_graph_sync(self):
        from unittest import mock
        import ouroboros_task.automations as au
        import ouroboros_task.home as home
        import ouroboros_task.scheduler as sch
        store = tempfile.mkdtemp()
        patches = [mock.patch.object(au, "STORE", store), mock.patch.object(au, "SEEN", os.path.join(store, ".seen.json")),
                   mock.patch.object(au, "store_files", lambda *a: []), mock.patch.object(home, "home_pass", lambda r: None),
                   mock.patch.object(graph, "live", lambda: graph.derive(LISTS, GUIDES, TERMS, "vm-demo")),
                   mock.patch.object(graph, "configured", lambda: None),
                   mock.patch.object(graph, "root", lambda: os.path.join(store, "graph")),
                   mock.patch.object(sch, "_synced", 0)]
        patches += [mock.patch.object(au, n, lambda *a, **k: None) for n in (
            "stopped_pass", "archive_pass", "news_pass", "end_done_pass", "memory_guard", "cli_check_pass", "machines_pass")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        report = {}
        au.one_pass(report)
        got = graph.answer(graph.Store(os.path.join(store, "graph")), {"op": "subtree", "id": "okeanos"})
        self.assertIn("task:SHOP-1", [n["id"] for n in got["nodes"]])
        self.assertGreater(report.get("graph", 0), 0)


class ProviderFaults(unittest.TestCase):
    """A provider that hangs, dies or is down never stalls a caller, reorders writes or loses a retraction."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.local, self.pstore = os.path.join(self.tmp.name, "local"), os.path.join(self.tmp.name, "provider")
        os.makedirs(self.pstore)
        from unittest import mock
        p = mock.patch.dict(os.environ, {"OUROBOROS_GRAPH": self.pstore})
        p.start()
        self.addCleanup(p.stop)
        self.serve = {"command": sys.executable, "args": [os.path.join(BIN, "ouroboros-task"), "graph", "serve"],
                      "env": {"OUROBOROS_GRAPH": "${OUROBOROS_GRAPH}"}}

    def script(self, body):
        p = os.path.join(self.tmp.name, "p.py")
        with open(p, "w") as f:
            f.write("import sys, json, time\nl = sys.stdin.readline()\n"
                    "print(json.dumps({'contract': '1', 'ops': ['hello', 'put', 'node']}), flush=True)\n" + body)
        return {"command": sys.executable, "args": [p]}

    def client(self, spec):
        c = graph.Client(spec, self.local)
        self.addCleanup(c.close)
        return c

    def test_a_provider_that_stops_reading_never_holds_a_hook(self):
        import threading
        c = self.client(self.script("time.sleep(30)\n"))
        c._hello(time.monotonic() + 5)
        big = {"op": "put", "nodes": [{"id": f"n{i}", "kind": "memory", "scope": "s", "text": "x" * 200} for i in range(2000)]}
        got, t = [], time.monotonic()
        th = threading.Thread(target=lambda: got.append(c.ask(big, wait=graph.HOOK_WAIT)), daemon=True)
        th.start()
        th.join(3)
        self.assertEqual(got, [{"queued": 1}])
        self.assertLess(time.monotonic() - t, 1)

    def test_a_provider_that_died_is_no_answer(self):
        c = self.client(self.script(""))
        c._hello(time.monotonic() + 5)
        time.sleep(0.3)
        self.assertIsNone(c.ask({"op": "node", "id": "x"}, wait=graph.HOOK_WAIT))
        self.assertIsNone(c.proc)

    def test_a_write_queued_during_a_replay_never_overtakes_a_newer_one(self):
        put = lambda t: {"op": "put", "nodes": [{"id": "m", "kind": "memory", "scope": "s", "text": t}]}
        sched, hook = self.client(self.serve), self.client(self.serve)
        sched._queue(put("A"))
        real = graph.Client._deliver

        def deliver(c, p, dl):
            r = real(c, p, dl)
            if p["nodes"][0]["text"] == "A":
                self.assertIn("queued", hook.ask(put("B"), wait=graph.HOOK_WAIT))
            return r
        from unittest import mock
        with mock.patch.object(graph.Client, "_deliver", deliver):
            sched.ask(put("C"))
        self.assertEqual(sched._queued(), [])
        self.assertEqual(sched.ask({"op": "node", "id": "m"})["node"]["text"], "C")

    def test_a_missed_read_loses_no_retraction(self):
        c = self.client(self.serve)
        graph.sync(c, graph.derive(LISTS, GUIDES, TERMS, "vm-demo"))
        later = graph.derive(LISTS, GUIDES, [t for t in TERMS if t["address"] != "t9"], "vm-demo")
        real = c.ask
        c.ask = lambda req, wait=None: None if req.get("op") == "nodes" else real(req, wait)
        with self.assertRaises(RuntimeError):  # the scheduler's log says so
            graph.sync(c, later)
        c.ask = real
        graph.sync(c, later)
        self.assertEqual(c.ask({"op": "node", "id": "agent:vm-demo/t9"})["node"]["state"], "gone")
        self.assertFalse([e for e in c.ask({"op": "subtree", "id": "okeanos"})["edges"] if "t9" in json.dumps(e)])

    def test_a_down_provider_keeps_one_queued_write(self):
        c = self.client({"command": os.path.join(self.tmp.name, "no-such-provider")})
        for t in ("A", "B", "C"):
            c.ask({"op": "put", "nodes": [{"id": "m" + t, "kind": "memory", "scope": "s", "text": t}]})
        self.assertEqual(len(c._queued()), 1)
        c.spec = self.serve
        self.assertEqual(c.ask({"op": "nodes", "scope": "s"})["nodes"][0]["id"], "mA")
        self.assertEqual(len(c.ask({"op": "nodes", "scope": "s"})["nodes"]), 3)


class Plans(unittest.TestCase):
    """L6: the plan record. `plan show` re-derives its tasks' states from the task list, never from a copy."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = os.path.join(self.tmp.name, "tasks")
        os.makedirs(self.store)
        self.write_list("running", "todo")
        self.env = {**os.environ, "OUROBOROS_GRAPH": os.path.join(self.tmp.name, "graph"), "OUROBOROS_TASK_STORE": self.store}

    def write_list(self, a, b):
        with open(os.path.join(self.store, "shop.json"), "w") as f:
            json.dump({"folder": "/x/shop", "prefix": "SHOP", "tasks": [
                {"id": 1, "title": "Add the API route", "state": a}, {"id": 2, "title": "Use it in the page", "state": b}]}, f)

    def run_(self, *a):
        r = subprocess.run([sys.executable, os.path.join(BIN, "ouroboros-task"), "plan", *a, "--json"],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        return json.loads(r.stdout)

    def test_show_rederives_task_states_from_the_task_list(self):
        p = self.run_("new", "Ship checkout", "--space", "sp1", "--tasks", "SHOP-1,SHOP-2")["id"]
        self.run_("decide", p, "Stripe, not PayPal", "--by", "me")
        self.run_("decide", p, "Retry the webhook once", "--by", "self", "--why", "reversible, inside scope")
        self.run_("park", p, "Which currency first?", "--tasks", "SHOP-2", "--options", "USD,EUR", "--recommend", "USD")
        shown = self.run_("show", p)
        self.assertEqual([(t["ref"], t["state"]) for t in shown["tasks"]], [("SHOP-1", "running"), ("SHOP-2", "todo")])
        self.assertEqual(sorted(d["by"] for d in shown["decisions"]), ["me", "self"])
        self.assertEqual(shown["parked"][0]["tasks"], ["SHOP-2"])
        self.write_list("done", "running")  # the task list moved: the plan copied nothing, so show follows it
        self.assertEqual([t["state"] for t in self.run_("show", p)["tasks"]], ["done", "running"])
        self.assertEqual([x["id"] for x in self.run_("list", "--space", "sp1")["plans"]], [p])
        self.run_("close", p)
        self.assertEqual(self.run_("list", "--space", "sp1")["plans"], [])


if __name__ == "__main__":
    unittest.main()
