"""Token cost of the two call protocol on an 80 lesson example store (tokens estimated at four characters each).

Run: python3 examples/bench.py   (also rewrites examples/graph.example.json)
"""
import json, random, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import observer as ob
random.seed(3)
projects = ["Billing API","Web App","Docs Site","Mobile App","Data Pipeline","Auth Service","Design System","Marketing Site","CLI Tool","Infra","Analytics","Search Service"]
verbs = ["deploy","migrate","refactor","update","fix","rename","test","release","review","document"]
objs = ["schema","readme","config","build","tests","env vars","dependencies","changelog","routes","styles","cache","logs"]
g = ob.empty_graph()
ops=[{"op":"entity","name":p,"aliases":[p.split()[0].lower()]} for p in projects]
ops+= [{"op":"entity","name":"Docs Site","confusable_with":["Marketing Site"]},{"op":"entity","name":"Web App","confusable_with":["Mobile App"]}]
for i in range(80):
    p=random.choice(projects); v=random.choice(verbs); o=random.choice(objs)
    ops.append({"op":"record","triggers":["%s %s"%(v,o)],"about":[p],"guard":random.choice(ob.GUARDS[:3]),
     "mistake":"a request to %s the %s of %s also changed a neighbouring project and skipped the check that would have caught it"%(v,o,p),
     "rule":"before you %s the %s, name %s as the only target, run its checks, and ask if another project is involved"%(v,o,p)})
ops+=[{"op":"pattern","text":"writes long loosely structured prompts; short prompts lose scope","triggers":["*"]}]
ops+=[{"op":"pattern","text":"prefers a diagnostic before any fix","triggers":["fix"]}]
ok,_=ob.execute(g,ops); assert ok
t=lambda s: ob.est_tokens(s)
graph=json.dumps(g, indent=1)
ledger="\n".join("%s | %s | %s | %s | %s | s0 r0 | 2026-12-08"%(i,n["guard"],"; ".join(n["triggers"]),n["mistake"],n["rule"]) for i,n in g["nodes"].items() if n["kind"]=="lesson")
skill=open(os.path.join(HERE, "..", "SKILL.md")).read()
tools=json.dumps(ob.TOOLS)
print("skill_md", t(skill)); print("mcp_tools", t(tools)); print("graph_json", t(graph)); print("flat_ledger", t(ledger))
qs=["update the readme of the billing api","fix the cache in the web app","write a cover letter","deploy the docs site","rename routes in the analytics service"]
for q in qs:
    out=ob.search(g,q); print("search", repr(q), t(out), "lines", len(out.splitlines()) if out else 0)
json.dump(g, open(os.path.join(HERE, "graph.example.json"), "w"), indent=1)
