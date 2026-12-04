"""Personal analytics (ouroboros_task/analytics.py, core/analytics.js, service/analytics.ts): a record kept only on the
person's own machines. What it records (events and timings, never content), its off switch, its retention, Delete
all, and the promise itself: nothing in its code path opens a network connection or feeds what goes out (feedback
reports, GitHub issues)."""
import home_guard  # noqa: F401  (first: every test on a throwaway home, never the real one)
import calendar
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "mods", "tasks", "bin"))
from ouroboros_task import analytics as A  # noqa: E402

DAY = 86400_000


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dir = os.path.join(self.tmp, "analytics")
        self.settings = os.path.join(self.tmp, "settings.json")
        self.env = mock.patch.dict(os.environ, {"OUROBOROS_ANALYTICS_DIR": self.dir, "OUROBOROS_TASK_SETTINGS": self.settings})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def lines(self):
        out = []
        for p in A.files():
            if p.endswith(".jsonl"):
                with open(p) as f:
                    out += [json.loads(x) for x in f]
        return out

    def run_cmd(self, *argv):
        args = SimpleNamespace(what=argv[0] if argv else "show", period=None, days=7, here=True, json=True)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = A.cmd_analytics(args)
        return rc, json.loads(buf.getvalue().strip().splitlines()[-1])


class NeverContent(Base):
    def test_only_allowed_fields_and_words(self):
        A.record("message.sent", how="typed", chat="sp1", text="my secret plan", prompt="do X", title="Fix login")
        A.record("message.sent", how="shouted", chat="a chat with spaces in it")
        A.record("task.done", task="SHEP-1", wait_ms=3600000.4, merged=True, model="claude-opus-5-5[1m]")
        got = self.lines()
        self.assertEqual([{k: v for k, v in e.items() if k != "t"} for e in got], [
            {"e": "message.sent", "how": "typed", "chat": "sp1"},
            {"e": "message.sent"},
            {"e": "task.done", "task": "SHEP-1", "wait_ms": 3600000, "merged": True, "model": "claude-opus-5-5[1m]"},
        ])
        raw = "".join(open(p).read() for p in A.files())
        for word in ("secret", "plan", "Fix login", "do X", "spaces"):
            self.assertNotIn(word, raw)

    def test_unknown_event_is_refused(self):
        self.assertFalse(A.record("message.text", chat="sp1"))
        self.assertEqual(self.lines(), [])

    def test_private_folder(self):
        A.record("app.opened", device="phone")
        self.assertEqual(os.stat(self.dir).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(A.files()[0]).st_mode & 0o777, 0o600)


class OffSwitch(Base):
    def test_off_records_nothing_at_all(self):
        with open(self.settings, "w") as f:
            json.dump({"everywhere": {"analytics_off": True}}, f)
        self.assertFalse(A.record("app.opened", device="phone"))
        A.saved({}, {"prefix": "T", "tasks": [{"id": 1, "state": "running"}]})
        self.assertFalse(os.path.exists(self.dir))

    def test_on_and_off_commands(self):
        self.assertEqual(self.run_cmd("off")[1], {"on": False})
        self.assertFalse(A.is_on())
        self.assertEqual(self.run_cmd("on")[1], {"on": True})
        self.assertTrue(A.is_on())


