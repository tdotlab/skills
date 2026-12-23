#!/usr/bin/env python3
"""Set up one round of tests, with and without a skill. Needs only Python 3.9 or later.

Usage: python3 start_round.py SKILL WORK [--old-skill FOLDER] [--runs N]

Reads WORK/tests.json. Makes WORK/round-N/eval-1/with_skill/run-1/job.md and so on.
See references/testing.md.
"""

import argparse
import json
import shutil
import sys
from pathlib import Path


def job_text(test, run_dir, inputs, skill):
    parts = []
    if skill:
        parts.append(f"First read {skill / 'SKILL.md'} and follow it for this job.\n")
    parts.append(test["prompt"].strip() + "\n")
    if inputs:
        parts.append("Files:\n" + "\n".join(f"- {path}" for path in inputs) + "\n")
    parts.append(
        f"Save every file you make in {run_dir / 'outputs'}. "
        "Save your final reply there too, as reply.md. Don't change files anywhere else."
    )
    return "\n".join(parts) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Set up one round of tests for a skill")
    parser.add_argument("skill", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--old-skill", type=Path, help="compare with this older copy, not with no skill")
    parser.add_argument("--runs", type=int, default=1, help="runs of each request, each way (default 1)")
    args = parser.parse_args()

    skill, work = args.skill.resolve(), args.work.resolve()
    old = args.old_skill.resolve() if args.old_skill else None
    for folder in filter(None, (skill, old)):
        if not (folder / "SKILL.md").is_file():
            sys.exit(f"No SKILL.md in {folder}")
        if work == folder or folder in work.parents:
            sys.exit("Keep the test folder outside the skill folder")
    if args.runs < 1:
        sys.exit("--runs must be 1 or more")
    try:
        tests = json.loads((work / "tests.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.exit(f"Write {work / 'tests.json'} first. references/testing.md shows how")
    except json.JSONDecodeError as error:
        sys.exit(f"tests.json isn't valid JSON: {error}")
    if not isinstance(tests, list) or not tests:
        sys.exit("tests.json must be a list with at least one test")
    for number, test in enumerate(tests, 1):
        if not isinstance(test, dict) or not str(test.get("prompt", "")).strip():
            sys.exit(f"Test {number} has no prompt")
        names = [Path(name).name for name in test.get("files", [])]
        if len(names) != len(set(names)):
            sys.exit(f"Test {number} has two files with the same name")
        for name in test.get("files", []):
            if not (work / name).is_file():
                sys.exit(f"Test {number} needs {work / name}, which isn't there")

    number = 1
    while (work / f"round-{number}").exists():
        number += 1
    round_dir = work / f"round-{number}"

    # Test a copy, so that later edits to the skill can't change this round's result.
    skills = work / f"round-{number}-skills"
    ignore = shutil.ignore_patterns("__pycache__", ".git")
    shutil.copytree(skill, skills / "new" / skill.name, ignore=ignore)
    configs = [("with_skill", skills / "new" / skill.name)]
    if old:
        shutil.copytree(old, skills / "old" / skill.name, ignore=ignore)
        configs.append(("old_skill", skills / "old" / skill.name))
    else:
        configs.append(("without_skill", None))

    jobs = []
    for eval_id, test in enumerate(tests, 1):
        eval_dir = round_dir / f"eval-{eval_id}"
        for config, config_skill in configs:
            for run in range(1, args.runs + 1):
                run_dir = eval_dir / config / f"run-{run}"
                (run_dir / "outputs").mkdir(parents=True)
                inputs = []
                for name in test.get("files", []):
                    target = run_dir / "inputs" / Path(name).name
                    target.parent.mkdir(exist_ok=True)
                    shutil.copy2(work / name, target)
                    inputs.append(target)
                job = run_dir / "job.md"
                job.write_text(job_text(test, run_dir, inputs, config_skill), encoding="utf-8")
                # The review page reads the request from here.
                (run_dir / "eval_metadata.json").write_text(
                    json.dumps({"eval_id": eval_id, "eval_name": test.get("name", f"Test {eval_id}"),
                                "prompt": test["prompt"]}, indent=2, ensure_ascii=False),
                    encoding="utf-8")
                jobs.append(job)

    print(f"Made {round_dir}. Send each of these files to its own clean helper:")
    for job in jobs:
        print(job)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
