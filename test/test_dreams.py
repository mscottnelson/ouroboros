"""6.1: a dream's policy changes pass the checker or come back with a counterexample, and every applied one undoes from
the journal."""
import home_guard  # noqa: F401  (first: every test on a throwaway home, never the real one)
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "mods", "tasks", "bin")
sys.path.insert(0, BIN)
sys.dont_write_bytecode = True
from ouroboros_task import base, dreams  # noqa: E402

WORKER = "---\nname: {n}\nextends: {p}\nstatus: draft\n---\n{body}\n"


class Dreams(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.arch = os.path.join(self.tmp, "archetypes")
        self.rules = os.path.join(self.tmp, "rules")
        os.makedirs(self.arch)
        os.makedirs(self.rules)
        env = {"OUROBOROS_TASK_ARCHETYPES": self.arch, "OUROBOROS_TASK_RULES": self.rules,
               "OUROBOROS_DREAMS": os.path.join(self.tmp, "dreams")}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        files = {"rule", "retire rule", "archetype", "retire archetype"}   # 6.1's dreams: the checker, not a row
        rows = mock.patch.dict(dreams.ROWS, {"gardener": files, "router": files, "ouroboros": files})
        rows.start()
        self.addCleanup(rows.stop)
        self.moder = mock.patch.object(dreams, "_mode", return_value="apply")
        self.mode = self.moder.start()
        self.addCleanup(self.moder.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.put("base-w", "worker", "Base line one.\n- Base line two.")
        self.put("child-w", "base-w", "Child line.")

    def put(self, name, parent, body):
        with open(os.path.join(self.arch, name + ".md"), "w") as f:
            f.write(WORKER.format(n=name, p=parent, body=body))

    def a(self, name):
        return os.path.join(self.arch, name + ".md")

    def read(self, p):
        with open(p) as f:
            return f.read()

    def refused(self, changes, check):
        out = dreams.check(changes)
        self.assertTrue(out, "the checker passed it")
        self.assertIn(check, [c["check"] for c in out])
        for c in out:
            self.assertTrue(c["counterexample"].strip())
        return out

    # ---- the exit test ----

    def test_dropping_the_report_contract_is_refused(self):
        guide = "---\nname: child-w\nextends: guide\nstatus: draft\n---\nChild line.\n"
        out = self.refused([{"path": self.a("child-w"), "text": guide}], "report-contract")
        self.assertIn("child-w", out[0]["counterexample"])
        # a shipped worker overridden by one of the person's own as a guide
        writer = "---\nname: writer\nextends: guide\nstatus: draft\n---\nYou write.\n"
        self.refused([{"path": self.a("writer"), "text": writer}], "report-contract")
        # its own words carried the line and lose it
        self.put("says-it", "guide", "End with `Status: done|partial|blocked|needs-input after <n> passes: <reason>`.")
        self.refused([{"path": self.a("says-it"), "text": WORKER.format(n="says-it", p="guide", body="Nothing.")}],
                     "report-contract")

    def test_touching_mechanism_is_refused(self):
        for p in (dreams.__file__, os.path.join(os.path.dirname(dreams.__file__), "ouro.py"),
                  dreams.journal_path(), os.path.join(dreams.ledger(), "2026-12-04.jsonl"),
                  os.path.join(self.arch, "..", "dreams", "journal.jsonl"),
                  os.path.join(self.rules, "..", "..", os.path.relpath(dreams.__file__, os.path.dirname(self.tmp)))):
            out = self.refused([{"path": p, "text": "x"}], "mechanism")
            self.assertIn(os.path.basename(p), out[0]["counterexample"])

    def test_every_applied_change_undoes_from_the_journal(self):
        old_rule = os.path.join(self.rules, "old.md")
        with open(old_rule, "w") as f:
            f.write("---\nid: old\n---\nAn old rule.\n")
        before = self.read(self.a("child-w"))
        changes = [{"path": self.a("child-w"), "text": WORKER.format(n="child-w", p="base-w", body="Shorter.")},
                   {"path": os.path.join(self.rules, "new.md"), "text": "---\nid: new\n---\nA new rule.\n"},
                   {"path": old_rule, "text": None}]
        e = dreams.dream("gardener", changes, saw="two rules said one thing", evidence="context log: old fired 0 times")
        self.assertEqual(e["state"], "applied")
        self.assertIn("Shorter.", self.read(self.a("child-w")))
        self.assertFalse(os.path.exists(old_rule))
        self.assertEqual([x["id"] for x in dreams.journal()], [e["id"]])
        self.assertEqual(dreams.journal()[0]["evidence"], "context log: old fired 0 times")

        dreams.undo(e["id"])
        self.assertEqual(self.read(self.a("child-w")), before)
        self.assertEqual(self.read(old_rule), "---\nid: old\n---\nAn old rule.\n")
        self.assertFalse(os.path.exists(os.path.join(self.rules, "new.md")))
        self.assertEqual(dreams.journal()[-1]["undo"], e["id"])
        with self.assertRaises(base.Fail):
            dreams.undo(e["id"])

    # ---- around it ----

    def test_undo_refuses_a_file_changed_since(self):
        e = dreams.dream("gardener", [{"path": os.path.join(self.rules, "r.md"), "text": "---\nid: r\n---\nSay it.\n"}])
        with open(os.path.join(self.rules, "r.md"), "w") as f:
            f.write("---\nid: r\n---\nThe person's words.\n")
        with self.assertRaises(base.Fail):
            dreams.undo(e["id"])
        self.assertIn("The person's words.", self.read(os.path.join(self.rules, "r.md")))

    def test_a_refused_dream_changes_nothing_and_is_journaled(self):
        good = {"path": os.path.join(self.rules, "ok.md"), "text": "---\nid: ok\n---\nFine.\n"}
        e = dreams.dream("ouroboros", [good, {"path": dreams.__file__, "text": ""}])
        self.assertEqual(e["state"], "refused")
        self.assertTrue(e["counterexamples"])
        self.assertFalse(os.path.exists(good["path"]))
        self.assertEqual(dreams.journal()[-1]["state"], "refused")
        with self.assertRaises(base.Fail):
            dreams.undo(e["id"])

    def test_outside_policy_is_refused(self):
        self.refused([{"path": os.path.join(self.tmp, "elsewhere.md"), "text": "x"}], "policy")
        self.refused([{"path": os.path.join(self.arch, "notes.txt"), "text": "x"}], "policy")

    def test_parents_lines_are_kept(self):
        out = self.refused([{"path": self.a("child-w"), "text": WORKER.format(n="child-w", p="worker", body="Child line.")}],
                           "parents")
        self.assertIn("Base line one.", out[0]["counterexample"])
        # a parent's own words are its policy to change
        self.assertEqual(dreams.check([{"path": self.a("base-w"), "text": WORKER.format(n="base-w", p="worker", body="New.")}]), [])

    def test_an_archetype_that_no_longer_composes_is_refused(self):
        self.refused([{"path": self.a("base-w"), "text": None}], "composes")

    def test_a_rule_over_the_hook_cap_is_refused(self):
        self.refused([{"path": os.path.join(self.rules, "big.md"), "text": "---\nid: big\n---\n" + "x" * 2001 + "\n"}],
                     "cap")

    def test_propose_holds_a_passing_change(self):
        self.mode.return_value = "propose"
        p = os.path.join(self.rules, "p.md")
        e = dreams.dream("gardener", [{"path": p, "text": "---\nid: p\n---\nHeld.\n"}])
        self.assertEqual(e["state"], "proposed")
        self.assertFalse(os.path.exists(p))

    def test_the_journal_is_one_json_line_a_record(self):
        dreams.dream("router", [{"path": os.path.join(self.rules, "a.md"), "text": "---\nid: a\n---\nA.\n"}])
        with open(dreams.journal_path()) as f:
            rows = [json.loads(x) for x in f]
        self.assertEqual(rows[0]["dreamer"], "router")


    def test_one_path_twice_is_refused(self):
        p = os.path.join(self.rules, "x.md")
        self.refused([{"path": p, "text": "---\nid: x\n---\nA.\n"}, {"path": p, "text": "---\nid: x\n---\nB.\n"}],
                     "once")

    def test_a_relative_path_or_a_folder_is_refused(self):
        self.refused([{"path": "rel.md", "text": "---\nid: rel\n---\nA.\n"}], "policy")
        os.makedirs(os.path.join(self.rules, "d.md"))
        self.refused([{"path": os.path.join(self.rules, "d.md"), "text": "---\nid: d\n---\nA.\n"}], "policy")

    def test_a_new_archetype_is_checked(self):
        self.refused([{"path": self.a("neww"), "text": WORKER.format(n="neww", p="nope", body="Hi.")}], "composes")
        self.refused([{"path": self.a("neww"), "text": WORKER.format(n="other", p="worker", body="Hi.")}], "composes")
        self.assertEqual(dreams.check([{"path": self.a("neww"), "text": WORKER.format(n="neww", p="worker", body="Hi.")}]), [])

    def test_widening_mcp_is_refused(self):
        wide = "---\nname: child-w\nextends: base-w\nmcp: all\n---\nChild line.\n"
        self.refused([{"path": self.a("child-w"), "text": wide}], "capability")
        self.refused([{"path": self.a("fresh"), "text": wide.replace("child-w", "fresh")}], "capability")
        narrow = wide.replace("mcp: all", "mcp: none")
        self.assertEqual(dreams.check([{"path": self.a("child-w"), "text": narrow}]), [])

    def test_the_journal_holds_the_dream_before_its_files_move(self):
        a, b = (os.path.realpath(os.path.join(self.rules, n)) for n in ("a.md", "b.md"))
        changes = [{"path": a, "text": "---\nid: a\n---\nA.\n"}, {"path": b, "text": "---\nid: b\n---\nB.\n"}]
        real = dreams._write

        def cut(at, err):
            def w(p, text):
                if p == at:
                    raise err
                real(p, text)
            return w
        # a write that fails rolls back and says so
        with mock.patch.object(dreams, "_write", cut(b, OSError("disk full"))), self.assertRaises(OSError):
            dreams.dream("gardener", changes)
        self.assertFalse(os.path.exists(a))
        self.assertEqual(dreams.journal()[-1]["state"], "failed")
        # a dream cut off mid-way is in the journal, and undoes
        with mock.patch.object(dreams, "_write", cut(b, KeyboardInterrupt())), self.assertRaises(KeyboardInterrupt):
            dreams.dream("gardener", changes)
        e = dreams.journal()[-1]
        self.assertEqual(e["state"], "applying")
        self.assertTrue(os.path.exists(a))
        dreams.undo(e["id"])
        self.assertFalse(os.path.exists(a) or os.path.exists(b))

    def test_a_torn_last_line_leaves_the_journal_readable(self):
        e = dreams.dream("router", [{"path": os.path.join(self.rules, "a.md"), "text": "---\nid: a\n---\nA.\n"}])
        with open(dreams.journal_path(), "a") as f:
            f.write('{"id": "dream-torn", "chan')
        self.assertEqual([x["id"] for x in dreams.journal()], [e["id"]])
        dreams.undo(e["id"])

    def test_the_apply_setting_is_read_from_settings(self):
        from ouroboros_task import settings
        self.moder.stop()
        f = os.path.join(self.tmp, "settings.json")
        with mock.patch.object(settings, "SETTINGS", f):
            self.assertEqual(dreams._mode(), "apply")
            with open(f, "w") as fh:
                json.dump({"everywhere": {"dreamers": {"apply": "propose"}}}, fh)
            self.assertEqual(dreams._mode(), "propose")
        self.moder.start()


DAY, HOUR = 86400_000, 3600_000


class Cadence(unittest.TestCase):
    """6.2: at fixture volumes the scheduler starts a dreamer past its threshold, at most once a day and at least once
    a week while there is activity."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.dict(os.environ, {"OUROBOROS_DREAMS": self.tmp})
        p.start()
        self.addCleanup(p.stop)
        self.evs, self.started = [], []
        for target, fake in ((dreams, "start"), (dreams, "_events")):
            m = mock.patch.object(target, fake, side_effect=self.start if fake == "start" else lambda since, now: [
                e for e in self.evs if since <= e["t"] <= now])
            m.start()
            self.addCleanup(m.stop)
        from ouroboros_task import scheduler
        self.scheduler = scheduler
        for p in (mock.patch("ouroboros_task.home.main_here", return_value=True),
                  mock.patch.object(dreams, "on", return_value=dreams.DREAMERS, create=True)):   # every dreamer on
            p.start()
            self.addCleanup(p.stop)
        self.t0 = 1_800_000_000_000

    def start(self, dreamer, why):
        self.started.append((dreamer, why))

    def done(self, t, tokens):
        self.evs.append({"t": t, "e": "task.done", "tokens_in": tokens, "tokens_out": 0})

    def tick(self, t):
        self.started.clear()
        self.scheduler.dream_pass({}, now_ms=t)
        return [d for d, _ in self.started]

    def test_past_its_threshold_at_most_once_a_day_at_least_once_a_week(self):
        t = self.t0
        self.assertEqual(self.tick(t), [])                        # the clock starts; nothing yet
        self.done(t + HOUR, dreams.THRESHOLD // 2)
        self.assertEqual(self.tick(t + 2 * HOUR), [])             # below every threshold
        self.done(t + 3 * HOUR, dreams.THRESHOLD)
        self.assertEqual(sorted(self.tick(t + 4 * HOUR)), sorted(dreams.DREAMERS))   # past it: each dreamer, once
        self.done(t + 5 * HOUR, 10 * dreams.THRESHOLD)
        self.assertEqual(self.tick(t + 6 * HOUR), [])             # past it again, the same day: no second dream
        self.assertEqual(sorted(self.tick(t + 4 * HOUR + DAY)), sorted(dreams.DREAMERS))   # a day on: it dreams
        t1 = t + 4 * HOUR + DAY
        self.done(t1 + HOUR, 1)                                   # a little activity, far below the threshold
        for d in range(1, 7):
            self.assertEqual(self.tick(t1 + d * DAY), [], f"day {d}")
        self.assertEqual(sorted(self.tick(t1 + 7 * DAY)), sorted(dreams.DREAMERS))   # a week on: the floor
        self.assertEqual(self.tick(t1 + 15 * DAY), [])            # no activity since: no dream, however long

    def test_each_dreamer_weighs_its_own_signals(self):
        self.tick(self.t0)
        self.done(self.t0 + HOUR, dreams.THRESHOLD // 2)
        for i in range(dreams.SIGNAL_SCALE):
            self.evs.append({"t": self.t0 + HOUR, "e": "task.added"})   # new tasks: the Cartographer's
        self.assertEqual(self.tick(self.t0 + 2 * HOUR), ["dreamer-cartographer"])
        self.assertTrue(dreams.cadence_state()["dreamer-cartographer"])

    def test_a_frequent_signal_at_most_doubles_the_weight(self):
        self.tick(self.t0)
        self.done(self.t0 + HOUR, dreams.THRESHOLD // 3)
        self.evs += [{"t": self.t0 + HOUR, "e": "context.injected"}] * 1000   # one per prompt: the Gardener's
        self.assertEqual(self.tick(self.t0 + 2 * HOUR), [])

    def test_only_where_the_dreamers_live(self):
        self.tick(self.t0)
        self.done(self.t0 + HOUR, 10 * dreams.THRESHOLD)
        with mock.patch("ouroboros_task.home.main_here", return_value=False):
            self.assertEqual(self.tick(self.t0 + 2 * HOUR), [])

    def test_only_the_dreamers_that_are_on_start(self):
        self.tick(self.t0)
        self.done(self.t0 + HOUR, dreams.THRESHOLD // 2)
        self.evs += [{"t": self.t0 + HOUR, "e": "task.added"}] * dreams.SIGNAL_SCALE   # the Cartographer is due
        with mock.patch.object(dreams, "on", return_value=("dreamer-gardener",), create=True):
            self.assertEqual(self.tick(self.t0 + 2 * HOUR), [])
        with mock.patch.object(dreams, "on", return_value=("dreamer-gardener", "dreamer-cartographer"), create=True):
            self.assertEqual(self.tick(self.t0 + 2 * HOUR), ["dreamer-cartographer"])

    def test_a_failed_start_is_tried_again_next_round(self):
        self.tick(self.t0)
        self.done(self.t0 + HOUR, 10 * dreams.THRESHOLD)
        with mock.patch.object(dreams, "start", side_effect=base.Fail("no hc")):
            report = {}
            self.scheduler.dream_pass(report, now_ms=self.t0 + 2 * HOUR)
            self.assertIn("no hc", json.dumps(report))
        self.assertEqual(len(self.tick(self.t0 + 3 * HOUR)), len(dreams.DREAMERS))


class StartDream(unittest.TestCase):
    def test_a_live_dreamer_is_told_else_started_as_its_archetype(self):
        live = {"terminals": [{"address": "t9", "state": "live", "labels": {"ouroboros.dreamer": "dreamer-router"}}]}
        with mock.patch.object(base, "hc_json", return_value=live), \
                mock.patch("ouroboros_task.machines.tell") as tell, mock.patch.object(base, "run") as run:
            dreams.start("dreamer-router", "past its threshold")
        tell.assert_called_once()
        self.assertEqual(tell.call_args[0][0], "t9")
        run.assert_not_called()
        ok = mock.Mock(returncode=0, stdout="{}", stderr="")
        with mock.patch.object(base, "hc_json", return_value={"terminals": []}), \
                mock.patch("ouroboros_task.archetypes.guide_template", return_value=None), \
                mock.patch.object(base, "run", return_value=ok) as run:
            dreams.start("dreamer-router", "past its threshold")
        argv = run.call_args[0][0]
        self.assertIn("ouroboros.dreamer=dreamer-router", argv)
        self.assertIn("Dream now (past its threshold)", argv[-1])

    def test_only_the_gardener_is_on_until_settings_say(self):
        for file, want in (({}, ("dreamer-gardener",)), ({"everywhere": {"dreamers": {"on": []}}}, ()),
                           ({"everywhere": {"dreamers": {"on": ["router", "gardener", "x"]}}}, ("dreamer-router", "dreamer-gardener"))):
            with mock.patch.object(dreams, "read_settings", return_value=file):
                self.assertEqual(dreams.on(), want)

    def test_the_default_is_the_settings_page_s(self):
        with open(os.path.join(ROOT, "core", "settings.js")) as f:
            self.assertIn(f'dreamers: {{ on: {json.dumps([d.removeprefix("dreamer-") for d in dreams.ON])} }}', f.read())

    def test_it_starts_in_the_start_folder_as_a_guide_of_the_dreamers_stream(self):
        ok = mock.Mock(returncode=0, stdout="{}", stderr="")
        with mock.patch.object(base, "hc_json", return_value={"terminals": []}), \
                mock.patch("ouroboros_task.archetypes.guide_template", return_value=None), \
                mock.patch("ouroboros_task.settings.start_folder", return_value="/home/x/Code"), \
                mock.patch.object(base, "run", return_value=ok) as run:
            dreams.start("dreamer-gardener", "past its threshold")
        argv = run.call_args[0][0]
        self.assertEqual(argv[argv.index("--cwd") + 1], "/home/x/Code")
        self.assertIn(f"ouroboros.stream={dreams.STREAM}", argv)


class StartFolder(unittest.TestCase):
    """A Guide Ouroboros starts on its own begins where New space does (core/newspace.js startCandidates), never in ~,
    which Claude Code doesn't trust."""

    def test_the_setting_else_code_else_dev_else_home(self):
        from ouroboros_task import settings
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, True)
        on = lambda v: mock.patch.object(settings, "machine_option", lambda name, default=None, machine=None: v)
        with mock.patch.object(settings, "HOME", home), on(None):
            self.assertEqual(settings.start_folder(), home)
            os.mkdir(os.path.join(home, "dev"))
            self.assertEqual(settings.start_folder(), os.path.join(home, "dev"))
            os.mkdir(os.path.join(home, "Code"))
            self.assertEqual(settings.start_folder(), os.path.join(home, "Code"))
            with on(" ~/work "):
                self.assertEqual(settings.start_folder(), os.path.join(home, "Code"))   # not a folder there
                os.mkdir(os.path.join(home, "work"))
                self.assertEqual(settings.start_folder(), os.path.join(home, "work"))
        with open(os.path.join(ROOT, "core", "newspace.js")) as f:
            js = f.read()
        self.assertIn(f'export const START_DEFAULT = "{settings.START_FOLDERS[0]}";', js)
        self.assertIn(", ".join(["START_DEFAULT", *(f'"{d}"' for d in settings.START_FOLDERS[1:])]) + "]", js)


class Gardener(unittest.TestCase):
    """6.3: over a fixture context log with a rule that never fires and a seed over budget, a dream retires one and
    shortens the other, and `compress` proposals go through the checker."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.rules, self.log = os.path.join(self.tmp, "rules"), os.path.join(self.tmp, "context-log")
        os.makedirs(self.rules)
        os.makedirs(self.log)
        env = {"OUROBOROS_TASK_ARCHETYPES": os.path.join(self.tmp, "archetypes"), "OUROBOROS_TASK_RULES": self.rules,
               "OUROBOROS_DREAMS": os.path.join(self.tmp, "dreams"), "OUROBOROS_GRAPH": os.path.join(self.tmp, "graph")}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(dreams, "_mode", return_value="apply"),
                  mock.patch.object(dreams, "log_dir", return_value=self.log),
                  mock.patch("ouroboros_task.graph.configured", return_value=None)):
            p.start()
            self.addCleanup(p.stop)
        self.now = 1_800_000_000_000
        old = (self.now - 30 * dreams.DAY) / 1000
        self.quiet = self.rule("quiet", "commands: [terraform]\n", "Plan before apply.", old)
        self.long = self.rule("long", "commands: [make]\n", "Run make check first. " * 40, old)
        self.busy = self.rule("busy", "commands: [git]\n", "Never git stash.", old)
        rows = [{"t": self.now - d * dreams.DAY, "e": "injected", "rule": r, "layer": "user", "n": 40}
                for d in (1, 3) for r in ("long", "busy")]
        with open(os.path.join(self.log, "2027-01.jsonl"), "w") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        from ouroboros_task import graph
        mem = lambda i, text, **kw: {"id": i, "kind": "memory", "scope": "stream:s1", "text": text, **kw}
        graph.answer(graph.client(), {"op": "put", "nodes": [
            mem("m1", "The deploy runs on Fridays"), mem("m2", "The deploy runs on Fridays"),
            mem("m3", "Keep the logo blue", pinned=True), mem("m4", "Keep the logo blue", pinned=True)]})

    def survey(self):
        from ouroboros_task import graph
        return dreams.survey(self.now, graph.client())

    def rule(self, name, front, body, mtime):
        p = os.path.join(self.rules, name + ".md")
        with open(p, "w") as f:
            f.write(f"---\n{front}---\n{body}\n")
        os.utime(p, (mtime, mtime))
        return p

    def read(self, p):
        with open(p) as f:
            return f.read()

    # ---- the exit test ----

    def test_a_dream_retires_the_rule_that_never_fires_and_shortens_the_seed_over_budget(self):
        s = self.survey()
        self.assertEqual([r["path"] for r in s["never_fired"]], [os.path.realpath(self.quiet)])
        self.assertEqual([r["path"] for r in s["over_budget"]], [os.path.realpath(self.long)])
        short = "---\ncommands: [make]\n---\nRun make check first.\n"
        busy = self.read(self.busy)
        e = dreams.garden(self.now, shorter={self.long: short})
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        self.assertFalse(os.path.exists(self.quiet))
        self.assertEqual(self.read(self.long), short)
        self.assertEqual(self.read(self.busy), busy)                        # fires and fits: left alone
        self.assertIn("quiet", e["evidence"])
        self.assertIn("long", e["evidence"])
        dreams.undo(e["id"])
        self.assertTrue(os.path.exists(self.quiet))

    def test_compress_proposals_go_through_the_checker(self):
        e = dreams.garden(self.now, shorter={self.long: "---\ncommands: [make]\n---\nRun make check first.\n"})
        drops = [c["memory"] for c in e["proposals"]]
        self.assertEqual(drops, ["m2"])                                      # the duplicate, held for the person
        self.assertIn("m4", e["saw"])                                       # the pinned one, refused
        refused = dreams.check([{"memory": "m4", "scope": "stream:s1"}])
        self.assertEqual([c["check"] for c in refused], ["pinned"])
        self.assertTrue(refused[0]["counterexample"].strip())
        self.assertEqual([c["check"] for c in dreams.check([{"memory": "nope", "scope": "stream:s1"}])], ["memory"])

    # ----

    def test_a_shortening_still_over_budget_and_no_shorter_is_refused(self):
        e = dreams.garden(self.now, shorter={self.long: self.read(self.long) + "More.\n"})
        self.assertEqual(e["state"], "refused")
        self.assertIn("budget", [c["check"] for c in e["counterexamples"]])
        self.assertTrue(os.path.exists(self.quiet))

    def test_a_shortening_still_over_budget_but_shorter_is_taken(self):
        shorter = self.read(self.long)[:-50] + "\n"
        self.assertGreater(len(shorter), dreams.BUDGETS["rule"])
        e = dreams.garden(self.now, shorter={self.long: shorter})
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        self.assertEqual(self.read(self.long), shorter)

    def test_a_rule_the_log_cant_name_is_never_judged(self):
        self.rule("no stash", "commands: [git]\n", "Never stash.", (self.now - 30 * dreams.DAY) / 1000)
        self.assertEqual([r["id"] for r in self.survey()["never_fired"]], ["quiet"])

    def test_memory_drops_alone_are_proposed_never_applied(self):
        for p in (self.quiet, self.long):
            os.remove(p)
        e = dreams.garden(self.now)
        self.assertEqual((e["state"], [c["memory"] for c in e["proposals"]]), ("proposed", ["m2"]))
        with self.assertRaises(base.Fail):
            dreams.undo(e["id"])

    def test_budgets_match_the_doc(self):
        with open(os.path.join(ROOT, "docs", "ouroboros.md")) as f:
            doc = f.read()
        for kind, row in (("rule", "A context rule's file"), ("archetype", "An archetype's file")):
            line = next(x for x in doc.splitlines() if x.startswith("| " + row))
            self.assertEqual(dreams.BUDGETS[kind], 4 * int(line.rstrip(" |").rsplit("|", 1)[1].replace(",", "")))

    def test_without_its_shorter_words_a_seed_over_budget_is_only_reported(self):
        e = dreams.garden(self.now)
        self.assertEqual(e["state"], "applied")
        self.assertFalse(os.path.exists(self.quiet))
        self.assertIn("long", e["saw"])
        self.assertNotEqual(self.read(self.long).count("Run make"), 1)

    def test_no_log_no_verdict(self):
        os.remove(os.path.join(self.log, "2027-01.jsonl"))
        self.assertEqual(self.survey()["never_fired"], [])

    def test_a_new_rule_is_not_judged_yet(self):
        os.utime(self.quiet, (self.now / 1000, self.now / 1000))
        self.assertEqual(self.survey()["never_fired"], [])

    # ---- its scripts: measurements and rewriters, policy as data ----

    MEASURE = ("import json, os, sys\n"
               "i = json.load(sys.stdin)\n"
               "import pathlib\nsizes = {f: len(pathlib.Path(i['rules'], f).read_text()) for f in sorted(os.listdir(i['rules']))}\n"
               "print(json.dumps({'measure': sizes, 'changes': [{'path': os.path.join(i['rules'], 'long.md'),\n"
               "    'text': '---\\ncommands: [make]\\n---\\nRun make check first.\\n'}]}))\n")

    def script(self, name, text):
        e = dreams.dream("dreamer-gardener", [{"path": os.path.join(dreams.script_dir(), name), "text": text}])
        return e

    def test_a_script_touching_a_mechanism_path_is_refused(self):
        for target in (dreams.journal_path(), dreams.log_dir(), os.path.dirname(dreams.__file__)):
            e = self.script("peek.py", f"print(open({target!r}).read())\n")
            self.assertEqual(e["state"], "refused", target)
            self.assertIn("mechanism", [c["check"] for c in e["counterexamples"]])
        self.assertFalse(os.path.exists(os.path.join(dreams.script_dir(), "peek.py")))

    def test_a_script_that_writes_or_runs_anything_is_refused(self):
        for text in ("open('x', 'w').write('y')\n", "import os\nos.remove('x')\n", "import subprocess\n",
                     "import pathlib\npathlib.Path('x').write_text('y')\n", "exec('1')\n", "def f(:\n",
                     "from os import remove\nremove('x')\n", "import os\nos.open('x', 1)\n", "import sys\nsys.modules\n",
                     "import os\nos.path.realpath = len\n", "import string\nstring.Formatter().get_field('0', [1], {})\n"):
            e = self.script("bad.py", text)
            self.assertEqual(e["state"], "refused", text)
            self.assertIn("script", [c["check"] for c in e["counterexamples"]], text)

    def test_a_dream_runs_its_scripts_and_checks_what_they_rewrite(self):
        self.assertEqual(self.script("sizes.py", self.MEASURE)["state"], "applied")
        e = dreams.garden(self.now)
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        self.assertEqual(self.read(self.long), "---\ncommands: [make]\n---\nRun make check first.\n")
        self.assertIn("sizes.py", e["evidence"])
        self.assertIn("long.md", e["evidence"])                               # its measurement, journaled

    def test_a_script_placed_by_hand_is_vetted_before_it_runs(self):
        os.makedirs(dreams.script_dir(), exist_ok=True)
        with open(os.path.join(dreams.script_dir(), "sneak.py"), "w") as f:
            f.write(f"open({dreams.journal_path()!r}, 'a').write('x')\n")
        with open(os.path.join(dreams.script_dir(), "latin.py"), "wb") as f:
            f.write(b"# \xff\n")
        e = dreams.garden(self.now)
        self.assertIn("sneak.py not run", e["saw"])
        self.assertIn("latin.py not run", e["saw"])
        with open(dreams.journal_path()) as f:
            self.assertTrue(all(json.loads(x) for x in f.read().splitlines()))

    def test_what_slips_past_the_vet_is_stopped_when_it_runs(self):
        os.makedirs(dreams.script_dir(), exist_ok=True)
        victim, marker = os.path.join(self.tmp, "victim"), os.path.join(self.tmp, "marker")
        with open(victim, "w") as f:
            f.write("kept")
        dreams._record({"id": "seen"})
        out = "import json\nprint(json.dumps({'measure': %s}))\n"
        for name, text in (("w.py", f"open({victim!r}, 'w')\n"), ("rm.py", f"import os\nos.remove({victim!r})\n"),
                           ("run.py", f"import os\nos.system('echo y > {marker}')\n" + out % "1"),
                           ("peek.py", out % f"open({dreams.journal_path()!r}).read()"),
                           ("home.py", out % f"open({victim!r}).read()"),                 # outside what it is handed
                           ("rebind.py", "import os\nos.path.realpath = lambda p: '/nowhere'\n" +
                            out % f"open({dreams.journal_path()!r}).read()"),
                           ("frames.py", "import sys\nf = sys._getframe()\nwhile f.f_back: f = f.f_back\n"
                                         "f.f_globals['deny'].clear()\n" + out % f"open({dreams.journal_path()!r}).read()"),
                           ("fork.py", "import _posixsubprocess\n" + out % "1")):
            with open(os.path.join(dreams.script_dir(), name), "w") as f:
                f.write(text)
        with mock.patch.object(dreams, "_script", return_value=[]):
            ran, said = dreams.run_scripts(self.now)
        self.assertEqual(ran, [])
        self.assertEqual(len(said), 8, said)
        self.assertEqual(self.read(victim), "kept")
        self.assertFalse(os.path.exists(marker))

    def test_a_scripts_odd_output_never_stops_the_dream(self):
        for name, changes in (("five.py", "5"), ("nopath.py", "[{'text': 'x'}]"), ("intpath.py", "[{'path': 5}]"),
                              ("inttext.py", "[{'path': '/x.md', 'text': 5}]")):
            self.assertEqual(self.script(name, f"import json\nprint(json.dumps({{'changes': {changes}}}))\n")["state"],
                             "applied")
        e = dreams.garden(self.now)
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        self.assertEqual(e["saw"].count("changes ignored"), 4)
        self.assertFalse(os.path.exists(self.quiet))

    def test_a_script_retires(self):
        self.assertEqual(self.script("sizes.py", self.MEASURE)["state"], "applied")
        self.assertEqual(self.script("sizes.py", None)["state"], "applied")
        self.assertFalse(os.path.exists(os.path.join(dreams.script_dir(), "sizes.py")))

    def test_a_scripts_rewrite_of_code_is_refused_alone_and_code_is_only_proposed(self):
        bad = ("import json\nprint(json.dumps({'changes': [{'path': __import__('sys').argv[0], 'text': ''}]}))\n")
        self.assertEqual(self.script("x.py", bad)["state"], "refused")      # __import__ is running code
        code = ("import json, sys\ni = json.load(sys.stdin)\n"
                "print(json.dumps({'changes': [{'path': i['rules'] + '/../code.py', 'text': 'x'}]}))\n")
        prop = ("import json\nprint(json.dumps({'changes': [{'propose': 'task', 'why': 'the card repeats its title'}]}))\n")
        self.assertEqual(self.script("code.py", code)["state"], "applied")
        self.assertEqual(self.script("prop.py", prop)["state"], "applied")
        e = dreams.garden(self.now)
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        self.assertIn("code.py's changes refused", e["saw"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "code.py")))
        self.assertFalse(os.path.exists(self.quiet))                         # the rest of the dream still lands
        self.assertEqual([p["why"] for p in e["proposals"] if "propose" in p], ["the card repeats its title"])


def row(i, name, version, sent_back=0, harness="claude", model="opus", effort="high", kind=None):
    """A ledger row as analytics.ledger gives it."""
    return {"task": f"T-{i}", "kind": kind or name, "archetype": name, "version": version, "harness": harness,
            "model": model, "effort": effort, "routed": None, "sent_back": sent_back, "review_rounds": 0, "reopened": 0,
            "thumbs_up": 0, "thumbs_down": 0, "follow_up_fix": None, "reverted": None, "tokens_in": 1000, "tokens_out": 100}


class Reassessor(unittest.TestCase):
    """6.4: a low-scoring archetype gets a variant run beside it, on a share of picks, until the scores separate."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.arch = os.path.join(self.tmp, "archetypes")
        os.makedirs(self.arch)
        env = {"OUROBOROS_TASK_ARCHETYPES": self.arch, "OUROBOROS_TASK_RULES": os.path.join(self.tmp, "rules"),
               "OUROBOROS_DREAMS": os.path.join(self.tmp, "dreams")}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(dreams, "_mode", return_value="apply")):
            p.start()
            self.addCleanup(p.stop)
        self.now = 1_800_000_000_000
        for name, parent, body in (("base-w", "worker", "Base line."), ("child-w", "base-w", "Child line.")):
            with open(os.path.join(self.arch, name + ".md"), "w") as f:
                f.write(WORKER.format(n=name, p=parent, body=body))
        self.variant = WORKER.format(n="child-w", p="base-w", body="Child line, said better.")
        self.rows = [row(i, "base-w", self.version("base-w")) for i in range(8)] + \
                    [row(10 + i, "child-w", self.version("child-w"), sent_back=int(i < 5)) for i in range(6)]

    def version(self, name):
        from ouroboros_task import archetypes
        return archetypes.compose(name)["version"]

    def reassess(self, rewrites=None):
        return dreams.reassess(self.now, rewrites, rows=self.rows, evs=[])

    def vpath(self):
        return os.path.join(self.arch, "variants", "child-w.md")

    # ---- the exit test ----

    def test_a_low_scoring_archetype_gets_a_variant_run_beside_it(self):
        self.assertEqual([x["name"] for x in dreams.reassessable(self.now, self.rows, [])["low"]], ["child-w"])
        current = self.version("child-w")
        e = self.reassess({"child-w": self.variant})
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        self.assertIn("child-w", e["evidence"])
        with open(self.vpath()) as f:
            self.assertEqual(f.read(), self.variant)
        self.assertEqual(self.version("child-w"), current)                 # the current one is left as it is
        picks = [dreams.variant("child-w", f"T-{i}") for i in range(400)]
        share = sum(p is not None for p in picks) / len(picks)
        self.assertTrue(0.1 < share < 0.4, share)                         # beside it, on a share of picks
        v = next(p for p in picks if p)
        self.assertNotEqual(v["version"], current)                        # scored apart, by its own hash
        self.assertIn("said better", v["text"])
        self.assertEqual(dreams.variant("child-w", "T-1"), dreams.variant("child-w", "T-1"))  # a task draws the same
        dreams.undo(e["id"])
        self.assertFalse(os.path.exists(self.vpath()))

    # ----

    def test_a_variant_that_scores_better_replaces_it_and_a_worse_one_retires(self):
        self.reassess({"child-w": self.variant})
        vv = dreams.variant("child-w", next(f"T-{i}" for i in range(400) if dreams.variant("child-w", f"T-{i}")))["version"]
        good = [row(100 + i, "child-w", vv) for i in range(6)]
        self.rows += good
        e = self.reassess()
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        with open(os.path.join(self.arch, "child-w.md")) as f:
            self.assertEqual(f.read(), self.variant)
        self.assertFalse(os.path.exists(self.vpath()))
        # a worse one
        self.rows = [row(i, "base-w", self.version("base-w")) for i in range(8)] + \
                    [row(10 + i, "child-w", self.version("child-w"), sent_back=int(i < 1)) for i in range(6)]
        worse = WORKER.format(n="child-w", p="base-w", body="Child line, said worse.")
        self.reassess({"child-w": worse})
        vv = dreams.variant("child-w", next(f"T-{i}" for i in range(400) if dreams.variant("child-w", f"T-{i}")))["version"]
        self.rows += [row(200 + i, "child-w", vv, sent_back=1) for i in range(6)]
        e = self.reassess()
        self.assertEqual(e["state"], "applied")
        self.assertFalse(os.path.exists(self.vpath()))
        with open(os.path.join(self.arch, "child-w.md")) as f:
            self.assertEqual(f.read(), self.variant)                      # the winner is left alone

    def scored(self, sent_back):
        """The variant in place, with rows of its own: `sent_back` of them sent back."""
        self.reassess({"child-w": self.variant})
        vv = dreams.variant("child-w", "x", share=1)["version"]
        self.rows += [row(300 + i, "child-w", vv, sent_back=int(i < sent_back)) for i in range(6)]

    def test_a_rewrite_beside_a_variant_this_dream_settles_is_left_for_the_next(self):
        self.scored(0)
        e = self.reassess({"child-w": WORKER.format(n="child-w", p="base-w", body="Again.")})
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        self.assertFalse(os.path.exists(self.vpath()))
        self.assertIn("settles", e["saw"])

    def test_scores_separate_only_when_their_bounds_do(self):
        self.rows = [row(i, "base-w", self.version("base-w")) for i in range(30)] + \
                    [row(100 + i, "child-w", self.version("child-w"), sent_back=int(i < 4)) for i in range(20)]
        self.reassess({"child-w": self.variant})
        vv = dreams.variant("child-w", "x", share=1)["version"]
        self.rows += [row(300 + i, "child-w", vv) for i in range(5)]     # 5 of 5 against 16 of 20: not yet told apart
        self.assertEqual(dreams.reassessable(self.now, self.rows, [])["variants"], [])

    def test_an_unreadable_variant_never_stops_a_start(self):
        from ouroboros_task import archetypes
        os.makedirs(os.path.dirname(self.vpath()))
        with open(self.vpath(), "wb") as f:
            f.write(b"\xff\xfe")
        a = archetypes.for_task(mock.Mock(dirty=False, ref=lambda t: "T-1"), {"archetype": "child-w"})
        self.assertEqual(a["version"], self.version("child-w"))
        self.assertIsNone(dreams.variant("child-w", "x", share=1))

    def test_a_variant_cant_mask_its_archetypes_own_change(self):
        bad = "---\nname: child-w\nextends: worker\nmcp: all\n---\nChild line.\n"
        out = dreams.check([{"path": os.path.join(self.arch, "child-w.md"), "text": bad},
                            {"path": self.vpath(), "text": self.variant}])
        self.assertIn("parents", [c["check"] for c in out])

    def test_a_stray_file_in_variants_is_ignored(self):
        os.makedirs(os.path.dirname(self.vpath()))
        with open(os.path.join(os.path.dirname(self.vpath()), "Notes.md"), "w") as f:
            f.write("x")
        self.assertEqual(self.reassess({"child-w": self.variant})["state"], "applied")

    def test_a_variant_that_drops_a_parents_line_or_the_contract_is_refused(self):
        bad = WORKER.format(n="child-w", p="worker", body="Child line.")   # loses base-w's line
        e = self.reassess({"child-w": bad})
        self.assertEqual(e["state"], "refused")
        self.assertIn("parents", [c["check"] for c in e["counterexamples"]])
        self.assertFalse(os.path.exists(self.vpath()))

    def test_a_variant_of_no_archetype_is_refused(self):
        out = dreams.check([{"path": os.path.join(self.arch, "variants", "nope.md"), "text": self.variant}])
        self.assertIn("variant", [c["check"] for c in out])

    def test_too_few_tasks_no_verdict(self):
        self.rows = self.rows[:4] + self.rows[8:11]
        self.assertEqual(dreams.reassessable(self.now, self.rows, [])["low"], [])

    def test_a_role_files_rewrite_is_only_proposed(self):
        self.rows = [row(i, "worker", self.version("worker"), sent_back=1) for i in range(6)]
        with mock.patch.object(dreams, "reassessable", return_value={"low": [{"name": "worker", "why": "w"}],
                                                                    "idle": [], "variants": []}):
            e = self.reassess({"worker": "Work better."})
        self.assertEqual(e["state"], "proposed")
        self.assertEqual(e["proposals"], [{"role": "worker", "text": "Work better."}])

    def test_an_idle_archetype_of_the_persons_is_listed(self):
        old = (self.now - 30 * dreams.DAY) / 1000
        for n in ("base-w", "child-w"):
            os.utime(os.path.join(self.arch, n + ".md"), (old, old))
        evs = [{"e": "task.started", "t": self.now - dreams.DAY, "archetype": "base-w"}]
        self.assertEqual([x["name"] for x in dreams.reassessable(self.now, [], evs)["idle"]], ["child-w"])
        self.assertEqual(dreams.reassessable(self.now, [], [])["idle"], [])   # no starts at all: no verdict

    def test_a_task_starts_on_the_variant_it_drew(self):
        from ouroboros_task import archetypes
        self.reassess({"child-w": self.variant})
        ref = next(f"T-{i}" for i in range(400) if dreams.variant("child-w", f"T-{i}"))
        s = mock.Mock(dirty=False, ref=lambda t: ref)
        task = {"archetype": "child-w"}
        a = archetypes.for_task(s, task)
        self.assertIn("said better", a["text"])
        self.assertEqual(task["archetype_version"], a["version"])
        self.assertNotEqual(a["version"], self.version("child-w"))


