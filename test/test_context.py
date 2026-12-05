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
        # its log never says the window, and no turn went past 200K: unknown, not guessed
        self.assertIsNone(c["window"])
        self.assertEqual(c["compacted"], [{"at": ms("2026-12-04T10:14:00"), "how": "auto"},
                                          {"at": ms("2026-12-04T11:02:00"), "how": "manual"}])

    def test_claude_code_1m(self):
        self.assertEqual(context.read(os.path.join(FIX, "claude.jsonl"), model="opus[1m]")["window"], 1_000_000)

    def lines(self, *rows):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        f = os.path.join(d, "s.jsonl")
        with open(f, "w") as fh:
            fh.writelines(json.dumps(r) + "\n" for r in rows)
        return f

    def turn(self, used):
        return {"type": "assistant", "timestamp": "2026-12-04T09:00:00Z", "message": {"model": "claude-opus-5-5", "usage": {"input_tokens": used}}}

    def test_claude_code_past_200k_is_a_1m_window(self):
        self.assertEqual(context.read(self.lines(self.turn(200_001)))["window"], 1_000_000)

    def test_claude_code_model_switch_to_1m(self):
        switch = {"type": "user", "timestamp": "2026-12-04T09:00:00Z", "message": {"role": "user", "content":
                  "<local-command-stdout>Set model to Opus 5.5 (1M context)</local-command-stdout>"}}
        self.assertEqual(context.read(self.lines(self.turn(5), switch))["window"], 1_000_000)

    def test_after_a_compaction_the_size_is_unknown_until_the_next_turn(self):
        cut = {"type": "system", "subtype": "compact_boundary", "timestamp": "2026-12-04T10:00:00Z",
               "compactMetadata": {"trigger": "auto", "postTokens": 9000}}
        self.assertIsNone(context.read(self.lines(self.turn(150_000), cut))["used"])
        self.assertEqual(context.read(self.lines(self.turn(150_000), cut, self.turn(90_000)))["used"], 90_000)

    def test_odd_lines_never_raise(self):
        f = self.lines({"type": "assistant", "message": "text"}, {"type": "assistant", "message": {"usage": {"input_tokens": "lots"}}},
                       {"type": "system", "subtype": "compact_boundary", "compactMetadata": []}, {"type": "event_msg", "payload": {"type": "token_count", "info": "x"}})
        self.assertEqual(len(context.read(f)["compacted"]), 1)

    def test_codex(self):
        c = context.read(os.path.join(FIX, "codex.jsonl"))
        self.assertEqual((c["used"], c["window"]), (31000, 258400))
        # one compaction (its rollout item and its event are the same one); Codex's log doesn't say auto or manual
        self.assertEqual(c["compacted"], [{"at": ms("2026-12-04T10:14:00"), "how": None}])

    def test_codex_counts_its_compacted_items_whatever_the_events_order(self):
        f = os.path.join(FIX, "codex.jsonl")
        with open(f) as fh:
            rows = [json.loads(x) for x in fh]
        ev, item = rows[4], rows[3]
        moved = rows[:3] + [ev, rows[5], item]  # the event first, a token count between
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        g = os.path.join(d, "r.jsonl")
        with open(g, "w") as fh:
            fh.writelines(json.dumps(r) + "\n" for r in moved)
        self.assertEqual(len(context.read(g)["compacted"]), 1)
        # only events (an older Codex): each one counts
        with open(g, "w") as fh:
            fh.writelines(json.dumps(r) + "\n" for r in rows[:3] + [ev, ev])
        self.assertEqual(len(context.read(g)["compacted"]), 2)

    def test_codex_before_its_first_token_count_has_no_window(self):
        f = os.path.join(FIX, "codex.jsonl")
        with open(f) as fh:
            head = fh.readlines()[:2]
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        g = os.path.join(d, "r.jsonl")
        with open(g, "w") as fh:
            fh.writelines(head)
        self.assertIsNone(context.read(g)["window"])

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

    def test_a_file_replaced_in_place_is_read_again(self):
        cache = {}
        shutil.copy(os.path.join(FIX, "codex.jsonl"), self.log)
        context.read(self.log, cache=cache)
        os.remove(self.log)
        with open(self.log, "w") as fh:  # a new file at the same path, longer than the old
            with open(os.path.join(FIX, "claude.jsonl")) as src:
                fh.write(src.read())
        self.assertEqual(len(context.read(self.log, cache=cache)["compacted"]), 2)

    def test_a_file_rewritten_with_the_same_inode_is_read_again(self):
        # what Linux does when a new file takes a removed one's inode: same inode, longer, other bytes
        cache = {}
        shutil.copy(os.path.join(FIX, "codex.jsonl"), self.log)
        context.read(self.log, cache=cache)
        with open(self.log, "w") as fh, open(os.path.join(FIX, "claude.jsonl")) as src:
            fh.write(src.read())
        self.assertEqual(len(context.read(self.log, cache=cache)["compacted"]), 2)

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
            self.assertEqual(got["t8"], {"used": 63000, "compactions": 2,
                                         "compacted_at": ms("2026-12-04T11:02:00"), "compacted_how": "manual"})
            self.assertEqual(got["t3"]["used"], 31000 // 2584 * 2584)
            self.assertEqual(got["t3"]["compactions"], 1)
            self.assertNotIn("compacted_how", got["t3"])

    def test_a_broken_store_file_is_started_again(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "context.json")
            for junk in ("[1, 2]", '{"logs": {"x": 5}}', '{"logs": {"%s": {"off": 3, "s": 7}}}' % os.path.join(FIX, "claude.jsonl")):
                with open(f, "w") as fh:
                    fh.write(junk)
                context.note({"t8": {"log": os.path.join(FIX, "claude.jsonl")}}, path=f)
                self.assertEqual(context.load(path=f)["t8"]["compactions"], 2)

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
        nodes = {n["id"]: n for n in graph.derive(LISTS, GUIDES, TERMS, "vm-demo", context=ctx)["nodes"]}
        self.assertEqual(nodes["guide:t3"]["context"]["used"], 1000)
        self.assertEqual(nodes["agent:vm-demo/t8"]["context"]["used"], 2000)
        self.assertEqual(nodes["agent:vm-demo/t9"]["context"]["used"], 3000)
        self.assertNotIn("context", nodes["task:SHOP-1"])

    def test_no_context_leaves_nodes_as_they_were(self):
        self.assertEqual(graph.derive(LISTS, GUIDES, TERMS, "vm-demo"), graph.derive(LISTS, GUIDES, TERMS, "vm-demo", context={}))


if __name__ == "__main__":
    unittest.main()
