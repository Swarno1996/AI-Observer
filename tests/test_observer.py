"""Run: python3 -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import observer as ob  # noqa: E402

SCRIPT = os.path.join(HERE, "..", "scripts", "observer.py")


def graph_with_lesson():
    g = ob.empty_graph()
    ok, _ = ob.execute(g, [
        {"op": "entity", "name": "Site Repo", "aliases": ["site"], "confusable_with": ["Docs Repo"]},
        {"op": "record", "triggers": ["deploy site"], "about": ["Site Repo"], "mistake": "deployed the docs repo",
         "rule": "ask which repo before deploying", "guard": "ask"},
    ])
    assert ok
    return g


class SearchTests(unittest.TestCase):
    def test_short_prompt_finds_lesson_and_confusable_pair(self):
        out = ob.search(graph_with_lesson(), "deploy the site")
        self.assertIn("L1 [ASK]", out)
        self.assertIn("easily confused: Site Repo / Docs Repo", out)
        self.assertIn("short prompt", out)

    def test_two_hops_through_confusable_entity(self):
        out = ob.search(graph_with_lesson(), "change the docs repo footer")
        self.assertIn("L1", out)
        self.assertIn("near Site Repo", out)

    def test_unrelated_request_returns_nothing(self):
        self.assertEqual(ob.search(graph_with_lesson(), "write a poem about rain"), "")

    def test_budget_cuts_output(self):
        g = ob.empty_graph()
        ob.execute(g, [{"op": "record", "triggers": ["build"], "mistake": "m" * 200, "rule": "r" * 200}
                       for _ in range(20)])
        out = ob.search(g, "build it", budget=150)
        self.assertLessEqual(ob.est_tokens(out), 260)
        self.assertIn("over budget", out)


class ExecuteTests(unittest.TestCase):
    def test_batch_is_all_or_nothing(self):
        g = graph_with_lesson()
        xp = g["xp"]
        ok, errs = ob.execute(g, [{"op": "save", "id": "L1"}, {"op": "amend", "id": "L9", "reason": "x"}])
        self.assertFalse(ok)
        self.assertEqual(g["xp"], xp)
        self.assertEqual(g["nodes"]["L1"]["saves"], 0)

    def test_amend_keeps_history(self):
        g = graph_with_lesson()
        ob.execute(g, {"op": "amend", "id": "L1", "rule": "name the repo, then ask", "reason": "more precise"})
        n = g["nodes"]["L1"]
        self.assertEqual(n["rule"], "name the repo, then ask")
        self.assertEqual(n["versions"][0]["rule"], "ask which repo before deploying")

    def test_relapse_escalates_guard_and_resets_streak(self):
        g = graph_with_lesson()
        ob.execute(g, {"op": "save", "id": "L1"})
        ob.execute(g, {"op": "relapse", "id": "L1", "add_triggers": ["ship site"]})
        n = g["nodes"]["L1"]
        self.assertEqual(n["guard"], "stop")
        self.assertIn("ship site", n["triggers"])
        self.assertEqual(g["streak"], 0)

    def test_supersede_moves_counts_without_double_counting(self):
        g = graph_with_lesson()
        ob.execute(g, [{"op": "save", "id": "L1"}, {"op": "save", "id": "L1"}])
        ob.execute(g, {"op": "supersede", "id": "L1", "reason": "broader", "triggers": ["deploy"],
                       "mistake": "wrong repo deployed", "rule": "ask which repo before any deploy"})
        self.assertEqual(g["nodes"]["L1"]["status"], "SUPERSEDED")
        self.assertEqual(g["nodes"]["L2"]["saves"], 2)
        self.assertEqual(ob.stats(g)["saves"], 2)
        self.assertNotIn("L1 [", ob.search(g, "deploy the site"))

    def test_observed_lesson_confirms_after_two_saves(self):
        g = ob.empty_graph()
        ob.execute(g, {"op": "record", "source": "observed", "triggers": ["npm install"],
                       "mistake": "install failed twice", "rule": "use npm ci"})
        self.assertEqual(g["nodes"]["L1"]["status"], "INFERRED")
        self.assertIn("L1?", ob.search(g, "npm install fails"))
        ob.execute(g, [{"op": "save", "id": "L1"}, {"op": "save", "id": "L1"}])
        self.assertEqual(g["nodes"]["L1"]["status"], "CONFIRMED")

    def test_rejected_lesson_is_never_returned(self):
        g = graph_with_lesson()
        ob.execute(g, {"op": "reject", "id": "L1", "reason": "wrong"})
        self.assertEqual(ob.search(g, "deploy the site").count("L1"), 0)
        ok, errs = ob.execute(g, {"op": "save", "id": "L1"})
        self.assertFalse(ok)


class GrowthTests(unittest.TestCase):
    def test_tier_needs_discipline_not_only_xp(self):
        g = ob.empty_graph()
        ob.execute(g, [{"op": "record", "triggers": ["t%d" % i], "mistake": "m", "rule": "r"} for i in range(20)])
        self.assertGreaterEqual(ob.level(g["xp"]), 3)
        self.assertEqual(ob.tier(g), 1)                      # no save yet
        ok, log = ob.execute(g, {"op": "save", "id": "L1"})
        self.assertEqual(ob.tier(g), 2)
        self.assertIn("TIER UP 1 -> 2", log)

    def test_relapses_can_lower_tier(self):
        g = ob.empty_graph()
        ob.execute(g, [{"op": "record", "triggers": ["t%d" % i], "mistake": "m", "rule": "r"} for i in range(20)])
        ob.execute(g, {"op": "save", "id": "L1"})
        ok, log = ob.execute(g, [{"op": "relapse", "id": "L2"}, {"op": "relapse", "id": "L3"}])
        self.assertEqual(ob.tier(g), 1)
        self.assertIn("TIER DOWN 2 -> 1", log)


class InterfaceTests(unittest.TestCase):
    def test_mcp_server_round_trip(self):
        with tempfile.TemporaryDirectory() as home:
            msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                    {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "execute", "arguments": {
                        "ops": [{"op": "record", "triggers": ["deploy"], "mistake": "m", "rule": "r"}]}}},
                    {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                     "params": {"name": "search", "arguments": {"request": "deploy now"}}}]
            out = subprocess.run([sys.executable, SCRIPT, "--home", home, "serve"],
                                 input="\n".join(json.dumps(m) for m in msgs) + "\n",
                                 capture_output=True, text=True, timeout=30).stdout.splitlines()
            replies = [json.loads(l) for l in out]
            self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4])
            self.assertEqual(len(replies[1]["result"]["tools"]), 3)
            self.assertIn("L1", replies[3]["result"]["content"][0]["text"])
            self.assertTrue(os.path.exists(os.path.join(home, "state.json")))

    def test_export_ids_follow_ai_blueprint_rule(self):
        bp = ob.export(graph_with_lesson())
        for n in bp["nodes"]:
            self.assertEqual(n["id"], ob.bp_id(n["kind"], n["domain"], n["title"]))


if __name__ == "__main__":
    unittest.main()
