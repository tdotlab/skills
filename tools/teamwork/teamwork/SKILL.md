---
name: teamwork
description: Use when the user asks for teamwork or a team of agents on a big build, migration, refactor or research job, a document review or a proof, or to resume a teamwork run. Agrees on a brief, splits the job into milestones, and has separate agents try to break each one. Uses a lot of tokens, so don't start it just because a task is big.
---
<!-- Copied from https://github.com/tdotlab/teamwork/tree/HEAD/skills/teamwork
     Edit it there. The next sync overwrites any change made here. -->

# Teamwork

Agree on what "done" means, split the job into milestones, hand the work to
sub-agents, and let separate sub-agents try to prove it wrong.
Being asked for this skill is permission to start sub-agents.

One idea carries the whole thing: **whoever checks the work never sees the
builder's reasoning.** Checkers get the brief, the code and the commands. They
do not get the worker's report, your opinion, or a hint that it probably passes.

Before starting, read `references/hosts.md` for the agent you are running in,
and `references/roles.md` for the text to give each sub-agent. If the result is an
answer, a report, a review or a proof instead of code, also read
`references/non-code.md` before writing the brief.

There are three ways to run. The user picks one in section 1, from those the host
allows:

- **This session is the Sentinel** (the default where sub-agents can start their
  own). You agree the brief, start a fresh **manager** for each milestone, check
  its gates yourself, and start the final auditor. The manager is the lead for
  that one milestone, then it is gone. Read `references/sentinel.md` before
  section 3 and follow it.
- **Separate Sentinel.** The same, but a sub-agent is the Sentinel, which leaves
  this session free for other things. It needs three layers of sub-agents below
  this session. Its questions reach the user through you. Follow "Separate
  Sentinel" in `references/sentinel.md`.
- **No Sentinel.** You are the lead for the whole run. The only choice where
  sub-agents can't start their own. Cheapest, and fine for a small job, but
  nobody double-checks the lead's gates until the final audit.

The first two are **managed** runs and the last is a **flat** run. "The lead"
below means the manager in a managed run and you in a flat one. If you were
started as a manager, your prompt says so: do sections 3 to 5 for your milestone
only, and never start another manager.

## 0. Is this the right tool?

If one agent could finish the job in a sitting, say so and offer to just do it:
even a one-function job costs several full agent sessions here.
If the user still wants the team, use the light size.

If the user says resume, or `.teamwork/` already holds a matching unfinished
run, go to **Resuming**.

## 1. Agree on the brief

Look at the project first, so you only ask what it can't tell you. Then ask in
two rounds, because the second depends on the first. Suggest an answer to every
question. If the host limits how many questions fit in one form, send another
form or ask in plain text. Never drop a question to make the rest fit.

**Round 1: the team.** Always ask these, even when the job is clear, unless the
user already said:

- Team size (below).
- Who is the Sentinel: this session, a separate one, or none? Offer only what
  `hosts.md` allows, say which you suggest, and skip it if only one is possible.
- How to staff the team, if `hosts.md` lists choices for this host. Offer every
  choice it lists, including the ones you don't recommend.

Then only what the request leaves open: what should exist at the end and who it is
for, what must stay unchanged or out of scope, how each requirement is checked
(prefer a command that passes or fails), and which shortcuts are off limits.
(Examples: mocking the hard part, skipping tests, adding a dependency, copying an
existing implementation, handing the core work to an outside tool, reading the
tests to work out expected answers.) Where the answer is fairly clear, don't ask:
put your suggestion in the brief, where the user can correct it.

**Round 2: what each level runs on.** Wait for the round 1 answers. Then ask for
the model and reasoning effort of every level this run will have, by name:

- the **Sentinel**, if it is a separate one
- **managers**, if there is any Sentinel
- **workers** (explorers use the same)
- **checkers** (the final auditor uses the same)

Offer only what `hosts.md` says this host can set. Give exact model names, never
just "the current model", and suggest one for each level with a short reason. If
the host can't set them, say what everything will run on instead of asking.

**No answer is not an answer.** If a question times out or comes back empty, ask it
again in plain text and end your turn. Don't fill in a default and carry on.

In the project's own folder, write `.teamwork/<slug>/brief.md`: the user's request in their exact words, the
goal, numbered requirements (R1, R2...) each with its check (something a new agent can
see in the result, not how the work was done), limits, off-limits
shortcuts, size, who is the Sentinel, the staffing choice, the model and effort for
each level, and an estimate of how many sub-agents the run will start, allowing for
one fix round per milestone and, if managed, one manager each. Count the separate
Sentinel, final auditor, and any planned capability probes or checker retries too,
so the estimate covers orchestration rather than only builders. For a command or an
API, write out the exact call with every argument, so the user can correct it now.
Show it and **wait for a yes**. Until then the brief is the only thing you write or
create: no code, no sub-agents, no profiles. Answers to your questions aren't the
yes. A detailed request isn't a yes, and neither is
being asked to use this skill. Once you have it, mark the brief approved, with the
date, and remove any "proposed" from its title: later agents trust the file. Skip the wait only if the request says to go ahead
without questions, or includes a brief the user has already approved; record
which. If another agent passed the job on, ask that agent.

| Size | Per milestone | Use for |
| --- | --- | --- |
| light | 1 worker, 1 reviewer doing all three checks | one contained change; tight quota |
| standard | 1-3 workers, critic, challenger, auditor | most projects |
| heavy | up to 5 workers, two challengers with different angles, critic, auditor | migrations, risky systems |

