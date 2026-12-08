"""The paths other AI tools use: HTTP (MCP and REST), function calling schemas, ledger files, the chat bridge.

Run: python3 -m unittest discover -s tests
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
sys.path.insert(0, SCRIPTS)
import observer as ob  # noqa: E402


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def http(method, url, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            raw = r.read()
            return r.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"null")


class HttpServerTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.port = free_port()
        self.proc = subprocess.Popen([sys.executable, os.path.join(SCRIPTS, "observer.py"), "--home", self.home,
                                      "serve", "--http", str(self.port), "--token", "s3cret"],
                                     stderr=subprocess.PIPE)
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)

    def tearDown(self):
        self.proc.terminate()
        self.proc.wait(5)
        self.proc.stderr.close()

    def test_token_is_required(self):
        code, _ = http("POST", "http://127.0.0.1:%d/search" % self.port, {"request": "x"})
        self.assertEqual(code, 401)

    def test_mcp_over_http_with_token_in_path(self):
        base = "http://127.0.0.1:%d/s3cret/mcp" % self.port
        code, r = http("POST", base, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(code, 200)
        self.assertEqual(r["result"]["serverInfo"]["name"], "ai-observer")
        code, _ = http("POST", base, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(code, 202)
        ops = [{"op": "record", "triggers": ["deploy site"], "mistake": "m", "rule": "ask which repo"}]
        code, r = http("POST", base, {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                      "params": {"name": "execute", "arguments": {"ops": ops}}})
        self.assertIn("record L1", r["result"]["content"][0]["text"])

    def test_rest_with_bearer_header(self):
        url = "http://127.0.0.1:%d" % self.port
        http("POST", url + "/execute", {"ops": [{"op": "record", "triggers": ["deploy site"], "mistake": "m",
                                                 "rule": "ask which repo"}]}, token="s3cret")
        code, r = http("POST", url + "/search", {"request": "deploy the site"}, token="s3cret")
        self.assertEqual(code, 200)
        self.assertIn("L1 [ASK]", r["result"])
        code, spec = http("GET", url + "/openapi.json", token="s3cret")
        self.assertIn("/execute", spec["paths"])

    def test_refuses_open_network_without_token(self):
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "observer.py"), "--home", self.home, "serve",
                            "--http", "9", "--host", "0.0.0.0"], capture_output=True, text=True, timeout=10,
                           env=dict(os.environ, OBSERVER_TOKEN=""))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--token", r.stderr)


class FormatTests(unittest.TestCase):
    def test_tool_schemas_for_each_api(self):
        self.assertEqual(ob.tool_schemas("openai")[0]["function"]["name"], "search")
        self.assertIn("input_schema", ob.tool_schemas("anthropic")[1])
        self.assertEqual(len(ob.tool_schemas("gemini")[0]["functionDeclarations"]), 3)
        self.assertEqual(len(ob.tool_schemas("mcp", persona_dir="/x")), 4)

    def test_execute_accepts_ops_sent_as_a_string(self):
        with tempfile.TemporaryDirectory() as home:
            store = ob.Store(home)
            text, err = ob.call_tool(store, "execute", {"ops": json.dumps(
                [{"op": "record", "triggers": ["t"], "mistake": "m", "rule": "r"}])})
            self.assertFalse(err)
            self.assertIn("record L1", text)

    def test_memory_file_ledger_imports_with_xp_and_patterns(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "observer-ledger.md")
            with open(path, "w") as fh:
                fh.write("---\nname: observer-ledger\n---\n- [stated] xp: 85\n"
                         "- [stated] L1 | ask | update mapper; design atlas | changed two repos | ask which repo | s1 r0 | 2026-12-06\n"
                         "- [stated] P1 | pattern | * | writes long prompts, sometimes short ones\n")
            g = ob.empty_graph()
            ok, _ = ob.import_ledger(g, path)
            self.assertTrue(ok)
            self.assertEqual(g["xp"], 85)
            self.assertEqual(g["nodes"]["L1"]["saves"], 1)
            self.assertIn("pattern: writes long prompts", ob.search(g, "update mapper"))
            out = subprocess.run([sys.executable, os.path.join(SCRIPTS, "observer.py"), "state", "--ledger", path],
                                 capture_output=True, text=True).stdout
            self.assertEqual(json.loads(out)["tier"], 2)


class MockModel(BaseHTTPRequestHandler):
    """An OpenAI compatible endpoint: first asks for an execute call, then answers."""
    requests = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        MockModel.requests.append(body)
        if body["messages"][-1]["role"] == "user" and "tools" in body:
            msg = {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {
                "name": "execute", "arguments": json.dumps({"ops": [{"op": "record", "triggers": ["deploy site"],
                                                                     "mistake": "wrong repo", "rule": "ask first"}]})}}]}
        else:
            msg = {"role": "assistant", "content": "Recorded: ask which repo before deploying."}
        data = json.dumps({"choices": [{"message": msg}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class ChatBridgeTests(unittest.TestCase):
    def test_bridge_runs_tools_and_injects_lessons(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), MockModel)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d/v1" % srv.server_address[1]
        MockModel.requests = []
        with tempfile.TemporaryDirectory() as home:
            cmd = [sys.executable, os.path.join(SCRIPTS, "chat.py"), "--base-url", url, "--model", "any",
                   "--home", home]
            personality = os.environ.get("PERSONALITY_DIR") or next((p for p in (os.path.join(HERE, "..", "..", n) for n in ("personality", "Personality", "Claude-Personality")) if os.path.exists(p)), "")
            has_persona = os.path.exists(os.path.join(personality, "scripts", "persona.py"))
            if has_persona:
                cmd += ["--personality", personality, "--persona", "owl"]
            out = subprocess.run(cmd + ["--once", "no, you deployed the wrong repo"], capture_output=True,
                                 text=True, timeout=60).stdout
            self.assertIn("Recorded", out)
            self.assertIn("[observer] record L1", out)
            out2 = subprocess.run(cmd + ["--once", "deploy the site"], capture_output=True, text=True,
                                  timeout=60).stdout
            self.assertIn("Recorded", out2)
        srv.shutdown()
        first_turn = MockModel.requests[0]["messages"]
        self.assertTrue(any(m["role"] == "system" and "may correct you" in m["content"] for m in first_turn))
        last_turn = MockModel.requests[-2]["messages"]
        self.assertFalse(any("may correct you" in m["content"] for m in last_turn if m["role"] == "system"))
        self.assertTrue(any(m["role"] == "system" and "Observer lessons" in m["content"] and "L1" in m["content"]
                            for m in last_turn))
        if has_persona:
            self.assertIn("Speak as Wick", last_turn[0]["content"])


if __name__ == "__main__":
    unittest.main()
