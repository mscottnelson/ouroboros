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
        s = mock.patch.object(dreams, "_mode", return_value="apply")
        self.mode = s.start()
        self.addCleanup(s.stop)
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


if __name__ == "__main__":
    unittest.main()