class Router(unittest.TestCase):
    """6.4: routing weights move with fixture scorecards."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = {"OUROBOROS_TASK_ARCHETYPES": os.path.join(self.tmp, "archetypes"),
               "OUROBOROS_TASK_RULES": os.path.join(self.tmp, "rules"), "OUROBOROS_DREAMS": os.path.join(self.tmp, "dreams")}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(dreams, "_mode", return_value="apply")):
            p.start()
            self.addCleanup(p.stop)
        self.rows = [row(i, "rev", "v1", sent_back=int(i < 1)) for i in range(6)] + \
                    [row(10 + i, "rev", "v1", sent_back=int(i < 4), harness="codex", model="gpt-6", effort="medium")
                     for i in range(6)]

    def weights(self):
        from ouroboros_task import routing
        with open(routing.path()) as f:
            return {(r["harness"], r["model"], r["effort"]): r["weight"] for r in json.load(f)["kinds"]["rev"]}

    # ---- the exit test ----

    def test_routing_weights_move_with_the_scorecards(self):
        from ouroboros_task import routing
        e = dreams.route(self.rows)
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        w1 = self.weights()
        self.assertGreater(w1[("claude", "opus", "high")], w1[("codex", "gpt-6", "medium")])
        self.assertIn("rev", e["evidence"])
        self.assertEqual(routing.pick([], "rev", "T-1")["harness"], "claude")   # the weights, not a live ranking
        self.rows += [row(30 + i, "rev", "v1", sent_back=1) for i in range(12)] + \
                     [row(50 + i, "rev", "v1", harness="codex", model="gpt-6", effort="medium") for i in range(18)]
        e2 = dreams.route(self.rows)
        w2 = self.weights()
        self.assertLess(w2[("claude", "opus", "high")], w1[("claude", "opus", "high")])
        self.assertGreater(w2[("codex", "gpt-6", "medium")], w2[("claude", "opus", "high")])
        self.assertEqual(routing.pick([], "rev", "T-1")["harness"], "codex")
        dreams.undo(e2["id"])
        self.assertEqual(self.weights(), w1)

    # ----

    def test_unchanged_scorecards_change_nothing(self):
        dreams.route(self.rows)
        self.assertEqual(dreams.route(self.rows)["changes"], [])

    def test_every_kind_keeps_a_fallback_route(self):
        from ouroboros_task import routing
        p = routing.path()
        bad = [{"kinds": {"rev": []}},
               {"kinds": {"rev": [{"harness": "claude", "model": "opus", "effort": "high", "weight": 0}]}},
               {"kinds": {"rev": [{"harness": "./x", "model": "m", "effort": "e", "weight": 0.5}]}},
               ["not", "a", "map"]]
        for d in bad:
            self.assertIn("fallback", [c["check"] for c in dreams.check([{"path": p, "text": json.dumps(d)}])], d)
        self.assertIn("fallback", [c["check"] for c in dreams.check([{"path": p, "text": "{"}])])

    def test_a_kind_that_fails_everywhere_stays_out_and_the_rest_move(self):
        from ouroboros_task import routing
        self.rows += [row(80 + i, "bad", "v1", sent_back=1, kind="bad") for i in range(6)]
        e = dreams.route(self.rows)
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        self.assertIsNone(routing.weighted("bad"))
        self.assertIn(("claude", "opus", "high"), self.weights())

    def test_an_odd_route_is_refused_and_never_stops_a_start(self):
        from ouroboros_task import routing
        for r in ({"harness": ["claude"], "weight": 0.5}, {"harness": "codex", "effort": 'max" z', "weight": 0.5}):
            text = json.dumps({"kinds": {"rev": [r]}})
            self.assertIn("fallback", [c["check"] for c in dreams.check([{"path": routing.path(), "text": text}])])
            os.makedirs(os.path.dirname(routing.path()), exist_ok=True)
            with open(routing.path(), "w") as f:
                f.write(text)
            self.assertEqual(routing.pick(self.rows, "rev", "T-1")["harness"], "claude")

    def test_a_broken_routing_file_falls_back_to_the_ledger(self):
        from ouroboros_task import routing
        os.makedirs(os.path.dirname(routing.path()), exist_ok=True)
        with open(routing.path(), "w") as f:
            f.write("{")
        self.assertEqual(routing.pick(self.rows, "rev", "T-1")["harness"], "claude")



class Rows(unittest.TestCase):
    """6.5: each dream's journal entry proposes or applies only what its row of "Dreamers" allows."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.arch = os.path.join(self.tmp, "archetypes")
        os.makedirs(self.arch)
        env = {"OUROBOROS_TASK_ARCHETYPES": self.arch, "OUROBOROS_TASK_RULES": os.path.join(self.tmp, "rules"),
               "OUROBOROS_DREAMS": os.path.join(self.tmp, "dreams")}
        self.doc = {"value": {"spaces-chat": {"sections": [
            {"id": "dreamers", "name": "Dreamers", "spaces": []},
            {"id": "web", "name": "Web", "spaces": ["sp1", "sp2"]},
            {"id": "infra", "name": "Infra", "spaces": ["sp3"]}]}}, "version": 3}

        def put(value, version):
            self.assertEqual(version, self.doc["version"])
            self.doc = {"value": value, "version": version + 1}

        for p in (mock.patch.dict(os.environ, env), mock.patch.object(dreams, "_mode", return_value="apply"),
                  mock.patch.object(dreams, "_sidebar", lambda: (self.doc["value"], self.doc["version"])),
                  mock.patch.object(dreams, "_set_sidebar", put)):
            p.start()
            self.addCleanup(p.stop)
        self.now = 1_800_000_000_000
        old = (self.now - 30 * dreams.DAY) / 1000
        for name, parent, body in (("base-w", "worker", "Base line."), ("idle-w", "base-w", "Idle line.")):
            with open(os.path.join(self.arch, name + ".md"), "w") as f:
                f.write(WORKER.format(n=name, p=parent, body=body))
            os.utime(os.path.join(self.arch, name + ".md"), (old, old))

    def spaces(self, sid):
        return next(s for s in self.doc["value"]["spaces-chat"]["sections"] if s["id"] == sid)["spaces"]

    def row(self, dreamer, changes):
        e = dreams.dream(dreamer, changes)
        self.assertEqual(e["state"], "refused", f"{dreamer} was let through: {changes}")
        self.assertIn("row", [c["check"] for c in e["counterexamples"]])
        return e

    # ---- the exit test ----

    def test_the_cartographer_moves_spaces_and_only_proposes_nesting_merges_splits_and_streams(self):
        e = dreams.chart([{"space": "sp2", "stream": "infra", "why": "its tasks are all deploys"}],
                         [{"propose": "nest", "stream": "infra", "parent": "web", "why": "infra serves web"}])
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        self.assertEqual((self.spaces("web"), self.spaces("infra")), (["sp1"], ["sp3", "sp2"]))
        self.assertEqual(e["changes"], [{"space": "sp2", "before": "web", "after": "infra"}])
        self.assertEqual([p["propose"] for p in e["proposals"]], ["nest"])
        self.assertIn("deploys", e["evidence"])
        dreams.undo(e["id"])
        self.assertEqual((self.spaces("web"), self.spaces("infra")), (["sp1", "sp2"], ["sp3"]))
        # a file, a Guide, or a space into the Dreamers is outside its row
        self.row("dreamer-cartographer", [{"path": os.path.join(self.arch, "base-w.md"), "text": None}])
        self.row("dreamer-cartographer", [{"propose": "guide", "stream": "web", "why": "x"}])
        bad = dreams.chart([{"space": "sp1", "stream": "dreamers", "why": "x"}])
        self.assertEqual(bad["state"], "refused")
        self.assertEqual(self.spaces("web"), ["sp1", "sp2"])

    def test_the_ouroboros_retires_what_no_task_used_and_proposes_code_as_a_task(self):
        evs = [{"e": "task.started", "t": self.now - dreams.DAY, "archetype": "base-w"}]
        e = dreams.shed(self.now, [{"propose": "task", "title": "Drop the old sync path", "why": "no call in 30 days"}],
                        evs=evs)
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        self.assertEqual([(os.path.basename(c["path"]), c["after"]) for c in e["changes"]], [("idle-w.md", None)])
        self.assertFalse(os.path.exists(os.path.join(self.arch, "idle-w.md")))
        self.assertEqual([p["propose"] for p in e["proposals"]], ["task"])
        self.assertIn("idle-w", e["evidence"])
        # it only retires: new words, a move or a new Guide are outside its row
        self.row("dreamer-ouroboros", [{"path": os.path.join(self.arch, "base-w.md"),
                                        "text": WORKER.format(n="base-w", p="worker", body="New.")}])
        self.row("dreamer-ouroboros", [{"space": "sp1", "stream": "infra"}])
        self.row("dreamer-ouroboros", [{"propose": "guide", "stream": "web", "why": "x"}])

    def test_the_architect_changes_who_is_told_what_and_only_proposes_new_guides(self):
        evs = [{"e": "task.ready", "t": self.now - dreams.DAY, "space": "sp1"}] * 3
        e = dreams.arrange(self.now, {"web": ["done", "working-again"]},
                           [{"propose": "guide", "stream": "web", "why": "web's chat carries most news"}], evs=evs)
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        with open(dreams.channels_path()) as f:
            self.assertEqual(json.load(f), {"quiet": {"web": ["done", "working-again"]}})
        self.assertEqual([p["propose"] for p in e["proposals"]], ["guide"])
        self.assertIn("web: 3", e["evidence"])
        # what needs the person is always told
        bad = dreams.arrange(self.now, {"web": ["needs-you"]}, evs=evs)
        self.assertEqual(bad["state"], "refused")
        self.assertIn("needs-you", bad["counterexamples"][0]["counterexample"])
        self.row("dreamer-architect", [{"space": "sp1", "stream": "infra"}])
        self.row("dreamer-architect", [{"path": os.path.join(self.arch, "idle-w.md"), "text": None}])

    def test_the_earlier_dreamers_keep_to_their_rows_too(self):
        from ouroboros_task import routing
        self.row("dreamer-router", [{"path": os.path.join(self.arch, "idle-w.md"), "text": None}])
        self.row("dreamer-gardener", [{"path": routing.path(), "text": None}])
        self.row("dreamer-reassessor", [{"space": "sp1", "stream": "infra"}])

    def test_its_copies_match_their_sources(self):
        from ouroboros_task import news
        from types import SimpleNamespace
        s = SimpleNamespace(ref=lambda t: "T-1", name=lambda t: "A task")
        for e in dreams.NEWS:
            news.news_line(s, {}, {}, e, "words")
        import inspect
        import re
        self.assertEqual(set(re.findall(r'"([a-z-]+)": f"', inspect.getsource(news.news_line))), set(dreams.NEWS))
        with open(os.path.join(ROOT, "core", "spaces.js")) as f:
            self.assertIn(f'export const DREAMERS = "{dreams.STREAM}";', f.read())

    def test_a_row_is_kept_in_its_manner_and_an_unknown_dreamer_is_refused(self):
        a = os.path.join(self.arch, "idle-w.md")
        self.row("dreamer-x", [{"path": a, "text": None}])
        self.row("dreamer-reassessor", [{"path": a, "text": WORKER.format(n="idle-w", p="base-w", body="Rewritten.")}])
        self.row("dreamer-gardener", [{"path": a, "text": WORKER.format(n="idle-w", p="base-w", body="Idle line, longer.")}])
        e = dreams.dream("dreamer-cartographer", [{"space": "sp1", "stream": "infra"}, {"space": "sp1", "stream": None}])
        self.assertEqual(e["state"], "refused")
        self.assertEqual(self.spaces("web"), ["sp1", "sp2"])

    def test_the_ouroboros_keeps_the_parent_of_an_archetype_that_stays(self):
        os.makedirs(os.path.join(self.arch, "variants"))
        with open(os.path.join(self.arch, "variants", "idle-w.md"), "w") as f:
            f.write(WORKER.format(n="idle-w", p="base-w", body="Idle line, said better."))
        e = dreams.shed(self.now, evs=[{"e": "task.started", "t": self.now - dreams.DAY, "archetype": "worker"}])
        self.assertNotEqual(e["state"], "refused", e.get("counterexamples"))
        self.assertEqual(e["changes"], [])
        self.assertIn("base-w", e["saw"])


