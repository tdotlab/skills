---
name: skill-maker
description: Use when creating, fixing or testing an agent skill. Covers turning a repeated job into a skill, editing a SKILL.md, a skill that never opens or opens too often, and finding out whether a skill helps at all.
license: Apache-2.0. See LICENSE.txt and NOTICE.md.
---

# Skill maker

Make a small skill that any agent can follow, then prove that it helps. A skill is a folder with a `SKILL.md` file: a short description that agents always see, and instructions they read only when the description fits the job.

In the commands below, `SKILL_DIR` is the folder that holds this file. Use `python` if `python3` isn't found.

## Procedure

To fix a skill that already exists, read all of it, find out what went wrong, then start at step 3. Change only what's broken. Every other step, check and file name stays as it was, unless the user asks.

### 1. Decide whether it should be a skill

Pick the first line that fits:

- **It will happen once:** just do the job. No skill.
- **The agent already does it well unaided:** no skill. Don't guess. If you can start a helper, give it a realistic example of the job with no skill, on the model that the user will run, and look at what it misses. Those misses are what the skill is for.
- **It's one or two rules that always apply:** no skill. They go in the agent's standing instructions, which it reads every time.
- **It's the same exact steps every time, with no judgment:** write a script. Add a skill only if agents need telling when to run it.
- **It repeats, and it needs steps, facts or judgment an agent wouldn't have:** make a skill.

If the answer isn't a skill, say why in a sentence and give the better option. For a rule, that's one plain sentence to paste, such as `Always answer in metric units.`, and where it goes for each agent the user has, from `references/instruction-files.md`. Then stop. Don't build a hook, a script or anything else they didn't ask for, and don't change those files unless they ask.

### 2. Look for one that already exists

If you have the skill-finder skill, use it for this step. If not, look in this order: the skills already installed, the user's own collection, the GitHub account of whoever makes the tool or service (many publish a `skills` folder), then a web search.

- **One covers the job:** recommend it and stop. Read all of it before you do, scripts included, because a skill can tell an agent to do anything.
- **One covers part of the job, or the good parts are spread over several:** tell the user what's missing, then make a small skill for what they asked, in step 4's template, using what you read.
- **None fits, or you can't search:** say so in a line and go on.

Leave a borrowed skill as its maker wrote it, so that updates still work. If you copy from one, check that its license allows it and keep the license with the copy.

### 3. Get the facts

Use what is already in the conversation and files. You need to know:

- what the finished job looks like
- what the user would type when they want it
- the steps, commands and facts an agent would get wrong unaided
- what has gone wrong before

Ask only for what's missing and would change the skill, in one message, three questions at most. If nobody is there to answer, choose the sensible default and say what you chose. Don't write a plan for approval. Go straight to a draft.

### 4. Write it

Make a folder where the user keeps their skills. If you don't know where that is, ask. Name the folder in lowercase words joined by hyphens, and give the skill the same name. Start from this:

```markdown
---
name: folder-name
description: Use when [the situation, in the user's own words]. Covers [other cases and phrases that should set it off].
---

# Title

One or two sentences: what this gets done.

## Procedure

1. First action, with the exact command or an example.
2. Next action.

## Pitfalls

- **What goes wrong:** how to avoid or fix it.

## Verification

- A check that shows the job worked, and what a good result looks like.
```

**The description decides everything.** Agents pick a skill from this line alone.

- Put the trigger in the first 57 characters, and make them read well alone. Some agents show no more than that.
- Say when to use the skill, not how it works. An agent that sees the steps here may follow them and never open the skill.
- Put every "when to use it" here. A "When to use" section in the body is read too late to help.
- Don't use `: ` or ` #` or angle brackets in it. They break the file in some agents.

**The body is for a smaller model than you.**

