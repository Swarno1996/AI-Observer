<p align="center">
  <img src="assets/lighthouse.jpg" alt="Plate I, the lighthouse: a lighthouse on a headland throws one beam across the sea onto three rocks on a ship's course; each rock is a past mistake with a buoy beside it showing its guard (note, check, ask, stop); one rock has a wreck marked as a relapse; the ship's red dashed course bends round the lit rocks; a legend shows the four buoys and a staircase of five tiers" width="100%" />
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2a2018?style=flat" alt="MIT" /></a>
  &nbsp;
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/version-2.4.1-9a2a1c?style=flat" alt="Version 2.4.1" /></a>
  &nbsp;
  <img src="https://img.shields.io/badge/python-standard%20library-2a2018?style=flat" alt="Standard library Python" />
</p>

**AI Observer** is a skill for Claude and other AI tools that remembers the model's mistakes and what fixed them, checks every new request against that record, and stops before the same mistake happens twice. It keeps the record as a small graph and hands Claude only the part a request needs, so growing the record does not grow the cost of every chat.

A model forgets between chats. It also takes a short prompt at face value: "deploy the site" can send it into the wrong repo even when the same thing went wrong yesterday. The Observer charts that rock once. Next time the words come up, the lesson comes back with its guard, and Claude asks "which repo?" before touching anything.

## Two calls, never the whole store

Cloudflare's API MCP server serves thousands of endpoints through two tools, `search` and `execute`, instead of one tool per endpoint, so the model's context holds about a thousand tokens of tools however large the API grows. The Observer uses the same shape for memory:

| Call | Does | Returns |
|---|---|---|
| `search "<request>"` | matches the request against lesson triggers, project names and their aliases, then follows the graph up to two hops (a lesson about a project, a lesson about a project that is easily confused with it) | the lessons, patterns and confusable names that apply, ranked, cut at a token budget |
| `execute <ops>` | checks a batch of ops, then applies all of them or none | what changed, xp earned, level and tier changes |

The graph is built the Atlas Mapper way. A request gets back only the part of the graph it needs, inside a token budget, as Atlas Mapper's `query` returns only the lines a question needs. Every change is kept in an event log. The whole graph exports as an Atlas Mapper ai-blueprint with Atlas Mapper's own node ids, so Atlas Mapper can validate it, map it beside your skills and merge it into another account. A short `report.md` sits beside the graph for people.

Measured on an example store of 80 lessons, 12 projects and 2 patterns (`examples/bench.py`, tokens estimated at four characters each):

| Read | Tokens |
|---|---|
| the whole graph | about 14,600 |
| the same lessons as a flat ledger | about 6,100 |
| one `search` for a request that touches a project | 242 to 253 |
| one `search` for an unrelated request | 36 |
| SKILL.md, read when the skill loads | about 2,400 |
| the MCP tool list | about 270 |

## Lessons that change

Knowledge gets corrected, so lessons do too:

- `amend` makes a lesson more precise and keeps every earlier wording as a version.
- `supersede` replaces a lesson with a broader one; the new lesson inherits the old one's saves, relapses and history, and the old one is never returned again.
- `relapse` records that a mistake happened despite its lesson: the guard moves up a step (note, check, ask, stop) and the triggers that were missed are added.
- `reject` retires a lesson that was wrong.

Lessons the user states start CONFIRMED. Lessons Claude concludes on its own (a loop it broke, a fix it found) start INFERRED and show with a `?` until they hold twice or the user confirms them.

## Noticing a mistake, and asking before writing

A correction is a sign, not proof; the person can be wrong too. So nothing is recorded just because someone said "wrong":

1. **Notice.** In Claude Code (the prompt hook) and the chat bridge, a small detector in code flags messages that sound like a correction: "no", "wrong", "again", "I said", "why did you", "not what I asked", undo or revert, and a few more. It costs nothing until it fires, and then adds one note. On claude.ai, where there is no hook, the same signs are listed in the skill.
2. **Check.** The model looks at the evidence: the build, the file, the output, what was said before.
3. **Decide.** Its own mistake: it fixes it and proposes the lesson. The evidence says it was right: it shows the evidence once and asks; if you still want the rule, it is stored as your preference, not as its mistake. Unclear: one question.
4. **Ask before writing.** At first every write to the record is shown as the exact line and waits for your yes, edit or no.

The asking shrinks as trust is earned. Every yes and no is counted; judgement is the share of proposals you accepted.

| Autonomy | Earned by | Asks for |
|---|---|---|
| ask | the start | every write |
| ask-new | tier III, 10 proposals, judgement 80% | new lessons and changes; saves and relapses are written and reported |
| report | tier V, 20 proposals, judgement 90% | nothing; each change is reported in one sentence and can be undone |

A run of refusals drops it back to asking, and "always ask" pins it there.

## Rewards and tiers

Every xp point comes from a recorded event: a lesson from the user 10, an observed lesson 4 (6 more when confirmed), a save 5, an amend or supersede 3. Level rises with xp. Tiers also need discipline, the share of saves against relapses, so a long list of lessons that never hold stays at tier 1, and relapses can bring a tier down.

| Tier | Level | Discipline | Saves |
|---|---|---|---|
| I | 1 | | |
| II | 3 | 50% | 1 |
| III | 6 | 70% | 5 |
| IV | 10 | 80% | 15 |
| V | 15 | 90% | 40 |

