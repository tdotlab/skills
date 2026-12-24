<!-- Written by sync/sync.py. Changes here are overwritten. -->
# Skills that belong to a tool

Each of these is a copy. The tool's own repo is the original, so edit it there.
They only help if you have the tool, so install them one tool at a time.

## joshua

Needs the Joshua MCP server, which lets an agent play PC games. From [tdotlab/joshua](https://github.com/tdotlab/joshua).

```sh
npx skills add tdotlab/skills/tools/joshua -g
```

| Skill | What it says it is for |
| --- | --- |
| joshua | How to play a game through the Joshua MCP server (start_game, step, look_around, repause, look, save_notes, end_session) without getting... |

## wake

Needs a Wake vault. From [tdotlab/wake](https://github.com/tdotlab/wake).

```sh
npx skills add tdotlab/skills/tools/wake -g
```

| Skill | What it says it is for |
| --- | --- |
| brain | The owner's second brain, a shared Obsidian vault of Markdown notes that every agent reads and writes. |
| brain-ingest | Ingest sources into the owner's second brain (Obsidian vault): files dropped in inbox/, a URL, a pasted article, a transcript, notes, an... |
| brain-lint | Health check and maintenance pass over the owner's second brain (Obsidian vault): dead links, orphan notes, notes missing from the index,... |

## teamwork

Needs an agent that can start sub-agents. From [tdotlab/teamwork](https://github.com/tdotlab/teamwork).

```sh
npx skills add tdotlab/skills/tools/teamwork -g
```

| Skill | What it says it is for |
| --- | --- |
| teamwork | Use when the user asks for teamwork or a team of agents on a big build, migration, refactor or research job, a document review or a proof,... |