class TaskChanges(Base):
    def test_a_tasks_life(self):
        t = {"id": 4, "state": "todo", "space": "sp1", "mode": "worktree", "created": 1000, "title": "Secret title",
             "prompt": "secret brief", "agent": "claude", "model": "opus", "effort": "high"}
        snap = A.snapshot([])
        evs = A.changes(snap, [dict(t, ref="T-4")], now_ms=2000)
        self.assertEqual([e for e, _ in evs], ["task.added"])
        steps = [
            (dict(t, state="running", started=5000), "task.started", {"waited_ms": 4000}),
            (dict(t, state="ready", started=5000, ready_at=65000), "task.ready", {"worked_ms": 60000}),
            (dict(t, state="running", started=5000, ready_at=65000), "task.sent_back", {"wait_ms": 35000}),
            (dict(t, state="ready", started=5000, ready_at=200000), "task.ready", {}),
            (dict(t, state="done", started=5000, ready_at=200000, done_at=500000, merged=True), "task.done", {"wait_ms": 300000, "merged": True}),
            (dict(t, state="running", started=5000), "task.reopened", {}),
            (dict(t, state="running", stopped_by="limit", stopped_at=600000), "task.stopped", {"by": "limit"}),
            (dict(t, state="running"), "task.carried_on", {"blocked_ms": 100000}),
        ]
        prev = A.snapshot([dict(t, ref="T-4")])
        for i, (now_t, want, fields) in enumerate(steps):
            at = {1: 100000, 2: 100000}.get(i, 700000)
            got = A.changes(prev, [dict(now_t, ref="T-4")], now_ms=at)
            self.assertEqual([e for e, _ in got], [want], f"step {i}")
            for k, v in fields.items():
                self.assertEqual(got[0][1][k], v, f"step {i} {k}")
            self.assertNotIn("title", got[0][1])
            prev = A.snapshot([dict(now_t, ref="T-4")])
        self.assertEqual([e for e, _ in A.changes(prev, [], now_ms=1)], ["task.removed"])

    def test_a_task_carries_its_archetype_by_name_and_version(self):
        """snakeherdr's ledger: which archetype a task's agent started as, and which version of its words, as ids only."""
        t = {"id": 4, "state": "todo", "space": "sp1", "mode": "worktree", "created": 1000, "agent": "claude"}
        prev = A.snapshot([dict(t, ref="T-4")])
        running = dict(t, state="running", started=5000, archetype="db-worker", archetype_version="1a2b3c4d")
        got = A.changes(prev, [dict(running, ref="T-4")], now_ms=6000)
        self.assertEqual(got[0][0], "task.started")
        self.assertEqual((got[0][1]["archetype"], got[0][1]["archetype_version"]), ("db-worker", "1a2b3c4d"))
        ready = A.changes(A.snapshot([running]), [dict(running, state="ready", ready_at=9000, ref="T-4")], now_ms=9000)
        self.assertEqual(ready[0][1]["archetype"], "db-worker")
        self.assertEqual(A.clean({"archetype": "db-worker", "archetype_version": "1a2b3c4d"}),
                         {"archetype": "db-worker", "archetype_version": "1a2b3c4d"})
        self.assertEqual(A.clean({"archetype": "You review one task's work. Read only."}), {})   # never its words

    def test_a_default_pick_is_named_from_the_agent_it_ran_on(self):
        """5.5: a task with no own agent, model or effort names what its last agent started on, so routing can rank
        Settings' default beside own picks; its own fields win."""
        argv = ["codex", "--no-daemon", "-m", "gpt-5", "-c", 'model_reasoning_effort="low"']
        t = {"id": 4, "state": "ready", "ready_at": 1000, "agents": [{"agent": "claude", "argv": ["claude"]}, {"agent": "codex", "argv": argv}]}
        prev = A.snapshot([t])
        done = A.changes(prev, [dict(t, state="done", done_at=2000, ref="T-4")], now_ms=2000)[0][1]
        self.assertEqual((done["agent"], done["model"], done["effort"]), ("codex", "gpt-5", "low"))
        own = A.changes(prev, [dict(t, state="done", done_at=2000, model="gpt-5-mini", ref="T-4")], now_ms=2000)[0][1]
        self.assertEqual((own["agent"], own["model"], own["effort"]), ("codex", "gpt-5-mini", "low"))

    def test_saved_records_refs_and_needs_you_wait(self):
        before = A.snapshot([{"id": 2, "state": "running"}])
        A.saved(before, {"prefix": "SHOP", "tasks": [{"id": 2, "state": "running", "attention": "Couldn't start: x"}]})
        before = A.snapshot([{"id": 2, "state": "running", "attention": "x"}])
        A.saved(before, {"prefix": "SHOP", "tasks": [{"id": 2, "state": "running"}]})
        got = self.lines()
        self.assertEqual([(e["e"], e["task"]) for e in got], [("task.needs_you", "SHOP-2"), ("task.needs_answered", "SHOP-2")])
        self.assertIsInstance(got[1].get("wait_ms"), int)
        self.assertNotIn("Couldn't", "".join(open(p).read() for p in A.files()))