- Write one action per step, in the order they happen, as an instruction.
- Give the exact command, path or format. Show one good example instead of describing it.
- Give the reason when a rule looks odd. A model that knows why handles cases you didn't list.
- Match strictness to risk. Give exact commands where a slip breaks something, and a goal where many ways work.
- Say what to do when a step fails.
- Before a step that can't be undone, spends money or reaches other people, have the agent show what it will do and wait for a yes.
- Leave out general knowledge. Keep facts about this job, and anything a small model gets wrong.
- Don't name an agent's own tools, because they differ. Say "read the file", "search the web" or "have a clean helper check it, or check it yourself if you can't start one". Command-line programs like `git` are fine: give the exact command.

**Keep it small.** Aim for about 150 lines, and never go over 500. Move detail that only some jobs need to `references/`, and say in `SKILL.md` when to read each file. Put code that agents would rewrite every time in `scripts/`, using only what the language ships with where you can. Don't add a readme, a changelog or empty folders.

### 5. Check the file

```sh
python3 SKILL_DIR/scripts/check_skill.py path/to/the-skill
```

Fix every error. Read each warning, and fix it unless you have a reason not to. Run every script you wrote. If one looks for problems, deletes things or handles private data, give it a case where you know the right answer, and read all it prints. If it works on the user's files, try a messy one too: mixed capitals, blanks, extra columns.

If you can't run Python, check by hand: the name matches the folder, the description starts with the trigger, and every file it mentions exists.

### 6. Try it

Always do the quick try:

1. Write one request the way the user would really type it, with the messy details.
2. Start a helper agent with a clean memory. Give it the skill's path and that request, and nothing you know from writing the skill. If your agent can't start helpers, ask the user to paste the request into a new session, or, if they're away, do the job yourself using only what the skill says.
3. Look at the result itself, and at where the helper got stuck, guessed or ignored a step. Keep the result, so that the user can check it too.

Never try it on the real thing when that sends, pays, deletes or publishes. Make a fake one, and check the real command's options with `--help`.

If you did the job yourself, tell the user that it's weak evidence, because you already knew what you meant. Give them the request to paste into a new session later.

If you can start helpers, do the full test in `references/testing.md` when the user wants proof, when two versions compete, or when a bad result would cost something. It runs the same requests with and without the skill and scores both.

When the skill opens at the wrong times or not at all, or it sounds like one the user already has, tune its description as `references/triggers.md` says. A script does it in Claude Code, Codex, OpenCode, Hermes and Antigravity, and any other agent can do it by hand.

### 7. Improve it

- Fix the cause, not the one example. A skill that only passes its own tests is useless.
- Cut lines that didn't change what the helper did.
- If the output had the wrong shape, show the right shape. That works better than a list of don'ts.
- If helpers kept writing the same code, put that code in `scripts/`.

Repeat steps 5 and 6 until the try goes cleanly or the changes stop helping. After three rounds with no gain, tell the user that the skill may not be worth having.

### 8. Hand it over

Tell the user where the skill is, what sets it off, what you tried and on which model, and what you haven't tested. Show the result of the last try, or the lines that prove it worked, and say where the file is. Name anything the skill drops or changes that they might not expect. Leave the test files unless they want them gone. Don't install, publish or push it unless they asked.

## Pitfalls

- **It passes on a strong model and fails on a cheap one:** try it on the cheapest model that will really use it. If you can't, say so.
- **It helps no more than having no skill:** don't keep it. Every skill's description takes up space in every session.
- **It names one agent's tools or folders:** rewrite the line as the action, or say plainly that the skill is for that agent only.
- **An edit breaks what already worked:** copy the old version outside every skills folder first, and compare against it.
- **Test files end up among the skills:** keep them somewhere else. An agent can load an old copy as a second skill.
- **It holds a password, key or private detail:** take it out and say where the agent should get it instead.

## Verification

- `check_skill.py` shows no errors.
- Someone who reads only the first 57 characters of the description knows when to use it.
- A clean helper, or the user in a new session, finished a realistic request using only the skill. If that didn't happen, you said so.
- The user knows which model it was tried on and what is untested.
