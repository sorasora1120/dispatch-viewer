---
name: dialectic
description: >-
  Work a hard question to convergence with three independent agents: one proposes, one
  attacks, one merges both into the next position. Use to test an idea until it settles.
  Triggers: "run a dialectic on X", "thesis/antithesis/synthesis this", "stress-test
  this to convergence".
license: MIT
metadata:
  author: Mehdi Foroozandeh
  version: "1.0"
---

> **このリポジトリでのきまり（2026-12-14 追加）**：エージェントは1回の作業で最大4つまで・無限に回さない（同じ所の作り直しは3回まで）。モデルは opus / sonnet / haiku だけ（grok・Cursor・外部の API は使わない）。お金のかかるサービス・メールやお客さんへの送信は、テストでもしない。認証情報は読まない・外に出さない。CLAUDE.md の「考え方のきまり」が優先。


# dialectic — three independent minds, sublated to convergence

Run a Hegelian/Socratic loop over a question using **three persistent subagents**. The
orchestrator (you) is the conductor: you spawn the three, relay *only distilled messages*
between them, emit a running digest, and detect convergence. Genuine dialectic seeks a
commonly-held truth, not a winner — no rhetoric, no scoring, just position → contradiction
→ sublation.

## The three roles (independent, with per-role memory)

Load the `dispatch` skill before spawning agents.

Three roles — Thesis, Antithesis, Synthesis (`subagent_type: general-purpose`). There is
no live persistent agent across rounds; instead you **re-spawn a fresh agent each round
and replay that role's own prior turns into its prompt**, so each role accumulates memory
of *its own* line of argument without ever seeing the others' reasoning.

- **Thesis** — proposes a position and its support.
- **Antithesis** — attacks it: strongest objection, the contradiction, the missing case,
  or a Socratic question that exposes a weak assumption.
- **Synthesis** — *sublates*: keeps what survives, drops what broke, forms a new position.

> Mechanism note: `SendMessage` can continue an agent with its context intact. This
> protocol still re-spawns and replays own history, which is equivalent here, since roles exchange only
> final messages, never internal thoughts — and you keep a per-role transcript of past
> turns to paste back in.

## The critical isolation rule

The three must be **independent thinkers**. They never see each other's chain of thought,
transcript, or system prompt. The **only** thing that crosses between them is the
distilled final message you relay:

- Thesis → you receive its **claim** (not its reasoning). You pass only the claim to Antithesis.
- Antithesis → you receive its **critique/question**. You pass thesis-claim + critique to Synthesis.
- Synthesis → you receive its **new position**. That becomes the next round's input to Thesis.

Do not paste one agent's internal reasoning into another's prompt. Relay conclusions, not thoughts.

## Round loop

You maintain three running transcripts (one per role), each a list of that role's prior
final messages. Every spawn = a fresh agent given its role prompt + its own transcript + this
round's new input.

1. **Thesis.** Spawn fresh; prompt = Thesis role + Thesis's own prior turns + this round's
   input. Round 1 input: the user's question. Round n>1 input: "Prior synthesis: «X».
   Defend or advance it." → returns a tight `CLAIM:`.
2. **Antithesis.** Spawn fresh; prompt = Antithesis role + Antithesis's own prior turns +
   *only* the thesis claim. → returns the single strongest objection/question (`CRITIQUE:`).
3. **Synthesis.** Spawn fresh; prompt = Synthesis role + Synthesis's own prior turns +
   thesis-claim + antithesis-critique. → returns either:
   - `CONVERGED: <answer>` — when the tension is resolved and the answer is clear, or
   - `NEXT THESIS: <new position>` (becomes next round's thesis input).
4. **Append** each role's return to its transcript. **Digest line** (see below).
5. Loop until `CONVERGED`, or stop at **round 15**.

## Running digest

One tight line per round, emitted as you go so user can watch and interrupt:

```
R1  T: <claim, few words>  →  A: <the hit>  →  S: <the move>
R2  T: …  →  A: …  →  S: …
```

## Convergence & escalation

- **Synthesis self-declares** (`CONVERGED`) → stop, present the final answer plus the
  digest of how it got there.
- **Hit round 15 with no convergence** → stop the loop and hand it to user: show the
  digest and the current synthesis, ask whether to continue, stop, or redirect. Never run
  past 15 rounds unattended.

## Notes

- Calling `/dialectic` is the explicit authorization to spawn agents.
- Run the three **sequentially** within a round (synthesis depends on the other two);
  rounds are inherently serial.
- The role prompt is fixed; only the replayed own-history and the round input change.
  Replay a role's *final messages* (CLAIM/CRITIQUE/position), not any narration around them.