class TokenCounts(Base):
    """The ledger's tokens in and out, from each agent's own session log, in each harness's recorded shape."""

    def write(self, name, rows):
        p = os.path.join(self.tmp, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows) + "not json\n")
        return p

    def claude(self):
        u = lambda i, cw, cr, o: {"input_tokens": i, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr, "output_tokens": o}
        p = self.write("claude/s1.jsonl", [
            {"type": "user", "message": {"role": "user", "content": "secret brief"}},
            # one reply streamed as two lines with the same id: counted once
            {"type": "assistant", "message": {"id": "msg_1", "role": "assistant", "usage": u(10, 100, 0, 5)}},
            {"type": "assistant", "message": {"id": "msg_1", "role": "assistant", "usage": u(10, 100, 0, 7)}},
            {"type": "assistant", "message": {"id": "msg_2", "role": "assistant", "usage": u(2, 20, 110, 30)}},
        ])
        self.write("claude/s1/subagents/agent-a1.jsonl", [
            {"type": "assistant", "message": {"id": "msg_3", "role": "assistant", "usage": u(1, 0, 50, 3)}}])
        return p

    def codex(self):
        tc = lambda i, o: {"type": "event_msg", "payload": {"type": "token_count", "info": {
            "total_token_usage": {"input_tokens": i, "cached_input_tokens": i // 2, "output_tokens": o, "reasoning_output_tokens": 0, "total_tokens": i + o},
            "last_token_usage": {"input_tokens": 1, "output_tokens": 1}}}}
        return self.write("codex/rollout-2026-12-04T08-59-05-x.jsonl", [
            {"type": "session_meta", "payload": {"id": "x", "source": "cli"}},
            tc(500, 20), {"type": "event_msg", "payload": {"type": "token_count", "info": None}}, tc(1200, 45)])

    def pi(self):
        u = lambda i, o, cr, cw: {"input": i, "output": o, "cacheRead": cr, "cacheWrite": cw, "totalTokens": i + o + cr + cw,
                                  "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 0}}
        return self.write("pi/sessions/--dev-shop-wt--/2026-12-04T09-00-00-000Z_y.jsonl", [
            {"type": "session", "id": "y", "cwd": "/x"},
            {"type": "message", "id": "a", "message": {"role": "user", "content": "secret brief"}},
            {"type": "message", "id": "b", "message": {"role": "assistant", "usage": u(40, 9, 0, 300)}},
            {"type": "message", "id": "c", "message": {"role": "assistant", "usage": u(5, 11, 300, 0)}},
        ])

    def test_each_harness_log(self):
        self.assertEqual(A.tokens_of(self.claude()), {"in": 110 + 132 + 51, "out": 7 + 30 + 3})
        self.assertEqual(A.tokens_of(self.codex()), {"in": 1200, "out": 45})
        self.assertEqual(A.tokens_of(self.pi()), {"in": 340 + 305, "out": 20})
        self.assertIsNone(A.tokens_of(os.path.join(self.tmp, "missing.jsonl")))

    def test_a_done_task_carries_its_tokens(self):
        claude = self.claude()
        resumed = self.write("claude/s2.jsonl", [  # a resumed session repeats msg_2, then adds msg_4
            {"type": "assistant", "message": {"id": "msg_2", "role": "assistant", "usage": {"input_tokens": 2, "cache_creation_input_tokens": 20,
                                                                                         "cache_read_input_tokens": 110, "output_tokens": 30}}},
            {"type": "assistant", "message": {"id": "msg_4", "role": "assistant", "usage": {"input_tokens": 7, "output_tokens": 1}}}])
        self.pi()
        start = calendar.timegm((2026, 12, 4, 9, 0, 0)) * 1000
        agents = [{"agent": "claude", "log": claude, "session": "s1"}, {"agent": "claude", "log": claude, "session": "s1"},
                  {"agent": "claude", "log": resumed}, {"agent": "codex", "log": self.codex()},
                  {"agent": "pi", "at": start - 1000, "ended": start + 5000, "log": claude},  # a pi row is never given another's log
                  {"agent": "pi", "at": start + 10000},  # started after that log: not its own
                  {"agent": "claude"}, {"agent": "codex", "log": 7, "session": 7}, "junk"]
        t = {"id": 4, "state": "ready", "space": "sp1", "agent": "claude", "started": 1, "ready_at": 2, "agents": agents,
             "worktree": "/dev/shop-wt"}
        with mock.patch.dict(os.environ, {"PI_CODING_AGENT_DIR": os.path.join(self.tmp, "pi")}):
            got = A.changes(A.snapshot([t]), [dict(t, state="done", done_at=3, ref="T-4")], now_ms=3)
        self.assertEqual(got[0][0], "task.done")
        self.assertEqual((got[0][1]["tokens_in"], got[0][1]["tokens_out"]), (293 + 7 + 1200 + 645, 40 + 1 + 45 + 20))
        A.record(*got[0][:1], **got[0][1])
        self.assertEqual(self.lines()[0]["tokens_in"], 2145)
        self.assertNotIn("secret", "".join(open(p).read() for p in A.files()))

    def test_no_logs_no_numbers(self):
        t = {"id": 4, "state": "ready", "agents": [{"agent": "claude"}, {"agent": "pi", "at": 1}]}
        got = A.changes(A.snapshot([t]), [dict(t, state="done", ref="T-4")], now_ms=3)
        self.assertNotIn("tokens_in", got[0][1])


class Outcomes(Base):
    """5.3: each task's outcomes from a fixture repo, its history (the record's events) and its agents' session logs."""

    T0 = calendar.timegm((2026, 11, 1, 12, 0, 0))  # seconds

    def git(self, *a, at=None):
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        if at is not None:
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"@{self.T0 + at * 86400} +0000"
        return subprocess.run(["git", "-C", self.repo, *a], env=env, check=True, capture_output=True, text=True).stdout.strip()

    def edit(self, line, text, msg, at, name="a.txt"):
        with open(os.path.join(self.repo, name)) as f:
            rows = f.read().splitlines()
        rows[line - 1] = text
        with open(os.path.join(self.repo, name), "w") as f:
            f.write("\n".join(rows) + "\n")
        self.git("commit", "-qam", msg, at=at)
        return self.git("rev-parse", "HEAD")

    def task(self, n, line, at):
        """Task n's branch changes one line at day `at` and merges into main the same day."""
        start = self.git("rev-parse", "main")
        self.git("checkout", "-qb", f"t{n}", at=at)
        own = self.edit(line, f"task {n}", f"task {n}", at)
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", f"merge t{n}", f"t{n}", at=at)
        return {"id": n, "ref": f"S-{n}", "state": "done", "base": "main", "start": start, "own": own,
                "done_at": (self.T0 + at * 86400) * 1000 + 1}

    def log(self, name, texts):
        p = os.path.join(self.tmp, name)
        with open(p, "w") as f:
            for i, x in enumerate(texts):
                f.write(json.dumps({"type": "user", "uuid": f"u{i}", "message": {"role": "user", "content": x}}) + "\n")
            # an agent quoting the line, and a hook's words that show it: never the person's
            f.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text",
                    "text": '<hc from="person" reaction="👍" to="x"/>'}]}}) + "\n")
            f.write(json.dumps({"type": "attachment", "attachment": {"content": 'a line like <hc from="person" reaction="👎" to="y"/>'}}) + "\n")
        return p

    def setUp(self):
        super().setUp()
        self.fixture()

    def fixture(self):
        self.repo = os.path.join(self.tmp, "shop")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        with open(os.path.join(self.repo, "a.txt"), "w") as f:
            f.write("".join(f"line {i}\n" for i in range(1, 21)))
        self.git("add", ".")
        self.git("commit", "-qm", "start", at=0)
        self.t1 = self.task(1, 3, at=1)   # a follow-up changes its line 3 days later
        self.t2 = self.task(2, 8, at=2)   # its line changes only after 20 days
        self.t3 = self.task(3, 13, at=3)  # reverted
        self.edit(3, "fixed", "fix line 3", at=4)
        self.git("revert", "--no-edit", "-m", "1", self.git("rev-parse", "main~1"), at=5)
        self.edit(8, "much later", "later", at=23)
        self.t4 = self.task(4, 18, at=40)  # merged 2 days before "now": its window is still open
        self.t5 = {"id": 5, "ref": "S-5", "state": "running", "base": "main", "start": self.t4["own"]}  # never merged

    def test_each_outcome(self):
        now = (self.T0 + 42 * 86400) * 1000
        ev = lambda e, ref, **f: {"t": 1, "e": e, "task": ref, **f}
        evs = [ev("task.sent_back", "S-1"), ev("review.done", "S-1", round=1), ev("review.done", "S-1", round=2),
               ev("task.done", "S-1"), ev("task.reopened", "S-3"), ev("review.done", "S-3", round=1),
               ev("task.sent_back", "S-9")]
        self.t1["agents"] = [{"agent": "claude", "log": self.log("c1.jsonl", [
            '<hc from="person" reaction="👍" to="Done: the card"/>', '<hc from="person" reaction="👎" to="Sent"/>',
            'ok\n<hc from="person" reaction-removed="👎" to="Sent"/>', '<hc from="person" reaction="👍🏽" to="Merged"/>'])}]
        self.t3["agents"] = [{"agent": "claude", "log": self.log("c3.jsonl", ['<hc from="person" reaction="👎" to="Ready"/>', "thanks"])}]
        got = {t["ref"]: A.outcomes(t, evs, self.repo, now_ms=now) for t in (self.t1, self.t2, self.t3, self.t4, self.t5)}
        self.assertEqual(got["S-1"], {"sent_back": 1, "review_rounds": 2, "reopened": 0, "follow_up_fix": True,
                                      "reverted": False, "thumbs_up": 2, "thumbs_down": 0})
        self.assertEqual(got["S-2"], {"sent_back": 0, "review_rounds": 0, "reopened": 0, "follow_up_fix": False,
                                      "reverted": False, "thumbs_up": 0, "thumbs_down": 0})
        self.assertEqual(got["S-3"], {"sent_back": 0, "review_rounds": 1, "reopened": 1, "follow_up_fix": False,
                                      "reverted": True, "thumbs_up": 0, "thumbs_down": 1})
        # not yet known: its 14 days aren't over, or it never merged
        self.assertIsNone(got["S-4"]["follow_up_fix"])
        self.assertFalse(got["S-4"]["reverted"])
        self.assertEqual((got["S-5"]["follow_up_fix"], got["S-5"]["reverted"]), (None, None))
        self.assertEqual(A.outcomes(self.t1, evs, None, now_ms=now)["reverted"], None)  # no repo to read


    def test_only_its_own_commits_and_its_squash(self):
        # task 6 merges main mid-work: someone else's commit there, fixed and reverted later, is not its own
        start = self.git("rev-parse", "main")
        self.git("checkout", "-qb", "t6", at=50)
        self.edit(16, "task 6", "task 6", 50)
        self.git("checkout", "-q", "main")
        self.edit(10, "other", "someone else's", 50)
        other = self.edit(6, "other", "someone else's too", 50)
        self.git("checkout", "-q", "t6")
        self.git("merge", "-q", "--no-ff", "-m", "main into t6", "main", at=51)
        t6 = {"ref": "S-6", "base": "main", "start": start, "own": self.git("rev-parse", "HEAD"), "done_at": (self.T0 + 51 * 86400) * 1000 + 1}
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "merge t6", "t6", at=51)
        self.edit(10, "fix other", "fix someone else's", 52)
        self.git("revert", "--no-edit", other, at=53)
        self.git("mv", "a.txt", "c.txt")
        self.git("commit", "-qm", "only a rename", at=54)
        # task 7 is squash-merged, as GitHub's squash does, then its line is fixed and the squash reverted
        start = self.git("rev-parse", "main")
        self.git("checkout", "-qb", "t7", at=60)
        self.edit(17, "task 7", "task 7a", 60, name="c.txt")
        own = self.edit(18, "task 7", "task 7b", 60, name="c.txt")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--squash", "t7", at=60)
        self.git("commit", "-qm", "task 7 (#7)", at=60)
        t7 = {"ref": "S-7", "base": "main", "start": start, "own": own, "done_at": (self.T0 + 60 * 86400) * 1000 + 1}
        self.edit(18, "fixed", "fix task 7", 61, name="c.txt")
        now = (self.T0 + 90 * 86400) * 1000
        got = A.outcomes(t6, [], self.repo, now_ms=now)
        self.assertEqual((got["follow_up_fix"], got["reverted"]), (False, False))
        self.assertEqual(A.outcomes(t7, [], self.repo, now_ms=now)["follow_up_fix"], True)
        self.assertFalse(A.outcomes(t7, [], self.repo, now_ms=now)["reverted"])
        # a revert by hand (the fix collides with git revert), with git's own words naming the squash
        self.edit(17, "line 17", f"Revert task 7\n\nThis reverts commit {self.git('rev-parse', 'main~1')}.", 62, name="c.txt")
        self.assertTrue(A.outcomes(t7, [], self.repo, now_ms=now)["reverted"])

    def test_reactions_in_each_harness_and_taken_in_mid_turn(self):
        line = lambda e, to, on=True: f'<hc from="person" {"reaction" if on else "reaction-removed"}="{e}" to="{to}"/>'
        claude = os.path.join(self.tmp, "c.jsonl")
        with open(claude, "w") as f:
            for o in [
                # typed while the agent worked: taken in mid-turn, then handed back by the stopped turn
                {"type": "attachment", "uuid": "q1", "attachment": {"type": "queued_command", "commandMode": "prompt", "prompt": line("👎", "a")}},
                {"type": "user", "uuid": "u1", "message": {"role": "user", "content": line("👎", "a")}},
                {"type": "attachment", "uuid": "q2", "attachment": {"type": "queued_command", "commandMode": "task-notification", "prompt": line("👎", "b")}},
                {"type": "user", "uuid": "u2", "isCompactSummary": True, "message": {"role": "user", "content": line("👎", "c")}},
                {"type": "user", "uuid": "u3", "message": {"role": "user", "content": [{"type": "text", "text": {"x": 1}}]}},
            ]:
                f.write(json.dumps(o) + "\n")
        codex = os.path.join(self.tmp, "x.jsonl")
        with open(codex, "w") as f:
            for o in [{"type": "event_msg", "payload": {"type": "user_message", "message": line("👍", "d")}},
                      {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": line("👍", "d")}]}}]:
                f.write(json.dumps(o) + "\n")
        start = calendar.timegm((2026, 12, 4, 9, 0, 0)) * 1000
        pi = os.path.join(self.tmp, "pi", "sessions", "--dev-shop-wt--", "2026-12-04T09-00-00-000Z_y.jsonl")
        os.makedirs(os.path.dirname(pi))
        with open(pi, "w") as f:
            f.write(json.dumps({"type": "message", "id": "a", "message": {"role": "user", "content": line("👍", "e")}}) + "\n")
        t = {"ref": "S-8", "worktree": "/dev/shop-wt", "agents": [{"agent": "claude", "log": claude}, {"agent": "codex", "log": codex},
                                                                 {"agent": "pi", "at": start - 1000}, "junk"]}
        with mock.patch.dict(os.environ, {"PI_CODING_AGENT_DIR": os.path.join(self.tmp, "pi")}):
            got = A.outcomes(t, [{"e": "task.sent_back"}, "junk"], None)
        self.assertEqual((got["thumbs_up"], got["thumbs_down"], got["sent_back"]), (2, 1, 0))
        self.assertEqual(A.outcomes("junk", None, None)["sent_back"], 0)  # never raises

class Scores(Base):
    """5.4: `ouroboros-task scores` groups the ledger's done tasks per archetype@hash and per kind × harness × model ×
    effort, each with 5.3's outcomes from Outcomes' fixture repo."""
    T0, git, edit, task, log, fixture = Outcomes.T0, Outcomes.git, Outcomes.edit, Outcomes.task, Outcomes.log, Outcomes.fixture

    def setUp(self):
        super().setUp()
        self.fixture()
        who = lambda arch, ver, agent, model, effort: {"archetype": arch, "archetype_version": ver, "agent": agent, "model": model, "effort": effort}
        a, b = who("worker", "aaa", "claude", "opus", "high"), who("worker", "bbb", "codex", "gpt-5", "medium")
        for t, w in ((self.t1, a), (self.t2, a), (self.t3, b), (self.t4, b)):
            t.update(w)
        self.t1["agents"] = [{"agent": "claude", "log": self.log("c1.jsonl", ['<hc from="person" reaction="👍" to="Done"/>'])}]
        self.store = os.path.join(self.tmp, "store")
        os.makedirs(self.store)
        with open(os.path.join(self.store, "shop.json"), "w") as f:
            # stored as store.py keeps them: an id and the list's prefix, never a ref
            json.dump({"folder": self.repo, "prefix": "S", "tasks": [{k: v for k, v in t.items() if k != "ref"}
                                                                     for t in (self.t1, self.t2, self.t3, self.t4, self.t5)]}, f)
        now = time.time() * 1000
        rec = lambda e, ref, **f: A.record(e, at=now - DAY, task=ref, **f)
        rec("task.sent_back", "S-1")
        rec("task.sent_back", "S-1")  # twice: one task sent back
        for r in (1, 2):
            rec("review.done", "S-1", round=r)
        rec("task.reopened", "S-3")
        rec("review.done", "S-3", round=1)
        for t, n in ((self.t1, 1000), (self.t2, 3000), (self.t3, 500), (self.t4, None)):
            rec("task.done", t["ref"], **{k: t[k] for k in ("archetype", "archetype_version", "agent", "model", "effort")},
                **({"tokens_in": n, "tokens_out": n // 10} if n else {}))
        # a done task since deleted from its list: its history still counts, its repo can't be read
        rec("task.done", "S-9", **a, tokens_in=200, tokens_out=0)
        rec("task.sent_back", "S-9")

    def scores(self, *argv):
        from ouroboros_task import cli
        buf = io.StringIO()
        now = (self.T0 + 42 * 86400)
        with mock.patch("ouroboros_task.store.STORE", self.store), mock.patch.object(sys, "argv", ["ouroboros-task", "scores", "--here", *argv]), \
                mock.patch.object(A, "_now_ms", lambda: now * 1000), redirect_stdout(buf):
            rc = cli.main()
        return rc, buf.getvalue()

    def test_figures_match_the_fixture(self):
        rc, out = self.scores("--json")
        self.assertEqual(rc, 0)
        got = json.loads(out)
        self.assertEqual(got["tasks"], 5)
        aaa = {"tasks": 3, "first_time": 1, "sent_back": 2, "review_rounds": 0.7, "reopened": 0,
               "follow_up_fix": [1, 2], "reverted": [0, 2], "thumbs_up": 1, "thumbs_down": 0, "tokens_per_accepted": 1533}
        bbb = {"tasks": 2, "first_time": 2, "sent_back": 0, "review_rounds": 0.5, "reopened": 1,
               "follow_up_fix": [0, 1], "reverted": [1, 2], "thumbs_up": 0, "thumbs_down": 0, "tokens_per_accepted": 550}
        self.assertEqual(got["by_archetype"], [{"archetype": "worker@aaa", **aaa}, {"archetype": "worker@bbb", **bbb}])
        self.assertEqual(got["by_route"], [{"kind": "worker", "harness": "claude", "model": "opus", "effort": "high", **aaa},
                                           {"kind": "worker", "harness": "codex", "model": "gpt-5", "effort": "medium", **bbb}])
        # ids and numbers only: nothing the record's own rules would refuse
        for v in (v for r in got["rows"] for v in r.values()):
            self.assertTrue(v is None or isinstance(v, (int, float, bool)) or A.WORD.match(v), v)
        rc, text = self.scores()
        self.assertEqual(rc, 0)
        self.assertIn("worker@aaa: 3 tasks, 1 first time", text)
        self.assertIn("claude opus high (worker)", text)


    def test_days_pick_the_tasks_not_their_history(self):
        ev = lambda t, e, ref, **f: {"t": t * DAY, "e": e, "task": ref, **f}
        evs = [ev(1, "task.sent_back", "S-1"), ev(1, "task.reopened", "S-2"), ev(9, "task.done", "S-1", archetype="worker"),
               ev(9, "task.done", "S-2"), ev(2, "task.done", "S-3"), ev(9, "task.done", "S-4"), ev(9, "task.reopened", "S-4")]
        rows = {r["task"]: r for r in A.ledger([None, {"folder": self.repo}], evs, since_ms=5 * DAY, now_ms=10 * DAY)}
        self.assertEqual(sorted(rows), ["S-1", "S-2"])  # S-3 done before the window, S-4 reopened since
        self.assertEqual((rows["S-1"]["sent_back"], rows["S-1"]["kind"], rows["S-2"]["reopened"]), (1, "worker", 1))
        self.assertEqual(A._row({"task": "a b", "sent_back": "x", "reverted": 1, "tokens_in": 5}),
                         {"task": None, "sent_back": 0, "review_rounds": 0, "reopened": 0, "thumbs_up": 0, "thumbs_down": 0,
                          "tokens_in": 5, "tokens_out": None, "follow_up_fix": None, "reverted": None})


class Retention(Base):
    def test_old_days_fold_into_a_months_rollup_and_old_rollups_go(self):
        os.makedirs(self.dir)
        now = time.time() * 1000
        old = now - (A.KEEP_DAYS + 5) * DAY
        day = A.day_of(old)
        with open(os.path.join(self.dir, f"{day}.jsonl"), "w") as f:
            f.write(json.dumps({"t": old, "e": "task.done", "wait_ms": 100}) + "\n")
            f.write(json.dumps({"t": old, "e": "task.done", "wait_ms": 300}) + "\n")
        ancient = os.path.join(self.dir, "rollup-2001-01.json")
        with open(ancient, "w") as f:
            f.write("{}")
        A.record("app.opened", device="desktop")
        self.assertFalse(os.path.exists(os.path.join(self.dir, f"{day}.jsonl")))
        self.assertFalse(os.path.exists(ancient))
        with open(os.path.join(self.dir, f"rollup-{day[:7]}.json")) as f:
            r = json.load(f)
        self.assertEqual(r["counts"], {"task.done": 2})
        self.assertEqual(r["sums"], {"task.done.wait_ms": 400})

    def test_a_day_stops_growing(self):
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, A.day_of(time.time() * 1000) + ".jsonl"), "w") as f:
            f.write("x" * (A.DAY_MAX + 1))
        self.assertFalse(A.record("app.opened", device="phone"))


class DeleteAll(Base):
    def test_leaves_nothing_behind(self):
        A.record("app.opened", device="phone")
        A.saved({}, {"prefix": "T", "tasks": [{"id": 1, "state": "running", "attention": "x"}]})
        self.assertTrue(os.listdir(self.dir))
        rc, out = self.run_cmd("delete")
        self.assertEqual(rc, 0)
        self.assertEqual(out, {"deleted": {"this machine": True}})
        self.assertFalse(os.path.exists(self.dir))
        self.assertEqual(self.run_cmd("raw")[1]["events"], [])

    def test_every_machine_of_theirs(self):
        A.record("app.opened", device="phone")
        args = SimpleNamespace(what="delete", period=None, days=7, here=False, json=True)
        with mock.patch.object(A, "_others", return_value=["mini", "laptop"]), \
                mock.patch.object(A, "_theirs", side_effect=lambda m, argv: {"deleted": {"this machine": True}} if m == "mini" else None) as theirs, \
                redirect_stdout(io.StringIO()) as buf:
            rc = A.cmd_analytics(args)
        self.assertEqual([c.args for c in theirs.call_args_list], [("mini", ["delete"]), ("laptop", ["delete"])])
        self.assertEqual(json.loads(buf.getvalue())["deleted"], {"this machine": True, "mini": True, "laptop": False})
        self.assertEqual(rc, 1)  # one not reached: said, not hidden
        self.assertFalse(os.path.exists(self.dir))


class Reading(Base):
    def test_summary_numbers_and_words(self):
        A.record("app.opened", device="phone")
        A.record("message.sent", how="dictated", chat="sp1")
        A.record("message.sent", how="bubble", chat="sp1")
        A.record("task.done", task="T-1", wait_ms=3 * 3600_000)
        A.record("task.ready", task="T-1", agent="claude", model="opus", effort="high", worked_ms=600000)
        rc, s = self.run_cmd("show")
        self.assertEqual(rc, 0)
        self.assertEqual(s["messages"]["how"], {"dictated": 1, "bubble": 1})
        self.assertEqual(s["waits"]["ready_for_review"]["avg_ms"], 3 * 3600_000)
        self.assertEqual(s["agents"][0]["tasks"], 1)
        self.assertIn("Ready for review 3.0 h on average", s["text"])

    def test_other_machines_events_are_merged_with_their_name(self):
        A.record("app.opened", device="phone")
        theirs = {"events": [{"t": int(time.time() * 1000), "e": "task.done", "task": "X-1"}, {"t": 1, "e": "evil", "text": "x"}]}
        args = SimpleNamespace(what="raw", period="week", days=None, here=False, json=True)
        with mock.patch.object(A, "_others", return_value=["mini"]), mock.patch.object(A, "_theirs", return_value=theirs), \
                redirect_stdout(io.StringIO()) as buf:
            A.cmd_analytics(args)
        evs = json.loads(buf.getvalue())["events"]
        self.assertEqual(sorted(e["e"] for e in evs), ["app.opened", "task.done"])
        self.assertEqual([e.get("machine") for e in evs if e["e"] == "task.done"], ["mini"])


class NoNetwork(Base):
    """The promise, by construction: nothing in personal analytics' code reaches for the network."""

    FILES = ["mods/tasks/bin/ouroboros_task/analytics.py", "core/analytics.js", "service/analytics.ts", "web/plugins/analytics/client.tsx"]
    NET = re.compile(r"\b(import\s+(socket|urllib|http|requests|ssl|ftplib|smtplib)|from\s+(socket|urllib|http|requests)\b|fetch\s*\(|"
                     r"XMLHttpRequest|WebSocket|sendBeacon|node:(net|http|https|dgram|tls)|[\"'](net|http|https|dgram|tls)[\"']|https?://)")

    def test_no_network_in_its_code(self):
        for f in self.FILES:
            with open(os.path.join(ROOT, f)) as fh:
                src = fh.read()
            self.assertIsNone(self.NET.search(src), f"{f} reaches for the network: {self.NET.search(src) and self.NET.search(src).group(0)}")

    def test_its_command_never_opens_a_connection(self):
        def refuse(*a, **k):
            raise AssertionError("personal analytics opened a network connection")
        with mock.patch.object(socket.socket, "connect", refuse), mock.patch.object(socket, "create_connection", refuse), \
                mock.patch.object(socket, "getaddrinfo", refuse):
            A.record("app.opened", device="tablet")
            A.saved({}, {"prefix": "T", "tasks": [{"id": 1, "state": "running"}]})
            for what in ("show", "raw", "export", "delete"):
                self.assertEqual(self.run_cmd(what)[0], 0)

    def test_never_in_what_goes_out(self):
        # feedback reports and GitHub issues are built in these; none of them reads the record
        for f in ("feedback.py", "github.py", "ghnews.py", "news.py", "systemic.py"):
            with open(os.path.join(ROOT, "mods", "tasks", "bin", "ouroboros_task", f)) as fh:
                self.assertNotIn("analytics", fh.read(), f)
        for f in os.listdir(os.path.join(ROOT, "service")):
            if f.endswith(".ts") and not f.endswith(".test.ts") and f not in ("analytics.ts", "main.ts", "voice-data.ts", "next.ts"):
                with open(os.path.join(ROOT, "service", f)) as fh:
                    self.assertNotIn("analytics", fh.read(), f)


class SameRules(unittest.TestCase):
    def test_python_and_javascript_agree(self):
        js = subprocess.run(["node", "--input-type=module", "-e",
                             f"import * as A from {json.dumps(os.path.join(ROOT, 'core', 'analytics.js'))};"
                             "console.log(JSON.stringify({e: Object.keys(A.EVENTS), f: A.FIELDS, c: A.CHOICES, "
                             "x: A.clean({how: 'typed', text: 'hi there', n: 2, how2: 1, device: 'tv'})}))"],
                            capture_output=True, text=True, check=True)
        got = json.loads(js.stdout)
        self.assertEqual(got["e"], list(A.EVENTS))
        self.assertEqual(set(got["f"]), A.FIELDS)
        self.assertEqual({k: set(v) for k, v in got["c"].items()}, A.CHOICES)
        self.assertEqual(got["x"], A.clean({"how": "typed", "text": "hi there", "n": 2, "how2": 1, "device": "tv"}))


if __name__ == "__main__":
    unittest.main()
