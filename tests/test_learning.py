"""Noticing mistakes, asking before writing, and keeping the record small.

Run: python3 -m unittest discover -s tests
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "scripts", "observer.py")
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import observer as ob  # noqa: E402


def record(triggers, rule="r", asked=False, **kw):
    op = {"op": "record", "triggers": triggers, "mistake": "m", "rule": rule}
    if asked:
        op["asked"] = True
    op.update(kw)
    return op


class DetectorTests(unittest.TestCase):
    def test_corrections_are_flagged(self):
        for text in ("Why did you complete ignore the previous build?", "no, the other repo",
                     "that's wrong", "I said only the mapper", "please revert that", "you changed the readme again"):
            self.assertTrue(ob.correction_signals(text), text)

    def test_plain_requests_are_not_flagged(self):
        for text in ("Lets look at a few things that have been built.", "push the two repos",
                     "make the personality skill useful for Ollama", "know your options"):
            self.assertEqual(ob.correction_signals(text), [], text)

    def test_hook_prints_the_check_even_without_lessons(self):
        with tempfile.TemporaryDirectory() as home:
            subprocess.run([sys.executable, SCRIPT, "--home", home, "init"], capture_output=True)
            out = subprocess.run([sys.executable, SCRIPT, "--home", home, "hook"], input=json.dumps(
                {"prompt": "why did you change the readme"}), capture_output=True, text=True).stdout
            self.assertIn("may correct you", out)
            self.assertIn("A sign, not proof", out)
            quiet = subprocess.run([sys.executable, SCRIPT, "--home", home, "hook"], input=json.dumps(
                {"prompt": "draw a chart of sales"}), capture_output=True, text=True).stdout
            self.assertEqual(quiet, "")


class AutonomyTests(unittest.TestCase):
    def test_starts_by_asking_and_shows_it_in_search(self):
        g = ob.empty_graph()
        ob.execute(g, record(["deploy"], asked=True))
        self.assertEqual(ob.autonomy(g), "ask")
        self.assertIn("autonomy ask", ob.search(g, "deploy it"))

    def test_judgement_counts_accepted_and_declined_proposals(self):
        g = ob.empty_graph()
        ob.execute(g, [record(["a"], asked=True), record(["b"], asked=True), record(["c"]),
                       {"op": "decline", "text": "L? | ask | c | m | r", "reason": "I was right"}])
        st = ob.stats(g)
        self.assertEqual((st["proposals"], st["accepted"]), (3, 2))
        self.assertEqual(st["judgement"], 0.67)

    def test_asking_reduces_once_tier_and_judgement_are_earned(self):
        g = ob.empty_graph()
        ob.execute(g, [record(["t%d" % i], asked=True) for i in range(70)])      # level 6, judgement 1.0
        ob.execute(g, [{"op": "save", "id": "L%d" % i} for i in range(1, 6)])   # 5 saves: tier 3
        self.assertEqual(ob.tier(g), 3)
        self.assertEqual(ob.autonomy(g), "ask-new")
        ob.execute(g, [{"op": "decline", "text": "x"} for _ in range(20)])     # judgement falls below 0.8
        self.assertEqual(ob.autonomy(g), "ask")

    def test_user_can_pin_always_ask(self):
        g = ob.empty_graph()
        ob.execute(g, [record(["t%d" % i], asked=True) for i in range(70)])
        ob.execute(g, [{"op": "save", "id": "L%d" % i} for i in range(1, 6)])
        ok, log = ob.execute(g, {"op": "autonomy", "mode": "ask"})
        self.assertTrue(ok)
        self.assertEqual(ob.autonomy(g), "ask")
        ok, errs = ob.execute(g, {"op": "autonomy", "mode": "always"})
        self.assertFalse(ok)


class CompactTests(unittest.TestCase):
    def test_merge_keeps_both_rules_and_counts(self):
        g = ob.empty_graph()
        ob.execute(g, [record(["deploy"], rule="ask which repo"),
                       record(["deploy", "ship site"], rule="run the checks first")])
        ob.execute(g, {"op": "save", "id": "L1"})
        plan = ob.compact_plan(g)
        self.assertEqual(plan, [("merge", "L1", "L2")])
        ob.apply_compact(g, plan)
        self.assertEqual(g["nodes"]["L1"]["status"], "SUPERSEDED")
        self.assertIn("ask which repo", g["nodes"]["L2"]["rule"])
        self.assertEqual(ob.stats(g)["saves"], 1)

    def test_retires_only_idle_lessons_over_the_cap(self):
        g = ob.empty_graph()
        ob.execute(g, [record(["t%d" % i]) for i in range(5)])
        ob.execute(g, {"op": "save", "id": "L1"})
        plan = ob.compact_plan(g, cap=3)
        self.assertEqual([p[1] for p in plan], ["L2", "L3"])
        ob.apply_compact(g, plan)
        self.assertEqual(ob.search(g, "t2 now"), "")


class LedgerTests(unittest.TestCase):
    def test_memory_ledger_carries_proposals_and_pin(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "observer-ledger.md")
            with open(path, "w") as fh:
                fh.write("- [stated] xp: 24\n- [stated] proposals: a3 d1\n- [stated] autonomy: ask\n"
                         "- [stated] L1 | ask | mapper | m | r | s0 r0 | 2026-12-06\n")
            g = ob.empty_graph()
            self.assertTrue(ob.import_ledger(g, path)[0])
            st = ob.stats(g)
            self.assertEqual((st["accepted"], st["proposals"]), (3, 4))
            self.assertEqual(g["autonomy"], "ask")


if __name__ == "__main__":
    unittest.main()
