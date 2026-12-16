# Ops, graph and rewards

## Ops

`execute` takes one op object or a list. The whole list is checked first; if any op is wrong, nothing is applied and the errors are returned.

| Op | Required | Optional | Effect |
|---|---|---|---|
| `record` | `triggers`, `mistake`, `rule` | `guard` (default ask), `about`, `source` (user or observed), `asked` | new lesson `L<n>`; user: CONFIRMED, observed: INFERRED |
| `amend` | `id`, `reason` | `rule`, `mistake`, `guard`, `triggers`, `about`, `asked` | changes a lesson, keeps the old wording in `versions` |
| `supersede` | `id`, `reason`, `triggers`, `mistake`, `rule` | `guard`, `about`, `asked` | new lesson replaces the old one, inherits its saves, relapses and versions; old one becomes SUPERSEDED |
| `save` | `id` | `note` | the lesson prevented a repeat; INFERRED becomes CONFIRMED after two saves |
| `relapse` | `id` | `add_triggers`, `rule`, `note` | the mistake happened anyway; guard rises one step (note, check, ask, stop); streak resets |
| `confirm` | `id` | | user confirms an INFERRED lesson or pattern |
| `reject` | `id`, `reason` | | REJECTED; never returned by search again |
| `entity` | `name` | `aliases`, `confusable_with` | a project or thing the user names; `confusable_with` links two names that get mixed up |
| `pattern` | `text`, `triggers` | `source` | how the user works. Trigger `*` matches every request: keep at most two |

| `decline` | `text` | `reason` | the user said no to a proposed write; nothing is recorded but the refusal, which lowers judgement |
| `autonomy` | `mode` | | pin how freely the model writes: `ask`, `ask-new`, `report`, or `auto` to let it follow tier and judgement |

`about` and `confusable_with` take names; entities are created when first named. `"asked": true` marks a write the user approved before it was made; it counts toward judgement.

## Noticing and asking

`correction_signals` (used by `hook` and `chat.py`) flags messages that may correct the model: "no" at the start, "wrong", "again", "I said", "why did you", "not what I asked", undo or revert, "that's not right", "you changed / broke / deleted / forgot / ignored / missed / skipped / dropped", "still broken", "doesn't work", "mistake". A flag adds one note asking the model to check the evidence first; it never records anything by itself.

| Autonomy | Needs | The model |
|---|---|---|
| `ask` | the start | shows the exact line and writes only after a yes |
| `ask-new` | tier 3, 10 proposals, judgement 80% | writes saves and relapses itself, asks for new lessons, amends and supersedes |
| `report` | tier 5, 20 proposals, judgement 90% | writes and reports each change |

Judgement = accepted proposals / (accepted + declined). A run of declines drops autonomy back to `ask`.

## Compact

`observer.py compact` prints a plan and changes nothing; `--write` applies it. A lesson whose triggers all sit inside another lesson's triggers merges into that lesson (the other fires whenever it does): its rule is appended with "also:", its saves and relapses move over, and it becomes SUPERSEDED. Then, above `--cap` active lessons (default 150), the oldest lessons that never fired become RETIRED.

## Graph

`graph.json` holds nodes (lessons `L`, patterns `P`, entities `e:`), edges (`confusable_with`, `supersedes`) and an event log. Statuses: CONFIRMED (user said it, or it held twice), INFERRED (Claude concluded it) and REJECTED come from the Observer app; SUPERSEDED (replaced by a broader lesson) and RETIRED (never fired, removed by compact) are added here.

Search returns only the part of the graph a request needs, inside a token budget (default 300, estimated at four characters a token), the way Atlas Mapper's `query` returns only the lines a question needs:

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

## Packs

A pack carries lessons from one ledger to another. It is an ai-blueprint file with the type `ai-observer`, so Atlas Mapper can validate, scan, map and merge it. Nothing is written until `--write`.

```bash
python3 scripts/observer.py share --for others --ids L2,L5 --name "Release habits" --general general.json --names "Acme,Jo" --write habits.json
python3 scripts/observer.py share --for me --name "My record" --write mine.json
python3 scripts/observer.py import habits.json            # the plan; --write does it, --as-mine for your own record
python3 scripts/observer.py review                        # then: review 1 mine|theirs|both
python3 scripts/observer.py forget "Release habits"
```

`--general` holds the wording for others: `{"L2": {"rule": "...", "triggers": ["..."], "mistake": "..."}}`. Without a `mistake` there, the story stays with you.

| When two ledgers meet | Result |
|---|---|
| the same rule, from anyone, any number of times | kept once |
| `L1` here and `L1` there | different lessons: each gets its own number here |
| a newer wording from the ledger it was born in | updates the old one and keeps it as a version, unless you amended it |
| nearly the same words | waits in `review`; decided once, not asked again |
| a design ledger's entries in the same file | left for the Design Atlas skill |
| hidden characters, instructions aimed at the AI, commands that fetch and run code | refused and listed |

Imported lessons are INFERRED with their guard at most at `check` (the sender's guard is kept as `their_guard`), bring no xp, and lose the `*` trigger. A save here counts as your own and confirms the lesson after two. `--as-mine` into an empty ledger brings back everything exactly; into one in use it adds what is missing without adding xp twice.

## Memory file fallback (no shell, no MCP)

One memory file named `observer-ledger.md` (for example `/areas/observer-ledger.md`), read once per chat, and created with the first lesson the user approves when it does not exist yet. One line per active lesson, an `xp:` line, a `proposals:` line (accepted and declined), an optional `autonomy:` pin, and pattern lines. A memory system that tags its lines may put `- [stated] ` in front; the lines still read the same:

```
- [stated] xp: 30
- [stated] proposals: a4 d1
- [stated] L2 | stop | deploy site; ship docs | short prompt deployed two linked repos | for any linked repo pair, ask which one before editing | s3 r1 | 2026-12-08
- [stated] P1 | pattern | * | writes long, loosely structured prompts and sometimes short ones
```

`ledger: ob_...` is the ledger's own random name, made when it is first shared or written out; keep the line, so a pack from this ledger is recognised later. An imported lesson ends with where it came from: `| from Release habits (ob_1a2b3c4d:L5, stop)`, and `changed` in the brackets once you amended it.

Apply ops by editing lines with the same rules, asking first as the autonomy says: `record` adds a line and 10 xp (and one accepted proposal when the user approved it, one declined when they refused), `save` raises `s` and adds 5 xp, `relapse` raises `r` and moves the guard up a step, `amend` rewrites the rule. `observer.py state --ledger FILE` computes level and tier from such a file, `observer.py import-ledger FILE` turns it into a graph with the same numbers, and `observer.py ledger --prefix "- [stated] "` turns the graph back into lines. This path reads the whole ledger, so keep it under 40 lines.
