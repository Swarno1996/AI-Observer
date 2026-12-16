#!/usr/bin/env python3
"""AI Observer: a small graph of mistakes, fixes and user patterns that an AI searches
before acting and updates after, instead of rereading memory. Works with Claude, GPT,
Ollama, LM Studio, Gemini and any agent that speaks MCP, HTTP or function calling.

Two entry points, like Cloudflare's Code Mode MCP server (search, execute):

  search   "<request>"     the scoped subgraph this request needs, inside a token budget
  execute  '<json ops>'    record, amend, supersede, save, relapse, confirm, reject,
                           entity, pattern; validated as a batch, applied together

Serving the same two calls to other tools
  serve                     MCP over stdio (Claude Code, Claude Desktop, Cursor, LM Studio, Codex, Gemini CLI)
  serve --http 8765         MCP at /mcp plus REST at /search /execute /state /persona and /openapi.json
                            (remote clients such as ChatGPT developer mode or a Custom GPT action)
  tools --format openai     tool definitions for function calling (openai, anthropic, gemini, mcp)
  prompt [--target ...]     the protocol as a system prompt for any model (tools, no-tools, agents)
  scripts/chat.py           a chat loop for any OpenAI compatible API (OpenAI, Ollama, LM Studio)

Helpers
  init                      create the store
  state [--ledger f]        level, tier, stats (also written to state.json after every execute)
  report                    report.md for people: stats, hotspots, open items, history
  show <id>                 one node with its version history
  hook                      Claude Code UserPromptSubmit hook (prompt JSON on stdin)
  export --out f.json       the whole graph as an ai-blueprint for Atlas Mapper (map, validate, merge)
  import-ledger ledger.md   bring in a ledger file (0.1 format or the memory file format)
  ledger [--out f.md]       write the graph as memory file lines (the way back from import-ledger)

Sharing (nothing is written until --write)
  share --for others --ids L2,L5 --name N [--general f.json] [--names "Acme,Jo"] [--write f]
                            chosen lessons, in general words, with project names taken out
  share --for me --name N --write f     everything, for your own next account
  import f [--as-mine] [--write]        take lessons in: known ones are skipped, close ones are asked about
  review [N mine|theirs|both]           decide what two ledgers say differently, once
  packs | forget NAME                   what was imported, and take all of it out again
  compact [--write]         merge lessons whose triggers sit inside another's, retire idle ones over the cap

Store: --home, else $OBSERVER_HOME, else ~/.observer   (graph.json, state.json)
Standard library only. Python 3.8 or newer.
"""
import argparse
import datetime
import hashlib
import json
import math
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledgerpack as lp  # noqa: E402

VERSION = "2.4.0"
TYPE = "ai-observer"
GUARDS = ["note", "check", "ask", "stop"]
ACTIVE = ("CONFIRMED", "INFERRED")
REWARD = {"record_confirmed": 10, "record_inferred": 4, "confirm": 6, "save": 5, "amend": 3, "supersede": 3,
          "pattern": 4, "relapse": 0, "reject": 0}
# tier gates: (tier, min level, min discipline, min saves)
TIERS = [(5, 15, 0.90, 40), (4, 10, 0.80, 15), (3, 6, 0.70, 5), (2, 3, 0.50, 1), (1, 1, 0.0, 0)]
SHORT_PROMPT_WORDS = 20
CAP_LESSONS = 150                                   # active lessons before compact retires idle ones
AUTONOMY = ("auto", "ask", "ask-new", "report")
# signs that a message may be correcting the model: a sign, not proof (the user can be wrong too)
SIGNALS = [(r"^\W*no\b", "no"), (r"\bwrong\b", "wrong"), (r"\bagain\b", "again"), (r"\bi said\b", "I said"),
           (r"\bwhy did you\b", "why did you"), (r"\bnot what i (asked|wanted|meant|said)\b", "not what I asked"),
           (r"\b(undo|revert|roll ?back)\b", "undo"), (r"\bthat'?s not (right|it|correct|true)\b", "that's not right"),
           (r"\byou (changed|broke|deleted|removed|forgot|ignored|missed|skipped|dropped)\b", "you changed something"),
           (r"\b(still|it'?s) (broken|failing|wrong)\b", "still broken"), (r"\bdoes(n'?t| not) work\b", "doesn't work"),
           (r"\bmistake\b", "mistake")]
STOP = set("a an the to of and or in on for with my your this that it is be do please can could would "
           "should i we you me us our just".split())


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ store

