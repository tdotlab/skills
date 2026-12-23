# Where this came from

Adapted from Anthropic's `skill-creator` (https://github.com/anthropics/skills, `skills/skill-creator`, commit 719bc4d, last changed April 20, 2026), under the Apache License 2.0. The license is in `LICENSE.txt`. This version was changed in December 2026, and Anthropic has no part in it.

## Changed

- `SKILL.md`: rewritten and much shorter, for any agent.
- `references/testing.md`, `references/triggers.md`, `references/grading.md`: rewritten from sections of the original `SKILL.md` and `agents/grader.md`, `agents/analyzer.md`, `agents/comparator.md` and `references/schemas.md`.
- `scripts/check_skill.py`: from `quick_validate.py`. Needs no extra packages and checks more.
- `scripts/score_round.py`: from `aggregate_benchmark.py`. Makes blank grading files, works out totals itself, and always compares the skill against the baseline, in that order.
- `scripts/review_round.py`: from `eval-viewer/generate_review.py`. Never stops other programs to free a port, and reads and writes UTF-8 on Windows.
- `assets/viewer.html`: from `eval-viewer/viewer.html`. Wording made neutral and web fonts taken out.

- `scripts/tune_description.py`: from `run_eval.py` and `run_loop.py`. Works with Claude Code, Codex, OpenCode, Hermes and Antigravity, and uses nothing that only Unix has. Runs each request once unless told otherwise. A run that failed isn't counted as "didn't open".

## Added

- `scripts/start_round.py`: sets up the folders and messages for a test.
- `references/instruction-files.md`: where each agent keeps rules that always apply.

## Taken out

- `improve_description.py`, which has the `claude` command write each new description. Whichever agent is using the skill writes it now.
- `generate_report.py` and `eval_review.html`, the web pages for the tuner. It prints its results instead.
- `package_skill.py`, and the sections about Claude.ai, Cowork and `.skill` files.

## Ideas, not text, from elsewhere

- Descriptions that never give away the steps: `writing-skills` in obra/superpowers (MIT).
- Matching strictness to risk: OpenAI's `skill-creator` (Apache 2.0).
- Procedure, Pitfalls, Verification: Hermes Agent's skill template (Nous Research).
