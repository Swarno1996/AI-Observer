# Setup

## Claude Code

```bash
python3 scripts/observer.py init                     # ~/.observer/graph.json
claude mcp add ai-observer -- python3 /path/to/ai-observer/scripts/observer.py serve
```

Optional prompt hook, so every request is searched before Claude sees it and a message that may correct Claude gets a note to check the evidence first (prints nothing when neither applies). In `~/.claude/settings.json`:

```json
{"hooks": {"UserPromptSubmit": [{"hooks": [
  {"type": "command", "command": "python3 /path/to/ai-observer/scripts/observer.py hook"}
]}]}}
```

## Claude Desktop

In `claude_desktop_config.json`:

```json
{"mcpServers": {"ai-observer": {"command": "python3", "args": ["/path/to/ai-observer/scripts/observer.py", "serve"]}}}
```

## claude.ai

Upload the skill. Without an MCP connector the ledger lives in one memory file, `observer-ledger.md` (format in `ops.md`). That path reads the whole ledger once per chat, so it saves less than the MCP path; keep it short. A hosted MCP server would bring the two call protocol to claude.ai as a custom connector; the server here speaks stdio only.

A skill loads when its description matches the request. To make it steady, add to your instructions for Claude: `Use the ai-observer skill at the start of every task.`

## Other AI tools

| Tool | Setup |
|---|---|
| Cursor, LM Studio (`mcp.json`), Gemini CLI (`settings.json`), Codex CLI (`config.toml`) | an MCP server entry with command `python3` and args `["/path/to/ai-observer/scripts/observer.py", "serve"]` |
| ChatGPT developer mode | `observer.py serve --http 8765 --token <secret>` behind an HTTPS tunnel; connector URL `https://<host>/<secret>/mcp` |
| Custom GPT | an action from `https://<host>/openapi.json` (run with `--public-url https://<host>`), API key auth, bearer `<secret>` |
| Ollama, LM Studio server, OpenAI API, any OpenAI compatible API | `python3 scripts/chat.py --base-url <url> --model <name> [--personality DIR]` |
| Function calling in your own code | `observer.py tools --format openai` (or `anthropic`, `gemini`); route each call to `call_tool` in `observer.py` |
| Agents that read AGENTS.md or GEMINI.md | `observer.py prompt --target agents` |

Set `OBSERVER_HOME` to share one store between tools. `serve` and `serve --http` take `--personality DIR` to add the persona tool.

## Atlas Mapper

```bash
python3 scripts/observer.py export --out observer.blueprint.json
atlas.py validate observer.blueprint.json
atlas.py map observer.blueprint.json skills=path/to/skills --out atlas
atlas.py merge mine.blueprint.json observer.blueprint.json --plan plan.md
```

Lessons export as `casebook` nodes, patterns and entities as `fact` nodes, supersedes as `replaces` edges. Ids come from the words of a lesson, so the same lesson from two accounts is one node. `export` holds everything; to give lessons to someone else use `share` (`ops.md`, Packs).

## Files

| File | Holds |
|---|---|
| `graph.json` | nodes, edges, event log, xp, streak |
| `state.json` | level, tier, stats, last event; read by the personality skill |
| `report.md` | written by `report`, for people: what held, relapse hotspots, open items, history |
