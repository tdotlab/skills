# Full test: with and without the skill

The same requests are done twice, once with the skill and once without it, and both are scored. If the skill doesn't win, it isn't earning its place.

`SKILL_DIR` is the skill-maker folder. `WORK` is a new folder for the test. Keep `WORK` outside every folder that agents load skills from.

## 1. Write the tests

Make `WORK/tests.json` with 2 or 3 realistic requests:

```json
[
  {
    "name": "messy-sales-file",
    "prompt": "my boss sent me sales_q4.csv, can you add a profit margin column? revenue is column C",
    "files": ["inputs/sales_q4.csv"],
    "checks": [
      "The output has a margin column with a percentage in every data row",
      "The original columns are unchanged"
    ]
  }
]
```

- `files` are paths from `WORK`. Leave the list empty if there are none.
- A good check is one that a bad result would fail. "A file was created" is a poor check. "Row 5 shows 42%" is a good one.
- For taste, like writing style or looks, leave `checks` empty and let the user judge.

Show the user the requests before you run them, if they're there.

## 2. Set up a round

```sh
python3 SKILL_DIR/scripts/start_round.py path/to/the-skill WORK
```

When you're improving a skill, compare it with the old copy instead of with nothing:

```sh
python3 SKILL_DIR/scripts/start_round.py path/to/the-skill WORK --old-skill path/to/old-copy
```

This makes `WORK/round-1/` with one folder for each run, and prints the list of `job.md` files. Each holds the exact message for one run. Add `--runs 3` when results vary from run to run.

## 3. Do the runs

**If you can start helper agents:** start one for each `job.md`, all together if you can. Send it the text of that file and nothing else. Don't tell it that it's a test.

**If you can't:** the user can paste each `job.md` into its own new session. If they won't, do only the runs with the skill yourself. Don't fake the runs without it: you know the skill and the checks, so they'd prove nothing. Tell the user that there was no comparison.

If your agent tells you how long a run took or how many tokens it used, save that next to its `job.md` as `timing.json`:

```json
{"total_duration_seconds": 23.3, "total_tokens": 84852}
```

## 4. Score them

```sh
python3 SKILL_DIR/scripts/score_round.py WORK/round-1
```

The first time, this makes a blank `grading.json` for each run. Fill them in as `references/grading.md` says, with a clean helper if you have one. Then run the same command again to get `benchmark.md`.

Look past the average:

- **A check that passes both ways** tells you nothing about the skill. Replace it.
- **A check that fails both ways** may be broken, or the skill misses that part.
- **A check that passes only without the skill** means the skill is doing harm there.
- **One odd run** needs repeating before you believe it.

## 5. Show the user

```sh
python3 SKILL_DIR/scripts/review_round.py WORK/round-1 --static WORK/round-1/review.html
```

This makes one page that shows each result and has a box for comments. The user opens it in a browser and sends back the `feedback.json` it downloads. Empty comments mean that the result was fine. From round 2, add `--previous-workspace WORK/round-1` to show the last results too.

Leave out `--static` to run it as a small local site, which saves comments straight into the round folder. That command keeps running until you stop it, so start it in the background.

If the user can't open a page, show each request and result in the chat and ask what's wrong with it.

## 6. Go again

Improve the skill, run `start_round.py` again for the next round, and repeat. Stop when the user is happy, or when a round changes nothing.

## Comparing two versions blind

When the scores are close, give a clean helper both results as A and B, without saying which is which. Swap the order for half the requests. Ask which one better does what was asked, and why. Only then look up which was which.
