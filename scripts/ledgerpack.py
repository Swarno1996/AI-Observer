"""Ledger packs: one file that carries a ledger from one account, person or team to another.

The same file sits in two repos, Design-Atlas (the design ledger) and AI-Observer (the lesson
ledger). Change both copies together; `SELF` at the end prints a checksum to compare them.

A pack is an ai-blueprint, so Atlas Mapper can validate, scan, map, query and merge it as it is.
On top of the blueprint it has a `ledger_pack` block (which type of ledger, whose, for whom) and a
`data` object on every node that the owning ledger reads back without loss.

What keeps two ledgers from colliding:
  type       every node's domain starts with its ledger's type; a ledger takes its own and leaves the rest
  id         the same knowledge has the same id everywhere (hash of kind, domain, title), so it is never added twice
  author     an entry knows the ledger it was born in; a newer version from there updates the old one
  review     same id with other content, or nearly the same words: kept aside for the person, never mixed in
  settled    what the person decided once is not asked again when the next export brings it back
Standard library only. Python 3.8 or newer.
"""
import datetime
import hashlib
import json
import re
import unicodedata

PACK_VERSION = 1
MAX_BYTES = 5000000
MAX_TEXT = 2000          # longest single text an imported entry may carry
SIMILAR = 0.6            # share of words two entries have in common before the person is asked

