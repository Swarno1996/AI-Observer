#!/usr/bin/env python3
"""Chat with any OpenAI compatible model, with AI Observer and, if you have it, a Personality persona.

  python3 chat.py --model llama3.1                                   # Ollama on this computer
  python3 chat.py --base-url http://localhost:1234/v1 --model qwen2.5   # LM Studio
  OPENAI_API_KEY=... python3 chat.py --base-url https://api.openai.com/v1 --model gpt-4.1
  python3 chat.py --model llama3.1 --personality ~/skills/personality  # with the persona

Every turn: the request is searched first and the lessons that apply go in front of it; the model
can call search, execute and state as tools (or, with --no-tools, you record lessons yourself with
the commands below). When the level or tier changes, the persona prompt is rebuilt, so it grows.

Commands in the chat
  /lesson triggers; more | mistake | rule [| guard]   record a lesson from the user
  /save L1   /relapse L1   /amend L1 | new rule | reason
  /search text   /state   /card [file.svg]   /quit

Standard library only. Python 3.8 or newer.
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import observer as ob  # noqa: E402

MAX_TOOL_ROUNDS = 6


def post(base_url, payload, key, timeout):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode("utf-8"),
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as exc:
        raise SystemExit("model API error %s: %s" % (exc.code, exc.read().decode("utf-8", "replace")[:400]))
    except urllib.error.URLError as exc:
        raise SystemExit("cannot reach %s: %s" % (base_url, exc.reason))


class Session:
    def __init__(self, a):
        self.a = a
        self.store = ob.Store(a.home)
        if not self.store.exists():
            self.store.g = ob.empty_graph()
            self.store.save()
        self.pdir = os.path.abspath(os.path.expanduser(a.personality)) if a.personality else None
        self.tools = None if a.no_tools else ob.tool_schemas("openai")
        self.history = []
        self.system = self.build_system()

    def persona(self, cmd, *extra):
        if not self.pdir:
            return ""
        args = [sys.executable, os.path.join(self.pdir, "scripts", "persona.py"), cmd,
                "--state", os.path.join(self.store.home, "state.json")] + list(extra)
        if self.a.persona:
            args += ["--persona", self.a.persona]
        r = subprocess.run(args, capture_output=True, text=True, timeout=60)
        return r.stdout.strip()

    def build_system(self):
        parts = [self.a.system, ob.PROTOCOL_PROMPT_NO_TOOLS if self.a.no_tools else ob.PROTOCOL_PROMPT]
        persona = self.persona("prompt")
        if persona:
            parts.append(persona)
        return "\n\n".join(p for p in parts if p)

    def changed(self, before):
        after = ob.state(self.store.load())
        notes = []
        if after["level"] != before["level"] or after["tier"] != before["tier"]:
            notes.append("[observer] level %d, tier %d" % (after["level"], after["tier"]))
            self.system = self.build_system()          # the persona grows with the record
        return notes

    def turn(self, text):
        before = ob.state(self.store.load())
        lessons = ob.search(self.store.load(), text, self.a.budget)
        msgs = [{"role": "system", "content": self.system}] + self.history[-2 * self.a.keep:]
        if lessons:
            msgs.append({"role": "system", "content": "Observer lessons for this request:\n" + lessons})
        sig = ob.correction_signals(text)
        if sig:                                        # a sign, not proof: the model checks before it records
            msgs.append({"role": "system", "content": ob.SIGNAL_NOTE % ", ".join(sig)})
        msgs.append({"role": "user", "content": text})
        notes, reply = [], None
        for _ in range(MAX_TOOL_ROUNDS):
            payload = {"model": self.a.model, "messages": msgs}
            if self.tools:
                payload["tools"] = self.tools
            msg = post(self.a.base_url, payload, self.a.key, self.a.timeout)["choices"][0]["message"]
            calls = msg.get("tool_calls") or []
            if not calls:
                reply = msg.get("content") or ""
                break
            msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
            for c in calls:
                fn = c.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except ValueError:
                    args = {}
                out, is_err = ob.call_tool(self.store, fn.get("name"), args)
                if fn.get("name") == "execute":
                    notes.append("[observer] " + out.replace("\n", "; "))
                msgs.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": out})
        if reply is None:
            reply = "(stopped after %d tool rounds)" % MAX_TOOL_ROUNDS
        self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
        return reply, notes + self.changed(before)

    def command(self, line):
        cmd, _, rest = line.partition(" ")
        parts = [p.strip() for p in rest.split("|")]
        before = ob.state(self.store.load())
        if cmd == "/lesson" and len(parts) >= 3:
            op = {"op": "record", "triggers": [t.strip() for t in parts[0].split(";") if t.strip()],
                  "mistake": parts[1], "rule": parts[2], "guard": parts[3] if len(parts) > 3 and parts[3] else "ask",
                  "asked": True}
            out = ob.call_tool(self.store, "execute", {"ops": [op]})[0]
        elif cmd in ("/save", "/relapse") and rest.strip():
            out = ob.call_tool(self.store, "execute", {"ops": [{"op": cmd[1:], "id": rest.strip()}]})[0]
        elif cmd == "/amend" and len(parts) >= 3:
            out = ob.call_tool(self.store, "execute", {"ops": [{"op": "amend", "id": parts[0], "rule": parts[1],
                                                                "reason": parts[2]}]})[0]
        elif cmd == "/search":
            out = ob.call_tool(self.store, "search", {"request": rest})[0]
        elif cmd == "/state":
            out = json.dumps(ob.state(self.store.load()), indent=1)
        elif cmd == "/card":
            out = self.persona("card", "--out", rest.strip() or "card.svg") or "no personality folder given"
        else:
            out = __doc__.split("Commands in the chat")[1].split("Standard library")[0].strip()
        return "\n".join([out] + self.changed(before))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", default=os.environ.get("OBSERVER_BASE_URL", "http://localhost:11434/v1"),
                    help="OpenAI compatible endpoint (default: Ollama on this computer)")
    ap.add_argument("--model", required=True)
    ap.add_argument("--api-key-env", default="OPENAI_API_KEY", help="environment variable holding the key, if any")
    ap.add_argument("--home", default=os.environ.get("OBSERVER_HOME", "~/.observer"))
    ap.add_argument("--personality", default=os.environ.get("PERSONALITY_DIR"), help="folder of the Personality skill")
    ap.add_argument("--persona", help="persona id, else the active one")
    ap.add_argument("--system", default="You are a helpful assistant.", help="base system prompt")
    ap.add_argument("--no-tools", action="store_true", help="for models without tool calling")
    ap.add_argument("--budget", type=int, default=300, help="token budget for lessons per request")
    ap.add_argument("--keep", type=int, default=10, help="turns of history to send")
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--once", help="send one message, print the answer, exit")
    a = ap.parse_args()
    a.key = os.environ.get(a.api_key_env, "")
    s = Session(a)

    def handle(text):
        if text.startswith("/"):
            return s.command(text)
        reply, notes = s.turn(text)
        return "\n".join([reply] + notes)

    if a.once:
        print(handle(a.once))
        return
    print("AI Observer chat with %s at %s. /help for commands, /quit to leave." % (a.model, a.base_url))
    while True:
        try:
            text = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text in ("/quit", "/exit"):
            break
        print(handle(text))


if __name__ == "__main__":
    main()
