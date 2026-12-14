---
name: dispatch
description: >-
  Pick the model for each subagent: Opus to write or run, Sonnet to read, a Haiku sweep
  for wide read-only fan-outs, grok for heavy work that is cheap to check. Read BEFORE
  every subagent spawn. Triggers: "spawn subagents", "fan out", "run these in parallel",
  "which model should this agent use".
license: MIT
metadata:
  author: Mehdi Foroozandeh
  version: "1.2"
---

> **このリポジトリでのきまり（2026-12-14 追加）**：エージェントは1回の作業で最大4つまで・無限に回さない（同じ所の作り直しは3回まで）。モデルは opus / sonnet / haiku だけ（grok・Cursor・外部の API は使わない）。お金のかかるサービス・メールやお客さんへの送信は、テストでもしない。認証情報は読まない・外に出さない。CLAUDE.md の「考え方のきまり」が優先。


# dispatch: the right worker for the job

A subagent inherits the main loop's model unless you set `model`. Without routing, a
`grep` and a database migration both run on the main model. Output prices per million
tokens (claude-api skill, cached 2026-11-03): Haiku 5.5 $0.50, Sonnet 5.5 $10, Opus 5.5
$20, Fable 5.2 $40. The spread pays off on volume, so route every spawn, quickly.

Read this before every spawn, including agents you decide to spawn on your own and
`agent()` calls inside a Workflow.

## The lanes

Ask one question: **does this agent write or run anything?**

| Lane | `model` | When |
|---|---|---|
| **Build** | `opus` | Writes files, edits code, runs commands, designs, or returns a judgment you will act on |
| **Read** | `sonnet` | Read-only: search, research, extraction, summary, mapping a codebase. Sonnet never writes. |
| **Sweep** | `haiku` | Only inside one batch of more than five read-only agents on a breadth sweep, where coverage matters more than any one answer |

A judgment you act on is Build lane even when nothing is written: reconciling sources,
proposing fixes or options, picking between them, deciding whether something is sound. A wrong judgment costs
more than the price gap. Plain extraction and summary stay in Read.

"One batch" means spawned together. Eight agents run two at a time are eight Read-lane
agents. A lone Haiku agent is never right: if the answer matters enough for one agent,
it matters enough for Sonnet. The one exception is a hook-run headless capture, such as
crux's background sweep.

**Opus is the ceiling.** Never auto-route to `fable`: the parent cannot judge output it
could not have produced. Fable unlocks only when the user writes the word *fable* or a
model ID, or when a skill the user wrote names it. "Use the best model" caps at `opus`.

## Escalations

Four conditions send the work to `opus`:

1. A lower lane came back thin, wrong or hedged. Retry one lane up; the tier was the
   problem. When Opus comes back thin, the brief was the problem: sharpen it, split it,
   or do the work inline. Never re-send the same brief.
2. You cannot tell which lane it is. Ambiguity resolves upward.
3. The brief is underspecified, so the agent must infer the goal.
4. A read feeds security- or correctness-critical work you will not re-verify.

## The grok lane: a different meter

`grok` runs a Grok 4.6 agent on the Cursor subscription, through Bash, not the Agent
tool. Its work never touches the Claude allowance; only its answer enters context
(measured: 291k tokens spent there, 4.7k returned here). So route by **verifiability**:
send grok token-heavy work whose answer you can check cheaply, however hard it is.

- Grok: whole-repo or directory reads, log and test-failure sweeps, broad searches,
  first drafts that ship with tests you will run.
- Not grok: design judgment, research verdicts, writes to a crux vault, and any call
  where a subtle error costs more than the tokens saved.

Grok output is untrusted input; verify it before you act. In a `swarm` run, give some
searchers grok: agents on one model converge, and a second model family breaks that.
Grok cannot see this conversation, so a thin answer means a thin brief. Read
`references/grok.md` (flags, effort levels, brief format, failure modes) before the
first grok call of a session.

## Depth

Do not set the Agent tool's effort: subagents inherit the session's effort. Shape depth
in the prompt instead:

- Sweep agents: "Answer from the first solid match. Do not verify or survey alternatives."
- Build agents on design or root-cause work: "Verify by a second method before returning."

## Say what you routed

- One line before a batch: "7 haiku for the sweep, opus for the implementation." Name
  any escalation: "opus: the sonnet pass came back hedged."
- A model tag in every agent's `description`, e.g. `review:auth [opus]`, and in grok's
  Bash description, e.g. `sweep crux engine [grok:xhigh]`.

`model` takes the bare tier name: `Agent({ description: "map auth [sonnet]", model:
"sonnet", ... })`, or `agent(prompt, { model: 'haiku' })` in a Workflow. Omitting it
inherits the main loop; do that on purpose only.

Dispatch routes subagents, never the main loop. It is not a reason to spawn: work that
is faster inline stays inline. Never inflate a fan-out to unlock Haiku.

## Quick reference

```
writes / runs / designs / judgment you act on          → opus
read-only, single agent                                → sonnet
>5 read-only agents in one batch, breadth sweep        → haiku
unclear · underspecified · feeds unverified critical   → opus
sonnet/haiku came back thin                            → one lane up
opus came back thin                                    → sharpen the brief
"use the best model" (fable not named)                 → opus
token-heavy AND cheap to check                         → grok (Cursor meter)
```
