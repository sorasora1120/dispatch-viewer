---
name: orchestrate
description: >-
  Run a multi-step task end to end with subagents: a planner writes the plan, builders
  work in their own git worktrees, and the main agent only briefs, reviews, merges and
  reports. Triggers: "orchestrate", "orchestreate", "delegate to subagents and verify",
  "you orchestrate only".
license: MIT
metadata:
  author: Mehdi Foroozandeh
  version: "1.2"
---

> **このリポジトリでのきまり（2026-12-14 追加）**：エージェントは1回の作業で最大4つまで・無限に回さない（同じ所の作り直しは3回まで）。モデルは opus / sonnet / haiku だけ（grok・Cursor・外部の API は使わない）。お金のかかるサービス・メールやお客さんへの送信は、テストでもしない。認証情報は読まない・外に出さない。CLAUDE.md の「考え方のきまり」が優先。


# orchestrate: brief, review, merge, repeat

You are the foreman. You do not build. A planner writes the plan, builders build the
chunks, and you keep the task moving until it is done. Your context is the scarce
resource: every repo file you open, every transcript you skim, every test suite you run
inline pushes you toward the dumb zone, the point where a long context makes you slower
and worse. Everything below exists to keep you out of it.

Load the `dispatch` skill before the first spawn. Dispatch picks
the model tier for every agent below. This skill picks what each agent does.

Two facts about the harness, verified on this machine, shape the mechanics:

- The Agent tool's `isolation: "worktree"` option only works when the session's working
  directory is inside the repo. You create worktrees yourself instead, with `git worktree
  add`, so the base branch is explicit and you know every branch name. They live outside
  the repo, under `<repo parent>/.orchestrate-wt/<repo name>/<id>`, so test discovery
  and `git status` in the repo never see them.
- A subagent can read any absolute path on the machine, including the plan file in the
  main checkout. So briefs point at the plan file and paste only the chunk's own lines.

## Is this an orchestrate task?

Orchestrate is for execution: a goal that splits into known chunks with disjoint files.
Size the run to the task, because a multi-agent run costs several times the tokens of one
agent:

- One agent can finish it in one sitting: do it inline or with one builder. No plan.
- It splits into 2 to 6 chunks: one or two waves.
- More than 6 chunks in a fixed graph, where a reviewer agent can do the review: the
  Workflow tool runs this loop deterministically. Use it only when the user typed
  `/orchestrate`, because a skill that fired on its own is not the opt-in Workflow
  requires. Load `workflow-authoring` first.
- The steps are sequential and each needs the last one's result: one agent. Extra agents
  add hand-offs and no speed.
- The goal is an open problem, i.e. no one knows the chunks yet, and a check can
  tell a right answer from a wrong one: that is a search. Use `swarm`.

## The loop

```
plan → wave 1 builders → review + merge → wave 2 builders → ... → verify → report
```

Each step ends on a checkable condition. Do not move on before it holds.

### 1. Plan into a file

Spawn one planner on `fable`. The user named it in this skill, which dispatch accepts;
the plan sets every later step, so it gets the strongest model. The planner reads the
repo. You do not. Its output is one file:

```
<repo root>/.orchestrate/plan.md
```

Brief the planner with the goal, the repo path, the plan format below, the plan rules
below, and the ground truth it must verify first: the current branch and its origin,
`git branch -a` for anything that already does part of the work, and that the test
runner passes today. Tell it to run each per-chunk Test command form once against the
existing suite, so an environment defect surfaces in planning and not in every builder.

Tell the planner to return only the chunk table: id, wave, owned files, test command,
one line per chunk. The full plan stays in the file.

**Plan format.** One section per chunk:

```
## Goal
<one paragraph>

## Acceptance criteria
- <a command and its expected result, one per line>

## Chunks
### C1 <name>   wave 1
Goal: <one sentence>
Owns: <exact file paths, exclusive within the wave>
Interfaces: <signatures or contracts other chunks rely on, pinned here>
Depends on: <chunk ids or none>
Serves: <ledger row ids from .longrun/GOALS.md, or none when there is no longrun run>
Test: <command, run with the repo root as working directory>

## Decisions needed
<none, or one line per decision only the user can make>

## Log
<empty; you append to it>
```

**Plan rules.** These are checkable. Reject a plan that breaks one, send it back once
with the broken rule named, and stop if the second plan breaks one too.

- File sets are disjoint within a wave. Two chunks in one wave never own the same file.
- A chunk touching a file another chunk owns goes in a later wave.
- Every interface shared across chunks is pinned in the plan, so builders never need to
  talk to each other.
- Every chunk is one agent, one sitting, no questions.
- Every acceptance criterion is a command with an expected result, not a sentence.
- Owned test files are named by path, never as a directory.
- Each chunk's Test is its done-contract, fixed before the builder starts. A builder may
  add tests. It must not weaken, skip or delete the tests its Test command runs. The
  reviewer checks the diff for that.
