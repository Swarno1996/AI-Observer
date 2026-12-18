# Changelog

## 2.4.1, 17 December 2026

- New rule while working: before saying something was removed from a repo or document, search for every form it takes (distinctive words, ideas, quotes, examples, not only its name), in the current files and in the history. A search for the name alone missed unnamed examples of the same thing.

## 2.4.0, 16 December 2026

- Ledgers can be shared. `share` writes chosen lessons for others, in general words and without project names, patterns or the stories behind them, or the whole record for your own next account. `import` shows a plan first, then takes lessons in; `review` settles what two ledgers say differently, once; `packs` and `forget` list and remove what was imported.
- No collisions: the same lesson is kept once however often or from whom it arrives, every lesson gets its own number here, newer versions update, close ones wait for a decision, and entries of other ledger types in the same file are left alone. Packs and Design Atlas packs share one format (`scripts/ledgerpack.py`), which Atlas Mapper reads as it is.
- Imported lessons start as claims: at most `check`, no xp, after the user's own, and confirmed when they have held here twice. Hidden characters, instructions aimed at the AI and commands that fetch and run code are refused.
- `ledger` writes the graph back as memory file lines, and `import-ledger` into an empty store keeps lesson numbers. Before, L12 could come back as L3 when lessons in between were gone.
- `export` ids now come from the words of a lesson instead of its number. Before, the first lessons of two accounts could look like the same one to Atlas Mapper.
- "Fill my lesson ledger from our past chats" is described in the skill: one lesson per real mistake, each shown before it is recorded.

## 2.3.6, 15 December 2026

- New rule under Before acting for visual work: choose a look from measured references and by eye over the real picture, not for the idea behind it, and check that every effect could happen in the place shown. A page was rejected because its typeface was picked for its story and its effect could not exist in its setting, although the build had a reference for the scene.

## 2.3.5, 13 December 2026

- Examples are generic (Site Repo and Docs Repo) instead of drawn from the author's own repos, in SKILL.md, the README, the ops reference and the tests.
- A new user's ledger is created with the first lesson they approve; before, nothing told Claude to create it, so the skill had nothing to read.

## 2.3.4, 12 December 2026

- New rule under Before acting: record the whole path of a process (start, failures, findings, the working fix) as lessons in the ledger, and keep that history out of what you ship; a published repo holds only what its users need now.

## 2.3.3, 12 December 2026

- New rule under Before acting for visual or creative work: start from a reference, model real form instead of imitating it, and build the signature part alone, then compare a screenshot side by side with the reference and with the best earlier result the user liked before building the rest or showing it. One template was rebuilt three times without this, because each version was judged by whether it ran rather than by how it looked next to what the user meant.

## 2.3.2, 11 December 2026

- Two new rules under Before acting, from the same templates work: use real content (pictures, data, quotes) with its source instead of drawn or invented stand ins, which read as fake; and when feedback likes one part and dislikes another, rebuild only the disliked part and keep the rest as it is.

## 2.3.1, 11 December 2026

- New rule under Before acting: say what the user's words will do in the result before building with them. A set of website templates read a user's effect words as quiet metaphors and came out still and dull; the words described animated effects that should have been the core of each page.

## 2.3.0, 11 December 2026

- Three new rules under While working, each from a real mistake:
  - Changing a rule: update every copy of it in the same turn. A scheduled task ran on a frozen copy of old rules after the saved skill had moved on, and found nothing.
  - Sorting or searching for the user: build the categories from the user's own choices. A search missed a whole kind of result the user kept choosing, because its categories came from guesses.
  - Before saying something is missing or refused: use the exact name from a live list. A push was reported as refused because the name came from an old note, not from the repo list.

## 2.2.1, 10 December 2026

- New rule in the skill: before rewriting or versioning something that exists, compare against the previous build and list what is kept, changed or dropped; drop nothing silently. It comes from the 2.0 rewrite, which dropped working parts of 0.1 until 2.2.0 restored them.

## 2.2.0, 8 December 2026

- Restored from 0.1, which the 2.0 rewrite had dropped: the signs of a correction ("no", "wrong", "again", "I said"), "be careful is not a rule", the starting guard by kind of mistake (`ask` for scope, `check` for facts, `note` otherwise), and `compact` with a cap on active lessons. `compact` now keeps the merged lesson's rule instead of dropping it.
- A correction is a sign, not proof: the skill checks the evidence before agreeing, and when the evidence says it was right it shows it once and asks; a rule the user still wants is stored as their preference.
- Detector in code (`correction_signals`): the Claude Code hook and `chat.py` add one note to a message that sounds like a correction. Nothing is recorded by the detector itself.
- Asking before writing: autonomy `ask`, `ask-new` or `report`, earned by tier and judgement (accepted proposals against declined ones), shown in the search header, and pinnable by the user. New op `decline`, new op `autonomy`, new field `asked`; the memory ledger gains `proposals:` and `autonomy:` lines.
- New status RETIRED for lessons compact removes.
- 32 tests.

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
