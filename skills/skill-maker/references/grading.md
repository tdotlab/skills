# Grading a run

You're given a run folder. It holds `job.md` (what was asked), `outputs/` (what came back) and `grading.json` (the checks, still blank).

1. Read `job.md`, then open every file in `outputs/`. Judge the files, not what the run says about them.
2. For each check in `grading.json`, set `passed` to `true` or `false`, and write in `evidence` what you saw: a quote, a value, a line number.
3. Where a check can be computed, like a sum or a row count, compute it. Don't judge it by eye.
4. Leave every `text` as it is.

A filled-in check looks like this:

```json
{"text": "Every data row has a margin", "passed": false, "evidence": "Rows 14 and 15 are blank"}
```

Rules:

- **Pass** needs evidence that the job was really done. The right file name with the wrong contents is a fail.
- **When unsure, fail it** and say why. There's no half pass.
- Don't soften a grade because the run explained itself well.

At the end, say which checks were too easy, and what went wrong that no check covers.
