# Hermes profiles

For runs on Hermes where the user chose profiles. Each role is a Hermes profile
of its own, and work reaches it as a card on a Kanban board. Every card runs in a
real session under that profile, where the user can open it later.

The rest of the skill still applies. Where it says to start an agent, create a
card with `kanban_create`. Don't use `delegate_task` for the team.

## Names

Agree them in round 2, one each for the manager, worker and checker. Name new
ones `team-<project>-<role>`, with one short word for the project:
`team-cad-worker`. Several cards can run on one profile at once, so two workers
don't need two profiles. The user can also use profiles they already have.

Run `hermes profile list` first. Never overwrite or change a profile that is
already there. If this project has some, offer to reuse them. If another project
took the name, pick a different word.

The Sentinel needs no profile: this session does it, and stays free between cards.

## Set up, only after the yes to the brief

1. `hermes gateway status`. Nothing picks up cards without a running gateway. If
   it is down, ask the user to start it.
2. For each new profile:
   `hermes profile create <name> --clone --no-alias --description "<its role>"`,
   then `hermes -p <name> config set model.provider <provider>`, and the same for
   `model.default <model>` and `agent.reasoning_effort <effort>`. Ignore the
   warning that the last one isn't a recognized key: it works.
3. `hermes kanban boards create <slug>`. Pass `board: "<slug>"` on every kanban
   call from this session, lookups too, or it reports real cards as not found.
   Cards made by a manager land there by themselves.

## Every card

- `assignee`: the profile. `workspace_kind`: `dir`. `workspace_path`: the project's
  full path. Without those two it works in a temp folder that gets deleted.
- `title`: `M1 r1 worker: reader`, `M1 critic k7`, `M1 manager step 2`. A checker's
  ends like its verdict file, with random characters and no round number.
- `body`: the shared header and the role text from `roles.md`, filled in, then the
  "Card rules" below. The profile knows nothing else about its job.
- `idempotency_key`: the title. Hermes restarts a card that crashed or hit a rate
  limit, and the key stops the second try from making the same cards again.
- Leave out `model` and `provider`. The profile sets them.
- Never make a worker's card a parent of a checker's. A card shows its parents'
  summaries, so the checker would read the builder's side.

**Card rules** (add to every body):

> You were given this as a Kanban card. Finish with `kanban_complete`, not
> `kanban_request_review`: this team has its own checks. The summary is your report
> path and nothing about how it went. Don't create cards unless your role says to.
> Nobody can answer a permission prompt here. If a command is refused, don't work
> around the refusal: do without it, or call `kanban_block` with the exact command
> and why you need it. Don't save anything about this job to memory.
>
> A crash or a rate limit can restart this card with no memory of what you did. Look
> in your scratch folder first and carry on from your own notes. Write each result
> to `notes.md` there as soon as you have it, with the command and its output.

A checker's summary never says PASS or FAIL. Kanban shows a profile its own recent
summaries, and the next checker must not see the last verdict.

## Managers work in steps

A card can't wait for other cards. So a manager does one step per card, and each
step is a new session that picks up from the run folder. Use this text for a
manager's card, with the shared header first and the card rules after it. It
replaces the Manager text in `roles.md`.

> You are the lead for `<milestone, or "planning and M1">`, and nothing after it.
> Read `<path to SKILL.md>` and its `references/`, then the run folder's `plan.md`,
> `progress.md` and `log.md`. Trust files over summaries. Don't build or judge the
> work yourself, and don't change `brief.md`. Workers: `<profile>`. Checkers:
> `<profile>`. You: `<profile>`.
>
> Do the next step of sections 3 and 4 for your milestone, and only that one: plan
> and start the workers, or look at their work and start the checkers, or read the
> verdicts and start a fix, or record that every gate passed. To start agents:
>
> 1. Create one card for each with `kanban_create`, as "Every card" in
>    `hermes-profiles.md` says. Leave `parents` out.
> 2. Create one card for your own profile, `<milestone> manager step <n+1>`. Set
>    `parents` to the ids of **all** the cards from 1, and set `workspace_kind` and
>    `workspace_path` as on every other card. Copy this whole body, shared header
>    included, with the step number raised by one: the next session knows only what
>    the card says. It starts by itself when the parents are done. Without it the
>    run stops here.
>    If a card came out wrong, make a corrected one with a new key and name the bad
>    card's id in your summary. Only the Sentinel can remove it.
> 3. Log each card in `log.md`, update `progress.md`, and finish your own card.
>
> The one exception to the card rules is your summary. Start it with one word, then
> one sentence: `WAITING` (cards are running and the next step is queued), `DONE`
> (every gate for this milestone passed on the current code), `HANDOFF` (stopped
> unfinished) or `BLOCKED` (the user has to decide something; say what).

## The Sentinel

Follow `sentinel.md`, with these differences:

- Create the first manager card, tell the user which profiles and board to watch,
  and end your turn. Don't poll. Each finished or blocked card in the run arrives
  as a message, including those a manager made. A card can take a minute to start.
- A worker's or checker's card finished, or a manager's says `WAITING`: give the
  user one line and end your turn.
- A manager names a bad card: archive it, or two managers will run at once.
- `DONE`, `HANDOFF` or `BLOCKED` from a manager: do what `sentinel.md` says.
- A card hit a rate limit: leave it. Hermes tries again by itself after a few minutes.
  If the same card is cut off three times, tell the user: a paid or different model,
  or fewer cards at once, will get further than waiting.
- A card is blocked or gave up: read why with `kanban_show`. The manager's next
  step is waiting on it. If the user has to decide or allow something, ask, add the
  answer with `kanban_comment`, then `kanban_unblock`. If the card can't be saved,
  archive it and the step waiting on it (`hermes kanban --board <slug> archive
  <id>`) and create a new manager step.
- The final auditor is a card for the checker profile.
- To stop the run, archive its open cards.

With no Sentinel, this session is the lead: create the worker and checker cards
yourself, and take the next step when the last one of a batch reports in.

At the end, ask before deleting any profile or the board. Offer to keep the
profiles for the next job on this project.
