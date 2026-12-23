# Research, documents and math

For jobs where the result is an answer, a report, a review or a proof. The rest
of the skill still applies. This file says what changes. If a job is part code,
use this only for the milestones that aren't.

## What changes for every kind

- **The product** is the document the user will read. Keep it at the path the
  brief names, not in `.teamwork/`. Where the skill says code, read the document
  and its evidence. Skip the baseline test run if there is nothing to run.
- **Checks** can't always be a command. Write each one so two people would
  agree on the result: "every figure has a source that states it", not "well
  researched". The brief also says what counts as evidence, which sources to
  prefer, the cut-off date, and how long the result should be.
- **"We couldn't settle this" is a valid result**, if the document says so and
  shows what was tried. Filling the hole with a guess is a FAIL.
- **Off limits, always:** invented sources, quotes or data; citing something
  nobody opened; reporting a calculation nobody ran.
- **Gaps** means anything the document says, implies or leaves out that would
  mislead the user. A limit the document already states plainly isn't a gap,
  unless it means a requirement isn't met.
- Checkers get the brief, the document and its evidence list. They don't get
  worker reports, drafts or explorer notes. That includes any shared board or
  feed the host has.

If there is no Git repo, record a hash of the document when the gate starts.
The verdicts only count for that version.

## Research

- **Plan** by question. Send explorers at different questions, or at the same
  one from opposing sides. Tell at least one to look for evidence against the
  answer the user seems to expect.
- **Workers** write the document, plus an evidence list next to it: each claim
  that matters, its source with a link or page, and the date it was read. Mark
  what is a source's claim and what is the team's own conclusion.
- **Critic**: does it answer the question that was asked? Look for missing
  views, conclusions stronger than the evidence, and old sources treated as
  current.
- **Challenger**: search from scratch for evidence that the main conclusions
  are wrong. Don't start from the document's own sources.
- **Auditor**: open the sources. Check every one behind a main conclusion and a
  sample of the rest, and say which you checked. Does the source say that? Is it
  the original, or a copy of a copy? Do two "independent" sources share one
  origin? Redo the arithmetic. A source you can't open is unverified, so say so.

## Reviewing a document

The document under review is **read-only** unless the brief says to edit it. The
product is the review.

- **Explorers** each read the whole document from one angle, such as
  correctness, feasibility, what is missing, or the reader it is meant for.
- **One worker** turns that into a single review: the most serious points first,
  each with the place in the document and why it matters. It checks each point
  against the document and drops the ones that don't hold.
- **Critic**: is each point fair, correct and located? What serious problem did
  the review miss?
- **Challenger**: make the best honest case for the document against each major
  point. A point that doesn't survive is a finding.
- **Auditor**: check that quotes and references match the document, and that the
  document wasn't changed.

## Math and proofs

- **Write the exact statement first**, with every assumption and definition, and
  have the user approve it in the brief. Proving a slightly different statement
  is a FAIL.
- **Explorers** look for known results. If it is already proved, or already
  known to be false, stop and tell the user.
- **Workers** try different routes, each in its own scratch folder, without
  seeing each other's. Number every step and say what it follows from. An
  honest "stuck at step 6" is a useful result.
- **Challenger**: hunt for counterexamples to the statement and to each step.
  Try small, extreme and degenerate cases, by program where possible. Finding
  none in a search is not proof; say how far it went.
- **Auditor**: go line by line. Rederive each step without looking ahead. Check
  that no step assumes the conclusion, that every case is covered, and that each
  cited theorem exists and its conditions are met.
- If a proof assistant such as Lean is available and the brief allows it, a
  proof it accepts settles the steps. Someone still has to check that the
  formal statement matches the approved one, and that nothing was assumed or
  skipped.
- For several finished attempts, gate each one separately. Agreement between
  them isn't evidence, because they may share a mistake.

The document must say how it was checked. Unless a proof assistant accepted it,
say plainly that agents checked it and that this isn't the same as review by a
mathematician.