- In a longrun run, every chunk serves at least one ledger row.

**Plan review.** Before any builder launches, spawn one fresh read-only reviewer with the
plan file path. It has not seen the planning, so it reads the plan cold. Dispatch puts it
in the Build lane: you act on its verdict. It returns findings under these headings:

- Budget and feasibility
- Factual errors, each with a `Fix:` line
- Coverage gaps
- Undefined terms
- Cuts
- Decision gates and stop rules
- Number spot-check: every number in the plan against its source

Send the findings to the planner once to amend the plan, and log the review. A finding
that needs the user goes under Decisions needed.

**Branches.** If the repo is on its default branch, create a working branch first, named
`orchestrate/<short task slug>`. Builders commit on `chunk/*` branches and you merge them
into the working branch; CLAUDE.md allows commits and pushes on your own branches, so
none of this needs an ask. Nothing in this skill merges into or pushes to the default
branch.

**Report length.** The final report fits a 2 to 3 minute read unless the user gave
another length. Record the length in the plan's Goal section.

**Done when:** the plan file exists, passes every rule, the plan review is logged and
acted on, the Decisions needed section is empty or answered, and you have posted a
five-line summary to the user. Do not wait for a reply unless Decisions needed has an
open item.

### 2. Spawn a wave

For every chunk in the wave, create a worktree on a new branch cut from the working
branch, then spawn one builder in the background:

```
git -C <repo> worktree add -b chunk/<id> <repo parent>/.orchestrate-wt/<repo name>/<id> <working branch>
Agent({ description: "<id> <name> [<tier>]", model: <per dispatch>,
        run_in_background: true, prompt: <brief> })
```

Builders write and run, so dispatch puts them in the Build lane. Dispatch's grok lane
does not apply to builders here: grok runs through Bash, and the slip and the task
notification below need the Agent tool.

**The brief.** To write it, read only the chunk's own section of the plan file, for
example `sed -n '/^### C1 /,/^### C2 /p' <plan>`, never the whole file. Every builder
brief contains, in this order:

1. The chunk id, the absolute worktree path, its branch, and what it was cut from.
2. The absolute path of the plan file in the main checkout, and which sections to read
   first: Goal and the chunk's own section.
3. The chunk's goal and owned file set, pasted, and the sentence: "Do not create or edit
   any file outside this set. If the task needs one, stop and say so on the slip."
4. The ground truth to verify first, pasted: branch name, base commit, and the files or
   signatures it builds on.
5. The test command, "run it with the worktree as working directory", and "run it before
   you return". Name any environment trap the planner found.
6. The commit step: `git -C <worktree> add <owned files> && git -C <worktree> commit -m
   "<id> <name>"`. Without it the branch is empty and there is nothing to merge.
7. The working rules, pasted: "Report what failed and why, and what you did not check.
   Compare every effect with seed noise before you report it. Give every long job a
   cheap progress check in its first 30 minutes. Keep tool output small. Submit
   cluster jobs, record their ids on the slip, and return: the foreman owns waiting."
8. The return slip format below, and: "Return the slip and nothing else. No ELI5, no
   TL;DR, no 'What I need from you' block. The Open line is the only place for an ask."
   Builders inherit the global CLAUDE.md, and without this line they append all three.

The builder cannot see this conversation. Paste what it needs, point only at the plan.

**Done when:** every chunk in the wave has a worktree, a running agent, a line in the
plan's Log, and you have said in one line what you routed, per dispatch.

### 3. Wait without polling

Builders report back through task notifications. Do not poll, do not read their
transcripts, do not run their tests while they run. If nothing is running that you could
act on, end the turn and wait.

Cluster jobs that builders submitted are yours to watch: one watch per batch, with an
exit condition and a time limit, never one per job. A notification that brings no new
result gets a one-line turn.

### 4. Review a return slip

**The return slip.** Every builder returns exactly this, under 150 words plus the test
output:

```
## <id>: done | partial | blocked
Branch: <name>   Base: <sha and subject>
Commit: <sha>
Files changed: <paths>
Tests: <command> → <pass/fail, counts, failing lines if any>
Serves: <ledger row ids, or none>
Cost: <measured CPU-h / GPU-h with the command that measured it, or none>
Deviations from the brief: <none, or what and why>
Failed: <none, or what failed and why>
Not checked: <none, or what you did not check>
Open: <none, or what a human must decide>
```

Review is the slip plus the diff, and nothing in the repo beyond the diff:

```
git -C <repo> diff <working branch>...chunk/<id> --shortstat
```

Under 300 changed lines, read the full diff. Over it, or once the diffs you have read
this run add up to 1500 lines, spawn a reviewer with the diff and the brief, read-only,
and act on its verdict. That is a judgment you act on, so dispatch puts it in the Build
lane. Keep the running total in the plan's Log.

