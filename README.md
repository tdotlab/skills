# skills

One home for my agent skills, shared by every agent I use.

- `skills/` holds skills that work anywhere. Edit them here.
- `tools/` holds skills that belong to one of my tools. They're mirrored from that tool's repo, so edit them there. See [tools/README.md](tools/README.md).

## Install

The general ones, for Claude Code, Codex, OpenCode, Antigravity and [others](https://github.com/vercel-labs/skills):

```sh
npx skills add tdotlab/skills -g
```

One tool's skills, if you have the tool:

```sh
npx skills add tdotlab/skills/tools/joshua -g
```

`npx skills update -g` fetches changes later.

The names of Wake's skills are the same as the ones a Wake vault installs. If yours came from your vault, keep those and skip `tools/wake`.

For Hermes, clone the repo and list the folders you want under `skills.external_dirs` in `~/.hermes/config.yaml`, such as `skills` and `tools/joshua`.

## General skills

| Skill | Use it for |
| --- | --- |
| skill-maker | making, fixing and testing skills like these |
| pdf-tools | reading, filling, making and changing PDFs, scans included |
| agent-builder | building a new agent, bot or automation |
| agent-repair | fixing one that's broken, or that runs fine and is still useless |
| agent-evolve | extending, migrating or tuning one that works |
| job-profile | setting up who a job search is for: the work, the place and the deal breakers |
| job-find | finding open jobs that fit that person, on employers' own pages |
| job-check | reading a whole posting and saying apply, maybe or no, with the line that decided it |
| job-track | keeping the record of jobs seen, turned down and applied to |
| job-apply | drafting a resume, cover note and form answers. It never sends anything |

The five job skills work together and keep their notes in `~/job-seeker/<first name>/` on your own machine, never here.

skill-maker is adapted from Anthropic's [skill-creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator) under the Apache License 2.0, and reworked for any agent. [What changed](skills/skill-maker/NOTICE.md).

pdf-tools is new code, built on one idea each from the PDF skills by [Anthropic](https://github.com/anthropics/skills/tree/main/skills/pdf), [Nous Research](https://github.com/NousResearch/hermes-agent/tree/main/skills/productivity/pdf), [OpenAI](https://github.com/openai/skills/tree/main/skills/.curated/pdf) and [MiniMax](https://github.com/MiniMax-AI/skills/tree/main/skills/minimax-pdf). Its setup downloads PyMuPDF, which has its own license (AGPL-3.0). [Sources and licenses](skills/pdf-tools/NOTICE.md).

The three agent skills began in [tdotlab/agent-builder](https://github.com/tdotlab/agent-builder). Here, the lines that only made sense in ChatGPT, Codex or Superpowers are gone, and a line asking for light process took their place.

[Teamwork](https://github.com/tdotlab/teamwork), for running a big job as a team of sub-agents, now has its own repo and a Hermes plugin. Its skill is mirrored under `tools/teamwork`.

## How the mirror works

A GitHub Action runs once a day, or when you press **Run workflow** under Actions. It copies each tool's skills with the tool's license, and adds a note at the top saying where the original is. New skills are picked up on their own.

It fails, and GitHub emails you, when something needs a person: a skill was deleted or moved, two skills share a name, or a repo can't be read. Everything else still syncs, and the last good copy stays.

To add a tool, add it to [sync/sources.json](sync/sources.json). It has to be a public repo with a license. To try a change first, run `python3 sync/sync.py --check`.

GitHub switches off scheduled Actions in a public repo after 60 days with no activity. If that happens, turn it back on under Actions.
