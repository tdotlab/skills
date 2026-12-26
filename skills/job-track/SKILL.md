---
name: job-track
description: Keeps the record of jobs a person has seen, turned down, applied to or heard back from, so no job is shown twice and nothing is forgotten. Use when someone says they applied, got an interview, an offer or a rejection, asks where things stand or who to follow up with, wants to skip a job, or whenever a job search or check has results to save.
---

# Track jobs

The record is `~/job-seeker/<name>/jobs.jsonl`, one job to a line. If you can't write files, keep the same facts in the memory you have.

```json
{"id":"greenhouse:acme:12345","company":"Acme","title":"Content Editor","location":"Remote, Asia","url":"https://...","status":"maybe","why":"country not stated","quote":"","question":"Do you hire in Vietnam?","first_seen":"2026-12-23","checked":"2026-12-23","log":["2026-12-23 found"]}
```

**status:** `no`, `maybe`, `apply`, `drafted`, `applied`, `interview`, `offer`, `rejected`, `closed`, or `skipped` (the person said no). `applied` and what follows it come only from the person, or from a reply they asked you to read.

- **Same job, one line.** It is the same job if the employer's job number matches, or the link without everything after `?`, or the company, title and text. Copies on other boards and one job posted once per country are the same job. Keep the employer's own link. When a copy for another country turns up, tell the person and add the country and link to the `log`. Move the line to that copy only if they can take it there.
- **Another title at a known company is a new job.**
- **A known job with a new place, pay or requirement** gets its line updated. Say what changed. If the change removes the reason for a `no`, make it a `maybe`.
- **Change one line at a time.** Add to its `log` with the date and leave the rest as it is. Keep the reason and the quote for a `no`.

Don't show `no`, `skipped`, `rejected` or `closed` again, except a `no` older than 30 days or one whose deal breaker has left the profile. Open a `maybe` or `apply` again before you mention it if it was last checked over a week ago.

Suggest a follow-up when `applied` has had no news for two weeks. Asked what to chase, go through every `applied` line in the record, older ones first, and count the days from its `log`. The one they just mentioned is rarely the one that's due. When asked how it's going, say what needs the person first, then the counts in one line.
