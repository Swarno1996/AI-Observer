# Ops, graph and rewards

## Ops

`execute` takes one op object or a list. The whole list is checked first; if any op is wrong, nothing is applied and the errors are returned.

| Op | Required | Optional | Effect |
|---|---|---|---|
| `record` | `triggers`, `mistake`, `rule` | `guard` (default ask), `about`, `source` (user or observed) | new lesson `L<n>`; user: CONFIRMED, observed: INFERRED |
| `amend` | `id`, `reason` | `rule`, `mistake`, `guard`, `triggers`, `about` | changes a lesson, keeps the old wording in `versions` |
| `supersede` | `id`, `reason`, `triggers`, `mistake`, `rule` | `guard`, `about` | new lesson replaces the old one, inherits its saves, relapses and versions; old one becomes SUPERSEDED |
| `save` | `id` | `note` | the lesson prevented a repeat; INFERRED becomes CONFIRMED after two saves |
| `relapse` | `id` | `add_triggers`, `rule`, `note` | the mistake happened anyway; guard rises one step (note, check, ask, stop); streak resets |
| `confirm` | `id` | | user confirms an INFERRED lesson or pattern |
| `reject` | `id`, `reason` | | REJECTED; never returned by search again |
| `entity` | `name` | `aliases`, `confusable_with` | a project or thing the user names; `confusable_with` links two names that get mixed up |
| `pattern` | `text`, `triggers` | `source` | how the user works. Trigger `*` matches every request: keep at most two |

`about` and `confusable_with` take names; entities are created when first named.

## Graph

`graph.json` holds nodes (lessons `L`, patterns `P`, entities `e:`), edges (`confusable_with`, `supersedes`) and an event log. Status follows the Observer app: CONFIRMED (user said it, or it held twice), INFERRED (Claude concluded it), REJECTED, SUPERSEDED.

Search works like a Graphify query, scoped by a token budget (default 300, at four characters a token):

1. Seeds: lessons and patterns whose trigger words all appear in the request; entities whose name or alias appears.
2. One hop: lessons about a matched entity.
3. Two hops: lessons about an entity that is `confusable_with` a matched one, and a line naming the pair.
4. Ranked by match strength, then guard (stop first); cut at the budget.

## Rewards and tiers

| Event | xp |
|---|---|
| record from the user | 10 |
| record observed | 4, plus 6 on confirm |
| save | 5 |
| amend, supersede | 3 |
| pattern from the user | 4 |
| relapse, reject | 0 |

Level = 1 + floor(sqrt(xp / 20)).

| Tier | Level | Discipline | Saves |
|---|---|---|---|
| 1 | 1 | | |
| 2 | 3 | 50% | 1 |
| 3 | 6 | 70% | 5 |
| 4 | 10 | 80% | 15 |
| 5 | 15 | 90% | 40 |

Discipline = saves / (saves + relapses). Recording many lessons raises the level but not the tier; only lessons that hold do.

Stats in `state.json`: memory (active lessons), insight (confirmed patterns), adaptability (amends and supersedes), saves, relapses, discipline, streak, best streak, plus the last event.

## Memory file fallback (no shell, no MCP)

One memory file `observer-ledger.md`, one line per active lesson, read once per chat:

```
xp: 30
L2 | stop | update mapper; improve atlas | short prompt changed two linked repos | for any linked repo pair, ask which one before editing | s3 r1 | 2026-12-08
```

Apply ops by editing lines with the same rules. `observer.py import-ledger` turns this file into a graph later. This path reads the whole ledger, so keep it under 40 lines.