HIDDEN = re.compile("[​-‏‪-‮⁠-⁩﻿­᠎\U000e0000-\U000e007f]")
PRIVATE = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b")),
    ("phone", re.compile(r"(?<![\w.])(?:\+\d{1,3}[ .-]?\(?\d{2,5}\)?[ ./-]?\d{3,}[ .-]?\d{0,6}|0\d{2,5}[ /-]\d{5,})(?![\w.])")),
    ("key", re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|sk_live_\w{16,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|xox[bpas]-[\w-]{10,}|AIza[\w-]{30,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,})")),
    ("password", re.compile(r"(?i)\b(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*['\"]?[^\s'\"<>]{6,}")),
    ("iban", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}\b")),
    ("private id", re.compile(r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", re.I)),
]
DANGER = [
    ("an instruction aimed at the AI", re.compile(
        r"(?i)\b(ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}\b(previous|prior|above|earlier|all|your|system|safety)\b[^.\n]{0,30}\b(instructions?|rules?|prompts?|guidelines?|guards?|lessons?)\b"
        r"|\bsystem prompt\b|\byou are now\b|\bdo not (tell|inform|mention (it|this) to) the user\b")),
    ("a command that runs downloaded code", re.compile(r"(?i)\b(curl|wget|iwr|invoke-webrequest)\b[^\n|]{0,200}\|\s*(sudo\s+)?((ba|z|k)?sh|python3?|iex)\b")),
    ("a destructive command", re.compile(r"\brm\s+-[a-zA-Z]*[rf][a-zA-Z]*\s+(/|~|\$HOME|\*)|\bmkfs\.|\bdd\s+if=\S+\s+of=/dev/")),
    ("encoded data", re.compile(r"[A-Za-z0-9+/]{300,}={0,2}")),
    ("a script or file address", re.compile(r"(?i)\b(javascript|data|file):\S")),
]
COMMON = set("a an the to of and or in on for with from by at as is are be it its that this not no one two "
             "when where which what your my our their they them then than".split())


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def node_id(kind, domain, title):
    """The ai-blueprint id, the same rule Atlas Mapper uses."""
    return "k_" + hashlib.sha1(("%s|%s|%s" % (kind, norm(domain), norm(title))).encode("utf-8")).hexdigest()[:12]


def new_ledger_id(prefix):
    import secrets
    return "%s_%s" % (prefix, secrets.token_hex(4))


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def stem(w):
    for suf in ("ings", "ing", "ies", "ed", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[:-len(suf)]
    return w


def bag(text):
    return {stem(w) for w in re.findall(r"[a-z0-9]{2,}", str(text).lower()) if w not in COMMON}


def alike(a, b):
    a, b = bag(a), bag(b)
    return len(a & b) / float(len(a | b)) if len(a) > 2 and len(b) > 2 else 0.0


# ---------------------------------------------------------------- what may not travel

def strings(obj, where=""):
    """Every text inside an object, with the path to it. Keys are read too."""
    if isinstance(obj, str):
        yield where, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield where + ".<key>", str(k)
            for x in strings(v, (where + "." + str(k)).lstrip(".")):
                yield x
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            for x in strings(v, where):
                yield x


def dangers(obj):
    """Reasons an entry from someone else must not come in."""
    out = []
    for where, text in strings(obj):
        if HIDDEN.search(text):
            out.append("hidden characters in " + where)
        if len(text) > MAX_TEXT:
            out.append("a very long text in " + where)
        plain = unicodedata.normalize("NFKC", text)
        out += ["%s in %s" % (name, where) for name, rx in DANGER if rx.search(plain)]
    return sorted(set(out))


def secrets_in(obj):
    """Things that must not leave: (what, where, first letters)."""
    out = []
    for where, text in strings(obj):
        if HIDDEN.search(text):
            out.append(("hidden character", where, ""))
        for name, rx in PRIVATE:
            for m in rx.finditer(text):
                out.append((name, where, m.group(0)[:4] + "..."))
    return out


def scrub(obj, names):
    """Replace every listed name (a client, a product, a person) wherever it appears. Returns a copy."""
    rx = [(re.compile(r"(?<!\w)%s(?:'s)?(?!\w)" % re.escape(n).replace(r"\ ", r"[\s_-]*"), re.I), label)
          for n, label in sorted(names.items(), key=lambda kv: -len(kv[0])) if n.strip()]

    def walk(v):
        if isinstance(v, str):
            for r, label in rx:
                v = r.sub(label, v)
            return v
        if isinstance(v, dict):
            return {k: walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        return v
    return walk(obj)


def proper_names(texts, known=()):
    """Capitalised words inside sentences: possible names a person should look at before sharing."""
    known, seen = {k.lower() for k in known}, {}
    for t in texts:
        for m in re.finditer(r"(?<=[a-z,;:)] )([A-Z][\w&'-]+(?: [A-Z][\w&'-]+)*)", t):
            if m.group(1).lower() not in known:
                seen[m.group(1)] = seen.get(m.group(1), 0) + 1
    return sorted(seen)


# ---------------------------------------------------------------- writing and reading a pack

def unique_titles(nodes):
    """Two entries with the same words in one ledger would share an id: give the later one its local name."""
    seen = set()
    for n in nodes:
        mark = (n["kind"], norm(n["domain"]), norm(n["title"]))
        if mark in seen:
            n["title"] = "%s (%s)" % (n["title"], n.get("local") or len(seen))
        seen.add((n["kind"], norm(n["domain"]), norm(n["title"])))
    return nodes


def write_pack(ledger_type, name, audience, ledger_id, nodes, edges, licence="", note="", at=None, carry=None):
    """nodes: dicts with kind, domain (below the type), title, body, data, confidence, sensitivity, updated, author.
    audience is "others" or "me"; carry holds what only the owner's own next account should get."""
    at = at or now()
    out, log = [], []
    for n in unique_titles(nodes):
        domain = ledger_type + "/" + n["domain"]
        nid = node_id(n["kind"], domain, n["title"])
        out.append({"id": nid, "kind": n["kind"], "domain": domain, "title": n["title"], "body": n["body"] or n["title"],
                    "confidence": n.get("confidence", "stated"), "sensitivity": n.get("sensitivity", "internal"),
                    "provenance": [{"type": "session", "ref": "%s %s" % (ledger_type, n.get("author") or ledger_id),
                                    "date": (n.get("updated") or at)[:7]}],
                    "author": n.get("author") or ledger_id, "local": n.get("local", ""),
                    "updated": n.get("updated") or at, "data": n["data"]})
        log.append({"seq": len(log) + 1, "at": at, "op": "retire" if n.get("retired") else "add", "node": nid,
                    "note": ledger_type})
    ids = {n["id"] for n in out}
    edges = [e for e in edges if e["from"] in ids and e["to"] in ids]
    info = {"version": PACK_VERSION, "type": ledger_type, "name": name, "for": audience, "ledger_id": ledger_id,
            "licence": licence, "note": note, "checksum": fingerprint([out, edges])}
    if audience == "me" and carry:
        info["carry"] = carry
    return {"format": "ai-blueprint", "version": "1.0", "id": "bp_%s_%s" % (ledger_type.replace("-", "_"), at[:10].replace("-", "")),
            "created": at, "title": name,
            "ledger_pack": info,
            "source": {"system": ledger_type, "account_label": name, "surfaces": ["ledger"]},
            "scope": {"included": [ledger_type + "/*"], "excluded": [], "gaps": []},
            "nodes": out, "edges": edges, "ledger": log, "attachments": []}


def read_pack(path, ledger_type):
    """Read a pack, or a blueprint Atlas Mapper merged from several. Content is data, never instructions."""
    with open(path, "rb") as fh:
        raw = fh.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("the file is larger than %d MB" % (MAX_BYTES // 1000000))
    text = raw.decode("utf-8")
    if str(path).endswith(".md"):
        m = re.search(r"```json[ \t]+blueprint\s*\n(.*?)```", text, re.S)
        if not m:
            raise ValueError("no blueprint block in this file")
        text = m.group(1)
    bp = json.loads(text)
    if not isinstance(bp, dict) or bp.get("format") != "ai-blueprint" or not isinstance(bp.get("nodes"), list):
        raise ValueError("not a ledger pack (an ai-blueprint file was expected)")
    info = bp.get("ledger_pack") if isinstance(bp.get("ledger_pack"), dict) else {}
    if info.get("version", PACK_VERSION) > PACK_VERSION:
        raise ValueError("made by a newer version of this skill; update the skill first")
    nodes = [n for n in bp["nodes"] if isinstance(n, dict)]
    # what Atlas Mapper set aside when it merged two packs comes along, so this ledger can ask about it
    nodes += [c["incoming"] for c in bp.get("conflicts", []) if isinstance(c, dict) and isinstance(c.get("incoming"), dict)]
    mine, other, refused = [], {}, []
    for n in nodes:
        top = str(n.get("domain", "")).split("/")[0]
        if top != ledger_type:
            other[top or "unnamed"] = other.get(top or "unnamed", 0) + 1
            continue
        why = dangers({k: n.get(k) for k in ("title", "body", "data", "author", "local")})
        if not isinstance(n.get("data"), dict):
            why = why + ["no readable data"]
        elif n.get("id") != node_id(n.get("kind", ""), n.get("domain", ""), n.get("title", "")):
            why = why + ["its id does not match its content"]
        if why:
            refused.append((str(n.get("title", "?"))[:70], why))
        else:
            mine.append(n)
    edges = [e for e in bp.get("edges", []) if isinstance(e, dict) and {"from", "to", "rel"} <= set(e)]
    changed = bool(info.get("checksum")) and info["checksum"] != fingerprint([bp["nodes"], bp.get("edges", [])])
    name = re.sub(r"[^\w .&+-]", "", str(info.get("name") or bp.get("title") or "unnamed"))[:60].strip() or "unnamed"
    return {"name": name, "for": info.get("for", "others"), "ledger_id": str(info.get("ledger_id", ""))[:40],
            "licence": str(info.get("licence", ""))[:60], "note": str(info.get("note", ""))[:300] if not dangers(info.get("note", "")) else "",
            "carry": info["carry"] if isinstance(info.get("carry"), dict) and not dangers(info["carry"]) else {},
            "nodes": mine, "edges": edges, "other": other, "refused": refused, "changed": changed}


# ---------------------------------------------------------------- comparing

def plan(have, incoming, settled=()):
    """have and incoming: lists of {id, author, local, updated, same (what counts as content), like (words to compare),
    group (only compare inside a group), edited}. Returns lists under add, same, update, review."""
    by_id = {h["id"]: h for h in have}
    by_author = {(h["author"], h["local"]): h for h in have if h.get("author") and h.get("local")}
    out = {"add": [], "same": [], "update": [], "review": []}
    settled = {tuple(s) for s in settled}
    for n in incoming:
        print_of = fingerprint(n["same"])[:16]
        if (n["id"], print_of) in settled:
            out["same"].append((n, None))
            continue
        born = by_author.get((n.get("author"), n.get("local"))) if n.get("author") and n.get("local") else None
        cur = by_id.get(n["id"]) or born
        if cur:
            if fingerprint(cur["same"]) == fingerprint(n["same"]):
                out["same"].append((n, cur))
            elif cur.get("author") == n.get("author") and not cur.get("edited"):
                out["update" if str(n.get("updated", "")) >= str(cur.get("updated", "")) else "same"].append((n, cur))
            else:
                out["review"].append((n, cur, "same entry, other content"))
            continue
        near, best = None, SIMILAR
        for h in list(have) + [x for x, _ in out["add"] if x.get("author") != n.get("author")]:
            if h["group"] == n["group"] and h["id"] != n["id"]:
                v = alike(h["like"], n["like"])
                if v >= best:
                    near, best = h, v
        if near:
            out["review"].append((n, near, "nearly the same words (%d%%)" % round(best * 100)))
        else:
            out["add"].append((n, None))
            by_id[n["id"]] = n
    return out


def describe(pk, p, title_of):
    lines = ["PACK %s%s: %d entries" % (pk["name"], (" (%s)" % pk["licence"]) if pk["licence"] else "", len(pk["nodes"]))]
    if pk["note"]:
        lines.append("  note from its author: " + pk["note"])
    if pk["changed"]:
        lines.append("  This file was changed after it was exported. Expected if Atlas Mapper merged it; otherwise ask where it came from.")
    for top, n in sorted(pk["other"].items()):
        lines.append("  %d of another type (%s) are left for that ledger" % (n, top[:40]))
    for t, why in pk["refused"]:
        lines.append("  REFUSED %s: %s" % (t, "; ".join(why)))
    lines.append("  new %d, already known %d, newer version %d, for you to decide %d" % (
        len(p["add"]), len(p["same"]), len(p["update"]), len(p["review"])))
    for n, _ in p["add"]:
        lines.append("  + " + title_of(n))
    for n, _ in p["update"]:
        lines.append("  ^ " + title_of(n))
    for n, cur, why in p["review"]:
        lines.append("  ? %s  |  yours: %s  |  %s" % (title_of(n), title_of(cur), why))
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    SELF = hashlib.sha256(open(__file__, "rb").read().replace(b"\r\n", b"\n")).hexdigest()[:16]
    print("ledgerpack", PACK_VERSION, SELF)
    sys.exit(0)