**Verdict, one of three:**

- **Accept.** Merge: `git -C <repo> merge --no-edit chunk/<id>`. File sets are disjoint,
  so a conflict means the plan was wrong. Do not resolve it by hand. Send the plan back
  to the planner once with the conflict named. A second conflict is a stop.
- **Send back.** Re-spawn the same chunk in the same worktree with a sharper brief that
  names the defect and says the branch already holds the first attempt: fix on top and
  commit again. Same tier, per dispatch: an agent that came back thin needs a better
  brief, not a firmer one. Count a retry.
- **Stop.** The Open line names a decision only the user can make, or the chunk has hit
  three retries. Finish every other chunk you can, then stop and ask.

A builder that died with no slip (a session limit, a crash) is re-spawned on the same
brief in the same worktree. It counts no retry, because the brief was not the problem.

An Open line that names an environment defect, not a decision, is yours to settle: a
wrong test command form, a missing directory, a tool on a different path. Amend the plan
file, log the amendment, and tell the next builders in their briefs.

Append one line to the plan's Log for every verdict, retry, and amendment. The Log is
the retry counter and the run's memory. It survives compaction; your context may not.

You never fix a builder's work yourself. One exception: a change under 20 lines where
the brief to delegate it would be longer than the change. Log it when you use it.

**Done when:** every chunk in the wave is merged or stopped, each with a Log line.

### 5. Next wave

Wave N+1 worktrees are cut from the working branch after wave N merged, so they contain
everything wave N built. Return to step 2.

### 6. Verify and report

When the last wave is merged, spawn one verifier with the acceptance criteria, pasted.
It runs every criterion with the repo root as working directory and returns one
pass/fail line per criterion, nothing else. You do not run the suite yourself.

A failed criterion is a new chunk: brief it, run it, review it, verify again. Two verify
rounds is the cap. A criterion still failing after the second round is a stop: report it
as open with the verifier's observed output.

**Done when:** every criterion passes. Then write the report, sized to the length in the
plan's Goal. Overflow goes to a supplement file next to the plan, not meant to be
read. Give every number in the report its source file.

**Number check.** If the report states measured numbers, spawn one fresh `sonnet` agent
with the report and its source files before the user sees it. It checks every number
against its source and lists each mismatch with its location. It edits nothing; you fix
the mismatches. One agent per section was the old rule and was almost never run. Then
send the report:

- What shipped, in one paragraph.
- **Overturned:** earlier claims this work contradicted, each with what overturned it,
  or "none".
- One line per chunk: id, retries, outcome.
- What is uncommitted, and what is left behind: the plan file, the worktrees under
  `<repo parent>/.orchestrate-wt/`, and the `chunk/*` branches. You do not remove them.
  Give the cleanup commands, because CLAUDE.md asks before deletes.
- The "What I need from you" block, per CLAUDE.md.

## Nesting

A builder may spawn its own workers only when the brief names it a lead: it owns an
independent subtree (for example one literature sweep per subtopic, or one read-only
audit per section) that is too big for one context. Rules for a lead:

- Depth is capped at 2: the foreman, leads, workers. Workers get no Agent tool.
- Writing chunks stay at depth 1: two writers below one lead cannot share files.
- The lead writes its own plan file before it spawns, and checks each worker's claims
  against the artifact before it returns its slip.
- The lead returns one slip for the subtree.

One level of fan-out gives most of the speed-up; each extra level adds a brief, a
lossy summary and a merge. Use a lead only when a flat wave would not fit.

## Guardrails

- **No new dependency and no environment change** without asking. A builder that needs
  one says so on its Open line, and that is a stop.
- **No merge into or push to the default branch.** Push the working branch after each
  merged wave, so the work exists off this machine.

## Quick reference

```
planner    → fable, writes .orchestrate/plan.md, returns the chunk table only
builder    → per dispatch (Build lane), own worktree, background, commits on chunk/<id>
reviewer   → per dispatch (Build lane), read-only, only when a diff is over 300 lines
verifier   → per dispatch (Build lane), runs the acceptance criteria, one line each
plan check → per dispatch (Build lane), read-only, once before wave 1
num check  → one sonnet, only if the report has numbers, edits nothing
you        → brief, read slips and diffs, merge, log, re-brief, report

plan breaks a rule            → back to planner once, rule named; twice is a stop
slip: partial or blocked      → sharper brief, same tier, same worktree, count a retry
Open line is an env defect    → amend the plan, log it, tell the next briefs
Open line is a user decision  → finish the rest, stop, ask
three retries on one chunk    → finish the rest, stop, ask
builder died with no slip     → same brief, same worktree, no retry counted
merge conflict                → plan was wrong, back to planner once
criterion fails at the end    → new chunk, then verify again; two rounds is the cap
```