Default to light if the user mentions quota or cost, otherwise standard. Every
size ends with a final auditor.

## 2. Set up

- In a Git repo: check for uncommitted work and leave it alone. Work on a new
  branch, `teamwork/<slug>`. Add `.teamwork/` to `.git/info/exclude`. If
  uncommitted work is in the way, ask.
- Not in a repo, or the host blocks Git writes: work in the agreed folder, keep a
  copy of the starting files in `scratch/` for comparison, and tell the user
  nothing was committed. Don't create a repo or work around the block.
- Run the existing tests once and record the result, so old failures aren't
  blamed on the team.

```
.teamwork/<slug>/
  brief.md      agreed goal; only the user changes it
  plan.md       milestones, file ownership, order
  progress.md   current state and next action; rewritten, kept short
  log.md        one line per event: agent started, verdict, decision and why
  work/         worker and explorer reports
  gates/        one verdict file per check: M1-critic-k7.md. End it with random
                characters, never a round number: the checker sees the name
  scratch/      throwaway scripts, one folder per sub-agent
```

Sub-agents write long results to these files and reply with a path and a
sentence. Product code and real tests go in the project, never in `.teamwork/`.

## 3. Plan

For unfamiliar code, send 1-3 explorers (read-only) with different questions.
Then write `plan.md`: milestones that each leave something working and
checkable, the requirements each covers, and which files each worker owns. Two
workers never own the same file at the same time. If they would, run them in
order. Every requirement must belong to a milestone.

## 4. Run each milestone

1. **Build.** Start the workers. Independent ones go in parallel.
2. **Look.** Confirm the files changed and the checks run. Don't review the
   quality yourself; that is the gate's job.
3. **Gate.** Start fresh checkers, in parallel where the host allows. Each
   writes a verdict file that starts with `PASS` or `FAIL`. Compare the project
   before and after: checkers must not change product code.
4. **Fix.** On any FAIL, give the findings to a worker, then gate again with
   **new** checkers. Rerun every gate the fix could affect, not only the one
   that failed.
5. **Record.** When all gates pass, commit on the branch if there is one, and
   update `progress.md` and `log.md`.

A missing verdict, a crash, or a check that couldn't run counts as FAIL. You
may set aside a finding only by showing it is wrong, with a command and its
output, and logging that. Read each verdict file in full, not just its first
line: a PASS with no "Gaps" section, or with anything but "none" in it, or that
mentions wrong behaviour elsewhere, is a FAIL. Track and resolve each distinct
finding and unverified gap in a verdict separately; disproving one does not
clear the others. Check a claimed scope violation against the approved brief,
not a stricter checker-specific convention. A gap gets fixed, or the user
agrees to it. If nobody can be asked, fix it.

If the host refused a checker's command because nobody could approve it, that is
not a flaw in the work. Don't start round after round of checkers into the same
refusal, and don't disguise the command to get it through: tell the user the exact
command, or have an agent that can ask run it.

Fix a gap without making the tool worse at its job. If the behaviour is
reasonable and the only problem is that the user isn't told, telling them, in the
output or the docs, is the fix. A wrong result can't be documented away. Either
way, new checkers decide whether it is closed.

Start every sub-agent with the model and effort the brief gives its level. If the
host refuses one, tell the user (a manager replies `BLOCKED`); don't quietly
switch.

You don't write product code yourself. If a sub-agent dies, check what it left
on disk before starting another.

## 5. Keep your own head clear

After each milestone, `progress.md` must let someone with no memory of this
conversation carry on: what is done, what is open, the next action. If your
context is filling up or the host is about to compact it, update that file. Then
a manager replies `HANDOFF`, and the Sentinel starts a successor. In a flat run,
or as the Sentinel, tell the user to start a new session with "teamwork resume
<slug>".

Keep the user posted. Give them one line when a worker finishes, a gate comes back
(with what it found, if it failed), a fix round starts, a milestone passes, or
something is taking much longer than expected. Update `progress.md` at the same
points, so anyone who asks gets a current answer. A manager sends its lines up the
way `hosts.md` says. Never send them to a checker.

## 6. Final audit

When every milestone has passed, start (as the Sentinel, if managed) one final auditor that has taken no part
in the run. It checks every requirement from a clean start. A FAIL goes back to
step 4. Only a PASS lets you say the job is done.

Then report: what was built, each requirement with its check and result, what
wasn't tested, findings set aside and why, sub-agents used, and where the work
is. Leave merging to the user.

## Stop and ask when

- the same milestone fails its gates three times, counted in `gates/` across all
  its managers
- a requirement is wrong, impossible, or contradicts another
- the work needs something the brief didn't cover: a new account or cost, a
  deploy, a push, a deletion, a message to someone
- the run is heading well past the estimated number of sub-agents

A manager can't ask the user: it replies `BLOCKED` and the Sentinel asks.

Say what is stuck, what was tried, and what you recommend. Never lower a check
to get a pass. The host's own permission rules always apply, to you and to
every sub-agent.

## Resuming

Read `brief.md`, `plan.md`, `progress.md`, the end of `log.md`, and the Git
status. Trust the files and the code over anyone's memory. Rerun the last
milestone's checks before building on it, then continue. As the Sentinel, do the
check in `sentinel.md` on every milestone marked done, and leave the rest to a
new manager. If several unfinished runs exist, ask which one.
