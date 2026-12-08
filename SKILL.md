---
name: ai-observer
description: Keeps a small graph of Claude's past mistakes, their fixes and the user's patterns, searches it before acting and updates it after, so mistakes are not repeated and memory is not reread. Use at the start of any task that edits, updates, builds or fixes something; when the user corrects Claude or says a mistake happened again; when an error or fix repeats; or when the user asks about lessons, level, tier or stats.
license: MIT
---

# AI Observer

Two calls, never the whole store. Search before acting, execute after.

## Where the calls go

Use the first that exists: MCP tools `search` and `execute` (server `ai-observer`); a shell with `python3 scripts/observer.py search "<request>"` and `observer.py execute '<json>'`; else the memory file `observer-ledger.md` (such as `/areas/observer-ledger.md`), read once per chat (format in `references/ops.md`); to get level and tier from it, run `observer.py state --ledger` on a copy. Never reread other memory files to recover lessons.

## Before acting

Search with the user's request. The result lists only what applies: lessons with their guard, user patterns, and names that are easily confused. Apply each guard:

- `NOTE` follow the rule. `CHECK` verify it holds first. `ASK` confirm scope in one line before changing anything. `STOP` change nothing until the user answers.
- A `?` after an id marks an INFERRED lesson: apply it, but say so if it decides anything.
- Short prompt plus any match: ask one scoping question first. "Improve the mapper" becomes "Atlas Mapper only, or Design Atlas too?"

## While working

Same error twice, or the same fix about to be tried again: stop, say what was tried, search with the error text, then change approach or ask. No third identical attempt.

## Before you write about the work

Before a README, changelog, doc, answer or commit message names a source, a method, a number or a feature, open the build and check it is there: grep the code, run the command, read the file.

- Credit a source only for what the code actually takes from it. A reference the user gave is where the work started, not proof it was used.
- Every number comes from a run you can point to.
- Say what is new as new; do not borrow a name for it.

## After

Execute one batch. Pick the op that fits what happened:

| Happened | Op |
|---|---|
| user corrected a mistake | `record` (source user, starts CONFIRMED) |
| you broke a loop or found a fix after failing | `record` with `"source": "observed"` (INFERRED until it holds twice or the user confirms) |
| a matched guard prevented the mistake | `save` |
| the mistake happened despite its lesson | `relapse` (guard rises one step; add the triggers that were missed) |
| new information makes a lesson more precise | `amend` with a reason (old wording kept as a version) |
| a lesson was wrong or is replaced by a broader one | `supersede` with a reason, or `reject` |
| a name the user uses for a project, or two names easily mixed up | `entity` with aliases and `confusable_with` |
| how the user works, stated by them | `pattern` |

Example: `[{"op":"record","triggers":["update mapper"],"about":["Atlas Mapper"],"mistake":"short prompt changed two repos","rule":"ask which repo before editing","guard":"ask"}]`. Full fields: `references/ops.md`.

Rules for a good lesson: triggers are the words the user will type next time; the rule is an action or check precise enough to follow without this chat; one lesson per mistake (amend, do not duplicate). Show the result line of the execute call to the user in one sentence.

## Growth

Every execute returns xp, level and tier changes. Rewards come only from recorded events; tiers also need discipline (saves against relapses), so a relapse can lower the tier. State is written to `state.json`; the personality skill (repo Swarno1996/Personality) reads it to give the growth a voice. This skill has no voice of its own.
