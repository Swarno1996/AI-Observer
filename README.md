<p align="center">
  <img src="assets/lighthouse.jpg" alt="Plate I, the lighthouse: a lighthouse on a headland throws one beam across the sea onto three rocks on a ship's course; each rock is a past mistake with a buoy beside it showing its guard (note, check, ask, stop); one rock has a wreck marked as a relapse; the ship's red dashed course bends round the lit rocks; a legend shows the four buoys and a staircase of five tiers" width="100%" />
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2a2018?style=flat" alt="MIT" /></a>
  &nbsp;
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/version-2.0.0-9a2a1c?style=flat" alt="Version 2.0.0" /></a>
  &nbsp;
  <img src="https://img.shields.io/badge/python-standard%20library-2a2018?style=flat" alt="Standard library Python" />
</p>

**AI Observer** is a Claude skill that remembers Claude's mistakes and what fixed them, checks every new request against that record, and stops before the same mistake happens twice. It keeps the record as a small graph and hands Claude only the part a request needs, so growing the record does not grow the cost of every chat.

A model forgets between chats. It also takes a short prompt at face value: "improve the mapper" can send it into the wrong repo even when the same thing went wrong yesterday. The Observer charts that rock once. Next time the words come up, the lesson comes back with its guard, and Claude asks "which repo?" before touching anything.

## Two calls, never the whole store

Cloudflare's API MCP server serves thousands of endpoints through two tools, `search` and `execute`, instead of one tool per endpoint, so the model's context holds about a thousand tokens of tools however large the API grows. The Observer uses the same shape for memory:

| Call | Does | Returns |
|---|---|---|
| `search "<request>"` | matches the request against lesson triggers, project names and their aliases, then follows the graph up to two hops (a lesson about a project, a lesson about a project that is easily confused with it) | the lessons, patterns and confusable names that apply, ranked, cut at a token budget |
| `execute <ops>` | checks a batch of ops, then applies all of them or none | what changed, xp earned, level and tier changes |

The graph follows the Graphify method: one JSON graph, a scoped subgraph per question instead of reading files, statuses on everything that was concluded rather than stated, and a human report (`report.md`) beside it.

Measured on an example store of 80 lessons, 12 projects and 2 patterns (`examples/bench.py`, tokens estimated at four characters each):

| Read | Tokens |
|---|---|
| the whole graph | about 14,600 |
| the same lessons as a flat ledger | about 6,100 |
| one `search` for a request that touches a project | 245 to 311 |
| one `search` for an unrelated request | 32 |
| SKILL.md, read when the skill loads | about 830 |
| the MCP tool list | about 200 |

## Lessons that change

Knowledge gets corrected, so lessons do too:

- `amend` makes a lesson more precise and keeps every earlier wording as a version.
- `supersede` replaces a lesson with a broader one; the new lesson inherits the old one's saves, relapses and history, and the old one is never returned again.
- `relapse` records that a mistake happened despite its lesson: the guard moves up a step (note, check, ask, stop) and the triggers that were missed are added.
- `reject` retires a lesson that was wrong.

Lessons the user states start CONFIRMED. Lessons Claude concludes on its own (a loop it broke, a fix it found) start INFERRED and show with a `?` until they hold twice or the user confirms them.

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

## Install

```bash
git clone https://github.com/Swarno1996/-AI-Observer ai-observer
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

## Works with

- **Atlas Mapper:** `observer.py export` writes the graph as an ai-blueprint, which Atlas Mapper can validate, map beside your skills and merge into another account.
- **The Observer app:** the same trust statuses and the same idea, that knowledge lives in a graph outside the model, in a Claude skill instead of a program on your computer.

## Limits

- Matching is by words and aliases, not meaning. A lesson fires when its trigger words appear; choose triggers in the words you actually type.
- On claude.ai without an MCP connector the record lives in one memory file that is read whole once per chat; the savings above need the MCP server or a shell.
- A skill loads when its description matches the request. For steady use, add an instruction to use it at the start of every task.
- Nothing here retrains the model. The learning is the graph.

## Tests

```bash
python3 -m unittest discover -s tests
```

MIT. The plate is drawn with `assets/source/inkkit.py` from Atlas Mapper.
