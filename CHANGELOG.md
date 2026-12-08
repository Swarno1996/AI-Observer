# Changelog

## 2.1.1, 8 December 2026

- The README, the ops reference and this changelog credit the graph method to Atlas Mapper and name only what the code takes from it: the token budgeted query, the event log, and the ai-blueprint export with Atlas Mapper's node ids (checked: the ids match Atlas Mapper's `node_id`, and its `validate` passes on an export).
- Trust statuses: CONFIRMED, INFERRED and REJECTED are credited to the Observer app; SUPERSEDED is marked as new here.
- New step in the skill, Before you write about the work: open the build and check it before a README, changelog, doc, answer or commit names a source, method, number or feature.

## 2.1.0, 8 December 2026

- Works with other AI tools, not only Claude. One `call_tool` entry point behind every interface:
  - `serve --http PORT`: MCP over HTTP at `/mcp`, REST at `/search`, `/execute`, `/state`, `/persona`, and `/openapi.json` for Custom GPT actions. A token is required to listen beyond this computer, as a bearer header or as the first part of the path.
  - `tools --format openai|anthropic|gemini|mcp`: tool definitions for function calling.
  - `prompt --target tools|no-tools|agents`: the protocol as a system prompt or an AGENTS.md section.
  - `scripts/chat.py`: a chat loop for any OpenAI compatible API (Ollama, LM Studio, OpenAI), with lessons put in front of every request, tool calls run locally, `/lesson`, `/save`, `/relapse` and `/amend` commands, and `--no-tools` for models without tool calling.
- With the Personality skill: `serve --personality DIR` adds a `persona` tool; `chat.py --personality DIR` keeps the persona in the system prompt and rebuilds it when the level or tier changes.
- Ledger files in the memory file format (`- [stated] L1 | ...`, `xp:` and `P1 | pattern | ...` lines) import, and `state --ledger FILE` computes level and tier from one.
- `execute` accepts ops sent as a JSON string, which small models often do.
- 22 tests, including the HTTP server and the chat bridge against a stand-in model server.

## 2.0.0, 8 December 2026

- Two call protocol in the manner of Cloudflare's Code Mode MCP server: `search` returns only the subgraph a request needs inside a token budget, `execute` applies a validated batch of ops, all or nothing.
- The flat ledger became a graph (`graph.json`): lessons, user patterns and entities, with `confusable_with` and `supersedes` edges, searched in up to two hops and cut to a token budget, the way Atlas Mapper's `query` returns only the lines a question needs.
- Lessons can change: `amend` keeps every earlier wording as a version, `supersede` replaces a lesson with a broader one and carries its record over, `reject` retires it for good.
- Trust statuses from the Observer app: CONFIRMED, INFERRED, REJECTED, SUPERSEDED. Observed lessons stay INFERRED until they hold twice or the user confirms.
- Rewards and tiers: xp from recorded events only; five tiers gated by level, discipline and saves, so relapses can lower a tier. `state.json` is written after every change for the personality skill (repo Swarno1996/Personality).
- MCP server over stdio (`serve`) with three tools: search, execute, state.
- `report` writes report.md for people; `export` writes an ai-blueprint for Atlas Mapper; `import-ledger` brings in a 0.1 ledger.
- Personas moved out into their own skill, personality (repo Swarno1996/Personality).
- 14 tests.

## 0.1.0, 7 December 2026

- First version: one markdown ledger of lessons with guards, a prompt hook, xp and levels, two personas inside the skill.
