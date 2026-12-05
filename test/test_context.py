"""An agent's context, read from its CLI's own session log (fixtures in test/fixtures/context), and how it reaches the
loop's nodes in the knowledge graph."""
import home_guard  # noqa: F401  (first: every test on a throwaway home, never the real one)
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "mods", "tasks", "bin"))
sys.dont_write_bytecode = True
from ouroboros_task import context, graph  # noqa: E402

FIX = os.path.join(ROOT, "test", "fixtures", "context")


def ms(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp() * 1000)


class Reading(unittest.TestCase):
    def test_claude_code(self):
        c = context.read(os.path.join(FIX, "claude.jsonl"))
        # the newest main-thread turn's prompt and reply: not the helper's sidechain line, not the API error's
        self.assertEqual(c["used"], 2 + 1000 + 60000 + 2000)
        self.assertEqual(c["window"], 200_000)
        self.assertEqual(c["compacted"], [{"at": ms("2026-12-04T10:14:00"), "how": "auto"},
                                          {"at": ms("2026-12-04T11:02:00"), "how": "manual"}])

    def test_claude_code_1m(self):
        self.assertEqual(context.read(os.path.join(FIX, "claude.jsonl"), model="opus[1m]")["window"], 1_000_000)

    def test_claude_code_over_200k_is_a_1m_window(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "s.jsonl")
            with open(f, "w") as fh:
                fh.write(json.dumps({"type": "assistant", "timestamp": "2026-12-04T09:00:00Z", "message": {
                    "model": "claude-opus-5-5", "usage": {"input_tokens": 1, "cache_read_input_tokens": 420_000, "output_tokens": 9}}}) + "\n")
            self.assertEqual(context.read(f)["window"], 1_000_000)

    def test_codex(self):
        c = context.read(os.path.join(FIX, "codex.jsonl"))
        self.assertEqual((c["used"], c["window"]), (31000, 258400))
        # one compaction (its rollout item and its event are the same one); Codex's log doesn't say auto or manual
        self.assertEqual(c["compacted"], [{"at": ms("2026-12-04T10:14:00"), "how": None}])

    def test_nothing_to_read(self):
        self.assertIsNone(context.read("/nowhere/at/all.jsonl"))


class Incremental(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.log = os.path.join(self.d, "s.jsonl")

    def test_reads_only_what_was_added(self):
        with open(os.path.join(FIX, "claude.jsonl")) as f:
            lines = f.readlines()
        cache = {}
        with open(self.log, "w") as fh:
            fh.writelines(lines[:3])
            fh.write(lines[3][:20])  # a line still being written
        first = context.read(self.log, cache=cache)
        self.assertEqual(len(first["compacted"]), 1)
        with open(self.log, "w") as fh:
            fh.writelines(lines)
        self.assertEqual(context.read(self.log, cache=cache), context.read(os.path.join(FIX, "claude.jsonl")))

    def test_a_shorter_file_is_read_again(self):
        cache = {}
        shutil.copy(os.path.join(FIX, "claude.jsonl"), self.log)
        context.read(self.log, cache=cache)
        shutil.copy(os.path.join(FIX, "codex.jsonl"), self.log)
        self.assertEqual(context.read(self.log, cache=cache)["window"], 258400)


class Noted(unittest.TestCase):
    def test_note_then_load_by_address(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "context.json")
            context.note({"t8": {"log": os.path.join(FIX, "claude.jsonl")}, "t3": {"log": os.path.join(FIX, "codex.jsonl")},
                          "t4": {"log": None}}, path=f)
            got = context.load(path=f)
            self.assertEqual(set(got), {"t8", "t3"})
            # what a node carries: tokens to a 1% step of the window, how many compactions, the last one's time and kind
            self.assertEqual(got["t8"], {"used": 62000, "window": 200_000, "compactions": 2,
                                         "compacted_at": ms("2026-12-04T11:02:00"), "compacted_how": "manual"})
            self.assertEqual(got["t3"]["compactions"], 1)
            self.assertNotIn("compacted_how", got["t3"])

    def test_model_hint_from_the_agents_argv(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "context.json")
            context.note({"t8": {"log": os.path.join(FIX, "claude.jsonl"), "argv": ["claude", "--model", "opus[1m]"]}}, path=f)
            self.assertEqual(context.load(path=f)["t8"]["window"], 1_000_000)


LISTS = [{"prefix": "SHOP", "tasks": [{"id": 1, "title": "Checkout", "state": "running", "space": "sp1",
                                       "agents": [{"address": "t8", "parent": "t3"}]}]}]
GUIDES = [{"target": "t3", "address": "t3", "space": "sp1", "space_name": "shop", "machine": "vm-demo"}]
TERMS = [{"address": "t3", "status": "working"}, {"address": "t8", "status": "working", "parent": "t3"},
         {"address": "t9", "status": "idle", "parent": "t8"}]


class InTheGraph(unittest.TestCase):
    def test_derive_puts_context_on_agent_guide_and_subagent_nodes(self):
        ctx = {a: {"used": 1000 * i, "window": 200_000, "compactions": 0} for i, a in enumerate(["t3", "t8", "t9"], 1)}
        nodes = {n["id"]: n for n in graph.derive(LISTS, GUIDES, TERMS, "vm-demo", ctx)["nodes"]}
        self.assertEqual(nodes["guide:t3"]["context"]["used"], 1000)
        self.assertEqual(nodes["agent:vm-demo/t8"]["context"]["used"], 2000)
        self.assertEqual(nodes["agent:vm-demo/t9"]["context"]["used"], 3000)
        self.assertNotIn("context", nodes["task:SHOP-1"])

    def test_no_context_leaves_nodes_as_they_were(self):
        self.assertEqual(graph.derive(LISTS, GUIDES, TERMS, "vm-demo"), graph.derive(LISTS, GUIDES, TERMS, "vm-demo", {}))


if __name__ == "__main__":
    unittest.main()
