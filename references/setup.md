# Setup

## Claude Code

```bash
python3 scripts/observer.py init                     # ~/.observer/graph.json
claude mcp add ai-observer -- python3 /path/to/ai-observer/scripts/observer.py serve
```

Optional prompt hook, so every request is searched before Claude sees it (prints nothing when nothing matches). In `~/.claude/settings.json`:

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

## Other agents

Any agent that speaks MCP can use `serve`. Any agent with a shell can call `search` and `execute`. Set `OBSERVER_HOME` to share one store between agents.

## Atlas Mapper

```bash
python3 scripts/observer.py export --out observer.blueprint.json
atlas.py validate observer.blueprint.json
atlas.py map observer.blueprint.json skills=path/to/skills --out atlas
atlas.py merge mine.blueprint.json observer.blueprint.json --plan plan.md
```

Lessons export as `casebook` nodes, patterns and entities as `fact` nodes, supersedes as `replaces` edges.

## Files

| File | Holds |
|---|---|
| `graph.json` | nodes, edges, event log, xp, streak |
| `state.json` | level, tier, stats, last event; read by the personality skill |
| `report.md` | written by `report`, for people: what held, relapse hotspots, open items, history |