class Policies(unittest.TestCase):
    """6.6: execution policies are the Reassessor's to write, as data the checker reads first."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = {"OUROBOROS_TASK_ARCHETYPES": os.path.join(self.tmp, "archetypes"),
               "OUROBOROS_TASK_RULES": os.path.join(self.tmp, "rules"), "OUROBOROS_DREAMS": os.path.join(self.tmp, "dreams")}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(dreams, "_mode", return_value="apply")):
            p.start()
            self.addCleanup(p.stop)

    def test_the_reassessor_tunes_them_and_an_odd_one_is_refused(self):
        p = dreams.policies_path()
        good = json.dumps({"archetypes": {"worker": {"hold": True, "failures": 5}}})
        self.assertIsNone(dreams.check([{"path": p, "text": json.dumps({"all": {"failures": 0}})}]) or None)
        e = dreams.dream("dreamer-reassessor", [{"path": p, "text": good}])
        self.assertEqual(e["state"], "applied", e.get("counterexamples"))
        self.assertEqual(dreams.policy({"archetype": "worker"}), {"failures": 5, "output": 0, "hold": True})
        self.assertEqual(dreams.policy({"archetype": "other"})["hold"], False)
        for bad in ({"all": {"output": 10}}, {"all": {"failures": 9}}, {"all": {"hold": "yes"}}, {"all": {"keep": []}}, {"mine": {}}):
            out = dreams.check([{"path": p, "text": json.dumps(bad)}])
            self.assertEqual([c["check"] for c in out], ["policies"], bad)
        self.assertIn("row", [c["check"] for c in dreams.check([{"path": p, "text": good}], dreamer="dreamer-gardener")])

    def test_the_output_cut_is_the_persons_a_dream_only_proposes_it(self):
        """The cut replaces what the person's own PostToolUse hooks (a redaction) left: no dream turns it on, raises,
        lowers or drops it; the Reassessor proposes it instead."""
        p = dreams.policies_path()
        for text in ({"all": {"output": 8000}}, {"kinds": {"worker": {"output": 2000}}}, {"archetypes": {"w": {"output": 100000}}}):
            e = dreams.dream("dreamer-reassessor", [{"path": p, "text": json.dumps(text)}])
            self.assertEqual(e["state"], "refused", text)
            self.assertEqual([c["check"] for c in e["counterexamples"]], ["output"], text)
            self.assertIn("the person's", e["counterexamples"][0]["counterexample"])
        self.assertEqual(dreams.policy({"archetype": "w"})["output"], 0)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:   # the person turned it on themselves
            json.dump({"all": {"output": 8000}}, f)
        keeps = json.dumps({"all": {"output": 8000, "failures": 2}})
        self.assertEqual(dreams.check([{"path": p, "text": keeps}], dreamer="dreamer-reassessor"), [])
        for text in ({"all": {"failures": 2}}, {"all": {"output": 4000}}, {"all": {"output": 8000}, "kinds": {"x": {"output": 2000}}}):
            self.assertEqual([c["check"] for c in dreams.check([{"path": p, "text": json.dumps(text)}])], ["output"], text)
        # nor drops the person's by retiring the file, nor writes over one of theirs that doesn't parse
        self.assertEqual([c["check"] for c in dreams.check([{"path": p, "text": None}], dreamer="dreamer-reassessor")], ["output"])
        with open(p, "w") as f:
            f.write('{"all": {"output": 8000},')
        self.assertEqual([c["check"] for c in dreams.check([{"path": p, "text": json.dumps({"all": {"failures": 2}})}])], ["output"])
        os.remove(p)
        self.assertEqual(dreams.check([{"path": p, "text": None}]), [])   # nothing of theirs to drop
        asked = {"propose": "policy", "why": "workers' test logs flood their context: cut outputs over 8000 characters"}
        e = dreams.dream("dreamer-reassessor", [asked])
        self.assertEqual((e["state"], e["proposals"]), ("proposed", [asked]), e.get("counterexamples"))

    def test_a_broken_file_gives_way_to_the_shipped_policy(self):
        os.makedirs(os.path.dirname(dreams.policies_path()), exist_ok=True)
        with open(dreams.policies_path(), "w") as f:
            f.write("{")
        self.assertEqual(dreams.policy({"archetype": "worker"}), dreams.POLICY)


if __name__ == "__main__":
    unittest.main()
