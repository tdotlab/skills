# Does the skill open at the right times?

Use this when a skill doesn't open, opens for the wrong jobs, or sits close to another skill.

`SKILL_DIR` is the skill-maker folder.

## 1. Write 12 requests

Save them as `requests.json` in a new folder, outside every folder that agents load skills from:

```json
[
  {"request": "boss sent me a scanned form (w9 FINAL.pdf), can you fill in my address", "should_open": true},
  {"request": "summarize this pdf in two lines", "should_open": false}
]
```

- **6 that should open it.** Vary the wording and use the user's way of talking: file names, half sentences, typos. In at least two, don't name the skill, the tool or the file type.
- **6 near misses that shouldn't.** They share words with the skill but need something else. For a skill that fills in PDF forms, "summarize this pdf" is a good one. "Write a poem" is useless, because nothing would get it wrong.
- Make each one big enough to need help. Agents often skip a skill for a job they can do in one step, whatever the description says.
- Ask for nothing harmful. These go to a real agent. In Hermes, leave out requests to change or delete skills, because it could really do that.

Show the user the list if they're there. They know best what they'd type.

## 2. Test it

**In Claude Code, Codex, OpenCode, Hermes or Antigravity,** use the script. `--agent` is `claude`, `codex`, `opencode`, `hermes` or `antigravity`. Pick the one that the user runs this skill in.

```sh
python3 SKILL_DIR/scripts/tune_description.py path/to/the-skill requests.json --agent claude
```

It sends each request to a new session of that agent and notes whether it opened the skill. First tell the user how many sessions that is, because they count toward that agent's usage: 12 requests are 12 sessions. Add `--model` to use the model that the user really runs.

Runs that failed aren't counted. If they all failed, sign in to that agent or fix what the message names, then try again.

**In any other agent, or if the script can't run,** do it by hand:

1. Open a new session with the skill installed next to the user's other skills.
2. Send one request exactly as written. Don't mention the skill.
3. Note whether the agent opened the skill, then stop it there. Repeat for each request.

**If you can't open sessions either,** give a clean helper the names and descriptions of all the installed skills and the 12 requests in mixed order. Ask which skill it would open for each, if any. Don't say which one you're testing. Tell the user that this checks the wording and not the agent.

## 3. Fix the description

- **Missed a request it should open for:** add that situation in the user's words. If it's the main one, move it to the front.
- **Opened for a near miss:** make the situation narrower, or add "Not for ..." and name that kind of job.
- **Clashes with another skill:** say in both what sets them apart, or merge them. Don't edit a borrowed skill.
- **Never opens at all:** check that the agent lists the skill before you blame the wording.

Name the kind of job, and don't paste in the failed requests one by one. Then try the new line without changing the skill yet:

```sh
python3 SKILL_DIR/scripts/tune_description.py path/to/the-skill requests.json --agent claude --description "Use when ..."
```

The script holds back a third of the requests and shows only how many of those were right. If the practice score goes up and the held-back score doesn't, you fitted the wording to the list. By hand, keep 4 requests aside and try them only at the end.

Agents aren't consistent. When two descriptions are close, add `--runs 3` before you pick one.

Stop after four tries, or sooner when nothing is wrong. The script names the best line so far. Put that one in `SKILL.md`, then run `check_skill.py` again.

## 4. Report

Give the user the old and new description, how many requests each got right, and which agent and model you tested.