class Store:
    def __init__(self, home):
        self.home = os.path.expanduser(home)
        self.path = os.path.join(self.home, "graph.json")
        self.g = None

    def exists(self):
        return os.path.exists(self.path)

    def load(self):
        if not self.exists():
            raise SystemExit("no store at %s; run: observer.py init" % self.path)
        with open(self.path, encoding="utf-8") as fh:
            self.g = json.load(fh)
        return self.g

    def save(self):
        os.makedirs(self.home, exist_ok=True)
        for name, data in (("graph.json", self.g), ("state.json", state(self.g))):
            tmp = os.path.join(self.home, name + ".tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=1, ensure_ascii=False)
            os.replace(tmp, os.path.join(self.home, name))


def empty_graph():
    return {"schema": "ai-observer/2", "created": now(), "nodes": {}, "edges": [], "events": [],
            "counters": {"L": 0, "P": 0}, "xp": 0, "streak": 0, "best_streak": 0, "autonomy": "auto"}


# ------------------------------------------------------------------ words and matching

def stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def words(text):
    return set(stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP)


def phrase_in(phrase, ws):
    p = words(phrase)
    return bool(p) and p <= ws


def est_tokens(s):
    return (len(s) + 3) // 4


# ------------------------------------------------------------------ scoring

def level(xp):
    return 1 + int(math.isqrt(max(xp, 0) // 20))


def stats(g):
    nodes = g["nodes"].values()
    lessons = [n for n in nodes if n["kind"] == "lesson" and n["status"] in ACTIVE]
    counted = [n for n in nodes if n["kind"] == "lesson" and n["status"] != "SUPERSEDED"]  # successor carries counts
    saves = sum(n.get("saves", 0) for n in counted)
    relapses = sum(n.get("relapses", 0) for n in counted)
    amends = sum(1 for e in g["events"] if e["type"] in ("amend", "supersede"))
    patterns = sum(1 for n in nodes if n["kind"] == "pattern" and n["status"] == "CONFIRMED")
    tried = saves + relapses
    accepted = sum(1 for e in g["events"] if e.get("asked"))
    declined = sum(1 for e in g["events"] if e["type"] == "decline")
    proposed = accepted + declined
    return {"memory": len(lessons), "insight": patterns, "adaptability": amends, "saves": saves,
            "relapses": relapses, "discipline": round(saves / tried, 2) if tried else None,
            "streak": g.get("streak", 0), "best_streak": g.get("best_streak", 0),
            "proposals": proposed, "accepted": accepted,
            "judgement": round(accepted / proposed, 2) if proposed else None}


def autonomy(g):
    """How freely the model may write: ask before every write, ask only for new lessons, or write and report.
    Earned by tier (which already needs discipline) and by judgement: the share of proposals the user accepted."""
    pin = g.get("autonomy", "auto")
    if pin != "auto":
        return pin
    st, t = stats(g), tier(g)
    n, j = st["proposals"], st["judgement"] or 0
    if t >= 5 and n >= 20 and j >= 0.9:
        return "report"
    if t >= 3 and n >= 10 and j >= 0.8:
        return "ask-new"
    return "ask"


def correction_signals(text):
    low = text.lower()
    return [label for rx, label in SIGNALS if re.search(rx, low)]


SIGNAL_NOTE = ("OBSERVER: this message may correct you (%s). A sign, not proof: check the evidence (the build, "
               "the file, the output, what the user said before). If it was your mistake, fix it and propose the lesson; "
               "if the evidence says you were right, show it once and ask; if unclear, ask one question.")


def tier(g):
    st, lv = stats(g), level(g["xp"])
    disc = st["discipline"] if st["discipline"] is not None else 1.0
    for t, min_lv, min_disc, min_saves in TIERS:
        if lv >= min_lv and disc >= min_disc and st["saves"] >= min_saves:
            return t
    return 1


def next_tier_needs(g):
    t = tier(g)
    for tt, min_lv, min_disc, min_saves in sorted(TIERS):
        if tt == t + 1:
            return {"tier": tt, "level": min_lv, "discipline": min_disc, "saves": min_saves}
    return None


def state(g):
    last = g["events"][-1] if g["events"] else None
    return {"schema": "observer-state/1", "updated": now(), "xp": g["xp"], "level": level(g["xp"]),
            "next_level_xp": 20 * level(g["xp"]) ** 2, "tier": tier(g), "next_tier": next_tier_needs(g),
            "stats": stats(g), "autonomy": autonomy(g), "last_event": last}


# ------------------------------------------------------------------ search

def entity_hits(g, ws):
    out = {}
    for nid, n in g["nodes"].items():
        if n["kind"] == "entity":
            names = [n["name"]] + n.get("aliases", [])
            hit = [a for a in names if phrase_in(a, ws)]
            if hit:
                out[nid] = hit
    return out


def neighbours(g, nid, rels=None):
    for e in g["edges"]:
        if rels and e["rel"] not in rels:
            continue
        if e["src"] == nid:
            yield e["dst"], e["rel"]
        elif e["dst"] == nid and e["rel"] in ("confusable_with", "related"):
            yield e["src"], e["rel"]


def search(g, request, budget=300):
    ws = words(request)
    n_words = len(re.findall(r"\S+", request))
    scores, why = {}, {}

    def add(nid, s, reason):
        n = g["nodes"].get(nid)
        if not n or n["status"] not in ACTIVE:
            return
        scores[nid] = scores.get(nid, 0) + s
        why.setdefault(nid, []).append(reason)

    ents = entity_hits(g, ws)
    for nid, n in g["nodes"].items():                      # seeds: triggers on lessons and patterns
        if n["kind"] in ("lesson", "pattern") and n["status"] in ACTIVE:
            hit = [t for t in n.get("triggers", []) if t == "*" or phrase_in(t, ws)]
            if hit:
                add(nid, 2 * len(hit), "words: " + ", ".join(hit))
    for eid in ents:                                       # one hop: entity -> lessons about it
        for lid, n in g["nodes"].items():
            if n["kind"] == "lesson" and eid in n.get("about", []):
                add(lid, 2, "about " + g["nodes"][eid]["name"])
    confusable = []
    for eid in ents:                                       # two hops: confusable entity -> its lessons
        for other, rel in neighbours(g, eid, ("confusable_with",)):
            if other not in ents:
                confusable.append((g["nodes"][eid]["name"], g["nodes"][other]["name"]))
            for lid, n in g["nodes"].items():
                if n["kind"] == "lesson" and other in n.get("about", []):
                    add(lid, 1, "near " + g["nodes"][other]["name"])

    # at the same strength the user's own lessons come before imported ones
    ranked = sorted(scores, key=lambda i: (-scores[i], bool(g["nodes"][i].get("from")), -GUARDS.index(g["nodes"][i].get("guard", "note"))
                                           if g["nodes"][i]["kind"] == "lesson" else 0, i))
    lines = []
    lessons = [i for i in ranked if g["nodes"][i]["kind"] == "lesson"]
    patterns = [i for i in ranked if g["nodes"][i]["kind"] == "pattern"]
    if not lessons and not patterns and not confusable:
        return ""
    st = state(g)
    lines.append("OBSERVER level %d tier %d autonomy %s | %d lesson(s), %d pattern(s)" % (
        st["level"], st["tier"], st["autonomy"], len(lessons), len(patterns)))
    for i in lessons:
        n = g["nodes"][i]
        mark = "" if n["status"] == "CONFIRMED" else "?"
        was = " | was: " + n["mistake"] if n["mistake"] else ""
        lines.append("%s%s [%s] %s%s | %s | s%d r%d v%d%s" % (
            i, mark, n["guard"].upper(), n["rule"], was, "; ".join(why[i]),
            n.get("saves", 0), n.get("relapses", 0), len(n.get("versions", [])) + 1,
            " | from " + n["from"] if n.get("from") else ""))
    for i in patterns:
        n = g["nodes"][i]
        lines.append("%s%s pattern: %s" % (i, "" if n["status"] == "CONFIRMED" else "?", n["text"]))
    for a, b in confusable:
        lines.append("easily confused: %s / %s" % (a, b))
    if n_words <= SHORT_PROMPT_WORDS and (lessons or confusable):
        lines.append("short prompt (%d words): confirm scope in one line before changing anything" % n_words)
    out, used = [], 0
    for ln in lines:
        if out and used + est_tokens(ln) > budget:
            out.append("(%d more lines over budget; raise budget)" % (len(lines) - len(out)))
            break
        out.append(ln)
        used += est_tokens(ln)
    return "\n".join(out)


# ------------------------------------------------------------------ execute

OP_FIELDS = {
    "record": {"required": ["triggers", "mistake", "rule"], "optional": ["guard", "about", "source", "title", "asked"]},
    "amend": {"required": ["id", "reason"], "optional": ["rule", "mistake", "guard", "triggers", "about", "asked"]},
    "supersede": {"required": ["id", "reason", "triggers", "mistake", "rule"], "optional": ["guard", "about", "asked"]},
    "decline": {"required": ["text"], "optional": ["reason"]},
    "autonomy": {"required": ["mode"], "optional": []},
    "save": {"required": ["id"], "optional": ["note"]},
    "relapse": {"required": ["id"], "optional": ["add_triggers", "rule", "note"]},
    "confirm": {"required": ["id"], "optional": []},
    "reject": {"required": ["id", "reason"], "optional": []},
    "entity": {"required": ["name"], "optional": ["aliases", "confusable_with", "kind_of"]},
    "pattern": {"required": ["text", "triggers"], "optional": ["source"]},
}


def ent_id(name):
    return "e:" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def check_op(g, op, pending_ids):
    kind = op.get("op")
    if kind not in OP_FIELDS:
        return "unknown op %r (one of %s)" % (kind, ", ".join(OP_FIELDS))
    spec = OP_FIELDS[kind]
    for f in spec["required"]:
        if op.get(f) in (None, "", []):
            return "%s needs %s" % (kind, f)
    extra = set(op) - set(spec["required"]) - set(spec["optional"]) - {"op"}
    if extra:
        return "%s does not take %s" % (kind, ", ".join(sorted(extra)))
    if "id" in op and kind != "entity":
        n = g["nodes"].get(op["id"])
        if not n and op["id"] not in pending_ids:
            return "no node %s" % op["id"]
        if n and kind in ("amend", "supersede", "save", "relapse") and n["kind"] != "lesson":
            return "%s works on lessons, %s is a %s" % (kind, op["id"], n["kind"])
        if n and n["status"] in ("REJECTED", "SUPERSEDED", "RETIRED") and kind != "confirm":
            return "%s is %s; record a new lesson instead" % (op["id"], n["status"])
    if op.get("guard") and op["guard"] not in GUARDS:
        return "guard must be one of %s" % ", ".join(GUARDS)
    if op.get("source") and op["source"] not in ("user", "observed"):
        return "source must be user or observed"
    if "asked" in op and not isinstance(op["asked"], bool):
        return "asked must be true or false"
    if kind == "autonomy" and op["mode"] not in AUTONOMY:
        return "mode must be one of %s" % ", ".join(AUTONOMY)
    for f in ("triggers", "about", "aliases", "confusable_with", "add_triggers"):
        if f in op and not isinstance(op[f], list):
            return "%s must be a list" % f
    return None


def lower_list(xs):
    return [x.strip().lower() for x in xs if x and x.strip()]


def link_about(g, names):
    ids = []
    for name in names:
        eid = ent_id(name)
        if eid not in g["nodes"]:
            g["nodes"][eid] = {"kind": "entity", "name": name, "aliases": [], "status": "CONFIRMED", "created": now()}
        ids.append(eid)
    return ids


def new_lesson(g, op):
    g["counters"]["L"] += 1
    lid = "L%d" % g["counters"]["L"]
    src = op.get("source", "user")
    g["nodes"][lid] = {"kind": "lesson", "triggers": lower_list(op["triggers"]), "mistake": op["mistake"].strip(),
                       "rule": op["rule"].strip(), "guard": op.get("guard", "ask"),
                       "about": link_about(g, op.get("about", [])),
                       "status": "CONFIRMED" if src == "user" else "INFERRED", "source": src,
                       "saves": 0, "relapses": 0, "versions": [], "created": now(), "updated": now()}
    return lid


def snapshot(n):
    return {k: n[k] for k in ("triggers", "mistake", "rule", "guard", "about") if k in n}


def apply_op(g, op, log):
    kind, t = op["op"], now()

    def event(etype, nid, xp, note=""):
        g["xp"] += xp
        ev = {"type": etype, "id": nid, "at": t, "xp": xp}
        if note:
            ev["note"] = note
        if op.get("asked"):
            ev["asked"] = True                         # the user approved this write before it was made
        g["events"].append(ev)
        log.append("%s %s%s" % (etype, nid, (" +%d xp" % xp) if xp else ""))

    if kind == "record":
        lid = new_lesson(g, op)
        event("record", lid, REWARD["record_confirmed"] if op.get("source", "user") == "user" else REWARD["record_inferred"])
        return lid
    if kind == "pattern":
        g["counters"]["P"] += 1
        pid = "P%d" % g["counters"]["P"]
        src = op.get("source", "user")
        g["nodes"][pid] = {"kind": "pattern", "text": op["text"].strip(), "triggers": lower_list(op["triggers"]),
                           "status": "CONFIRMED" if src == "user" else "INFERRED", "source": src, "created": t}
        event("pattern", pid, REWARD["pattern"] if src == "user" else 0)
        return pid
    if kind == "decline":
        event("decline", "", 0, (op["text"] + (" / " + op["reason"] if op.get("reason") else ""))[:300])
        return ""
    if kind == "autonomy":
        g["autonomy"] = op["mode"]
        log.append("autonomy %s" % op["mode"])
        return ""
    if kind == "entity":
        eid = ent_id(op["name"])
        n = g["nodes"].setdefault(eid, {"kind": "entity", "name": op["name"], "aliases": [], "status": "CONFIRMED",
                                        "created": t})
        n["aliases"] = sorted(set(n.get("aliases", []) + lower_list(op.get("aliases", []))))
        for other in op.get("confusable_with", []):
            oid = link_about(g, [other])[0]
            if not any(e["rel"] == "confusable_with" and {e["src"], e["dst"]} == {eid, oid} for e in g["edges"]):
                g["edges"].append({"src": eid, "rel": "confusable_with", "dst": oid, "at": t})
        log.append("entity %s" % eid)
        return eid

    n = g["nodes"][op["id"]]
    if kind == "amend":
        n.setdefault("versions", []).append(dict(snapshot(n), at=n.get("updated", t), reason=op["reason"]))
        for f in ("rule", "mistake", "guard"):
            if op.get(f):
                n[f] = op[f].strip()
        if op.get("triggers"):
            n["triggers"] = lower_list(op["triggers"])
        if op.get("about"):
            n["about"] = link_about(g, op["about"])
        n["updated"] = t
        if n.get("from"):
            n["edited"] = True                           # an update of the pack must not undo this
        event("amend", op["id"], REWARD["amend"], op["reason"])
    elif kind == "supersede":
        lid = new_lesson(g, dict(op, source="user"))
        new = g["nodes"][lid]
        new["saves"], new["relapses"] = n.get("saves", 0), n.get("relapses", 0)
        new["versions"] = n.get("versions", []) + [dict(snapshot(n), at=n.get("updated", t), reason=op["reason"],
                                                        was=op["id"])]
        n["status"], n["superseded_by"], n["updated"] = "SUPERSEDED", lid, t
        g["edges"].append({"src": lid, "rel": "supersedes", "dst": op["id"], "at": t})
        event("supersede", lid, REWARD["supersede"], op["reason"])
        return lid
    elif kind == "save":
        n["saves"] = n.get("saves", 0) + 1
        g["streak"] = g.get("streak", 0) + 1
        g["best_streak"] = max(g.get("best_streak", 0), g["streak"])
        if n["status"] == "INFERRED" and n["saves"] >= 2:
            n["status"] = "CONFIRMED"               # held twice in practice: evidence outside the claim
        event("save", op["id"], REWARD["save"], op.get("note", ""))
    elif kind == "relapse":
        n["relapses"] = n.get("relapses", 0) + 1
        g["streak"] = 0
        i = GUARDS.index(n["guard"]) if n["guard"] in GUARDS else 0
        n.setdefault("versions", []).append(dict(snapshot(n), at=n.get("updated", t), reason="relapse"))
        n["guard"] = GUARDS[min(i + 1, len(GUARDS) - 1)]
        n["triggers"] = sorted(set(n["triggers"] + lower_list(op.get("add_triggers", []))))
        if op.get("rule"):
            n["rule"] = op["rule"].strip()
            if n.get("from"):
                n["edited"] = True
        n["updated"] = t
        event("relapse", op["id"], REWARD["relapse"], op.get("note", "guard now %s" % n["guard"]))
    elif kind == "confirm":
        if n["status"] == "INFERRED":
            n["status"] = "CONFIRMED"
            event("confirm", op["id"], REWARD["confirm"])
    elif kind == "reject":
        n["status"], n["reason"], n["updated"] = "REJECTED", op["reason"], t
        event("reject", op["id"], 0, op["reason"])
    return op["id"]


def execute(g, ops):
    if isinstance(ops, dict):
        ops = [ops]
    if not isinstance(ops, list) or not ops:
        return False, ["give one op object or a list of ops"]
    pending = set()
    errors = []
    for k, op in enumerate(ops):
        if not isinstance(op, dict):
            errors.append("op %d is not an object" % (k + 1))
            continue
        err = check_op(g, op, pending)
        if err:
            errors.append("op %d: %s" % (k + 1, err))
    if errors:
        return False, errors                         # nothing applied: the batch is all or nothing
    before_lv, before_tier = level(g["xp"]), tier(g)
    log = []
    for op in ops:
        apply_op(g, op, log)
    lv, tr = level(g["xp"]), tier(g)
    if lv > before_lv:
        log.append("LEVEL UP %d -> %d" % (before_lv, lv))
        g["events"].append({"type": "level_up", "id": "", "at": now(), "xp": 0, "note": "%d" % lv})
    if tr != before_tier:
        word = "TIER UP" if tr > before_tier else "TIER DOWN"
        log.append("%s %d -> %d" % (word, before_tier, tr))
        g["events"].append({"type": "tier_up" if tr > before_tier else "tier_down", "id": "", "at": now(),
                            "xp": 0, "note": "%d" % tr})
    return True, log


# ------------------------------------------------------------------ compact (restored from 0.1)

def compact_plan(g, cap=CAP_LESSONS):
    """Merge a lesson whose triggers are all contained in another's (the other fires whenever it does),
    then, over the cap, retire the oldest lessons that never fired. Returns the plan; nothing changes yet."""
    active = [(i, n) for i, n in sorted(g["nodes"].items()) if n["kind"] == "lesson" and n["status"] in ACTIVE]
    plan, merged = [], set()
    for i, n in active:
        for j, o in active:
            if i != j and j not in merged and n.get("from") == o.get("from") and set(n["triggers"]) < set(o["triggers"]):
                plan.append(("merge", i, j))
                merged.add(i)
                break
    left = [(i, n) for i, n in active if i not in merged]
    idle = sorted([(i, n) for i, n in left if not n.get("saves") and not n.get("relapses")],
                  key=lambda x: (not x[1].get("from"), x[1].get("updated", "")))      # imported ones go first
    for i, _ in idle[:max(0, len(left) - cap)]:
        plan.append(("retire", i, None))
    return plan


def apply_compact(g, plan):
    t = now()
    for act, i, j in plan:
        n = g["nodes"][i]
        if act == "merge":
            o = g["nodes"][j]
            o["saves"] = o.get("saves", 0) + n.get("saves", 0)
            o["relapses"] = o.get("relapses", 0) + n.get("relapses", 0)
            o.setdefault("versions", []).append(dict(snapshot(o), at=t, reason="merged %s in" % i))
            if n["rule"] not in o["rule"]:
                o["rule"] = o["rule"] + "; also: " + n["rule"]  # keep the smaller lesson's rule, do not drop it
            n["status"], n["superseded_by"], n["updated"] = "SUPERSEDED", j, t
            g["edges"].append({"src": j, "rel": "supersedes", "dst": i, "at": t})
            g["events"].append({"type": "compact", "id": i, "at": t, "xp": 0, "note": "merged into " + j})
        else:
            n["status"], n["updated"] = "RETIRED", t
            g["events"].append({"type": "compact", "id": i, "at": t, "xp": 0, "note": "retired: never fired"})


def describe_plan(g, plan):
    out = []
    for act, i, j in plan:
        if act == "merge":
            out.append("merge %s into %s: every trigger of %s is also a trigger of %s" % (i, j, i, j))
        else:
            out.append("retire %s: never fired since %s" % (i, g["nodes"][i].get("updated", "")[:10]))
    return "\n".join(out) or "nothing to compact"


# ------------------------------------------------------------------ report, show, export, import

def report(g):
    st = state(g)
    s = st["stats"]
    nodes = g["nodes"]
    out = ["# Observer report", "",
           "Level %d, tier %d, %d xp (next level at %d). Discipline %s, streak %d (best %d)." % (
               st["level"], st["tier"], st["xp"], st["next_level_xp"],
               "%d%%" % round(100 * s["discipline"]) if s["discipline"] is not None else "not yet measured",
               s["streak"], s["best_streak"]), ""]
    if st["next_tier"]:
        nt = st["next_tier"]
        out.append("Next tier %d needs level %d, discipline %d%%, %d saves." % (
            nt["tier"], nt["level"], round(100 * nt["discipline"]), nt["saves"]))
        out.append("")
    def table(title, rows, head):
        if rows:
            out.extend(["## " + title, "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)])
            out.extend("| " + " | ".join(str(c) for c in r) + " |" for r in rows)
            out.append("")
    les = [(i, n) for i, n in nodes.items() if n["kind"] == "lesson" and n["status"] in ACTIVE]
    table("Lessons that held", [(i, n["saves"], n["rule"][:80]) for i, n in
                                sorted(les, key=lambda x: -x[1]["saves"]) if n["saves"]][:10], ["id", "saves", "rule"])
    table("Relapse hotspots", [(i, n["relapses"], n["guard"], n["rule"][:70]) for i, n in les if n["relapses"]],
          ["id", "relapses", "guard now", "rule"])
    table("Waiting for confirmation", [(i, n.get("rule", n.get("text", ""))[:80]) for i, n in nodes.items()
                                       if n.get("status") == "INFERRED"], ["id", "claim"])
    table("Changed over time", [(i, len(n.get("versions", [])), n["versions"][-1].get("reason", "")[:60])
                                for i, n in les if n.get("versions")], ["id", "versions", "last reason"])
    conf = [(nodes[e["src"]]["name"], nodes[e["dst"]]["name"]) for e in g["edges"] if e["rel"] == "confusable_with"]
    table("Easily confused", conf, ["this", "and this"])
    return "\n".join(out)


def show(g, nid):
    n = g["nodes"].get(nid)
    if not n:
        return "no node %s" % nid
    return json.dumps(dict(n, id=nid), indent=1, ensure_ascii=False)


def bp_id(kind, domain, title):
    norm = lambda s: re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
    return "k_" + hashlib.sha1(("%s|%s|%s" % (kind, norm(domain), norm(title))).encode("utf-8")).hexdigest()[:12]


def ledger_id(g):
    """The name of this ledger in packs: random, says nothing about the user, stays the same."""
    if not g.get("ledger_id"):
        g["ledger_id"] = lp.new_ledger_id("ob")
    return g["ledger_id"]


LESSON_DATA = ("triggers", "mistake", "rule", "guard")
OWNER_DATA = LESSON_DATA + ("status", "source", "saves", "relapses", "versions", "created", "from", "their_guard", "edited")


def as_node(g, nid, n, fields):
    base = {"author": n.get("author") or ledger_id(g), "local": n.get("local") or nid, "updated": n.get("updated") or n.get("created"),
            "confidence": "stated" if n.get("source", "user") == "user" else "observed",
            "retired": n.get("status") in ("REJECTED", "SUPERSEDED", "RETIRED")}
    if n["kind"] == "lesson":
        data = {f: n[f] for f in fields if f in n}
        body = "Rule: %s Guard: %s. Triggers: %s.%s" % (n["rule"], n["guard"], "; ".join(n["triggers"]),
                                                       " Mistake: " + n["mistake"] if n.get("mistake") and "mistake" in fields else "")
        return dict(base, kind="casebook", domain="lesson", title=n["rule"], body=body, data=dict(data, type="lesson"))
    if n["kind"] == "pattern":
        return dict(base, kind="fact", domain="pattern", title=n["text"], body=n["text"],
                    data=dict({f: n[f] for f in ("text", "triggers", "status", "source", "created") if f in n}, type="pattern"))
    return dict(base, kind="fact", domain="entity", title=n["name"], body="Known as: %s." % ", ".join([n["name"]] + n.get("aliases", [])),
                data=dict({f: n[f] for f in ("name", "aliases", "status", "created") if f in n}, type="entity"))


def share(g, name, audience, ids=None, general=None, names=(), licence="", note=""):
    """Returns (pack, text to show, problems). For others: only the lessons named in ids, in the general words given
    for them, without the story behind them unless those words hold one. Patterns and project names never go."""
    general, left = general or {}, []
    if audience == "me":
        chosen = [(i, n) for i, n in g["nodes"].items()]
        fields = OWNER_DATA
    else:
        bad = [i for i in ids or [] if g["nodes"].get(i, {}).get("kind") != "lesson"]
        if bad:
            return None, "", ["no lesson %s" % i for i in bad]
        out_names = {x: "the project" for n in g["nodes"].values() if n["kind"] == "entity" for x in [n["name"]] + n.get("aliases", [])}
        out_names.update({x.strip(): "the project" for x in names if x.strip()})
        chosen, fields = [], LESSON_DATA
        for i in ids or []:
            n = dict(g["nodes"][i])
            if n["status"] not in ACTIVE:
                left.append("%s (%s)" % (i, n["status"].lower()))
                continue
            words_ = general.get(i, {})
            n["mistake"] = words_.get("mistake", "")          # the story is the user's own unless rewritten for others
            n["rule"] = words_.get("rule", n["rule"])
            n["triggers"] = lower_list(words_.get("triggers", [t for t in n["triggers"] if "[[" not in t and t != "*"]))
            n = lp.scrub(n, out_names)
            n["triggers"] = [t for t in n["triggers"] if "the project" not in t]
            if not n["triggers"]:
                left.append("%s (no general trigger left: give it some in --general)" % i)
                continue
            chosen.append((i, n))
        name, note = lp.scrub(name, out_names), lp.scrub(note, out_names)
    nodes = lp.unique_titles([as_node(g, i, n, fields) for i, n in chosen])
    idmap = {i: lp.node_id(x["kind"], TYPE + "/" + x["domain"], x["title"]) for (i, _), x in zip(chosen, nodes)}
    edges = []
    if audience == "me":
        rels = {"supersedes": "replaces", "confusable_with": "related"}
        edges = [{"from": idmap[e["src"]], "to": idmap[e["dst"]], "rel": rels.get(e["rel"], "related")}
                 for e in g["edges"] if e["src"] in idmap and e["dst"] in idmap]
        edges += [{"from": idmap[i], "to": idmap[x], "rel": "part_of"} for i, n in chosen for x in n.get("about", []) if x in idmap]
    pack = lp.write_pack(TYPE, name, audience, ledger_id(g), nodes, edges, licence, note, carry={"graph": g})
    show_ = ["WOULD LEAVE in \"%s\" for %s: %d entries" % (name, audience, len(nodes))]
    if audience == "me":
        show_.append("This holds the whole record, stories and project names included. It is for the user's own next account, not for posting.")
    for i, n in chosen:
        if n["kind"] == "lesson":
            show_.append("  %s [%s] %s%s  | triggers: %s" % (i, n["guard"], n["rule"], " | was: " + n["mistake"] if n.get("mistake") else "", "; ".join(n["triggers"])))
    if left:
        show_.append("STAYS HERE: " + ", ".join(left))
    problems = []
    if audience != "me":
        show_.append("STAYS HERE: your patterns, project names, counts and the story behind each lesson")
        words_ = lp.proper_names(t for x in pack["nodes"] for _, t in lp.strings(x["data"]))
        if words_:
            show_.append("LOOK AT THESE WORDS, they may be names: " + ", ".join(words_[:30]))
        problems = sorted({"%s in %s (%s)" % x for nd in pack["nodes"] for x in lp.secrets_in({k: nd[k] for k in ("title", "body", "data")})})
        if not chosen:
            problems.append("no lesson chosen: name them with --ids, such as --ids L2,L5")
    return pack, "\n".join(show_), problems


def export(g, sensitivity="internal"):
    """The whole graph for Atlas Mapper. The ids come from the words of each lesson, not from its number, so two
    accounts' L1 never mix and the same lesson from two accounts is recognised."""
    bp = share(g, "AI Observer graph", "me")[0]
    bp["ledger_pack"].pop("carry", None)
    for n in bp["nodes"]:
        n["sensitivity"] = sensitivity
    bp["ledger_pack"]["checksum"] = lp.fingerprint([bp["nodes"], bp["edges"]])
    return bp


def compare_row(g, nid, n):
    nd = as_node(g, nid, n, LESSON_DATA)
    same = {"lesson": lambda: [sorted(n["triggers"]), n["rule"], n.get("their_guard") or n["guard"]],
            "pattern": lambda: n["text"], "entity": lambda: n["name"].lower()}[n["kind"]]()
    like = {"lesson": lambda: n["rule"], "pattern": lambda: n["text"], "entity": lambda: ""}[n["kind"]]()
    return {"id": lp.node_id(nd["kind"], TYPE + "/" + nd["domain"], nd["title"]), "author": nd["author"], "local": nd["local"],
            "updated": nd["updated"] or "", "same": same, "like": like, "group": n["kind"], "edited": n.get("edited"), "nid": nid, "n": n}


def named(r):
    n = r["n"]
    return "%s %s" % (r.get("nid") or r["local"], {"lesson": n.get("rule"), "pattern": n.get("text"), "entity": n.get("name")}[n["kind"]][:110])


def read_lessons(pk, as_mine):
    rows = []
    text = lambda d, f: d[f] if isinstance(d.get(f), str) else ""
    texts = lambda d, f: [x for x in d.get(f, []) if isinstance(x, str)] if isinstance(d.get(f), list) else []
    count = lambda d, f: max(0, d[f]) if isinstance(d.get(f), int) and not isinstance(d.get(f), bool) else 0
    for nd in pk["nodes"]:
        d, what = nd["data"], nd["data"].get("type")
        title = text(d, {"lesson": "rule", "pattern": "text", "entity": "name"}.get(what, ""))
        if not title or not lp.norm(nd["title"]).startswith(lp.norm(title)):
            pk["refused"].append((str(nd.get("title", "?"))[:70], ["not a lesson, pattern or name this ledger can read"]))
            continue
        if what != "lesson" and not as_mine:
            continue                                         # how someone else works says nothing about this user
        base = {"kind": what, "author": str(nd.get("author") or pk["ledger_id"])[:40], "local": str(nd.get("local", ""))[:12],
                "created": text(d, "created") or now(), "updated": str(nd.get("updated") or "")[:25]}
        if what == "lesson":
            guard = text(d, "guard") if text(d, "guard") in GUARDS else "check"
            trig = [t for t in lower_list(texts(d, "triggers")) if as_mine or t != "*"][:20]
            if not trig:
                pk["refused"].append((title[:70], ["no trigger words"]))
                continue
            n = dict(base, triggers=trig, mistake=text(d, "mistake"), rule=title, about=[], versions=[])
            if as_mine:
                n.update(guard=guard, status=text(d, "status") or "CONFIRMED", source=text(d, "source") or "user",
                         saves=count(d, "saves"), relapses=count(d, "relapses"))
                n.update({f: d[f] for f in ("from", "their_guard") if text(d, f)})
            else:
                # someone else's lesson starts as a claim: it may ask to check, but cannot stop the work until it has held here
                n.update(guard=GUARDS[min(GUARDS.index(guard), 1)], their_guard=guard, status="INFERRED", source="imported",
                         saves=0, relapses=0)
                n["from"] = pk["name"]
        elif what == "pattern":
            n = dict(base, text=title, triggers=lower_list(texts(d, "triggers")) or ["*"], status=text(d, "status") or "CONFIRMED", source="user")
        else:
            n = dict(base, name=title, aliases=lower_list(texts(d, "aliases")), status="CONFIRMED")
        row = compare_row({"ledger_id": pk["ledger_id"]}, "", n)
        row["nid"] = ""
        rows.append(row)
    return rows


def take_lesson(g, r):
    n, kind = r["n"], r["n"]["kind"]
    if kind == "entity":
        nid = ent_id(n["name"])
    else:
        letter = "L" if kind == "lesson" else "P"
        g["counters"][letter] += 1
        nid = "%s%d" % (letter, g["counters"][letter])
    g["nodes"][nid] = n
    return nid


def import_pack(g, path, as_mine=False, write=False):
    pk = lp.read_pack(path, TYPE)
    g.setdefault("packs", {}); g.setdefault("review", []); g.setdefault("settled", [])
    as_mine = as_mine or (pk["for"] == "me" and pk["ledger_id"] == g.get("ledger_id"))
    name, i = pk["name"], 2
    while name in g["packs"] and g["packs"][name]["ledger_id"] != pk["ledger_id"]:
        name, i = "%s %d" % (pk["name"], i), i + 1
    pk["name"] = name
    whole = pk["carry"].get("graph")
    if as_mine and not g["nodes"] and isinstance(whole, dict) and whole.get("schema") == "ai-observer/2" and not pk["changed"]:
        if not write:
            return "PACK %s: your whole record, %d entries, level %d. This ledger is empty, so it comes back as it was.\n(nothing changed yet: run again with --write)" % (
                name, len(whole["nodes"]), level(whole["xp"]))
        g.clear()
        g.update(whole)
        return "your record is back: %d entries, level %d\nwritten" % (len(g["nodes"]), level(g["xp"]))
    rows = read_lessons(pk, as_mine)
    p = lp.plan([compare_row(g, i, n) for i, n in g["nodes"].items()], rows, g["settled"])
    text = lp.describe(pk, p, named)
    if pk["for"] == "me" and not as_mine:
        text += "\n  This pack was made by its owner for their own next account. If that is you, add --as-mine."
    if not write:
        return text + "\n(nothing changed yet: show this to the user, then run again with --write)"
    where = {}
    for r, _ in p["add"]:
        where[r["id"]] = take_lesson(g, r)
    for r, cur in p["update"]:
        old, new = cur["n"], r["n"]
        if old["kind"] == "lesson":
            old.setdefault("versions", []).append(dict(snapshot(old), at=old.get("updated", now()), reason="newer version from " + pk["name"]))
            old.update({f: new[f] for f in ("triggers", "mistake", "rule", "updated")})
            if old.get("their_guard"):
                old["their_guard"] = new.get("their_guard", new["guard"])
            else:
                old["guard"] = new["guard"]
        else:
            old.update({f: new[f] for f in ("text", "name", "aliases", "triggers", "updated") if f in new})
        where[r["id"]] = cur["nid"]
    for r, cur in p["same"]:
        if cur:
            where[r["id"]] = cur["nid"]
    for r, cur, why in p["review"]:
        against = where.get(cur["id"]) or cur["nid"]
        if not any(x["id"] == r["id"] and x["against"] == against for x in g["review"]):
            g["review"].append({"incoming": r["n"], "against": against, "why": why, "id": r["id"], "print": lp.fingerprint(r["same"])[:16]})
    if as_mine:
        for e in pk["edges"]:
            a, b = where.get(e["from"]), where.get(e["to"])
            if not a or not b:
                continue
            if e["rel"] == "part_of" and g["nodes"][a]["kind"] == "lesson":
                g["nodes"][a]["about"] = sorted(set(g["nodes"][a].get("about", [])) | {b})
            elif e["rel"] == "related" and not any(x["rel"] == "confusable_with" and {x["src"], x["dst"]} == {a, b} for x in g["edges"]):
                g["edges"].append({"src": a, "rel": "confusable_with", "dst": b, "at": now()})
            elif e["rel"] == "replaces" and not any(x["rel"] == "supersedes" and (x["src"], x["dst"]) == (a, b) for x in g["edges"]):
                g["edges"].append({"src": a, "rel": "supersedes", "dst": b, "at": now()})
    else:
        g["packs"][pk["name"]] = {"ledger_id": pk["ledger_id"], "at": now()[:10], "licence": pk["licence"]}
    g["events"].append({"type": "import", "id": "", "at": now(), "xp": 0, "note": "%s: %d new" % (pk["name"], len(p["add"]))})
    if p["review"]:
        text += "\nDecide the open ones with: observer.py review"
    return text + "\nwritten"


def review(g, n=None, choice=None):
    waiting = g.setdefault("review", [])
    if n is None:
        out = []
        for i, x in enumerate(waiting, 1):
            cur, inc = g["nodes"].get(x["against"], {}), x["incoming"]
            out.append("%d. %s" % (i, x["why"]))
            out.append("   yours  %s [%s] %s" % (x["against"], cur.get("guard", ""), cur.get("rule") or cur.get("text") or cur.get("name", "gone")))
            out.append("   theirs (%s) [%s] %s" % (inc.get("from", "your other account"), inc.get("their_guard") or inc.get("guard", ""),
                                                  inc.get("rule") or inc.get("text") or inc.get("name")))
        return "\n".join(out + ["Decide: observer.py review N mine|theirs|both"]) if out else "nothing to decide"
    if not 1 <= n <= len(waiting) or choice not in ("mine", "theirs", "both"):
        raise ValueError("review N mine|theirs|both, with N from the list")
    x = waiting.pop(n - 1)
    g.setdefault("settled", []).append([x["id"], x["print"]])
    inc, cur = x["incoming"], g["nodes"].get(x["against"])
    if choice == "both" or not cur:
        if choice != "mine":
            take_lesson(g, {"n": inc})
    elif choice == "theirs" and cur["kind"] == "lesson":
        cur.setdefault("versions", []).append(dict(snapshot(cur), at=cur.get("updated", now()), reason="replaced by the version from " + inc.get("from", "another account")))
        cur.update(rule=inc["rule"], triggers=sorted(set(cur["triggers"]) | set(inc["triggers"])), updated=now(), edited=True)
    elif choice == "theirs":
        cur.update({f: inc[f] for f in ("text", "name", "triggers", "aliases") if f in inc})
    return "settled: %s. It will not be asked again." % choice


def forget(g, name):
    packs = g.setdefault("packs", {})
    if name not in packs:
        raise ValueError("no pack called %s. Imported: %s" % (name, ", ".join(packs) or "none"))
    inside = [i for i, n in g["nodes"].items() if n.get("from") == name]
    kept = [i for i in inside if g["nodes"][i].get("edited") or g["nodes"][i].get("saves")]
    gone = [i for i in inside if i not in kept]
    for i in gone:
        del g["nodes"][i]
    g["edges"] = [e for e in g["edges"] if e["src"] in g["nodes"] and e["dst"] in g["nodes"]]
    g["review"] = [x for x in g.get("review", []) if x["incoming"].get("from") != name and x["against"] in g["nodes"]]
    del packs[name]
    return "%d lessons from %s taken out%s" % (len(gone), name, "; kept because you changed them or they saved you: " + ", ".join(kept) if kept else "")


def to_ledger(g, prefix="- "):
    """The memory file lines. import-ledger reads them back; what that format has no room for (versions, project
    names, superseded lessons) stays in the graph store only."""
    clean = lambda s: re.sub(r"\s*\|\s*", " / ", str(s)).strip()
    st = stats(g)
    out = ["ledger: " + ledger_id(g), "xp: %d" % g["xp"], "proposals: a%d d%d" % (st["accepted"], st["proposals"] - st["accepted"])]
    if g.get("autonomy", "auto") != "auto":
        out.append("autonomy: " + g["autonomy"])
    for i, n in g["nodes"].items():
        if n["kind"] == "lesson" and n["status"] in ACTIVE:
            marks = [n[f] for f in ("their_guard",) if n.get(f)] + ["changed"] * bool(n.get("edited"))
            came = " | from %s (%s:%s%s)" % (clean(n["from"]), n["author"], n["local"], "".join(", " + w for w in marks)) if n.get("from") else ""
            out.append("%s | %s | %s | %s | %s | s%d r%d | %s%s" % (i, n["guard"], clean("; ".join(n["triggers"])), clean(n["mistake"]) or "not told",
                                                                   clean(n["rule"]), n.get("saves", 0), n.get("relapses", 0), (n.get("updated") or now())[:10], came))
        elif n["kind"] == "pattern" and n["status"] in ACTIVE:
            out.append("%s | pattern | %s | %s" % (i, clean("; ".join(n["triggers"])), clean(n["text"])))
    for name, v in g.get("packs", {}).items():
        out.append("pack: %s (%s) %s" % (clean(name), v["ledger_id"], v["at"]))
    return "\n".join(prefix + x for x in out) + "\n"


LEDGER_LINE = re.compile(r"^(?:-\s*(?:\[\w+\]\s*)?)?(L\d+) \| (\w+) \| (.*?) \| (.*?) \| (.*?) \| s(\d+) r(\d+) \| (\d{4}-\d\d-\d\d)(?: \| from (.+?) \(([\w-]+):(\w+)((?:, \w+)*)\))?\s*$")
PATTERN_LINE = re.compile(r"^(?:-\s*(?:\[\w+\]\s*)?)?(P\d+) \| pattern \| (.*?) \| (.*?)\s*$")
XP_LINE = re.compile(r"^(?:-\s*(?:\[\w+\]\s*)?)?xp:\s*(\d+)")
PROPOSALS_LINE = re.compile(r"^(?:-\s*(?:\[\w+\]\s*)?)?proposals:\s*a(\d+)\s+d(\d+)")
ID_LINE = re.compile(r"^(?:-\s*(?:\[\w+\]\s*)?)?ledger:\s*([\w-]+)\s*$")
PACK_LINE = re.compile(r"^(?:-\s*(?:\[\w+\]\s*)?)?pack:\s*(.+?) \(([\w-]*)\) (\d{4}-\d\d-\d\d)\s*$")
AUTONOMY_LINE = re.compile(r"^(?:-\s*(?:\[\w+\]\s*)?)?autonomy:\s*([a-z-]+)")


def import_ledger(g, path):
    """Read a ledger file (0.1 format, or the memory file format with '- [stated] ' in front of each line).
    Into an empty graph the lessons keep their numbers, so L12 stays L12."""
    ops, facts, xp, proposals, pin, lid_, packs = [], [], None, None, None, None, {}
    fresh = not any(n["kind"] != "entity" for n in g["nodes"].values())
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            m, p, x = LEDGER_LINE.match(s), PATTERN_LINE.match(s), XP_LINE.match(s)
            pr, au, idl, pk = PROPOSALS_LINE.match(s), AUTONOMY_LINE.match(s), ID_LINE.match(s), PACK_LINE.match(s)
            if pr:
                proposals = (int(pr.group(1)), int(pr.group(2)))
            if au and au.group(1) in AUTONOMY:
                pin = au.group(1)
            if idl:
                lid_ = idl.group(1)
            if pk:
                packs[pk.group(1)] = {"ledger_id": pk.group(2), "at": pk.group(3), "licence": ""}
            if m:
                num, guard, trig, mistake, rule, sv, rl, day, came, author, local, marks = m.groups()
                ops.append({"op": "record", "guard": guard if guard in GUARDS else "ask", "mistake": mistake,
                            "rule": rule, "triggers": [t.strip() for t in trig.split(";") if t.strip()]})
                fact = {"saves": int(sv), "relapses": int(rl), "updated": day}
                if came:
                    marks = [w for w in marks.split(", ") if w]
                    fact.update({"from": came, "author": author, "local": local, "source": "imported",
                                 "status": "CONFIRMED" if int(sv) >= 2 else "INFERRED", "edited": "changed" in marks,
                                 "their_guard": next((w for w in marks if w in GUARDS), guard)})
                    if mistake == "not told":
                        fact["mistake"] = ""
                facts.append((num, fact))
            elif p:
                ops.append({"op": "pattern", "triggers": [t.strip() for t in p.group(2).split(";") if t.strip()],
                            "text": p.group(3)})
                facts.append((p.group(1), {}))
            elif x:
                xp = int(x.group(1))
    ok, log = execute(g, ops) if ops else (True, [])
    if ok:
        made = [l.split()[1] for l in log if l.startswith(("record ", "pattern "))]
        for nid, (num, fact) in zip(made, facts):
            g["nodes"][nid].update(fact)
        if fresh and len({num for num, _ in facts}) == len(facts):
            new = dict(zip(made, (num for num, _ in facts)))
            g["nodes"] = {new.get(i, i): n for i, n in g["nodes"].items()}
            for ev in g["events"]:
                ev["id"] = new.get(ev.get("id"), ev.get("id"))
            for letter in "LP":
                g["counters"][letter] = max([int(i[1:]) for i in new.values() if i[0] == letter] + [0])
        if xp is not None:
            g["xp"] = xp
        if proposals:
            t = now()
            g["events"] += [{"type": "ledger", "id": "", "at": t, "xp": 0, "asked": True} for _ in range(proposals[0])]
            g["events"] += [{"type": "decline", "id": "", "at": t, "xp": 0} for _ in range(proposals[1])]
        if pin:
            g["autonomy"] = pin
        if lid_ and (fresh or not g.get("ledger_id")):
            g["ledger_id"] = lid_
        if packs:
            g["packs"] = dict(packs, **g.get("packs", {}))
    return ok, log


# ------------------------------------------------------------------ tools: one definition, every format

TOOLS = [
    {"name": "search", "description": "Lessons from past mistakes, user patterns and easily confused names that apply "
     "to a request, as a short scoped subgraph inside a token budget. Call before acting on a request.",
     "inputSchema": {"type": "object", "properties": {"request": {"type": "string", "description": "the user's request"},
                                                      "budget": {"type": "integer", "description": "token budget, default 300"}},
                     "required": ["request"]}},
    {"name": "execute", "description": "Change the record, all ops or none. Ops: record, amend, supersede, save, relapse, "
     "confirm, reject, entity, pattern. Example: [{\"op\":\"record\",\"triggers\":[\"deploy site\"],\"mistake\":\"deployed "
     "the wrong repo\",\"rule\":\"ask which repo before deploying\",\"guard\":\"ask\"}]. Returns xp, level and tier changes.",
     "inputSchema": {"type": "object", "properties": {"ops": {"type": "array", "items": {"type": "object"},
                                                              "description": "list of op objects"}},
                     "required": ["ops"]}},
    {"name": "state", "description": "Level, tier, xp and stats of the record.",
     "inputSchema": {"type": "object", "properties": {}}},
]
PERSONA_TOOL = {"name": "persona", "description": "The persona to speak as this session: name, title, voice, traits "
                "grown from the record, and the line for the last event. Call once at the start.",
                "inputSchema": {"type": "object", "properties": {}}}


def tool_defs(persona_dir=None):
    return TOOLS + ([PERSONA_TOOL] if persona_dir else [])


def tool_schemas(fmt, persona_dir=None):
    defs = tool_defs(persona_dir)
    if fmt == "mcp":
        return defs
    if fmt == "openai":
        return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                  "parameters": t["inputSchema"]}} for t in defs]
    if fmt == "anthropic":
        return [{"name": t["name"], "description": t["description"], "input_schema": t["inputSchema"]} for t in defs]
    if fmt == "gemini":
        return [{"functionDeclarations": [{"name": t["name"], "description": t["description"],
                                           "parameters": t["inputSchema"]} for t in defs]}]
    raise SystemExit("format must be openai, anthropic, gemini or mcp")


def persona_voice(store, persona_dir):
    if not store.exists():
        store.g = empty_graph()
        store.save()
    if not os.path.exists(os.path.join(store.home, "state.json")):
        store.load()
        store.save()
    cmd = [sys.executable, os.path.join(persona_dir, "scripts", "persona.py"), "voice",
           "--state", os.path.join(store.home, "state.json")]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    return (r.stdout.strip() or r.stderr.strip()), r.returncode != 0


def call_tool(store, name, args, persona_dir=None):
    """One entry point for every client: MCP, HTTP, function calling, the chat bridge."""
    args = args if isinstance(args, dict) else {}
    if name == "persona":
        return persona_voice(store, persona_dir) if persona_dir else ("no personality folder configured", True)
    if not store.exists():
        store.g = empty_graph()
        store.save()
    g = store.load()
    if name == "search":
        try:
            budget = int(args.get("budget") or 300)
        except (TypeError, ValueError):
            budget = 300
        return search(g, str(args.get("request", "")), budget) or "no lessons apply", False
    if name == "execute":
        ops = args.get("ops", [])
        if isinstance(ops, str):                       # small models often send the list as a string
            try:
                ops = json.loads(ops)
            except ValueError:
                return "ops are not valid JSON", True
        ok, log = execute(g, ops)
        if ok:
            store.save()
        return "\n".join(log), not ok
    if name == "state":
        return json.dumps(state(g)), False
    return "unknown tool %s" % name, True


PROTOCOL_PROMPT = """You have an AI Observer: a record of your past mistakes, their fixes and how this user works.
Before acting on a request that changes something, call search with the request. Follow each lesson's guard: NOTE follow the rule; CHECK verify it first; ASK confirm scope in one line before changing anything; STOP change nothing until the user answers. A ? after an id marks an inferred lesson.
If the same error happens twice, stop, say what was tried, search with the error text, then change approach or ask.
A correction from the user is a sign, not proof. Check the evidence first. If it was your mistake, fix it and propose the lesson; if the evidence says you were right, show it once and ask; if unclear, ask one question.
The search header shows your autonomy. ask: show the exact lesson you would write and execute it only after a yes, with "asked": true; on a no, execute decline. ask-new: record saves and relapses yourself, ask for new lessons and changes. report: write and report each change in one sentence."""

PROTOCOL_PROMPT_NO_TOOLS = """You have an AI Observer: a record of your past mistakes, their fixes and how this user works.
Lessons that apply to a request arrive in a system message headed "Observer lessons". Follow each lesson's guard: NOTE follow the rule; CHECK verify it first; ASK confirm scope in one line before changing anything; STOP change nothing until the user answers.
If the same error happens twice, stop, say what was tried, then change approach or ask.
A correction from the user is a sign, not proof: check the evidence first. If it was your mistake, fix it and propose the lesson in one line (words that should trigger it, the mistake, the rule) so the user can save it with /lesson; if the evidence says you were right, show it once and ask."""


def agents_snippet(script):
    return """## AI Observer

Before acting on a request that changes files, run `python3 %s search "<the request>"` and follow each guard (NOTE follow, CHECK verify first, ASK confirm scope in one line, STOP wait for the user).
A correction is a sign, not proof: check the evidence first. If it was a mistake, fix it, show the user the lesson you would record, and only after a yes run `python3 %s execute '[{"op":"record","triggers":["words the user will type"],"mistake":"what went wrong","rule":"exact action that prevents it","guard":"ask","asked":true}]'`.
When a lesson prevented a repeat run `execute '{"op":"save","id":"L1"}'`; when it happened anyway run `execute '{"op":"relapse","id":"L1"}'`.
Same error twice: stop, search with the error text, change approach or ask.
""" % (script, script)


# ------------------------------------------------------------------ MCP: JSON-RPC 2.0 over stdio or HTTP

def handle_rpc(store, msg, persona_dir=None):
    if not isinstance(msg, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None                                    # notifications need no reply

    def ok(result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def err(code, message):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}

    if method == "initialize":
        return ok({"protocolVersion": (msg.get("params") or {}).get("protocolVersion", "2025-06-18"),
                   "capabilities": {"tools": {}}, "serverInfo": {"name": "ai-observer", "version": VERSION},
                   "instructions": PROTOCOL_PROMPT})
    if method == "tools/list":
        return ok({"tools": tool_defs(persona_dir)})
    if method == "tools/call":
        p = msg.get("params") or {}
        name = p.get("name")
        if name not in [t["name"] for t in tool_defs(persona_dir)]:
            return err(-32602, "unknown tool %s" % name)
        text, is_err = call_tool(store, name, p.get("arguments") or {}, persona_dir)
        return ok({"content": [{"type": "text", "text": text}], "isError": is_err})
    if method == "ping":
        return ok({})
    return err(-32601, "method not found: %s" % method)


def serve(store, persona_dir=None):
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except ValueError:
            continue
        replies = [handle_rpc(store, m, persona_dir) for m in msg] if isinstance(msg, list) else \
            [handle_rpc(store, msg, persona_dir)]
        replies = [r for r in replies if r]
        if replies:
            sys.stdout.write(json.dumps(replies if isinstance(msg, list) else replies[0]) + "\n")
            sys.stdout.flush()


def openapi(public_url):
    def op(summary, body=None):
        o = {"summary": summary, "operationId": summary.split()[0].lower(),
             "responses": {"200": {"description": "result", "content": {"application/json": {"schema": {
                 "type": "object", "properties": {"result": {"type": "string"}, "error": {"type": "boolean"}}}}}}}}
        if body:
            o["requestBody"] = {"required": True, "content": {"application/json": {"schema": body}}}
        return o
    return {"openapi": "3.1.0", "info": {"title": "AI Observer", "version": VERSION,
                                         "description": PROTOCOL_PROMPT},
            "servers": [{"url": public_url or "http://127.0.0.1:8765"}],
            "components": {"securitySchemes": {"bearer": {"type": "http", "scheme": "bearer"}}},
            "security": [{"bearer": []}],
            "paths": {"/search": {"post": op("Search lessons that apply to a request", TOOLS[0]["inputSchema"])},
                      "/execute": {"post": op("Execute ops on the record", TOOLS[1]["inputSchema"])},
                      "/state": {"get": op("State of the record")},
                      "/persona": {"get": op("Persona for this session")}}}


def serve_http(store, host, port, token, persona_dir=None, public_url=None):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        server_version = "ai-observer/" + VERSION

        def log_message(self, fmt_, *args):
            sys.stderr.write("%s %s\n" % (self.command, self.path.split("?")[0] if not token else "(path hidden)"))

        def route(self):
            path = self.path.split("?")[0].rstrip("/") or "/"
            if not token:
                return path
            if self.headers.get("Authorization", "") == "Bearer " + token:
                return path
            prefix = "/" + token                       # for clients that only take a URL, such as ChatGPT
            if path == prefix or path.startswith(prefix + "/"):
                return path[len(prefix):] or "/"
            return None

        def send(self, code, body):
            data = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = self.route()
            if path is None:
                return self.send(401, {"error": "token required"})
            if path == "/openapi.json":
                return self.send(200, openapi(public_url))
            if path in ("/state", "/persona"):
                with lock:
                    text, is_err = call_tool(store, path[1:], {}, persona_dir)
                return self.send(400 if is_err else 200, {"result": text, "error": is_err})
            if path == "/mcp":
                return self.send(405, {"error": "this server answers MCP over POST only"})
            if path == "/":
                return self.send(200, {"name": "ai-observer", "version": VERSION,
                                       "mcp": "/mcp", "rest": ["/search", "/execute", "/state", "/persona"]})
            return self.send(404, {"error": "not found"})

        def do_POST(self):
            path = self.route()
            if path is None:
                return self.send(401, {"error": "token required"})
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                return self.send(400, {"error": "invalid JSON"})
            with lock:
                if path == "/mcp":
                    if isinstance(body, list):
                        replies = [r for r in (handle_rpc(store, m, persona_dir) for m in body) if r]
                    else:
                        replies = handle_rpc(store, body, persona_dir)
                    if not replies:
                        self.send_response(202)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    return self.send(200, replies)
                if path in ("/search", "/execute", "/state", "/persona"):
                    text, is_err = call_tool(store, path[1:], body, persona_dir)
                    return self.send(400 if is_err else 200, {"result": text, "error": is_err})
            return self.send(404, {"error": "not found"})

    srv = ThreadingHTTPServer((host, port), Handler)
    sys.stderr.write("ai-observer %s on http://%s:%d (MCP at /mcp%s)\n" % (
        VERSION, host, port, ", token required" if token else ""))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return srv


# ------------------------------------------------------------------ command line

def sharing(store, g, a):
    if a.cmd == "share":
        general = {}
        if a.general:
            with open(a.general, encoding="utf-8") as fh:
                general = json.load(fh)
        ids = [i.strip() for i in a.ids.split(",") if i.strip()]
        had = g.get("ledger_id")
        pack, text, problems = share(g, a.name, a.audience, ids, general, a.names.split(","), a.licence, a.note)
        if not had:
            store.save()
        print(text)
        if problems:
            raise ValueError("this must not leave: " + "; ".join(problems) if pack else "; ".join(problems))
        if a.write:
            with open(a.write, "w", encoding="utf-8") as fh:
                json.dump(pack, fh, indent=1, ensure_ascii=False)
            print("written to " + a.write)
        else:
            print("(nothing written yet: let the user read this, then run again with --write FILE)")
        return 0
    if a.cmd == "import":
        text, changed = import_pack(g, a.file, a.as_mine, a.write), a.write
    elif a.cmd == "review":
        text, changed = review(g, a.n, a.choice), a.n is not None
    elif a.cmd == "forget":
        text, changed = forget(g, a.pack), True
    else:
        text, changed = "\n".join("%s  imported %s  %d lessons" % (k, v["at"], sum(1 for n in g["nodes"].values() if n.get("from") == k))
                                  for k, v in g.get("packs", {}).items()) or "no packs imported", False
    if changed:
        store.save()
    print(text)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", default=os.environ.get("OBSERVER_HOME", "~/.observer"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init").add_argument("--force", action="store_true")
    s = sub.add_parser("search"); s.add_argument("request"); s.add_argument("--budget", type=int, default=300)
    s = sub.add_parser("execute"); s.add_argument("ops", help="JSON op or list of ops; - reads stdin")
    sub.add_parser("state").add_argument("--ledger", help="compute state from a ledger file instead of the store")
    sub.add_parser("report")
    sub.add_parser("show").add_argument("id")
    sub.add_parser("hook").add_argument("--budget", type=int, default=300)
    s = sub.add_parser("export"); s.add_argument("--out", default="observer.blueprint.json")
    s.add_argument("--sensitivity", default="internal", choices=["personal", "internal", "public"])
    sub.add_parser("import-ledger").add_argument("file")
    sub.add_parser("ledger").add_argument("--out")
    sub.choices["ledger"].add_argument("--prefix", default="- ", help="what each line starts with, such as '- [stated] '")
    s = sub.add_parser("share")
    s.add_argument("--for", dest="audience", choices=["others", "me"], required=True)
    s.add_argument("--name", required=True)
    s.add_argument("--ids", default="", help="lessons to share with others, such as L2,L5")
    s.add_argument("--general", help='JSON file: {"L2": {"rule": "...", "triggers": ["..."]}}, the wording for others')
    s.add_argument("--names", default="", help="names to take out, separated by commas")
    s.add_argument("--licence", default=""); s.add_argument("--note", default=""); s.add_argument("--write", metavar="FILE")
    s = sub.add_parser("import"); s.add_argument("file")
    s.add_argument("--as-mine", action="store_true"); s.add_argument("--write", action="store_true")
    s = sub.add_parser("review"); s.add_argument("n", nargs="?", type=int); s.add_argument("choice", nargs="?", choices=["mine", "theirs", "both"])
    sub.add_parser("packs")
    sub.add_parser("forget").add_argument("pack")
    s = sub.add_parser("compact"); s.add_argument("--cap", type=int, default=CAP_LESSONS); s.add_argument("--write", action="store_true")
    s = sub.add_parser("serve")
    s.add_argument("--http", type=int, metavar="PORT", help="serve MCP and REST over HTTP instead of stdio")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--token", default=os.environ.get("OBSERVER_TOKEN"), help="required unless the host is local")
    s.add_argument("--public-url", help="the address clients use, for openapi.json")
    s.add_argument("--personality", help="folder of the Personality skill; adds a persona tool")
    s = sub.add_parser("tools"); s.add_argument("--format", default="openai", choices=["openai", "anthropic", "gemini", "mcp"])
    s.add_argument("--personality")
    s = sub.add_parser("prompt"); s.add_argument("--target", default="tools", choices=["tools", "no-tools", "agents"])
    a = ap.parse_args()
    store = Store(a.home)

    if a.cmd == "init":
        if store.exists() and not a.force:
            sys.exit("store exists at %s (--force replaces it)" % store.path)
        store.g = empty_graph()
        store.save()
        print("store created:", store.path)
    elif a.cmd == "serve":
        pdir = os.path.abspath(os.path.expanduser(a.personality)) if a.personality else None
        if a.http:
            if a.host not in ("127.0.0.1", "localhost", "::1") and not a.token:
                sys.exit("serving beyond this computer needs --token (or OBSERVER_TOKEN)")
            serve_http(store, a.host, a.http, a.token, pdir, a.public_url)
        else:
            serve(store, pdir)
    elif a.cmd == "tools":
        print(json.dumps(tool_schemas(a.format, a.personality), indent=1))
    elif a.cmd == "prompt":
        print(agents_snippet(os.path.abspath(__file__)) if a.target == "agents" else
              PROTOCOL_PROMPT if a.target == "tools" else PROTOCOL_PROMPT_NO_TOOLS)
    elif a.cmd == "state" and a.ledger:
        g = empty_graph()
        ok, log = import_ledger(g, a.ledger)
        if not ok:
            sys.exit("\n".join(log))
        print(json.dumps(state(g), indent=1))
    elif a.cmd == "hook":
        if not store.exists():
            return
        try:
            req = json.load(sys.stdin).get("prompt", "")
        except ValueError:
            return
        out = search(store.load(), req, a.budget)
        sig = correction_signals(req)
        if sig:
            out = (out + "\n" if out else "") + SIGNAL_NOTE % ", ".join(sig)
        if out:
            print(out)
    elif a.cmd == "compact":
        g = store.load()
        plan = compact_plan(g, a.cap)
        print(describe_plan(g, plan))
        if plan and a.write:
            apply_compact(g, plan)
            store.save()
            print("written")
        elif plan:
            print("(plan only: show it to the user, then run again with --write)")
    else:
        g = store.load()
        if a.cmd == "search":
            print(search(g, a.request, a.budget) or "no lessons apply")
        elif a.cmd == "execute":
            raw = sys.stdin.read() if a.ops == "-" else a.ops
            try:
                ops = json.loads(raw)
            except ValueError as exc:
                sys.exit("ops are not valid JSON: %s" % exc)
            ok, log = execute(g, ops)
            if ok:
                store.save()
            print("\n".join(log))
            if not ok:
                sys.exit(1)
        elif a.cmd == "state":
            print(json.dumps(state(g), indent=1))
        elif a.cmd == "report":
            text = report(g)
            with open(os.path.join(store.home, "report.md"), "w", encoding="utf-8") as fh:
                fh.write(text + "\n")
            print(text)
        elif a.cmd == "show":
            print(show(g, a.id))
        elif a.cmd == "export":
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(export(g, a.sensitivity), fh, indent=1, ensure_ascii=False)
            print("exported %d nodes to %s" % (len(g["nodes"]), a.out))
        elif a.cmd == "ledger":
            had = g.get("ledger_id")
            text = to_ledger(g, a.prefix)
            if not had:
                store.save()                             # the ledger's name is made once and kept
            if a.out:
                with open(a.out, "w", encoding="utf-8") as fh:
                    fh.write(text)
                print("%d lines written to %s" % (text.count("\n"), a.out))
            else:
                print(text, end="")
        elif a.cmd in ("share", "import", "review", "forget", "packs"):
            try:
                sys.exit(sharing(store, g, a))
            except (ValueError, OSError) as exc:
                sys.exit("not done: %s" % exc)
        elif a.cmd == "import-ledger":
            ok, log = import_ledger(g, a.file)
            if ok:
                store.save()
            print("\n".join(log) or "no ledger lines found")


if __name__ == "__main__":
    main()
