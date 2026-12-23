# Where each agent keeps its standing instructions

Rules that should always apply go in these files. Agents read them at the start of every session. Checked against each maker's docs in December 2026. For an agent that isn't here, look it up in its docs. If you can't, say that you don't know. Never guess a file name.

| Agent | Every project | One project |
| --- | --- | --- |
| Claude Code | `~/.claude/CLAUDE.md` | `CLAUDE.md`, or `AGENTS.md` if there's no `CLAUDE.md` |
| Codex | `~/.codex/AGENTS.md` | `AGENTS.md` |
| OpenCode | `~/.config/opencode/AGENTS.md`, or Claude Code's file if that's missing | `AGENTS.md` |
| Antigravity | `~/.gemini/AGENTS.md` | `AGENTS.md` |
| Hermes | `~/.hermes/SOUL.md`. It's meant for personality, but it's the only one read everywhere | `.hermes.md` if there is one, otherwise `AGENTS.md` |
| Muse (Meta's app) | In the app: assistant icon, Identity, then Soul or Memory. No public docs name a file | None known |

`~` is the user's home folder, `C:\Users\NAME` on Windows. Add to what's in the file, and never replace it.