After every change the Observer writes `state.json`. The [Personality](https://github.com/Swarno1996/Personality) skill reads it and gives the growth a voice and a face; the Observer itself has none.

## Share a ledger

What one person's AI got wrong can keep another's from doing the same. A ledger leaves as one pack file:

| Say | What happens |
|---|---|
| "Export my lesson ledger for my other account." | The whole record goes into one file: lessons, saves, level and history. Import it there and it continues where it was. |
| "Make a pack of our release lessons for the team." | You choose the lessons. They go in general words, without project names, your habits or the stories behind them, and you read the result before it is written. |
| "Import this ledger." | You see a plan first. A lesson you already have is skipped, a close one waits for your decision, and the rest come in as claims that must hold here twice before they count as confirmed. |

Imported lessons never outrank yours, cannot stop the work, bring no xp, and leave again with one command. Two ledgers never mix up their numbers: your L1 stays your L1. The same format carries the design ledger of [Design Atlas](https://github.com/Swarno1996/Design-Atlas), and each skill takes only its own entries, so one file can hold both. Commands: [`references/ops.md`](references/ops.md).

## Install

```bash
git clone https://github.com/Swarno1996/AI-Observer ai-observer
python3 ai-observer/scripts/observer.py init
claude mcp add ai-observer -- python3 /path/to/ai-observer/scripts/observer.py serve
```

Then add the folder as a skill. Claude Desktop, the prompt hook for Claude Code, claude.ai and other agents: [`references/setup.md`](references/setup.md). All ops and fields: [`references/ops.md`](references/ops.md).

```bash
python3 scripts/observer.py execute '[{"op":"entity","name":"Site Repo","aliases":["site"],"confusable_with":["Docs Repo"]},
  {"op":"record","triggers":["deploy site"],"about":["Site Repo"],"mistake":"deployed the docs repo","rule":"ask which repo before deploying"}]'
python3 scripts/observer.py search "deploy the site"
```

```
OBSERVER level 1 tier 1 | 1 lesson(s), 0 pattern(s)
L1 [ASK] ask which repo before deploying | was: deployed the docs repo | words: deploy site; about Site Repo | s0 r0 v1
easily confused: Site Repo / Docs Repo
short prompt (3 words): confirm scope in one line before changing anything
```

## With other AI tools

The record is one folder (`~/.observer`), and every tool reaches it through the same two calls, so lessons learned in one tool hold in the others.

| Tool | How it connects |
|---|---|
| Claude Code, Claude Desktop | the skill plus `observer.py serve` (MCP over stdio) |
| Cursor, LM Studio, Codex CLI, Gemini CLI, other MCP hosts | add `python3 /path/to/ai-observer/scripts/observer.py serve` to the tool's MCP server list |
| ChatGPT | developer mode takes remote MCP servers over HTTPS: run `observer.py serve --http 8765 --token <secret>` behind an HTTPS tunnel and give ChatGPT `https://<your-host>/<secret>/mcp`. Or a Custom GPT action built from `/openapi.json`, with the secret as its bearer key |
| Ollama | Ollama calls tools but has no MCP of its own: `python3 scripts/chat.py --model llama3.1` talks to Ollama on your computer with the Observer built in. An MCP client for Ollama works too |
| Any OpenAI compatible API (OpenAI, LM Studio, vLLM, Groq) | `scripts/chat.py --base-url <url> --model <name>`; the key comes from `OPENAI_API_KEY` |
| Your own code | `observer.py tools --format openai` (or `anthropic`, `gemini`, `mcp`) prints the tool definitions; send each call to `observer.py execute` or `search` |
| Agents that read AGENTS.md | `observer.py prompt --target agents >> AGENTS.md` |
| Models without tool calling | `chat.py --no-tools`: lessons still arrive before every request, and you record them with `/lesson triggers \| mistake \| rule` |

`observer.py prompt` prints the protocol as a system prompt for any model. Serving over HTTP refuses to listen beyond your computer without a token; anything you expose to the internet should sit behind HTTPS. Which ChatGPT plans allow write tools changes over time: check OpenAI's developer mode guide.

**Hand in hand with Personality.** `serve --personality /path/to/personality` adds a fourth tool, `persona`, so any MCP host gets the persona with the record. `chat.py --personality /path/to/personality` puts the persona in the system prompt and rebuilds it whenever the level or tier changes, so the persona grows inside Ollama or GPT the same way it does in Claude.

```bash
python3 scripts/chat.py --model llama3.1 --personality ../personality
```

## Works with

- **Atlas Mapper:** `observer.py export` and every pack are ai-blueprint files, which Atlas Mapper can validate, map beside your skills and merge.
- **Design Atlas:** its design ledger remembers which looks held; this one remembers which mistakes not to repeat. Packs of both use one format.
- **The Observer app:** the trust statuses CONFIRMED, INFERRED and REJECTED come from it (SUPERSEDED is new here), and so does the idea that knowledge lives in a graph outside the model, here as a skill instead of a program on your computer.

## Limits

- Matching is by words and aliases, not meaning. A lesson fires when its trigger words appear; choose triggers in the words you actually type.
- On claude.ai without a connector the record lives in one memory file that is read whole once per chat; the savings above need the MCP server, the HTTP server or a shell.
- `chat.py` was tested against a stand-in OpenAI compatible server, not against every model. Small local models follow the protocol less reliably than large ones; `--no-tools` keeps the lessons working when tool calls do not.
- A skill loads when its description matches the request. For steady use, add an instruction to use it at the start of every task.
- The checks on imported packs catch known shapes, not every trick. Import from people you trust and read the plan.
- Nothing here retrains the model. The learning is the graph.

## Tests

```bash
python3 -m unittest discover -s tests
```

MIT. The plate is drawn with `assets/source/inkkit.py` from Atlas Mapper.
