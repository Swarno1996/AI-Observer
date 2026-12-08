# Changelog

## 2.0.0, 8 December 2026

- Two call protocol in the manner of Cloudflare's Code Mode MCP server: `search` returns only the subgraph a request needs inside a token budget, `execute` applies a validated batch of ops, all or nothing.
- The flat ledger became a graph (`graph.json`): lessons, user patterns and entities, with `confusable_with` and `supersedes` edges, searched in up to two hops the way a Graphify query recalls a scoped subgraph.
- Lessons can change: `amend` keeps every earlier wording as a version, `supersede` replaces a lesson with a broader one and carries its record over, `reject` retires it for good.
- Trust statuses from the Observer app: CONFIRMED, INFERRED, REJECTED, SUPERSEDED. Observed lessons stay INFERRED until they hold twice or the user confirms.
- Rewards and tiers: xp from recorded events only; five tiers gated by level, discipline and saves, so relapses can lower a tier. `state.json` is written after every change for the personality skill (repo Swarno1996/Personality).
- MCP server over stdio (`serve`) with three tools: search, execute, state.
- `report` writes report.md for people; `export` writes an ai-blueprint for Atlas Mapper; `import-ledger` brings in a 0.1 ledger.
- Personas moved out into their own skill, personality (repo Swarno1996/Personality).
- 14 tests.

## 0.1.0, 7 December 2026

- First version: one markdown ledger of lessons with guards, a prompt hook, xp and levels, two personas inside the skill.
